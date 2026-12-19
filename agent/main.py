"""Voice interview agent: Fish STT -> OpenRouter LLM -> Fish TTS, on LiveKit.

Run from agent/:
    uv run main.py console     # talk through your Mac's mic/speakers (use headphones)
    uv run textmode.py         # type instead of talk: no voice, no LiveKit, no Fish cost

Use a CV-based plan from the backend planner:
    INTERVIEW_PLAN=../data/plans/<name>.json uv run main.py console
"""

import settings  # noqa: F401  (loads .env first)
from livekit.agents import (
    AgentServer,
    AgentSession,
    APIConnectOptions,
    JobContext,
    SessionConnectOptions,
    TurnHandlingOptions,
    cli,
    inference,
)
from livekit.plugins import fishaudio, silero

from interview import load_plan
from interviewer import Interviewer
from latency import attach_metrics
from transcript import TranscriptRecorder

server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    plan = load_plan(settings.INTERVIEW_PLAN)
    session = AgentSession(
        # Keyterms from the CV help the recognizer with technical words.
        stt=fishaudio.STT(model="transcribe-stream-2", keyterms=plan.keyterms or settings.DEFAULT_KEYTERMS),
        llm=settings.build_llm(),
        tts=fishaudio.TTS(latency_mode="balanced"),
        vad=silero.VAD.load(),
        turn_handling=TurnHandlingOptions(
            turn_detection=inference.TurnDetector(),
            preemptive_generation={"enabled": True},
        ),
        # One quick LLM retry, then the interviewer's own fallback takes over (see llm_node).
        # The default (3 retries, 2 s apart) left the candidate in silence for ~8 s.
        conn_options=SessionConnectOptions(
            llm_conn_options=APIConnectOptions(max_retry=1, retry_interval=0.3),
        ),
    )
    attach_metrics(session, ctx)

    agent = Interviewer(plan)
    recorder = TranscriptRecorder(session, agent, source="voice")
    ctx.add_shutdown_callback(recorder.save)  # runs on every ending, including disconnects

    await session.start(room=ctx.room, agent=agent)


if __name__ == "__main__":
    cli.run_app(server)
