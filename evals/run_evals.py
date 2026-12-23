"""Check the evaluator against hand-labeled answers in evals/golden/*.json.

Run from backend/ (it uses the backend's environment):
    uv run ../evals/run_evals.py            # every case once
    uv run ../evals/run_evals.py --runs 3   # each case 3 times, to see how stable grades are

Add your own labeled cases to evals/golden/ (same format) to grow the test set.
"""

import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.evaluator import Transcript, _bad_quotes, _exchange, grade_question  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden"


def case_transcript(meta: dict, case: dict) -> Transcript:
    turns = [{"speaker": "interviewer", "text": case["question"], "question_idx": 1}]
    turns += [{"speaker": s, "text": text, "question_idx": 1} for s, text in case["turns"]]
    return Transcript(id="eval", role_title=meta["role_title"], level=meta["level"], questions=[case["question"]],
                      questions_asked=1, end_reason="plan finished", started_at="", turns=turns,
                      language=meta.get("language", "en"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()

    jobs = []
    for f in sorted(GOLDEN.glob("*.json")):
        meta = json.loads(f.read_text())
        for case in meta["cases"]:
            jobs += [(f.stem, meta, case)] * args.runs

    def run(job):
        _, meta, case = job
        t = case_transcript(meta, case)
        ev = grade_question(t, 1)
        return ev, _bad_quotes(ev, _exchange(t, 1)[1])

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(run, jobs))

    by_case: dict[str, list] = {}
    for (file, meta, case), (ev, bad) in zip(jobs, results):
        by_case.setdefault(f"{file}: {case['name']}", []).append((case, ev, bad))

    right = total = 0
    for name, rows in by_case.items():
        case = rows[0][0]
        ok_set = {case["expected"], *case.get("accept", [])}
        verdicts = [ev.verdict for _, ev, _ in rows]
        hits = sum(v in ok_set for v in verdicts)
        right, total = right + hits, total + len(rows)
        quotes_ok = all(not bad for _, _, bad in rows)
        mark = "PASS" if hits == len(rows) else "FAIL"
        got = ", ".join(f"{v} x{n}" for v, n in Counter(verdicts).items())
        print(f"{mark}  {name:<52} expected {case['expected']:<17} got {got}{'' if quotes_ok else '  (bad quotes)'}")
    print(f"\n{right}/{total} grades match the labels ({100 * right / total:.0f}%)")


if __name__ == "__main__":
    main()
