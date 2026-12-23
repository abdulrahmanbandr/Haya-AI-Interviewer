"""Offline LLM calls (CV parsing, planning, later the evaluator) through OpenRouter.

These are not part of the live conversation, so we use a larger/cheaper model than the live interviewer.
"""

import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

OFFLINE_LLM_MODEL = os.getenv("OFFLINE_LLM_MODEL") or "deepseek/deepseek-v4.1-flash"

# Total seconds allowed per try. The client's own timeout isn't enough: while a model thinks (sometimes
# endlessly), OpenRouter keeps sending "still working" bytes, so that timeout never fires.
QUICK_LIMIT_S = 20
THINK_LIMIT_S = 60
TRIES = 3

logger = logging.getLogger("llm")


def structured[T: BaseModel](
    system: str, user: str, schema: type[T], temperature: float = 0.2, think: bool = True,
) -> T:
    """Ask the LLM for JSON matching `schema` and return it validated. `think=False` skips the
    model's reasoning: a few steady seconds instead of 4-40 s. Call it from a worker thread."""
    limit = THINK_LIMIT_S if think else QUICK_LIMIT_S
    for attempt in range(1, TRIES + 1):
        try:
            return asyncio.run(asyncio.wait_for(_ask(system, user, schema, temperature, think), limit))
        except TimeoutError:
            logger.warning("%s took over %d s (try %d of %d)", schema.__name__, limit, attempt, TRIES)
    raise TimeoutError(f"the model did not finish {schema.__name__} in {TRIES} tries")


async def _ask[T: BaseModel](system: str, user: str, schema: type[T], temperature: float, think: bool) -> T:
    async with AsyncOpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"]) as client:
        completion = await client.chat.completions.parse(
            model=OFFLINE_LLM_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format=schema,
            temperature=temperature,
            extra_body={
                "provider": {
                    "require_parameters": True,  # only hosts that support structured output
                    "data_collection": "deny",  # privacy: CVs are personal data
                },
                **({} if think else {"reasoning": {"enabled": False}}),
            },
        )
    msg = completion.choices[0].message
    if msg.parsed is None:
        raise ValueError(f"model returned no valid {schema.__name__}: {msg.refusal or msg.content!r:.200}")
    return msg.parsed
