# Project Prompt (v2): AI Mock Interview Voice Agent

This replaces the original prompt. It includes the decisions and changes agreed in discussion.

## Role
You are a senior engineer helping me (an entry-level AI Engineer, strong in cloud/DevOps, specializing in audio/speech ML) build a real-time voice agent that runs realistic mock job interviews. Give direct, honest feedback on my design choices, including problems you see. Keep explanations short and simple. English only.

## How we work together (important)
I want to be part of the development, not just watch. For each milestone:
1. **You explain** what we are building and why, in a few lines.
2. **I write the core part** (e.g. the agent entry point, prompts, evaluator schema). You give me the outline and the docs to read.
3. **You handle boilerplate** (Docker, config, glue code) and review what I wrote.
4. **We test together.** I read the latency numbers and decide what to change.
After each milestone, tell me how to run and test it and what to check before moving on.

## Goals
- A product real people can use to prepare for interviews.
- A portfolio piece proving skills in voice agents, LLM orchestration, and cloud deployment.
- Experimentation and learning.

## Core User Flow
1. **Onboarding:** upload CV (PDF/DOCX), choose years of experience (0-1, 1-3, 3-5, 5+), optionally paste a job description.
2. **CV parsing:** extract text, then an LLM with structured output (Pydantic schema) produces a JSON profile: skills, projects, roles, tech stack, education, achievements.
3. **Question plan:** an LLM builds a plan from the profile, job description, and experience level. Junior = fundamentals and project walkthroughs; mid = applied problem solving and trade-offs; senior = deep dives, system design, decisions.
4. **Live voice interview:** natural voice, one question at a time, follow-ups when answers are vague or interesting, barge-in support. The agent does NOT grade live. Every turn (question, answer, timestamp) is stored.
5. **Post-interview report (on demand):** a separate evaluator reads the transcript and produces, per question: cleaned question and answer, verdict (correct / partially correct / incorrect), explanation, ideal answer. Plus overall strengths, weak areas, and structure feedback (e.g. STAR). Export as markdown/PDF first.

