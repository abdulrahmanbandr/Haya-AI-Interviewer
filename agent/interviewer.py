"""The interviewer agent: prompt and the rules enforced in code.

How an interview runs:
  1. Greeting asks the candidate to introduce themselves.
  2. After each answer the LLM either writes one short follow-up question, or writes
     [NEXT] to move on. On [NEXT] the code asks the next planned question, exactly as
     planned. Follow-ups per question are limited (language.py).
  3. The interview ends when the plan is finished, the time or answer limit is reached,
     or the candidate wants to stop. Goodbyes are spotted in code (goodbye.py); the LLM
     writes [END] for other ways of saying it. It always ends with the closing line (language.py).

Why markers instead of tool calls: Groq's Llama often broke tool calls (failed requests,
calls written as text and spoken aloud, silence) and preferred moving on over asking
follow-ups. Plain-text markers parsed in code avoid all of that.
"""

import asyncio
import logging
import os
import re
import time

from livekit import rtc
from livekit.agents import Agent, get_job_context, llm

from goodbye import is_only_hello, wants_to_end
from interview import DEFAULT_PLAN, InterviewState, Plan
from language import LINES

logger = logging.getLogger("interviewer")

# Limits, overridable in .env. Time is the main limit; the answer count is a safety stop.
# An "answer" is any finished user turn, so the intro and follow-up answers count too.
MAX_MINUTES = float(os.getenv("INTERVIEW_MAX_MINUTES") or 20)
MAX_ANSWERS = int(os.getenv("INTERVIEW_MAX_ANSWERS") or 30)
MAX_STOP_WORDS = 15  # longer than this is an answer, not a request to stop (see _decide)

# Silence played before the very first line. Audio outputs (especially Bluetooth
# headphones) take a moment to wake up and cut off the start of the first sound.
LEAD_IN_SILENCE_S = 0.6

# On the website, wait for the browser to say it can play sound before greeting. If it
# never does (old page, lost message), greet anyway after this long.
READY_TIMEOUT_S = 20

# Hang up this long after the time limit even if nobody speaks (the time check in llm_node
# only runs when someone talks). Protects against calls left open.
HARD_STOP_GRACE_S = 90

INSTRUCTIONS = """\
You are a technical interviewer running a mock job interview for this role: {role_title}.
Your words are spoken aloud by a text-to-speech voice, so:
{language_rule}
- Keep each turn short: one or two sentences.

How the interview works:
- The main questions come from a plan and are asked for you. Never say or invent
  a main question yourself.
- After the candidate's introduction, reply with exactly: {thanks} [NEXT]
- After each answer to a main question, reply in ONE of these two ways:
  a) A follow-up: one short question asking for a concrete example, a number, the
     "how", or the "why". Use it when the answer is vague, short, generic, unsure,
     or skips the reasoning. Weak or unsure answers should usually get a follow-up.
  b) Moving on: a one-word acknowledgment and the marker, exactly like: {thanks} [NEXT]
     Use it when the answer was clear and specific, or after a follow-up was answered.
- If the candidate clearly wants to stop or says goodbye, reply with exactly: [END]
- You only ask. Never answer your own questions or speak for the candidate.

Tone:
- Stay neutral. Never praise or judge answers. Never say things like "great answer",
  "good example", "interesting", "exactly", or "that's wrong".
- Do not give hints or answers to your own questions.
- If the candidate asks you to repeat or rephrase, do so, then wait.
"""


