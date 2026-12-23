"""Shared settings. Import this first: it loads .env before anything reads it."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from livekit.plugins import openai  # noqa: E402

# Interviewer LLM. Pinned hosts keep latency numbers comparable between runs.
# Picked in M1 (text test, weak candidate): Llama 3.3 70B on Groq was clean and
# fastest (~480 ms first token). gpt-oss-120b leaked garbage after tool calls,
# Qwen 3.8 27B got stuck, GLM 5.3 was too slow (~4.7 s).
LLM_MODEL = os.getenv("LLM_MODEL") or "meta-llama/llama-3.3-70b-instruct"
LLM_PROVIDERS = (os.getenv("LLM_PROVIDERS") or "groq").split(",")

# Arabic interviewer (Dev, picked 2026-12-23): Llama wrote a follow-up and [NEXT] together and made
# grammar mistakes; Qwen4 35B got every test case right and costs about 11x less.
ARABIC_LLM_MODEL = "qwen/qwen4-35b-a3b"
ARABIC_LLM_PROVIDERS = ["coreweave"]

# Fish voices. None = the plugin's default (Sarah, English only).
VOICES = {"en": None, "ar": "05bf47f4aad948e1a7167a56e1d21c22"}  # ar: "حنان" (Hanan)

# Language of the generic plan when running locally: "en" or "ar". Website plans carry their own.
INTERVIEW_LANGUAGE = os.getenv("INTERVIEW_LANGUAGE") or "en"

# Plan file from the backend planner (backend/plan_cli.py). Empty = generic junior plan.
INTERVIEW_PLAN = os.getenv("INTERVIEW_PLAN") or None

# Used when the plan has no keyterms (default plan).
DEFAULT_KEYTERMS = [
    "Kubernetes", "Terraform", "Docker", "PyTorch", "LiveKit",
    "Whisper", "wav2vec", "MLOps", "CI/CD", "AWS",
]


def build_llm(language: str = "en") -> openai.LLM:
    if language == "ar":
        return openai.LLM.with_openrouter(
            model=ARABIC_LLM_MODEL,
            provider={"order": ARABIC_LLM_PROVIDERS, "allow_fallbacks": False, "data_collection": "deny"},
            reasoning_effort="none",  # thinking first would leave the candidate in silence
            temperature=0.5,
        )
    return openai.LLM.with_openrouter(
        model=LLM_MODEL,
        provider={
            "order": LLM_PROVIDERS,
            "allow_fallbacks": False,  # never silently route to a slow host
            "data_collection": "deny",  # privacy: no hosts that train on prompts
        },
        # gpt-oss reasons before answering; keep it short for TTFT. Other models ignore this.
        **({"reasoning_effort": "low"} if "gpt-oss" in LLM_MODEL else {}),
        temperature=0.5,
    )
