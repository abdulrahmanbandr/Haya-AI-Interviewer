"""Make an interview plan from a CV file.

Run from backend/:
    uv run plan_cli.py path/to/cv.pdf --level 0-1
    uv run plan_cli.py cv.docx --level 3-5 --jd job.txt --minutes 20
    uv run plan_cli.py cv.pdf --level 0-1 --lang ar     # questions in Saudi dialect

Writes data/plans/<cv name>.json (data/ is gitignored: plans contain personal info).
At the end it prints the exact command to start the interview with that plan.
"""

import argparse
import json
import re
import shlex
import time
from pathlib import Path
from typing import get_args

from app.cv import CVError, extract_text, parse_profile
from app.planner import build_plan
from app.schemas import Language, Level

ROOT = Path(__file__).resolve().parent.parent


def safe_name(stem: str) -> str:
    """'Jane Doe CV (final) ' -> 'jane_doe_cv_final': no spaces, safe to type in a shell."""
    return re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_") or "plan"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cv", type=Path)
    ap.add_argument("--level", required=True, choices=get_args(Level))
    ap.add_argument("--jd", type=Path, help="job description text file (optional)")
    ap.add_argument("--lang", default="en", choices=get_args(Language), help="ar = Saudi dialect")
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument("-o", "--out", type=Path)
    args = ap.parse_args()

    try:
        text = extract_text(args.cv)
    except CVError as e:
        raise SystemExit(f"Can't use this CV: {e}")

    t0 = time.time()
    profile = parse_profile(text)
    t1 = time.time()
    jd = args.jd.read_text() if args.jd else None
    plan = build_plan(profile, args.level, jd, args.minutes, args.lang)
    t2 = time.time()

    out = args.out or ROOT / "data" / "plans" / f"{safe_name(args.cv.stem)}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(
        {
            "level": args.level,
            "language": args.lang,
            "max_minutes": args.minutes,
            "role_title": plan.role_title,
            "questions": [q.model_dump() for q in plan.questions],
            "keyterms": plan.keyterms,
            "profile": profile.model_dump(),
        },
        indent=2,
        ensure_ascii=False,
    ))

    print(f"Parsed CV in {t1 - t0:.1f}s, planned in {t2 - t1:.1f}s")
    print(f"Role: {plan.role_title}  (level {args.level}, {len(plan.questions)} questions)\n")
    for i, q in enumerate(plan.questions, 1):
        print(f"{i:>2}. [{q.kind}] {q.text}")
    print(f"\nKeyterms: {', '.join(plan.keyterms)}")
    print(f"\nSaved: {out}")
    print("\nStart the interview (from the agent folder):")
    print(f"  INTERVIEW_PLAN={shlex.quote(str(out))} uv run main.py console     # voice")
    print(f"  INTERVIEW_PLAN={shlex.quote(str(out))} uv run textmode.py         # typing")


if __name__ == "__main__":
    main()
