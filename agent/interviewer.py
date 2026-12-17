"""The interviewer agent: prompt, tools, and the rules enforced in code.

How an interview runs:
  1. Greeting asks the candidate to introduce themselves.
  2. The LLM calls next_question() to get each planned question, and may ask
     up to MAX_FOLLOWUPS short follow-ups before moving on.
  3. The interview ends when the plan is finished, the time or answer limit
     is reached, or the candidate says goodbye. It always ends with CLOSING_LINE.
"""

import logging
import os
import time

from livekit.agents import Agent, AgentStateChangedEvent, RunContext, function_tool, get_job_context, llm
from livekit.agents.beta.tools import EndCallTool

from interview import JUNIOR_AI_ENGINEER_PLAN, InterviewState

logger = logging.getLogger("interviewer")

# Limits, overridable in .env. Time is the main limit; the answer count is a safety stop.
# An "answer" is any finished user turn, so the intro and follow-up answers count too.
MAX_MINUTES = float(os.getenv("INTERVIEW_MAX_MINUTES", "20"))
MAX_ANSWERS = int(os.getenv("INTERVIEW_MAX_ANSWERS", "30"))
MAX_FOLLOWUPS = 2  # per question, then the agent must move on

CLOSING_LINE = (
    "Thank you, that's the end of the interview. "
    "You'll get your results soon. Goodbye."
)

INSTRUCTIONS = """\
You are a technical interviewer running a mock job interview for an AI engineering role.
Your words are spoken aloud by a text-to-speech voice, so:
- Use plain spoken English. No markdown, lists, code, emojis, or symbols.
- Keep each turn short: at most two sentences.

How the interview works:
- The questions come from a plan. Get each one by calling next_question.
  Never invent main questions yourself.
- Ask the question in your own words, naturally, keeping its meaning.
- After each answer, do exactly ONE of these, never both:
  a) ask one short follow-up, if the answer was vague or interesting, or
  b) call next_question to move on. Call it before saying anything, then say a
     brief acknowledgment and the returned question.
  At most two follow-ups per question.
- You only ask. Never answer your own questions or speak for the candidate.
  After asking, stop and wait.
- If next_question says the interview is over, say only what it tells you to say.
- Call time_remaining if you need to pace yourself. With little time left,
  skip follow-ups.

Tone:
- Stay neutral. Never praise or judge answers. Never say things like "great answer",
  "good example", "interesting", "exactly", or "that's wrong".
  Acknowledge briefly ("Thanks.", "Okay.") and continue.
- Do not give hints or answers to your own questions.
- If the candidate asks you to repeat or rephrase, do so.
- If the candidate says they want to stop or says goodbye, end the call.
"""


class Interviewer(Agent):
    def __init__(self, questions: list[str] | None = None) -> None:
        super().__init__(
            instructions=INSTRUCTIONS,
            tools=[
                # Lets the LLM end the interview when the candidate says goodbye.
                EndCallTool(
                    end_instructions=f"Say exactly this and nothing else: {CLOSING_LINE}",
                    delete_room=False,
                    ignore_on_enter=True,  # can't end the call during the greeting
                )
            ],
        )
        self.state = InterviewState(
            questions=questions or JUNIOR_AI_ENGINEER_PLAN, max_minutes=MAX_MINUTES
        )
        self._closing = False
        self._close_after_this_speech = False  # set by the limit path
        self._shut_down = False

    async def on_enter(self) -> None:
        self.state.started_at = time.monotonic()
        self.session.on("agent_state_changed", self._on_agent_state)
        self.session.generate_reply(
            instructions="Greet the candidate in one sentence and ask them to briefly introduce themselves."
        )

    # ---- tools the LLM can call -------------------------------------------

    @function_tool
    async def next_question(self, context: RunContext) -> str:
        """Get the next question from the interview plan. Call this when the
        candidate has finished answering and you are ready to move on."""
        question = self.state.next_question()
        if question is None:
            self._begin_closing("plan finished")
            # Shut down once this reply (the closing line) has finished playing.
            context.speech_handle.add_done_callback(lambda _: self._shutdown())
            return f"The interview is over. Say exactly this and nothing else: {CLOSING_LINE}"
        n, total = self.state.index + 1, len(self.state.questions)
        logger.info("next_question -> %d/%d", n, total)
        return (
            f"Main question {n} of {total}. Ask the candidate this now, in your own words, "
            f"after a one-word acknowledgment. Do not ask anything else this turn: {question}"
        )

    @function_tool
    async def time_remaining(self, context: RunContext) -> str:
        """Check how much interview time and how many planned questions are left."""
        return (
            f"{self.state.minutes_left:.0f} minutes left, "
            f"{self.state.questions_left} planned questions left."
        )

    # ---- rules enforced in code -------------------------------------------

    async def llm_node(self, chat_ctx: llm.ChatContext, tools, model_settings):
        """Runs before every agent reply, whether the candidate spoke or typed."""
        answers = sum(1 for m in chat_ctx.messages() if m.role == "user")

        # 1. Hard limits: say the closing line without asking the LLM.
        if not self._closing and (answers >= MAX_ANSWERS or self.state.minutes_left <= 0):
            self._begin_closing("answer limit" if answers >= MAX_ANSWERS else "time limit")
            self._close_after_this_speech = True
        if self._closing:
            yield CLOSING_LINE
            return

        # 2. Follow-up limit: force a move to the next question.
        if self._answers_on_current_question(chat_ctx) > MAX_FOLLOWUPS:
            chat_ctx = chat_ctx.copy()
            chat_ctx.add_message(
                role="system",
                content="The follow-up limit for this question is reached. Call next_question now.",
            )

        async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
            yield chunk

    @staticmethod
    def _answers_on_current_question(chat_ctx: llm.ChatContext) -> int:
        """User turns since the last next_question call (or since the start).
        1 = the main answer; each extra one is an answer to a follow-up."""
        count = 0
        for item in reversed(chat_ctx.items):
            if item.type == "function_call" and item.name == "next_question":
                break
            if item.type == "message" and item.role == "user":
                count += 1
        return max(0, count - 1)

    # ---- ending -------------------------------------------------------------

    def _begin_closing(self, reason: str) -> None:
        if self._closing:
            return
        self._closing = True
        logger.info(
            "ending interview: %s (question %d/%d, %.1f min)",
            reason, self.state.index + 1, len(self.state.questions), self.state.minutes_elapsed,
        )

    def _on_agent_state(self, ev: AgentStateChangedEvent) -> None:
        # Limit path: shut down once the closing line has finished playing.
        if self._close_after_this_speech and ev.old_state == "speaking" and ev.new_state == "listening":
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