## Architecture
- **Pipeline voice agent (STT -> LLM -> TTS) on LiveKit Agents (Python).** Not speech-to-speech.
- **LiveKit:** the real-time audio transport between browser and agent (LiveKit Cloud free tier for dev) plus the Agents framework (turn-taking, interruptions, wiring STT/LLM/TTS).
- **STT:** Fish Audio (English), so STT and TTS share one vendor. Checked against `livekit-plugins-fishaudio` 1.9.3: model `transcribe-stream-2` streams with interim results, supports `keyterms` (pass CV terms like "Kubernetes", "PyTorch"), and returns word-level timestamps (useful later for pace analytics). Still measure its latency and technical-term accuracy in M0. Keep Deepgram as the fallback STT and do not hard-wire Fish here either.
- **Turn detection:** `livekit.agents.inference.TurnDetector` (the old `livekit-plugins-turn-detector` package is deprecated).
- **TTS:** Fish Audio via the LiveKit plugin, `balanced` latency mode, one consistent interviewer voice. Keep a fallback TTS (Cartesia, ElevenLabs, or Deepgram Aura) and do not hard-wire Fish anywhere.
- **LLM:** open-weights models through **OpenRouter** (OpenAI-compatible API; use LiveKit's OpenAI plugin with the OpenRouter base URL).
  - Interviewer: a fast mid-size model. Pin a fast hosting provider (e.g. Groq, Cerebras, Together, Fireworks) in requests because OpenRouter provider speed varies a lot.
  - Evaluator and CV parser: a larger model is fine (offline, speed does not matter).
  - Verify tool calling and JSON/structured output work reliably on each candidate model before committing. Pick from OpenRouter's current model list at build time.
- **Frontend:** Next.js with the LiveKit client SDK.
- **Backend:** FastAPI (CV upload/parsing, planning, sessions, transcripts, report generation and export).
- **Database:** Postgres.
- **Containerized** with Docker (docker-compose for dev).

## Design decisions from review

### Interviewer behavior
- Do not rely on a static plan inside the system prompt, since the agent will drift. Keep a small state (question list, current index, time elapsed) exposed via tools such as `next_question()` and `time_remaining()`. The agent wraps up on its own when the time cap is reached.
- Candidates pause to think. Use LiveKit's turn detector, tune endpointing delays, and avoid cutting people off. Enable preemptive generation.
- Stay neutral: "Thanks, let's move on", never "Great answer!".
- Add a text-only dev mode for fast prompt iteration without voice.

### Evaluator (this is the product)
- Build it early and in parallel with voice work. Test it without voice: have an LLM play the candidate (strong, mediocre, weak personas) in text, and feed the evaluator those transcripts.
- Hand-label about 10 transcripts as a golden set in `evals/`.
- Every verdict must quote evidence from the candidate's answer.
- Tell the evaluator the transcript is machine-generated and may contain recognition errors, so it does not penalize mishearings.
- Pace and filler-word analytics are deferred (they need word timestamps computed in code, not by an LLM, and many STT setups strip fillers). MVP keeps only structure/STAR feedback from the LLM.

### Scope cuts for the MVP
- No GitHub link fetching and no `requirements.txt`/`package.json` ingestion (large effort, SSRF and prompt-injection risk).
- Treat CV text as untrusted data in all prompts. A CV may contain hidden instructions.
- No full auth: invite codes are enough.
- No Kubernetes or Terraform yet. Add them later as a portfolio extra.

### Privacy
- Do not store audio.
- Store minimal data; auto-delete transcripts after N days; provide a delete-my-data endpoint.
- Log metadata and latency, not content.
- Check data-retention settings for each vendor.

### Cost controls (before sharing publicly)
- Session length cap (5-10 minutes), invite codes, rate limits, and spend limits on every API key (especially OpenRouter and Fish).

## Latency and quality
- Measure and log each stage (end-of-utterance, STT, LLM time-to-first-token, TTS time-to-first-audio) using LiveKit's metrics events, and report the numbers.
- Test the Fish voice in real streaming mode with the shipped latency setting, not just demo settings.

## Repo structure
```
voice_agent/
  agent/       # LiveKit worker: interviewer, tools, metrics
  backend/     # FastAPI: CV parsing, planner, sessions, evaluator, export
  frontend/    # Next.js + LiveKit client
  evals/       # golden transcripts, evaluator tests
  infra/       # docker-compose now, terraform later
  .env         # secrets, never committed
  .env.example # same names, empty values
```

## Environment variables
One `KEY=value` per line, no spaces around `=`, no quotes. Never commit `.env`; add it to `.gitignore` before `git init`. Never paste keys in chat.
```bash
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=
FISH_API_KEY=
# optional, fallback STT only
DEEPGRAM_API_KEY=
OPENROUTER_API_KEY=
```

## Milestones
- **M0, spike:** minimal agent with Fish STT + OpenRouter LLM + Fish TTS and per-stage latency logging. Decide: keep Fish for STT and TTS, or swap either. Run the same test clips through Fish STT and Deepgram and compare latency and technical-term accuracy. Compare 2-3 candidate LLMs for speed and tool-calling reliability.
- **M1, interviewer:** prompt, state, and tools; text-only dev mode.
- **M2, CV parsing and planner:** structured output, difficulty by experience level.
- **M3, transcript storage:** the agent writes turns with timestamps to Postgres at session end (not from the browser).
- **M4, evaluator and export:** rubric-based, evidence-quoted verdicts, markdown/PDF export, tested against the golden set.
- **M5, frontend polish.**
- **M6, deployment and cost controls:** frontend on Vercel (or similar), backend and managed Postgres on a small host, agent worker on LiveKit Cloud agent hosting or one container.

## Known risks
- Fish Audio latency/stability, now for both STT and TTS: one vendor outage takes down the whole voice path (mitigate with M0 spike, fallback STT and TTS).- Cumulative STT + LLM + TTS latency.
- Open-weights model reliability for tool calls and structured output.
- Generic evaluator feedback causes churn; invest in prompts and the golden set.
- Retention: interview prep is short-lived (consider one-time packs or B2B).
- Public voice demos get expensive fast.

## Later ideas (do not build yet)
JD tailoring refinements, system design and live-coding rounds, multiple personas, progress tracking, delivery analytics (pace, fillers), B2B for bootcamps/universities.

## Current status
- Environment: Python and Docker installed. Accounts and keys needed: LiveKit Cloud, Fish Audio, OpenRouter (Deepgram optional, as fallback STT).
- Done: repo skeleton, `.gitignore`, `.env.example`, git init, `agent/` uv project on Python 3.12 with LiveKit Agents 1.9.3 + Fish, OpenAI, Deepgram, Silero plugins.
- M0 done: voice pipeline works end to end (Fish STT + TTS, OpenRouter LLM, LiveKit), per-turn latency logging, interview ends on goodbye/time/answer limit.
- M1 done: question plan in code (`agent/interview.py`), `next_question` / `time_remaining` tools, max 2 follow-ups per question, text-only mode (`uv run textmode.py`, `--auto strong|average|weak`).
- Interviewer LLM chosen: Llama 3.3 70B on Groq (~480 ms first token, reliable tool calls). gpt-oss-120b leaked garbage after tool calls; Qwen 3.8 27B got stuck; GLM 5.3 too slow (~4.7 s).
- M2 done: `backend/` parses PDF/DOCX CVs into a profile (no contact details kept) and builds a plan by level and optional job description (`uv run plan_cli.py cv.pdf --level 0-1 [--jd job.txt]`). Plan rules (one behavioral, system design for 3-5/5+, walkthrough first) are checked in code with one retry. CV-injection test passed. The agent loads the plan via `INTERVIEW_PLAN` or `textmode.py --plan`, and passes its keyterms to Fish STT. Offline model: DeepSeek V4.1 Flash.
- M3 done: Postgres in Docker (`docker compose -f infra/docker-compose.yml --env-file .env up -d`), tables `interviews` and `turns` (infra/db/init.sql). The agent saves every turn with timestamp and plan question number at session end (voice: on shutdown, including disconnects; text mode too), plus why it ended. If the DB is down it writes `data/transcripts/<id>.json`. Rows expire after 30 days; `backend/cleanup.py` deletes them.
- Interviewer redesign (after the first voice test of M3): no more LLM tool calls. Groq's Llama broke them (failed requests, calls written as text and spoken aloud, silence) and skipped follow-ups. Now the LLM writes a follow-up or the marker `[NEXT]` / `[END]`; the code speaks the planned question exactly, filters anything that must not be spoken, and tells the model each turn which question it's on and the time left. Text tests: 8/8 questions, ~9 follow-ups, no leaks or silences.
- M4 done: `backend/report_cli.py` grades a saved interview (one LLM call per question, in parallel) with verdict, word-for-word quotes checked in code, explanation and ideal answer, plus overall strengths, weak areas and structure (STAR) feedback; exports Markdown and PDF to `data/reports/`. The evaluator is told the transcript comes from speech recognition and that candidate text is untrusted. `evals/run_evals.py` checks it against hand-labeled cases in `evals/golden/` (6 clear cases: 18/18 over 3 runs). Grades on borderline answers vary between runs: add real labeled cases to measure that.
- Fixed in M4: in voice mode, replies prepared early (preemptive generation) and then discarded used to advance the plan, skipping questions and mis-tagging answers. The plan now advances only when a reply is actually spoken.
- M5 built (Haya website): Next.js 16 app in `frontend/` (landing with CV upload, live interview, animated report with PDF download, sample report), FastAPI in `backend/app/api.py` (plans, LiveKit tokens, report JSON/PDF with grading cached in Postgres), agent joins rooms `haya-<plan id>` and loads the plan from the DB, publishing question progress to the page. Background: WebGL ink fluid (Pavel Dobryakov, MIT) that reacts to voice (cyan Haya, magenta candidate); reduced-motion fallback. CVs are parsed and discarded; plans/transcripts expire after 30 days.
- Run for the website: Postgres (docker compose), then `backend: uv run uvicorn app.api:app --reload --port 8000`, `agent: uv run main.py dev`, `frontend: npm run dev`, open http://localhost:3000.
- Privacy change (user decision, 2026-12-19): **Haya stores nothing.** The CV is parsed and discarded; the plan is returned to the browser and attached to the LiveKit room as metadata; at the end the agent sends the transcript to the browser (text stream `haya.transcript`, also on the End button via RPC `haya.end`); the browser asks `/api/report` to grade it and `/api/report/pdf` for the PDF. Everything lives in the tab's memory: a refresh clears it. No DB rows, no files, no transcript text in logs (agent runs at `--log-level info`). Postgres and `SAVE_TRANSCRIPTS=1` remain only for local development (`report_cli.py`, evals). PDF carries a faint "Haya Interviewer" watermark.
- Fixes from voice testing (2026-12-21): goodbyes are detected in code (`agent/goodbye.py`) and never graded; Haya greets only after the browser reports that the mic is on and sound plays (RPC `haya.ready`), the greeting can't be interrupted by speech, and an early "hello?" gets the introduction request again; `cacheComponents` is off so a second interview never reopens the first one's pages; LiveKit Cloud call recording is turned off (`record=False`).
- Next: M6, deployment and cost controls (invite codes, rate limits).
