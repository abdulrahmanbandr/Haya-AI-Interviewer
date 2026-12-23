"""Voice interview agent: Fish STT -> OpenRouter LLM -> Fish TTS, on LiveKit.

Run from agent/:
    uv run main.py console     # talk through your Mac's mic/speakers (use headphones)
    INTERVIEW_LANGUAGE=ar uv run main.py console   # the same, in Saudi Arabic
    uv run textmode.py         # type instead of talk: no voice, no LiveKit, no Fish cost

Use a CV-based plan from the backend planner:
    INTERVIEW_PLAN=../data/plans/<name>.json uv run main.py console

For the website, run the worker in dev mode (it joins rooms the website creates):
    uv run main.py dev --log-level info
A website room carries its plan as room metadata. At the end the transcript is sent to the
candidate's browser; nothing is stored (set SAVE_TRANSCRIPTS=1 to keep a copy in development).
"""

import asyncio
import logging


import settings  # noqa: F401  (loads .env first)
from livekit import rtc
from livekit.agents import (
    AgentServer,
    AgentSession,
    APIConnectOptions,
    JobContext,
    JobProcess,
    SessionConnectOptions,
    TurnHandlingOptions,
    cli,
    inference,
)
from livekit.agents.worker import ServerEnvOption
from livekit.plugins import fishaudio, silero

from interview import DEFAULT_PLANS, load_plan, plan_from_metadata
from interviewer import Interviewer
from latency import attach_metrics
from transcript import TranscriptRecorder

logger = logging.getLogger("main")



def prewarm(proc: JobProcess) -> None:
    """Runs once per worker process, before any call: load the voice-activity model here so
    a call doesn't wait for it."""
    proc.userdata["vad"] = silero.VAD.load()


# One spare process is plenty for 2 calls at a time (the production default keeps 8 warm,
# which needs far more memory than a small deployment has).
server = AgentServer(setup_fnc=prewarm, num_idle_processes=ServerEnvOption(dev_default=0, prod_default=1))

WEB_ROOM_PREFIX = "haya-"


def choose_plan(room_name: str, metadata: str):
    if room_name.startswith(WEB_ROOM_PREFIX) and metadata:  # created by the website
        return plan_from_metadata(metadata)
    if settings.INTERVIEW_PLAN:  # console / local testing
        return load_plan(settings.INTERVIEW_PLAN)
    return DEFAULT_PLANS[settings.INTERVIEW_LANGUAGE]


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    plan = choose_plan(ctx.job.room.name, ctx.job.room.metadata)
    logger.info("plan: %s (%d questions)", plan.role_title, len(plan.questions))
    voice = settings.VOICES[plan.language]
    session = AgentSession(
        # Keyterms from the CV help the recognizer with technical words.
        stt=fishaudio.STT(model="transcribe-stream-2", keyterms=plan.keyterms or settings.DEFAULT_KEYTERMS),
        llm=settings.build_llm(plan.language),
        tts=fishaudio.TTS(latency_mode="balanced", **({"voice_id": voice} if voice else {})),
        vad=ctx.proc.userdata["vad"],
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
    agent.on_finished = lambda: recorder.deliver(ctx.room)  # transcript → the browser
    ctx.add_shutdown_callback(recorder.save)  # development only (SAVE_TRANSCRIPTS=1)

    await ctx.connect()
    if ctx.job.room.name.startswith(WEB_ROOM_PREFIX):
        # The website calls this once the microphone is on and Haya's sound is playing.
        agent.candidate_ready = asyncio.Event()

        @ctx.room.local_participant.register_rpc_method("haya.ready")
        async def candidate_ready(data: rtc.RpcInvocationData) -> str:
            agent.candidate_ready.set()
            return "ok"

    # record=False: LiveKit Cloud would otherwise keep audio and transcripts of each call.
    await session.start(room=ctx.room, agent=agent, record=False)

    # The website's End button calls this. The transcript then arrives separately on the
    # "haya.transcript" text stream, just before the agent leaves.
    @ctx.room.local_participant.register_rpc_method("haya.end")
    async def end_interview(data: rtc.RpcInvocationData) -> str:
        await agent.end_now("candidate ended")
        return "ok"


if __name__ == "__main__":
    cli.run_app(server)
