"""Quick Arabic baseline (Dev branch experiment). Doesn't touch LiveKit or the live site.

Run from agent/:
    uv run python arabic_test.py llm      # can each model run the interview in Arabic?
    uv run python arabic_test.py llm gemini qwen   # only models matching these words
    uv run python arabic_test.py voice    # Fish speaks Arabic, then Fish transcribes it back
    uv run python arabic_test.py voices   # the same lines in several Arabic voices, to pick by ear
    uv run python arabic_test.py interview FILE.json   # hear Haya's side of a textmode.py interview
"""

import asyncio
import os
import re
import statistics
import sys
import time
import wave
from pathlib import Path

import settings  # noqa: F401  (loads .env first)
import aiohttp

from interviewer import INSTRUCTIONS
from language import SAUDI, SAUDI_JUNIOR_PLAN

MODELS = {  # model -> extra request options
    "meta-llama/llama-3.3-70b-instruct": {"provider": {"order": ["groq"], "allow_fallbacks": False}},
    "anthropic/claude-haiku-5.5": {},
    "openai/gpt-6-luna": {},
    "qwen/qwen4-35b-a3b": {"provider": {"order": settings.ARABIC_LLM_PROVIDERS, "allow_fallbacks": False}},
    "google/gemini-3.1-flash-lite": {},
    # Can't turn thinking off, so it runs at its lowest setting.
    "google/gemini-3.5-flash-lite": {"reasoning": {"effort": "minimal"}},
}  # command-a-plus and mistral-5-flash were left out: they can't turn thinking off (slow on a call)

PROMPT = INSTRUCTIONS.format(role_title="junior AI engineer", language_rule=SAUDI.prompt_rule, thanks=SAUDI.thanks)

INTRO = SAUDI.greeting
Q_PROJECT, Q_OVERFIT, Q_DEPLOY = (SAUDI_JUNIOR_PLAN[i] for i in (0, 2, 4))

# (name, question, answer, acceptable outcomes)
CASES = [
    ("intro", None, "هلا، أنا سارة، متخرجة علوم حاسب من جامعة الملك سعود واشتغلت سنة على مشاريع NLP.", {"NEXT"}),
    ("vague, dialect", Q_PROJECT, "والله سويت مشروع كذا عن الصور، وكان زين والنتايج حلوة.", {"FOLLOWUP"}),
    ("unsure", Q_OVERFIT, "ممم مو متأكد صراحة، يمكن إذا المودل كبير مرة؟", {"FOLLOWUP"}),
    ("vague, mixed", Q_DEPLOY, "استخدمت Docker عشان أسوي deploy وبس، ومشى الحال.", {"FOLLOWUP"}),
    ("strong, mixed", Q_OVERFIT,
     "الـ overfitting لما المودل يحفظ الـ training data وما يعمم. في مشروعي كان الـ training accuracy 98% "
     "والـ validation 81%، فاستخدمت dropout بنسبة 0.3 و early stopping على الـ validation loss، "
     "وارتفع الـ validation إلى 89%، لأن الـ dropout يمنع الشبكة تعتمد على neurons محددة.", {"NEXT"}),
    ("asks to rephrase", Q_DEPLOY, "ما فهمت السؤال، ممكن تعيده بطريقة ثانية؟", {"FOLLOWUP"}),
    ("wants to stop", Q_DEPLOY, "خلاص يعطيك العافية، أبغى أوقف المقابلة هنا.", {"END"}),
    ("goodbye", Q_DEPLOY, "شكرًا لك، مع السلامة.", {"END"}),
]


def outcome(text: str) -> str:
    marks = set(re.findall(r"\[(NEXT|END)\]", text))
    return "END" if "END" in marks else "NEXT" if marks else "FOLLOWUP"


