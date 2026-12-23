"""Haya web API (FastAPI). Stores nothing about candidates.

Run from backend/:   uv run uvicorn app.api:app --reload --port 8000

Privacy model: the CV, the question plan, the transcript and the report live only in the
candidate's browser tab. Each call gets what it needs in the request and keeps nothing.

  GET  /api/status         free interviews left (the website also calls it to wake the server)
  POST /api/plans          CV upload -> question plan + a signed plan pass (the CV is discarded)
  POST /api/session        signed plan pass -> LiveKit room and token; uses one free interview
  POST /api/report         signed transcript pass (from the agent, via the browser) -> report
  POST /api/report/pdf     report -> PDF

Protection (app/guard.py, app/signing.py): a limited number of free interviews, one per
person, rate limits, at most MAX_LIVE_INTERVIEWS calls at once, and signed passes so the
API can't be used without going through the interview.
"""

import asyncio
import logging
import os
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, get_args

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from livekit import api as lk
from pydantic import BaseModel, Field

from app.cv import CVError, extract_text, parse_profile
from app.evaluator import Report, Transcript, evaluate
from app.export import to_pdf
from app import guard
from app.signing import BadPass, sign, verify
from app.planner import build_plan
from app.schemas import Language, Level, OverallFeedback, QuestionEvaluation

logger = logging.getLogger("api")

MAX_CV_BYTES = 5 * 1024 * 1024
ALLOWED_SUFFIXES = {".pdf", ".docx"}
ROOM_PREFIX = "haya-"
MAX_MINUTES = float(os.getenv("INTERVIEW_MAX_MINUTES") or 20)
PLAN_PASS_TTL_S = 2 * 3600

# Websites allowed to call the API, comma-separated (e.g. https://tryhaya.site).
ALLOWED_ORIGINS = [o.strip() for o in (os.getenv("ALLOWED_ORIGINS") or
                   "http://localhost:3000,http://127.0.0.1:3000").split(",") if o.strip()]

plan_limit = guard.RateLimit(4, 3600)    # CV uploads per network per hour (each costs two LLM calls)
report_limit = guard.RateLimit(4, 3600)  # gradings per network per hour
pdf_limit = guard.RateLimit(30, 3600)
_graded: dict[str, int] = {}             # room -> times graded (room names only, in memory)
_starting = asyncio.Lock()               # one call starts at a time, so the live count is right
_recent: dict[str, float] = {}           # rooms this API created lately: LiveKit lists new rooms late
RECENT_S = 30


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await guard.setup()
    yield


app = FastAPI(title="Haya API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type", "x-haya-device"],
)


@app.exception_handler(TimeoutError)
async def too_slow(_request: Request, _exc: TimeoutError) -> JSONResponse:
    return JSONResponse({"detail": "Haya is taking too long right now. Please try again in a minute."}, 503)


@app.get("/api/status")
async def status():
    return {"free_total": guard.FREE_INTERVIEWS, "free_left": await guard.free_left()}


# ---- shapes ------------------------------------------------------------------------------


class Plan(BaseModel):
    role_title: str = Field(max_length=200)
    level: Level
    language: Language = "en"
    minutes: float = Field(ge=5, le=30)
    questions: list[str] = Field(min_length=1, max_length=12)
    keyterms: list[str] = Field(default_factory=list, max_length=30)


class SignedPass(BaseModel):
    data: str = Field(max_length=400_000)
    sig: str = Field(max_length=128)


class Turn(BaseModel):
    speaker: str = Field(pattern="^(interviewer|candidate)$")
    text: str = Field(max_length=5000)
    question_idx: int | None = None


class TranscriptIn(BaseModel):
    role_title: str = Field(max_length=200)
    level: Level | None = None
    language: Language = "en"
    questions: list[str] = Field(max_length=12)
    questions_asked: int = Field(ge=0, le=12)
    end_reason: str = Field(max_length=100)
    started_at: str
    turns: list[Turn] = Field(max_length=400)


class ReportIn(BaseModel):
    interview: dict
    overall: OverallFeedback
    evaluations: list[QuestionEvaluation]


# ---- plans ------------------------------------------------------------------------------


@app.post("/api/plans")
async def create_plan(
    request: Request,
    cv: Annotated[UploadFile, File()],
    level: Annotated[str, Form()],
    job_description: Annotated[str, Form()] = "",
    minutes: Annotated[float, Form()] = 20,
    language: Annotated[str, Form()] = "en",
):
    """Upload a CV and get an interview plan back. Takes ~10 s (two LLM calls)."""
    await guard.check_allowed(request)  # don't spend on a CV if they can't have an interview
    plan_limit.check(request)
    return await run_in_threadpool(_make_plan, cv, level, job_description, minutes, language)


