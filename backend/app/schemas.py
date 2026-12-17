"""Data shapes for CV profiles and interview plans.

Privacy: the profile deliberately has no name, email, phone or address.
The interview only needs skills and experience.
"""

from typing import Literal

from pydantic import BaseModel, Field

Level = Literal["0-1", "1-3", "3-5", "5+"]

QuestionKind = Literal[
    "project_walkthrough",  # "walk me through X"
    "fundamentals",  # core concepts
    "applied",  # problem solving, trade-offs
    "deep_dive",  # probing decisions in their own work
    "system_design",
    "behavioral",
]


# ---- CV profile -------------------------------------------------------------


class Role(BaseModel):
    title: str
    organization: str = Field(description="Company or institution. Empty if not given.")
    duration: str = Field(description="As written, e.g. '2022-2024' or '8 months'. Empty if not given.")
    highlights: list[str] = Field(description="Main responsibilities and results, short phrases.")


class Project(BaseModel):
    name: str
    description: str = Field(description="One or two sentences.")
    tech: list[str]
    candidate_role: str = Field(description="What the candidate did. Empty if unclear.")


class Education(BaseModel):
    degree: str
    field: str
    institution: str


class CandidateProfile(BaseModel):
    headline: str = Field(description="Current or target role in a few words, e.g. 'ML engineer, speech'.")
    years_experience: float = Field(description="Estimated professional years. 0 if only studies/internships.")
    skills: list[str] = Field(description="Concepts and abilities, e.g. 'speech recognition', 'model deployment'.")
    tech_stack: list[str] = Field(description="Named tools, languages, frameworks, platforms.")
    roles: list[Role]
    projects: list[Project]
    education: list[Education]
    achievements: list[str]


# ---- interview plan ---------------------------------------------------------


class PlannedQuestion(BaseModel):
    text: str = Field(description="The question as the interviewer would ask it. One question, spoken English.")
    topic: str = Field(description="Short label, e.g. 'overfitting' or 'Whisper deployment project'.")
    kind: QuestionKind
    based_on: str = Field(description="What in the CV or job description this question comes from.")


class InterviewPlan(BaseModel):
    role_title: str = Field(description="The role being interviewed for.")
    questions: list[PlannedQuestion]
    keyterms: list[str] = Field(
        description="Up to 30 technical words and names likely to be spoken, to help speech recognition."
    )
