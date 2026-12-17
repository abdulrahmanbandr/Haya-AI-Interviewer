"""M0 spike: Fish STT -> OpenRouter LLM -> Fish TTS, with per-turn latency logging.

Run from agent/:
    uv run main.py console     # talk through your Mac's mic/speakers (use headphones)
"""

import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    AgentStateChangedEvent,
    JobContext,
    TurnHandlingOptions,
    cli,
    get_job_context,
    inference,
    llm,
)
from livekit.agents.beta.tools import EndCallTool
from livekit.plugins import fishaudio, openai, silero

from latency import attach_metrics

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# M0 placeholders. In M2 these come from the parsed CV.
KEYTERMS = [
    "Kubernetes", "Terraform", "Docker", "PyTorch", "LiveKit",
    "Whisper", "wav2vec", "MLOps", "CI/CD", "AWS",
]

# Interviewer LLM. Pinned hosts keep latency numbers comparable between runs.
LLM_MODEL = "openai/gpt-oss-120b"
LLM_PROVIDERS = ["groq", "cerebras"]

# Interview limits, overridable in .env. The interview ends after whichever comes first.
# Time is the main limit; the answer count is a safety stop.
# An "answer" is any finished user turn, so the intro and follow-up answers count too.
MAX_MINUTES = float(os.getenv("INTERVIEW_MAX_MINUTES", "20"))
MAX_ANSWERS = int(os.getenv("INTERVIEW_MAX_ANSWERS", "15"))

CLOSING_LINE = (
    "Thank you, that's the end of the interview. "
    "You'll get your results soon. Goodbye."
)

logger = logging.getLogger("interviewer")

INSTRUCTIONS = """\
You are a technical interviewer running a mock job interview for an AI engineering role.
Your words are spoken aloud by a text-to-speech voice, so:
- Use plain spoken English. No markdown, lists, code, emojis, or symbols.
- Keep each turn short: one or two sentences, then one question.

Behavior:
- Ask exactly one question at a time and wait for the answer.
- Stay neutral. Never praise or judge answers ("great answer", "that's wrong").
  Acknowledge briefly ("Thanks.", "Okay, let's move on.") and continue.
- If an answer is vague, ask one short follow-up for specifics. Otherwise move to a new topic.
- If the candidate asks you to repeat or rephrase, do so.
- Do not give hints or answers to your own questions.
- If the candidate says they want to stop or says goodbye, end the call.
"""


class Interviewer(Agent):
    def __init__(self) -> None:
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
        self._started_at = 0.0
        self._closing = False

    async def on_enter(self) -> None:
        self._started_at = time.monotonic()
        self.session.on("agent_state_changed", self._on_agent_state)
        self.session.generate_reply(
            instructions="Greet the candidate in one sentence and ask them to briefly introduce themselves."
        )

    async def llm_node(self, chat_ctx: llm.ChatContext, tools, model_settings):
        """Runs before every agent reply, whether the candidate spoke or typed.

        Limits are enforced here in code, not by the LLM, so the interview
        always ends on time even if the model loses count.
        """
        answers = sum(1 for m in chat_ctx.messages() if m.role == "user")
        minutes = (time.monotonic() - self._started_at) / 60
        if self._closing or answers >= MAX_ANSWERS or minutes >= MAX_MINUTES:
            if not self._closing:
                reason = "answer limit" if answers >= MAX_ANSWERS else "time limit"
                logger.info("ending interview: %s (%d answers, %.1f min)", reason, answers, minutes)
            self._closing = True
            yield CLOSING_LINE  # skip the LLM: say the fixed closing line
            return

        async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
            yield chunk

    def _on_agent_state(self, ev: AgentStateChangedEvent) -> None:
        # Shut down once the closing line has finished playing.
        if self._closing and ev.old_state == "speaking" and ev.new_state == "listening":
            self.session.shutdown()
            try:
                get_job_context().shutdown(reason="interview finished")
            except RuntimeError:
                pass  # no job context (text-only tests)


server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    session = AgentSession(
        stt=fishaudio.STT(model="transcribe-stream-2", keyterms=KEYTERMS),
        llm=openai.LLM.with_openrouter(
            model=LLM_MODEL,
            provider={
                "order": LLM_PROVIDERS,
                "allow_fallbacks": False,  # never silently route to a slow host
                "data_collection": "deny",  # privacy: no hosts that train on prompts
            },
            reasoning_effort="low",  # gpt-oss reasons before answering; keep it short for TTFT
            temperature=0.5,
        ),
        tts=fishaudio.TTS(latency_mode="balanced"),
        vad=silero.VAD.load(),
        turn_handling=TurnHandlingOptions(
            turn_detection=inference.TurnDetector(),
            preemptive_generation={"enabled": True},
        ),
    )
    attach_metrics(session, ctx)

    await session.start(room=ctx.room, agent=Interviewer())


if __name__ == "__main__":
    cli.run_app(server)