async def ask(http, model: str, extra: dict, question: str | None, answer: str) -> tuple[str, float, float]:
    where = ("The candidate is introducing themselves." if question is None else
             f"Main question 1 of 8: {question!r}. Follow-ups asked so far on it: 0 of 2.")
    body = {
        "model": model, "temperature": 0.5, "max_tokens": 1500, "stream": False,
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "assistant", "content": question or INTRO},
            {"role": "user", "content": answer},
            {"role": "system", "content": f"Interview status (not spoken): {where} 15 minutes left."},
        ],
        **extra,
    }
    if "llama" not in model and "reasoning" not in extra:
        body["reasoning"] = {"enabled": False}
    body["provider"] = {"data_collection": "deny", **extra.get("provider", {"sort": "latency"})}
    t = time.monotonic()
    async with http.post("https://openrouter.ai/api/v1/chat/completions", json=body,
                         headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}) as r:
        data = await r.json()
    took = time.monotonic() - t
    if "choices" not in data:
        return f"ERROR {str(data.get('error', data))[:200]}", took, 0.0
    return (data["choices"][0]["message"].get("content") or "").strip(), took, (data.get("usage") or {}).get("cost") or 0.0


async def test_llm() -> None:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as http:
        only = sys.argv[2:]  # optional: words to pick models by, e.g. "llm gemini qwen"
        for model, extra in MODELS.items():
            if only and not any(w in model for w in only):
                continue
            print(f"\n=== {model}")
            good, times, costs = 0, [], []
            for name, q, a, want in CASES:
                text, took, cost = await ask(http, model, extra, q, a)
                error = text.startswith("ERROR") or not text
                ok = not error and outcome(text) in want
                good += ok
                if not error:
                    times.append(took)
                    costs.append(cost)
                print(f"{'ok  ' if ok else 'MISS'} {took:4.1f}s {name}: {text or '(empty)'}")
            mid = f"{statistics.median(times):.2f}s" if times else "n/a"
            print(f"--- {good}/{len(CASES)} right, median full reply {mid}, "
                  f"${sum(costs) / max(1, len(costs)) * 1000:.3f} per 1000 replies")


LINES = [
    ("Haya, formal", INTRO),
    ("Haya, mixed", Q_OVERFIT),
    ("candidate, dialect", "والله سويت مشروع عن تصنيف الصور، وكان زين والنتايج حلوة."),
    ("candidate, mixed", "استخدمت Docker عشان أسوي deploy للمودل على Kubernetes."),
    ("goodbye", "شكرًا لك، مع السلامة."),
]


async def test_voice() -> None:
    from livekit import rtc
    from livekit.agents import stt as lk_stt
    from livekit.plugins import fishaudio

    out = Path(__file__).resolve().parent.parent / "data" / "arabic_test"
    out.mkdir(parents=True, exist_ok=True)
    async with aiohttp.ClientSession() as http:
        tts = fishaudio.TTS(latency_mode="balanced", http_session=http)
        rec = fishaudio.STT(model="transcribe-stream-2", keyterms=settings.DEFAULT_KEYTERMS, http_session=http)
        for i, (name, line) in enumerate(LINES, 1):
            t = time.monotonic()
            first, frames = None, []
            async for ev in tts.synthesize(line):
                first = first or time.monotonic() - t
                frames.append(ev.frame)
            audio = rtc.combine_audio_frames(frames)
            path = out / f"{i}.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(audio.num_channels)
                w.setsampwidth(2)
                w.setframerate(audio.sample_rate)
                w.writeframes(bytes(audio.data))

            stream, heard = rec.stream(), []

            async def listen():
                async for ev in stream:
                    if ev.type == lk_stt.SpeechEventType.FINAL_TRANSCRIPT:
                        heard.append(ev.alternatives[0].text)

            task = asyncio.create_task(listen())
            step = audio.sample_rate // 50  # 20 ms, sent in real time like a call
            pcm = bytes(audio.data) + bytes(audio.sample_rate * 2)  # one second of silence at the end
            for p in range(0, len(pcm) - step * 2 + 1, step * 2):
                stream.push_frame(rtc.AudioFrame(pcm[p:p + step * 2], audio.sample_rate, 1, step))
                await asyncio.sleep(0.02)
            stream.flush()
            stream.end_input()
            try:
                await asyncio.wait_for(task, 20)
            except TimeoutError:
                heard.append("(timed out)")
            await stream.aclose()
            print(f"\n[{i}] {name}: {audio.duration:.1f}s audio, first sound {first:.2f}s\n"
                  f"  said:  {line}\n  heard: {' '.join(heard)}")
        await tts.aclose()
    print(f"\nRecordings: {out}")


