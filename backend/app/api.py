"""Haya web API (FastAPI). Stateless: it stores nothing.

Run from backend/:   uv run uvicorn app.api:app --reload --port 8000

Privacy model: the CV, the question plan, the transcript and the report live only in the
candidate's browser tab. Each call gets what it needs in the request and keeps nothing.

  POST /api/plans          CV upload -> question plan (returned, not stored; the CV is discarded)
  POST /api/session        plan -> LiveKit room (the plan rides along as room metadata) + token
  POST /api/report         transcript (from the agent, via the browser) -> graded report
  POST /api/report/pdf     report -> PDF
"""

import json
import logging
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, get_args

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from livekit import api as lk
from pydantic import BaseModel, Field

from app.cv import CVError, extract_text, parse_profile
from app.evaluator import Report, Transcript, evaluate
from app.export import to_pdf
from app.planner import build_plan
from app.schemas import Level, OverallFeedback, QuestionEvaluation

logger = logging.getLogger("api")

MAX_CV_BYTES = 5 * 1024 * 1024
ALLOWED_SUFFIXES = {".pdf", ".docx"}
ROOM_PREFIX = "haya-"

app = FastAPI(title="Haya API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- shapes ------------------------------------------------------------------------------


class Plan(BaseModel):
    role_title: str = Field(max_length=200)
    level: Level
    minutes: float = Field(ge=5, le=30)
    questions: list[str] = Field(min_length=1, max_length=12)
    keyterms: list[str] = Field(default_factory=list, max_length=30)


class Turn(BaseModel):
    speaker: str = Field(pattern="^(interviewer|candidate)$")
    text: str = Field(max_length=5000)
    question_idx: int | None = None


class TranscriptIn(BaseModel):
    role_title: str = Field(max_length=200)
    level: Level | None = None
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
def create_plan(
    cv: Annotated[UploadFile, File()],
    level: Annotated[str, Form()],
    job_description: Annotated[str, Form()] = "",
    minutes: Annotated[float, Form()] = 20,
) -> Plan:
    """Upload a CV and get an interview plan back. Takes ~15-25 s (two LLM calls)."""
    if level not in get_args(Level):
        raise HTTPException(422, f"level must be one of {', '.join(get_args(Level))}")
    suffix = Path(cv.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(422, "Please upload a PDF or Word (.docx) file.")
    data = cv.file.read(MAX_CV_BYTES + 1)
    if len(data) > MAX_CV_BYTES:
        raise HTTPException(413, "That file is over 5 MB.")
    minutes = max(5.0, min(30.0, minutes))

    # Parse from a temporary file that is deleted right away: the CV is never kept.
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(data)
        tmp.flush()
        try:
            text = extract_text(tmp.name)
        except CVError as e:
            raise HTTPException(422, str(e))
    profile = parse_profile(text)
    plan = build_plan(profile, level, job_description.strip() or None, minutes)
    return Plan(role_title=plan.role_title, level=level, minutes=minutes,
                questions=[q.text for q in plan.questions], keyterms=plan.keyterms)


# ---- live session ---------------------------------------------------------------------------


@app.post("/api/session")
async def create_session(plan: Plan):
    """Create the interview room with the plan attached (room metadata), and a token to
    join it. The agent reads the plan from the room; nothing is written anywhere."""
    room = f"{ROOM_PREFIX}{uuid.uuid4()}"
    async with lk.LiveKitAPI() as client:  # reads LIVEKIT_URL / _API_KEY / _API_SECRET
        await client.room.create_room(lk.CreateRoomRequest(
            name=room,
            metadata=plan.model_dump_json(),
            empty_timeout=120,  # the room disappears soon after everyone leaves
        ))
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
            "role_title": t.role_title, "level": t.level, "started_at": t.started_at,
            "questions_total": len(t.questions), "questions_answered": len(r.evaluations),
            "end_reason": t.end_reason,
        },
        "overall": r.overall.model_dump(),
        "evaluations": [e.model_dump() for e in r.evaluations],
    }


@app.post("/api/report")
def create_report(t: TranscriptIn):
    """Grade a transcript and return the report. Takes ~20 s. Nothing is stored."""
    # question_idx is None for the introduction and for a goodbye: neither is an answer.
    if t.questions_asked < 1 or not any(
        turn.speaker == "candidate" and turn.question_idx is not None for turn in t.turns
    ):
        raise HTTPException(422, "The interview ended before you answered a question, so there is nothing to grade.")
    transcript = Transcript(
        id="", role_title=t.role_title, level=t.level, questions=t.questions,
        questions_asked=min(t.questions_asked, len(t.questions)), end_reason=t.end_reason,
        started_at=t.started_at or datetime.now(timezone.utc).isoformat(),
        turns=[turn.model_dump() for turn in t.turns],
    )
    return _report_json(evaluate(transcript))


@app.post("/api/report/pdf")
def report_pdf(r: ReportIn):
    """Render a report (as returned by /api/report) to PDF. Nothing is stored."""
    i = r.interview
    t = Transcript(id="", role_title=str(i.get("role_title", "")), level=i.get("level"),
                   questions=[""] * int(i.get("questions_total", len(r.evaluations))),
                   questions_asked=len(r.evaluations), end_reason=str(i.get("end_reason", "")),
                   started_at=str(i.get("started_at", "")))
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        to_pdf(Report(transcript=t, evaluations=r.evaluations, overall=r.overall), Path(tmp.name))
        pdf = Path(tmp.name).read_bytes()
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="haya-interview-report.pdf"'})
