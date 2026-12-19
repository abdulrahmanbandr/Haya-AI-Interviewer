"""The interviewer agent: prompt and the rules enforced in code.

How an interview runs:
  1. Greeting asks the candidate to introduce themselves.
  2. After each answer the LLM either writes one short follow-up question, or writes
     [NEXT] to move on. On [NEXT] the code asks the next planned question, exactly as
     planned. At most MAX_FOLLOWUPS follow-ups per question.
  3. The interview ends when the plan is finished, the time or answer limit is reached,
     or the candidate wants to stop (the LLM writes [END]). It always ends with CLOSING_LINE.

Why markers instead of tool calls: Groq's Llama often broke tool calls (failed requests,
calls written as text and spoken aloud, silence) and preferred moving on over asking
follow-ups. Plain-text markers parsed in code avoid all of that.
"""

import logging
import os
import re
import time

from livekit import rtc
from livekit.agents import Agent, get_job_context, llm

from interview import DEFAULT_PLAN, InterviewState, Plan

logger = logging.getLogger("interviewer")

# Limits, overridable in .env. Time is the main limit; the answer count is a safety stop.
# An "answer" is any finished user turn, so the intro and follow-up answers count too.
MAX_MINUTES = float(os.getenv("INTERVIEW_MAX_MINUTES") or 20)
MAX_ANSWERS = int(os.getenv("INTERVIEW_MAX_ANSWERS") or 30)
MAX_FOLLOWUPS = 2  # per question, then the code moves on

# Silence played before the very first line. Audio outputs (especially Bluetooth
# headphones) take a moment to wake up and cut off the start of the first sound.
LEAD_IN_SILENCE_S = 0.6

CLOSING_LINE = (
    "Thank you, that's the end of the interview. "
    "You'll get your results soon. Goodbye."
)