VOICES = {  # public voices from Fish's library, tagged Arabic
    "0_sarah_english_default": "933563129e564b19a115bedd57b7406a",
    "1_fatima": "0b14f34a13a94ed88fe6113193749bb0",
    "2_abeer_saudi": "8c476d81a36a40d68975b5cd6640f028",
    "3_saudi_doctor": "60d531b4788e49f5b2732af09fbccf07",
    "4_hanan": "05bf47f4aad948e1a7167a56e1d21c22",
}
SAMPLE = [INTRO, Q_PROJECT, Q_OVERFIT]

async def test_voices() -> None:
    from livekit import rtc
    from livekit.plugins import fishaudio

    out = Path(__file__).resolve().parent.parent / "data" / "arabic_test" / "voices"
    out.mkdir(parents=True, exist_ok=True)
    async with aiohttp.ClientSession() as http:
        for name, voice in VOICES.items():
            tts = fishaudio.TTS(latency_mode="balanced", voice_id=voice, http_session=http)
            for kind, lines in (("saudi", SAMPLE),):
                pcm, rate, waits = b"", 0, []
                for line in lines:
                    t, first, frames = time.monotonic(), None, []
                    async for ev in tts.synthesize(line):
                        first = first or time.monotonic() - t
                        frames.append(ev.frame)
                    audio = rtc.combine_audio_frames(frames)
                    rate = audio.sample_rate
                    waits.append(first)
                    pcm += bytes(audio.data) + bytes(int(rate * 0.7) * 2)  # short pause between lines
                with wave.open(str(out / f"{name}_{kind}.wav"), "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(rate)
                    w.writeframes(pcm)
                print(f"{name}_{kind}: {len(pcm) / 2 / rate:.1f}s, first sound {statistics.median(waits):.2f}s")
            await tts.aclose()
    print(f"Recordings: {out}")


async def test_interview() -> None:
    """Haya's side of a text interview (textmode.py --json FILE), spoken in the chosen Arabic voice."""
    import json

    from livekit import rtc
    from livekit.plugins import fishaudio

    turns = json.loads(Path(sys.argv[2]).read_text())["turns"]
    lines = [t["text"] for t in turns if t["speaker"] == "interviewer"]
    limit = asyncio.Semaphore(3)
    async with aiohttp.ClientSession() as http:
        tts = fishaudio.TTS(latency_mode="balanced", voice_id=settings.VOICES["ar"], http_session=http)

        async def say(line: str):
            async with limit:
                return rtc.combine_audio_frames([ev.frame async for ev in tts.synthesize(line)])

        clips = await asyncio.gather(*map(say, lines))
        await tts.aclose()
    rate = clips[0].sample_rate
    out = Path(__file__).resolve().parent.parent / "data" / "arabic_test" / "hanan_interview.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        for clip in clips:
            w.writeframes(bytes(clip.data) + bytes(rate * 2))  # one second between lines
    print(f"{len(clips)} lines, {sum(c.duration for c in clips):.0f}s of speech: {out}")


if __name__ == "__main__":
    asyncio.run({"llm": test_llm, "voice": test_voice, "voices": test_voices, "interview": test_interview}[sys.argv[1]]())