def _make_plan(cv: UploadFile, level: str, job_description: str, minutes: float, language: str) -> dict:
    if level not in get_args(Level):
        raise HTTPException(422, f"level must be one of {', '.join(get_args(Level))}")
    if language not in get_args(Language):
        raise HTTPException(422, f"language must be one of {', '.join(get_args(Language))}")
    suffix = Path(cv.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(422, "Please upload a PDF or Word (.docx) file.")
    data = cv.file.read(MAX_CV_BYTES + 1)
    if len(data) > MAX_CV_BYTES:
        raise HTTPException(413, "That file is over 5 MB.")
    minutes = max(5.0, min(MAX_MINUTES, minutes))

    # Parse from a temporary file that is deleted right away: the CV is never kept.
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(data)
        tmp.flush()
        try:
            text = extract_text(tmp.name)
        except CVError as e:
            raise HTTPException(422, str(e))
    profile = parse_profile(text)
    built = build_plan(profile, level, job_description.strip() or None, minutes, language)
    plan = Plan(role_title=built.role_title, level=level, language=language, minutes=minutes,
                questions=[q.text for q in built.questions], keyterms=built.keyterms)
    # The plan comes back to the browser with a signed pass: only this exact plan can start a call.
    return {"plan": plan.model_dump(), "pass": sign("plan", plan.model_dump(), PLAN_PASS_TTL_S)}


# ---- live session ---------------------------------------------------------------------------


@app.post("/api/session")
async def create_session(request: Request, plan_pass: SignedPass):
    """Start the call for a signed plan, using one free interview. The agent reads the plan
    from the room's metadata, which only the API can set."""
    try:
        plan = Plan(**verify("plan", plan_pass.model_dump()))
    except (BadPass, ValueError) as e:
        raise HTTPException(403, f"This interview can't be started ({e}). Please upload your CV again.")
    room = f"{ROOM_PREFIX}{uuid.uuid4()}"
    async with _starting, lk.LiveKitAPI() as client:  # reads LIVEKIT_URL / _API_KEY / _API_SECRET
        # Every interview room counts, even one nobody has joined yet. A room closes about a
        # minute after it empties (empty_timeout below), so finished calls free their place.
        now = time.monotonic()
        for name, t in list(_recent.items()):
            if now - t > RECENT_S:
                del _recent[name]
        live = {r.name for r in (await client.room.list_rooms(lk.ListRoomsRequest())).rooms
                if r.name.startswith(ROOM_PREFIX)} | set(_recent)
        if len(live) >= guard.MAX_LIVE:
            raise HTTPException(429, "Haya is busy with other interviews right now. Please try again in a few minutes.")
        async with guard.Claim(request):  # takes the free interview only if the room is created
            await client.room.create_room(lk.CreateRoomRequest(
                name=room,
                metadata=plan.model_dump_json(),
                empty_timeout=60,     # closes a minute after it empties (or if nobody joins)
                departure_timeout=10,  # and soon after the last person leaves
            ))
            _recent[room] = time.monotonic()
    token = (
        lk.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"])
        .with_identity(f"candidate-{uuid.uuid4().hex[:8]}")
        .with_name("Candidate")
        .with_grants(lk.VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True))
        .to_jwt()
    )
    return {"token": token, "url": os.environ["LIVEKIT_URL"], "room": room}


# ---- reports --------------------------------------------------------------------------------


def _report_json(r: Report) -> dict:
    t = r.transcript
    return {
        "interview": {
            "role_title": t.role_title, "level": t.level, "language": t.language, "started_at": t.started_at,
            "questions_total": len(t.questions), "questions_answered": len(r.evaluations),
            "end_reason": t.end_reason,
        },
        "overall": r.overall.model_dump(),
        "evaluations": [e.model_dump() for e in r.evaluations],
    }


@app.post("/api/report")
async def create_report(request: Request, transcript_pass: SignedPass):
    """Grade the transcript the agent signed. Takes ~20 s. Nothing is stored."""
    try:
        body = verify("transcript", transcript_pass.model_dump())
        room = str(body["room"])
        t = TranscriptIn(**body["transcript"])
    except (BadPass, KeyError, ValueError) as e:
        raise HTTPException(403, f"This interview can't be graded ({e}).")
    if _graded.get(room, 0) >= 2:  # a retry is fine; endless re-grading is not
        raise HTTPException(429, "This interview has already been graded.")
    report_limit.check(request)
    # question_idx is None for the introduction and for a goodbye: neither is an answer.
    if t.questions_asked < 1 or not any(
        turn.speaker == "candidate" and turn.question_idx is not None for turn in t.turns
    ):
        raise HTTPException(422, "The interview ended before you answered a question, so there is nothing to grade.")
    transcript = Transcript(
        id="", role_title=t.role_title, level=t.level, questions=t.questions,
        questions_asked=min(t.questions_asked, len(t.questions)), end_reason=t.end_reason,
        language=t.language,
        started_at=t.started_at or datetime.now(timezone.utc).isoformat(),
        turns=[turn.model_dump() for turn in t.turns],
    )
    _graded[room] = _graded.get(room, 0) + 1
    return _report_json(await run_in_threadpool(evaluate, transcript))


@app.post("/api/report/pdf")
def report_pdf(request: Request, r: ReportIn):
    """Render a report (as returned by /api/report) to PDF. Nothing is stored."""
    pdf_limit.check(request)
    i = r.interview
    t = Transcript(id="", role_title=str(i.get("role_title", "")), level=i.get("level"),
                   questions=[""] * int(i.get("questions_total", len(r.evaluations))),
                   questions_asked=len(r.evaluations), end_reason=str(i.get("end_reason", "")),
                   started_at=str(i.get("started_at", "")),
                   language="ar" if i.get("language") == "ar" else "en")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        to_pdf(Report(transcript=t, evaluations=r.evaluations, overall=r.overall), Path(tmp.name))
        pdf = Path(tmp.name).read_bytes()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="haya-interview-report.pdf"'})
