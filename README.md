# Haya, your agent interviewer

Haya is an AI that interviews you out loud. Upload your CV, have a real spoken interview about your own
projects, and get a report that grades every answer.

![Haya home page](docs/home.jpg)

## What it does

1. **Reads your CV** and writes 8 questions about your projects, at your level. Add a job description to match a role.
2. **Interviews you by voice**: one question at a time, with follow-ups when an answer is vague. The background
   turns cyan when Haya speaks and magenta when you do.
3. **Grades every answer**: a verdict, exact quotes from what you said, why, and what a strong answer covers.
   Read it on the page or download the PDF.

| Live interview | Report |
|---|---|
| ![Live interview](docs/interview.jpg) | ![Graded report](docs/report.jpg) |

**Nothing is saved.** The CV is discarded after the questions are written. The transcript and report exist only in
the open browser tab. The speech and AI services do process the words during the call.

## How it works

```mermaid
flowchart LR
    B["Browser<br/>Next.js"] -->|CV| A["API<br/>FastAPI"]
    A -->|questions| B
    B <-->|live audio| L["LiveKit"]
    L <--> V["Voice agent<br/>Python"]
    V -->|transcript| B
    B -->|transcript| A
    A -->|graded report, PDF| B
```

The voice agent runs speech to text, then an LLM, then text to speech.

| Part | Built with |
|---|---|
| Voice agent | LiveKit Agents, Fish Audio (speech in and out), Llama 3.3 70B on Groq through OpenRouter |
| API | FastAPI, DeepSeek V4.1 Flash with structured output, fpdf2 |
| Website | Next.js, TypeScript, LiveKit client, WebGL fluid background |

## Problems worth reading about

- **The LLM broke its own tool calls.** Some failed, and some were written as text and read aloud to the candidate.
  I removed tools: the model writes a follow-up or a `[NEXT]` / `[END]` marker, and code asks the planned question
  word for word.
- **Questions were silently skipped.** To reply faster, LiveKit drafts answers early and may throw them away. Each
  discarded draft still moved the interview forward. The plan now advances only after a reply has been spoken.
- **Goodbye was sometimes ignored** when code moved on without asking the model. Goodbyes are now detected in
  code first, and never graded as answers.
- **The greeting was missed** when the agent spoke before the browser could play sound. The agent now waits for
  the browser to say it is ready.
- **Graders invent quotes.** Every quote is checked against the transcript in code, and dropped if it isn't there.
- **CVs and answers are untrusted input.** The prompts treat them as data, and tests include a CV and an answer
  that try to give the AI instructions.

## Testing

- The grader matched the expected verdict 18 out of 18 times: 6 hand-written cases, 3 runs each. These are
  clear-cut cases; grades on borderline answers can vary between runs.
- In one 8-turn voice session, the median time from the end of an answer to Haya's voice was about 1.2 seconds.

```bash
cd agent && uv run python test_goodbye.py            # goodbye detection
cd backend && uv run ../evals/run_evals.py --runs 3  # grading accuracy (uses the LLM)
```

## Run it yourself

You need [uv](https://docs.astral.sh/uv/), Node.js 22, and keys for [LiveKit Cloud](https://livekit.com),
[Fish Audio](https://fish.audio) and [OpenRouter](https://openrouter.ai).

```bash
cp .env.example .env                         # then fill in the LiveKit, Fish and OpenRouter keys
cp frontend/.env.example frontend/.env.local
```

Then run each part in its own terminal:

```bash
cd backend && uv run uvicorn app.api:app --port 8000
```

```bash
cd agent && uv run main.py dev --log-level info
```

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:3000 and use headphones. To try the interviewer by typing, with no voice:
`cd agent && uv run textmode.py`.

Postgres (`infra/`) is optional: it only keeps local test interviews when `SAVE_TRANSCRIPTS=1`.

## Project layout

```
agent/      the voice interviewer
backend/    CV reading, question planning, grading, PDF
frontend/   the website
evals/      grading tests and fictional sample CVs
infra/      optional local database
```

## Status

Deployment steps are in [DEPLOY.md](DEPLOY.md). Online, it offers a limited number of free interviews (one per person), and every request is signed so the API can only be used through the website.

## Credits

Background effect based on [WebGL Fluid Simulation](https://github.com/PavelDoGreat/WebGL-Fluid-Simulation)
by Pavel Dobryakov (MIT).
