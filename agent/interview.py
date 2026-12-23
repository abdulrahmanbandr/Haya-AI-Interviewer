"""Interview plan and state, kept in code so the LLM can't drift or lose count.

The plan comes from a JSON file made by the backend planner (backend/plan_cli.py),
built from the candidate's CV, level and job description. Without one, a generic
junior AI engineer plan is used.
"""

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from language import SAUDI_JUNIOR_PLAN

# Asked in order. The LLM rephrases each one naturally and may add short follow-ups.
JUNIOR_AI_ENGINEER_PLAN = [
    "Walk me through a machine learning project you are proud of. What problem did it solve, and what was your part?",
    "In that project, how did you measure whether the model was good enough? Which metrics did you use and why?",
    "What is overfitting, and what are two ways you have dealt with it?",
    "Explain the difference between precision and recall, and give an example where you would care more about one than the other.",
    "How would you take a trained model and serve it as an API that other services can call?",
    "Tell me about a time a model or pipeline broke or behaved unexpectedly. How did you find the cause?",
    "If a speech recognition model works well in testing but poorly for real users, what could be going on?",
    "What is something in AI engineering you want to get better at, and how are you working on it?",
]


@dataclass
class Plan:
    role_title: str
    questions: list[str]
    keyterms: list[str] = field(default_factory=list)
    max_minutes: float | None = None  # None = use INTERVIEW_MAX_MINUTES
    level: str | None = None  # "0-1", "1-3", "3-5", "5+"; None for the default plan
    language: str = "en"  # "en" or "ar" (Saudi dialect), see language.py
    profile: dict = field(default_factory=dict)  # parsed CV, used by text-mode fake candidates


DEFAULT_PLAN = Plan(role_title="junior AI engineer", questions=JUNIOR_AI_ENGINEER_PLAN)
DEFAULT_PLANS = {
    "en": DEFAULT_PLAN,
    "ar": Plan(role_title="junior AI engineer", questions=SAUDI_JUNIOR_PLAN, language="ar"),
}


def load_plan(path: str | Path | None, language: str = "en") -> Plan:
    """Load a plan file from the backend planner. No path = the default plan in that language."""
    if not path:
        return DEFAULT_PLANS[language]
    path = Path(path)
    if not path.is_absolute() and not path.exists():
        path = Path(__file__).resolve().parent.parent / path  # relative to the project root
    if not path.exists():
        plans = sorted(p.name for p in path.parent.glob("*.json")) if path.parent.exists() else []
        raise SystemExit(
            f"Plan file not found: {path}\n"
            f"Plans you have: {', '.join(plans) or 'none (make one with backend/plan_cli.py)'}"
        )
    data = json.loads(path.read_text())
    return Plan(
        role_title=data["role_title"],
        questions=[q["text"] for q in data["questions"]],
        keyterms=data.get("keyterms", []),
        max_minutes=data.get("max_minutes"),
        level=data.get("level"),
        language=data.get("language", "en"),
        profile=data.get("profile", {}),
    )


@dataclass
class InterviewState:
    questions: list[str]
    max_minutes: float
    index: int = -1  # -1 = intro, before the first planned question
    started_at: float = field(default_factory=time.monotonic)

    def next_question(self) -> str | None:
        """Advance to the next planned question. None when the plan is finished."""
        self.index += 1
        if self.index >= len(self.questions):
            return None
        return self.questions[self.index]

    @property
    def minutes_elapsed(self) -> float:
        return (time.monotonic() - self.started_at) / 60

    @property
    def minutes_left(self) -> float:
        return max(0.0, self.max_minutes - self.minutes_elapsed)

    @property
    def questions_left(self) -> int:
        return max(0, len(self.questions) - (self.index + 1))



def plan_from_metadata(metadata: str) -> Plan:
    """The plan the website attached to the room (backend POST /api/session)."""
    data = json.loads(metadata)
    return Plan(
        role_title=data["role_title"],
        questions=list(data["questions"]),
        keyterms=list(data.get("keyterms", [])),
        max_minutes=data.get("minutes"),
        level=data.get("level"),
        language=data.get("language", "en"),
    )
