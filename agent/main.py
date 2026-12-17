"""Voice interview agent: Fish STT -> OpenRouter LLM -> Fish TTS, on LiveKit.

Run from agent/:
    uv run main.py console     # talk through your Mac's mic/speakers (use headphones)
    uv run textmode.py         # type instead of talk: no voice, no LiveKit, no Fish cost
"""

import settings  # noqa: F401  (loads .env first)
from livekit.agents import AgentServer, AgentSession, JobContext, TurnHandlingOptions, cli, inference
from livekit.plugins import fishaudio, silero

from interviewer import Interviewer
from latency import attach_metrics

server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    session = AgentSession(
        stt=fishaudio.STT(model="transcribe-stream-2", keyterms=settings.KEYTERMS),
        llm=settings.build_llm(),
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
