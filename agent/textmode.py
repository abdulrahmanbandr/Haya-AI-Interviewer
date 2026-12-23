"""Text-only interview: same interviewer and LLM, no voice, no LiveKit, no Fish cost.

Run from agent/:
    uv run textmode.py                  # you type the answers
    uv run textmode.py --auto weak      # an LLM plays the candidate: strong | average | weak
    uv run textmode.py --plan data/plans/junior_speech.json --auto average   # CV-based plan

    uv run textmode.py --lang ar --auto average --json out.json   # Saudi Arabic, transcript kept

Useful for fast prompt changes and for checking tool calls.
"""

import argparse
import asyncio
import json
import logging
from pathlib import Path

import settings  # loads .env first
from livekit.agents import AgentSession
from livekit.agents import llm as lk

from interview import Plan, load_plan
from interviewer import Interviewer
from transcript import TranscriptRecorder

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"

PERSONAS = {
    "strong": "You are a strong candidate. Give clear, specific, correct answers with concrete details.",
    "average": "You are an average candidate. Your answers are mostly right but sometimes vague or missing details.",
    "weak": "You are a weak candidate. Your answers are short, vague, and sometimes wrong. You sometimes say you don't know.",
}
CANDIDATE_RULES = (
    " You are in a spoken job interview. Answer only the interviewer's last question, "
    "in two to four spoken sentences, no lists or markdown. Never ask the interviewer questions."
)


def print_events(result) -> None:
    for ev in result.events:
        item = getattr(ev, "item", None)
        if ev.type == "message" and item.text_content:
            print(f"{BOLD}Interviewer:{RESET} {item.text_content}")
        elif ev.type == "function_call":
            print(f"{DIM}  [tool: {item.name}]{RESET}")
        elif ev.type == "function_call_output":
            print(f"{DIM}  [-> {item.output}]{RESET}")


SAUDI_RULES = (
    " Speak only casual Saudi dialect written in Arabic script (never formal Arabic), with technical "
    "words in English letters, the way young Saudi engineers really talk."
)


class FakeCandidate:
    """An LLM that answers as a candidate with a given skill level."""

    def __init__(self, persona: str, plan: Plan) -> None:
        self.model = settings.build_llm(plan.language)
        self.ctx = lk.ChatContext()
        background = (
            f" Your CV, as a profile: {json.dumps(plan.profile)}. Answer in line with it."
            if plan.profile
            else f" You are applying for: {plan.role_title}."
        )
        self.ctx.add_message(role="system", content=PERSONAS[persona] + background + CANDIDATE_RULES
                             + (SAUDI_RULES if plan.language == "ar" else ""))

    async def answer(self, interviewer_text: str) -> str:
        self.ctx.add_message(role="user", content=interviewer_text)
        text = ""
        async with self.model.chat(chat_ctx=self.ctx) as stream:
            async for chunk in stream:
                if chunk.delta and chunk.delta.content:
                    text += chunk.delta.content
        text = text.strip()
        self.ctx.add_message(role="assistant", content=text)
        return text


def last_interviewer_text(session: AgentSession) -> str:
    for item in reversed(session.history.items):
        if item.type == "message" and item.role == "assistant" and item.text_content:
            return item.text_content
    return ""


async def main(auto: str | None, plan_path: str | None, lang: str, json_path: str | None) -> None:
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("interviewer").setLevel(logging.INFO)
    logging.getLogger("transcript").setLevel(logging.INFO)
    # The built-in end_call tool logs a harmless error here because text mode has no LiveKit job.
    logging.getLogger("livekit").setLevel(logging.CRITICAL)

    plan = load_plan(plan_path or settings.INTERVIEW_PLAN, lang)
    print(f"{DIM}Plan: {plan.role_title}, {len(plan.questions)} questions{RESET}")
    agent = Interviewer(plan)
    candidate = FakeCandidate(auto, plan) if auto else None
    closed = asyncio.Event()

    async with settings.build_llm(plan.language) as model, AgentSession(llm=model) as session:
        session.on("close", lambda _: closed.set())
        recorder = TranscriptRecorder(session, agent, source="text")
        await session.start(agent)

        # Wait for the greeting from on_enter.
        while not last_interviewer_text(session):
            await asyncio.sleep(0.1)
        print(f"{BOLD}Interviewer:{RESET} {last_interviewer_text(session)}")

        while not closed.is_set() and not agent._closing:
            if candidate:
                text = await candidate.answer(last_interviewer_text(session))
                print(f"{DIM}You ({auto}):{RESET} {text}")
            else:
                text = (await asyncio.to_thread(input, "You: ")).strip()
                if not text:
                    continue
            try:
                print_events(await session.run(user_input=text))
            except RuntimeError:
                break  # session already closed (e.g. the agent called end_call)

        await recorder.save()
        if json_path:
            Path(json_path).write_text(json.dumps(recorder.payload(), ensure_ascii=False, indent=1))

    s = agent.state
    print(f"\n{DIM}Done: question {min(s.index + 1, len(s.questions))}/{len(s.questions)}, "
          f"{s.minutes_elapsed:.1f} min{RESET}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--auto", choices=PERSONAS, help="let an LLM play the candidate")
    parser.add_argument("--plan", help="plan JSON from backend/plan_cli.py (default: INTERVIEW_PLAN or generic)")
    parser.add_argument("--lang", choices=["en", "ar"], default=settings.INTERVIEW_LANGUAGE)
    parser.add_argument("--json", help="write the transcript to this file (testing only)")
    try:
        args = parser.parse_args()
        asyncio.run(main(args.auto, args.plan, args.lang, args.json))
    except (KeyboardInterrupt, EOFError):
        pass
