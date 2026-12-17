"""Offline LLM calls (CV parsing, planning, later the evaluator) through OpenRouter.

Speed doesn't matter here, so we use a larger/cheaper model than the live interviewer.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

OFFLINE_LLM_MODEL = os.getenv("OFFLINE_LLM_MODEL") or "deepseek/deepseek-v4.1-flash"

_client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.environ["OPENROUTER_API_KEY"],
)


def structured[T: BaseModel](system: str, user: str, schema: type[T], temperature: float = 0.2) -> T:
    """Ask the LLM for JSON matching `schema` and return it validated."""
    completion = _client.chat.completions.parse(
        model=OFFLINE_LLM_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format=schema,
        temperature=temperature,
        extra_body={
            "provider": {
                "require_parameters": True,  # only hosts that support structured output
                "data_collection": "deny",  # privacy: CVs are personal data
            }
        },
    )
    msg = completion.choices[0].message
    if msg.parsed is None:
        raise ValueError(f"model returned no valid {schema.__name__}: {msg.refusal or msg.content!r:.200}")
    return msg.parsed