class Interviewer(Agent):
    def __init__(self, plan: Plan = DEFAULT_PLAN) -> None:
        self.lines = LINES[plan.language]
        super().__init__(instructions=INSTRUCTIONS.format(
            role_title=plan.role_title, language_rule=self.lines.prompt_rule, thanks=self.lines.thanks))
        # .env INTERVIEW_MAX_MINUTES wins over the plan's length, so short test runs stay easy.
        minutes = MAX_MINUTES if os.getenv("INTERVIEW_MAX_MINUTES") else (plan.max_minutes or MAX_MINUTES)
        self.state = InterviewState(questions=plan.questions, max_minutes=minutes)
        self.plan = plan
        self.end_reason = "disconnected"  # overwritten when the interview ends normally
        self._closing = False
        self.said_goodbye = False  # ended by the candidate's words (not the End button)
        # What the last prepared reply would change (next question, or closing). Applied only
        # once that reply is actually spoken: in voice mode LiveKit prepares replies early
        # (preemptive generation) and throws some away, which used to skip questions.
        self._pending = None
        self._user_turns_seen = 0  # user turns in the chat so far (updated each reply)
        self._user_turns_at_question = 0  # user turns when the current question was asked
        self._shut_down = False
        self._spoke_yet = False
        # Set by main.py: runs once the interview is over, before shutdown (hands the
        # transcript to the browser). None in text mode.
        self.on_finished = None
        # Set by main.py for website calls: an event the browser sets once sound plays.
        self.candidate_ready: asyncio.Event | None = None

    async def on_enter(self) -> None:
        self.state.started_at = time.monotonic()
        self.session.on("conversation_item_added", lambda ev: self.commit_pending(ev.item))
        self._greeting = asyncio.create_task(self._greet())  # keep a reference: tasks can be dropped

    async def _greet(self) -> None:
        if self.candidate_ready:
            try:
                await asyncio.wait_for(self.candidate_ready.wait(), READY_TIMEOUT_S)
            except TimeoutError:
                logger.warning("browser never said it was ready; greeting anyway")
            self.state.started_at = time.monotonic()  # waiting doesn't use up interview time
        if self._closing:
            return
        self._hard_stop = asyncio.create_task(self._stop_when_overdue())
        logger.info("greeting the candidate")
        # Not interruptible: a cough or an early "hello?" must not skip the greeting.
        self.session.generate_reply(
            instructions="Greet the candidate in one sentence and ask them to briefly introduce themselves.",
            allow_interruptions=False,
        )

    # ---- every reply goes through here ---------------------------------------

    async def llm_node(self, chat_ctx: llm.ChatContext, tools, model_settings):
        """Runs before every agent reply, whether the candidate spoke or typed."""
        answers = sum(1 for m in chat_ctx.messages() if m.role == "user")
        self._user_turns_seen = answers
        self._pending = None  # this run replaces any earlier prepared reply

        # 1. Hard limits: say the closing line without asking the LLM.
        if self._closing:
            yield self.lines.closing
            return
        if answers >= MAX_ANSWERS or self.state.minutes_left <= 0:
            yield self._propose_closing("answer limit" if answers >= MAX_ANSWERS else "time limit")
            return

        if answers == 0 and self.lines.greeting:
            yield self.lines.greeting
            return

        # 2. Goodbye: end right away, before anything could move on to another question.
        if any(wants_to_end(t) for t in _unanswered(chat_ctx)):
            yield self._propose_goodbye()
            return

        # "Hello? Can you hear me?" is not an introduction: ask for it again.
        if self.state.index < 0 and answers and all(is_only_hello(t) for t in _unanswered(chat_ctx)):
            yield self.lines.intro_request
            return

        # Follow-up limit: only moving on (or ending) is allowed now.
        # answers on this question: 1 = the main answer, each extra one answers a follow-up
        must_move_on = (self.state.index >= 0
                        and answers - self._user_turns_at_question - 1 >= self.lines.max_followups)

        # 3. Tell the model where the interview stands (replaces a time_remaining tool).
        chat_ctx = chat_ctx.copy()
        chat_ctx.add_message(role="system", content=self._status())

        # 4. Ask the LLM. Replies are one or two short sentences, so collect the whole
        #    reply first, then decide in code what is spoken.
        text = ""
        try:
            async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
                if isinstance(chunk, str):
                    text += chunk
                elif chunk.delta and chunk.delta.content:
                    text += chunk.delta.content
        except Exception as e:
            logger.warning("LLM failed (%s); moving on from code", type(e).__name__)
            yield self._move_on(self.lines.thanks)
            return

        yield self._decide(text, must_move_on, " ".join(_unanswered(chat_ctx)))

    def _status(self) -> str:
        s = self.state
        if s.index < 0:
            where = "The candidate is introducing themselves."
        else:
            followups = self._user_turns_seen - self._user_turns_at_question - 1
            where = (f"Main question {s.index + 1} of {len(s.questions)}: {s.questions[s.index]!r}. "
                     f"Follow-ups asked so far on it: {max(0, followups)} of {self.lines.max_followups}.")
            if followups > 0:
                where += self.lines.after_followup
        hurry = " Little time left: prefer moving on." if s.minutes_left < 3 else ""
        return f"Interview status (not spoken): {where} {s.minutes_left:.0f} minutes left.{hurry}"

    def _decide(self, raw: str, must_move_on: bool = False, said: str = "") -> str:
        """Turn the model's raw reply into what is actually spoken."""
        markers = {m.upper() for m in re.findall(r"\[(NEXT|END)\]", raw, re.IGNORECASE)}
        # Llama sometimes still writes tool-call syntax, e.g. "<function=next_question>{}".
        if re.search(r"<function=\s*next_question", raw, re.IGNORECASE):
            markers.add("NEXT")
        if re.search(r"<function=\s*end_call", raw, re.IGNORECASE):
            markers.add("END")
        text = _clean(raw)

        # Qwen sometimes ended the interview itself after a normal answer. Someone who wants to
        # stop says so briefly (clear goodbyes were already caught in code), so move on instead.
        if "END" in markers and self.lines.guard_end and len(said.split()) > MAX_STOP_WORDS:
            logger.info("model tried to end after a real answer; moving on instead")
            markers = {"NEXT"}

        if "END" in markers:
            return self._propose_goodbye()
        if self._user_turns_seen == 0:  # the greeting: nothing to move on from yet
            return text or self.lines.backup_greeting
        if must_move_on:
            return self._move_on(self.lines.thanks)
        if "NEXT" in markers or self.state.index < 0:  # after the intro, always start the plan
            if len(text.split()) > 4:
                logger.info("model wrote more than an acknowledgment before [NEXT]; dropped: %r", text[:80])
            return self._move_on(text if 0 < len(text.split()) <= 4 else self.lines.thanks)
        if self.lines.acks:  # Qwen: a lone "طيب." means moving on; before a question it's just a habit
            if len(text.split()) <= 3 and not re.search(r"[?؟]", text):
                return self._move_on(self.lines.thanks)
            text = re.sub(r"^(?:طيب|تمام|أوكي|اوكي)[.،,]?\s+", "", text)
        if not text:  # nothing left to say: never leave the candidate in silence
            logger.warning("empty reply from the model; moving on from code")
            return self._move_on(self.lines.okay)
        logger.info("follow-up on question %d", self.state.index + 1)
        return text

    def _move_on(self, ack: str) -> str:
        """Ask the next planned question from code, exactly as planned.
        The plan only advances once this reply is spoken (see commit_pending)."""
        nxt, turns = self.state.index + 1, self._user_turns_seen
        if nxt >= len(self.state.questions):
            return self._propose_closing("plan finished")
        self._pending = lambda: self._start_question(nxt, turns)
        if self.lines.acks:
            ack = self.lines.acks[nxt % len(self.lines.acks)]
        return f"{ack} {self.state.questions[nxt]}"

    def _propose_closing(self, reason: str) -> str:
        self._pending = lambda: self._begin_closing(reason)
        return self.lines.closing

    def _propose_goodbye(self) -> str:
        def apply() -> None:
            self.said_goodbye = True
            self._begin_closing("candidate ended")
        self._pending = apply
        return self.lines.closing

    def _start_question(self, i: int, user_turns: int) -> None:
        self.state.index = i
        self._user_turns_at_question = user_turns
        logger.info("next_question -> %d/%d", i + 1, len(self.state.questions))
        self._publish({"question": str(i + 1), "total": str(len(self.state.questions))})

    def _publish(self, attrs: dict[str, str]) -> None:
        """Share progress with the website (LiveKit participant attributes)."""
        try:
            room = get_job_context().room
        except RuntimeError:
            return  # text mode: no room
        asyncio.create_task(room.local_participant.set_attributes(attrs))

    def commit_pending(self, item) -> None:
        """Apply what the reply that was just spoken changes. A reply enters the chat
        history only after it has played, so this is when it really happened."""
        if item.type == "message" and item.role == "assistant" and self._pending:
            apply, self._pending = self._pending, None
            apply()

    async def tts_node(self, text, model_settings):
        """Speech output. Adds a short silence before the first line (see LEAD_IN_SILENCE_S)."""
        first = not self._spoke_yet
        self._spoke_yet = True
        async for frame in Agent.default.tts_node(self, text, model_settings):
            if first:
                first = False
                n = int(frame.sample_rate * LEAD_IN_SILENCE_S)
                yield rtc.AudioFrame(
                    data=bytes(n * frame.num_channels * 2),  # 16-bit samples, all zero
                    sample_rate=frame.sample_rate,
                    num_channels=frame.num_channels,
                    samples_per_channel=n,
                )
            yield frame

    # ---- ending ----------------------------------------------------------------

    def _begin_closing(self, reason: str) -> None:
        """Runs after the closing line has been spoken (see commit_pending)."""
        if self._closing:
            return
        self._closing = True
        self.end_reason = reason
        self._publish({"ended": reason})
        logger.info(
            "ending interview: %s (question %d/%d, %.1f min)",
            reason, min(self.state.index + 1, len(self.state.questions)), len(self.state.questions),
            self.state.minutes_elapsed,
        )
        asyncio.create_task(self._finish())

    async def end_now(self, reason: str) -> None:
        """The candidate pressed End on the website: stop talking and wrap up."""
        if self._closing:
            return
        self.session.interrupt(force=True)  # even during the greeting, which speech can't interrupt
        self._pending = None
        self._begin_closing(reason)

    async def _stop_when_overdue(self) -> None:
        await asyncio.sleep(self.state.max_minutes * 60 + HARD_STOP_GRACE_S)
        if not self._closing:
            logger.warning("interview ran past its limit with no reply; ending it")
            await self.end_now("time limit")

    async def _finish(self) -> None:
        if self.on_finished:
            try:
                await asyncio.wait_for(self.on_finished(), timeout=10)
            except Exception:
                logger.exception("finishing hook failed")
        self._shutdown()

    def _shutdown(self) -> None:
        if self._shut_down:
            return
        self._shut_down = True
        self.session.shutdown()
        try:
            get_job_context().shutdown(reason="interview finished")
        except RuntimeError:
            pass  # no job context (text-only mode)


# Model output that must never be spoken: markers, tool-call text, leaked status/instructions.
_LEAKS = re.compile(
    r"\[(NEXT|END)\]|<function=.*?(</function>|$)|</?function[^>]*>"
    r"|[^.?!؟]*\b(next_question|end_call|time_remaining|Main question \d+|Interview status|"
    r"Ask the candidate)\b[^.?!؟]*[.?!؟:]?",
    re.IGNORECASE | re.DOTALL,
)


def _unanswered(chat_ctx: llm.ChatContext) -> list[str]:
    """What the candidate said since the interviewer last spoke. Usually one turn; more when
    speech was split, or when they talked over a reply before it was heard."""
    said = []
    for m in reversed(chat_ctx.messages()):
        if m.role == "assistant":
            break
        if m.role == "user" and m.text_content:
            said.append(m.text_content)
    return said


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _LEAKS.sub(" ", text)).strip()