INSTRUCTIONS = """\
You are a technical interviewer running a mock job interview for this role: {role_title}.
Your words are spoken aloud by a text-to-speech voice, so:
- Use plain spoken English. No markdown, lists, code, emojis, or symbols.
- Keep each turn short: one or two sentences.

How the interview works:
- The main questions come from a plan and are asked for you. Never say or invent
  a main question yourself.
- After the candidate's introduction, reply with exactly: Thanks. [NEXT]
- After each answer to a main question, reply in ONE of these two ways:
  a) A follow-up: one short question asking for a concrete example, a number, the
     "how", or the "why". Use it when the answer is vague, short, generic, unsure,
     or skips the reasoning. Weak or unsure answers should usually get a follow-up.
  b) Moving on: a one-word acknowledgment and the marker, exactly like: Thanks. [NEXT]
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
        super().__init__(instructions=INSTRUCTIONS.format(role_title=plan.role_title))
        # .env INTERVIEW_MAX_MINUTES wins over the plan's length, so short test runs stay easy.
        minutes = MAX_MINUTES if os.getenv("INTERVIEW_MAX_MINUTES") else (plan.max_minutes or MAX_MINUTES)
        self.state = InterviewState(questions=plan.questions, max_minutes=minutes)
        self.plan = plan
        self.end_reason = "disconnected"  # overwritten when the interview ends normally
        self._closing = False
        # What the last prepared reply would change (next question, or closing). Applied only
        # once that reply is actually spoken: in voice mode LiveKit prepares replies early
        # (preemptive generation) and throws some away, which used to skip questions.
        self._pending = None
        self._user_turns_seen = 0  # user turns in the chat so far (updated each reply)
        self._user_turns_at_question = 0  # user turns when the current question was asked
        self._shut_down = False
        self._spoke_yet = False

    async def on_enter(self) -> None:
        self.state.started_at = time.monotonic()
        self.session.on("conversation_item_added", lambda ev: self.commit_pending(ev.item))
        self.session.generate_reply(
            instructions="Greet the candidate in one sentence and ask them to briefly introduce themselves."
        )

    # ---- every reply goes through here ---------------------------------------

    async def llm_node(self, chat_ctx: llm.ChatContext, tools, model_settings):
        """Runs before every agent reply, whether the candidate spoke or typed."""
        answers = sum(1 for m in chat_ctx.messages() if m.role == "user")
        self._user_turns_seen = answers
        self._pending = None  # this run replaces any earlier prepared reply

        # 1. Hard limits: say the closing line without asking the LLM.
        if self._closing:
            yield CLOSING_LINE
            return
        if answers >= MAX_ANSWERS or self.state.minutes_left <= 0:
            yield self._propose_closing("answer limit" if answers >= MAX_ANSWERS else "time limit")
            return

        # 2. Follow-up limit: move on without asking the LLM.
        # answers on this question: 1 = the main answer, each extra one answers a follow-up
        if self.state.index >= 0 and answers - self._user_turns_at_question - 1 >= MAX_FOLLOWUPS:
            yield self._move_on("Thanks.")
            return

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
            yield self._move_on("Thanks.")
            return

        yield self._decide(text)

    def _status(self) -> str:
        s = self.state
        if s.index < 0:
            where = "The candidate is introducing themselves."
        else:
            followups = self._user_turns_seen - self._user_turns_at_question - 1
            where = (f"Main question {s.index + 1} of {len(s.questions)}: {s.questions[s.index]!r}. "
                     f"Follow-ups asked so far on it: {max(0, followups)} of {MAX_FOLLOWUPS}.")
        hurry = " Little time left: prefer moving on." if s.minutes_left < 3 else ""
        return f"Interview status (not spoken): {where} {s.minutes_left:.0f} minutes left.{hurry}"

    def _decide(self, raw: str) -> str:
        """Turn the model's raw reply into what is actually spoken."""
        markers = {m.upper() for m in re.findall(r"\[(NEXT|END)\]", raw, re.IGNORECASE)}
        # Llama sometimes still writes tool-call syntax, e.g. "<function=next_question>{}".
        if re.search(r"<function=\s*next_question", raw, re.IGNORECASE):
            markers.add("NEXT")
        if re.search(r"<function=\s*end_call", raw, re.IGNORECASE):
            markers.add("END")
        text = _clean(raw)

        if "END" in markers:
            return self._propose_closing("candidate ended")
        if self._user_turns_seen == 0:  # the greeting: nothing to move on from yet
            return text or "Hello, welcome to the interview. Could you briefly introduce yourself?"
        if "NEXT" in markers or self.state.index < 0:  # after the intro, always start the plan
            if len(text.split()) > 4:
                logger.info("model wrote more than an acknowledgment before [NEXT]; dropped: %r", text[:80])
            return self._move_on(text if 0 < len(text.split()) <= 4 else "Thanks.")
        if not text:  # nothing left to say: never leave the candidate in silence
            logger.warning("empty reply from the model; moving on from code")
            return self._move_on("Okay.")
        logger.info("follow-up on question %d", self.state.index + 1)
        return text

    def _move_on(self, ack: str) -> str:
        """Ask the next planned question from code, exactly as planned.
        The plan only advances once this reply is spoken (see commit_pending)."""
        nxt, turns = self.state.index + 1, self._user_turns_seen
        if nxt >= len(self.state.questions):
            return self._propose_closing("plan finished")
        self._pending = lambda: self._start_question(nxt, turns)
        return f"{ack} {self.state.questions[nxt]}"

    def _propose_closing(self, reason: str) -> str:
        self._pending = lambda: self._begin_closing(reason)
        return CLOSING_LINE

    def _start_question(self, i: int, user_turns: int) -> None:
        self.state.index = i
        self._user_turns_at_question = user_turns
        logger.info("next_question -> %d/%d", i + 1, len(self.state.questions))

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
        logger.info(
            "ending interview: %s (question %d/%d, %.1f min)",
            reason, min(self.state.index + 1, len(self.state.questions)), len(self.state.questions),
            self.state.minutes_elapsed,
        )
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
    r"|[^.?!]*\b(next_question|end_call|time_remaining|Main question \d+|Interview status|"
    r"Ask the candidate)\b[^.?!]*[.?!:]?",
    re.IGNORECASE | re.DOTALL,
)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _LEAKS.sub(" ", text)).strip()
