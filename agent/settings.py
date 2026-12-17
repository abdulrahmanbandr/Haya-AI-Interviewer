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

# Plan file from the backend planner (backend/plan_cli.py). Empty = generic junior plan.
INTERVIEW_PLAN = os.getenv("INTERVIEW_PLAN") or None

# Used when the plan has no keyterms (default plan).
DEFAULT_KEYTERMS = [
    "Kubernetes", "Terraform", "Docker", "PyTorch", "LiveKit",
    "Whisper", "wav2vec", "MLOps", "CI/CD", "AWS",
]


def build_llm() -> openai.LLM:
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
