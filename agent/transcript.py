"""Records every interview turn and saves the transcript when the session ends.

Saved to Postgres (DATABASE_URL). If the database can't be reached, the transcript
is written to data/transcripts/<id>.json instead, so an interview is never lost.

Privacy: text only (no audio), no CV details. Rows expire after 30 days
(backend/cleanup.py deletes them).
"""

import json
import logging
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import asyncpg
from livekit.agents import AgentSession, ConversationItemAddedEvent

from interviewer import Interviewer

logger = logging.getLogger("transcript")

ROOT = Path(__file__).resolve().parent.parent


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

    async def save(self) -> None:
        if self._saved:
            return
        self._saved = True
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
            "questions": s.questions,
            "questions_asked": min(s.index + 1, len(s.questions)),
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
