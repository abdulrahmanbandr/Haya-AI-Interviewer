"""Interview plan and state, kept in code so the LLM can't drift or lose count.

M1: the plan is hard-coded for a junior AI engineer.
M2: the planner will build it from the parsed CV, job description and level.
"""

import time
from dataclasses import dataclass, field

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
