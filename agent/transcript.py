"""Records every interview turn and hands the transcript over when the interview ends.

Privacy: by default nothing is stored. On the website the transcript is sent to the
candidate's browser (deliver), which asks the backend to grade it; it lives only in that tab.

For local development only, SAVE_TRANSCRIPTS=1 also saves it to Postgres (DATABASE_URL),
or to data/transcripts/<id>.json if the database can't be reached.
"""

import json
import logging
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import asyncpg
from livekit import rtc
from livekit.agents import AgentSession, ConversationItemAddedEvent

from goodbye import is_only_goodbye
from signing import sign
from interviewer import Interviewer

logger = logging.getLogger("transcript")

ROOT = Path(__file__).resolve().parent.parent

SAVE_TRANSCRIPTS = os.getenv("SAVE_TRANSCRIPTS", "").lower() in ("1", "true", "yes")
TRANSCRIPT_TOPIC = "haya.transcript"  # the website listens on this text-stream topic
TRANSCRIPT_PASS_TTL_S = 24 * 3600  # the browser must ask for the report within a day


@dataclass
class Turn:
    speaker: str  # "interviewer" or "candidate"
    text: str
    spoken_at: datetime
    question_idx: int | None  # planned question (1-based) this turn belongs to; None = intro
    interrupted: bool


class TranscriptRecorder:
    def __init__(self, session: AgentSession, agent: Interviewer, source: str) -> None:
        self.id = uuid.uuid4()
        self.agent = agent
        self.source = source  # "voice" or "text"
        self.started_at = datetime.now(timezone.utc)
        self.turns: list[Turn] = []
        self._saved = False
        session.on("conversation_item_added", self._on_item)

    def _on_item(self, ev: ConversationItemAddedEvent) -> None:
        item = ev.item
        if item.type != "message" or item.role not in ("user", "assistant") or not item.text_content:
            return
        # Let the agent apply what this reply changes first (e.g. moving to the next
        # question), so the turn is tagged with the question it actually belongs to.
        self.agent.commit_pending(item)
        idx = self.agent.state.index
        n = len(self.agent.state.questions)
        self.turns.append(Turn(
            speaker="interviewer" if item.role == "assistant" else "candidate",
            text=item.text_content.strip(),
            spoken_at=datetime.fromtimestamp(item.created_at, timezone.utc),
            question_idx=min(idx + 1, n) if idx >= 0 else None,
            interrupted=bool(item.interrupted),
        ))

    def payload(self) -> dict:
        """What the website needs to get the report graded (backend POST /api/report)."""
        self._untag_goodbye()
        h = self._header()
        return {
            "role_title": h["role_title"], "level": h["level"], "language": h["language"],
            "questions": h["questions"],
            "questions_asked": h["questions_asked"], "end_reason": h["end_reason"],
            "started_at": h["started_at"].isoformat(),
            "turns": [{"speaker": t.speaker, "text": t.text, "question_idx": t.question_idx} for t in self.turns],
        }

    def _untag_goodbye(self) -> None:
        """A goodbye is not an answer: detach it from its question so it is never graded."""
        for t in self.turns:
            if t.speaker == "candidate" and is_only_goodbye(t.text):
                t.question_idx = None
        # Said in other words and recognized by the LLM ("I think I'm done here").
        last = next((t for t in reversed(self.turns) if t.speaker == "candidate"), None)
        if self.agent.said_goodbye and last and len(last.text.split()) <= 12:
            last.question_idx = None

    def _questions_asked(self) -> int:
        """Questions to grade. If the candidate left instead of answering the last one, skip it."""
        s = self.agent.state
        n = min(s.index + 1, len(s.questions))
        answered = {t.question_idx for t in self.turns if t.speaker == "candidate"}
        return n - 1 if n and self.agent.end_reason == "candidate ended" and n not in answered else n

    async def deliver(self, room: rtc.Room) -> None:
        """Send the transcript to the candidate's browser. Nothing is kept here."""
        candidates = [p.identity for p in room.remote_participants.values()
                      if p.kind != rtc.ParticipantKind.PARTICIPANT_KIND_AGENT]
        if not candidates:
            logger.info("no candidate in the room; transcript not delivered")
            return
        # Signed, so the API grades only real interviews (backend/app/api.py, /api/report).
        signed = sign("transcript", {"room": room.name, "transcript": self.payload()}, TRANSCRIPT_PASS_TTL_S)
        await room.local_participant.send_text(
            json.dumps(signed), topic=TRANSCRIPT_TOPIC,
            destination_identities=candidates, compress=False,
        )
        logger.info("transcript delivered to the browser (%d turns)", len(self.turns))

    async def save(self) -> None:
        """Development only (SAVE_TRANSCRIPTS=1). Off by default: Haya stores nothing."""
        if self._saved or not SAVE_TRANSCRIPTS:
            return
        self._saved = True
        self._untag_goodbye()
        if not any(t.speaker == "candidate" for t in self.turns):
            logger.info("no candidate answers; transcript not saved")
            return
        try:
            await self._save_db()
            logger.info("transcript saved: %s (%d turns)", self.id, len(self.turns))
        except Exception as e:
            path = self._save_file()
            logger.warning("database unavailable (%s); transcript saved to %s", type(e).__name__, path)

    # ---- storage -------------------------------------------------------------

    def _header(self) -> dict:
        s = self.agent.state
        return {
            "id": self.id,
            "started_at": self.started_at,
            "ended_at": datetime.now(timezone.utc),
            "role_title": self.agent.plan.role_title,
            "level": self.agent.plan.level,
            "language": self.agent.plan.language,
            "questions": s.questions,
            "questions_asked": self._questions_asked(),
            "end_reason": self.agent.end_reason,
            "source": self.source,
        }

    async def _save_db(self) -> None:
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL not set")
        h = self._header()
        conn = await asyncpg.connect(url, timeout=5)
        try:
            async with conn.transaction():
                await conn.execute(
                    """INSERT INTO interviews (id, started_at, ended_at, role_title, level, questions,
                                               questions_asked, end_reason, source)
                       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)""",
                    h["id"], h["started_at"], h["ended_at"], h["role_title"], h["level"],
                    json.dumps(h["questions"]), h["questions_asked"], h["end_reason"], h["source"],
                )
                await conn.executemany(
                    """INSERT INTO turns (interview_id, idx, speaker, text, spoken_at, question_idx, interrupted)
                       VALUES ($1, $2, $3, $4, $5, $6, $7)""",
                    [(self.id, i, t.speaker, t.text, t.spoken_at, t.question_idx, t.interrupted)
                     for i, t in enumerate(self.turns)],
                )
        finally:
            await conn.close()

    def _save_file(self) -> Path:
        out = ROOT / "data" / "transcripts" / f"{self.id}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        data = {**self._header(), "turns": [asdict(t) for t in self.turns]}
        out.write_text(json.dumps(data, indent=2, default=str))
        return out
