"""Grade a saved interview and export the report as Markdown and PDF.

Run from backend/:
    uv run report_cli.py                     # the latest interview
    uv run report_cli.py --id <interview id> # a specific one
    uv run report_cli.py --list              # recent interviews and their ids
    uv run report_cli.py --file ../data/transcripts/<id>.json   # a backup file (DB was down)

Writes data/reports/<date>_<id>.md and .pdf (data/ is gitignored).
"""

import argparse
import logging
import os
import time
from pathlib import Path

import psycopg

from app.evaluator import evaluate, load_transcript
from app.export import to_markdown, to_pdf

ROOT = Path(__file__).resolve().parent.parent


def list_recent() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        rows = conn.execute(
            "SELECT id, started_at, source, questions_asked, end_reason, role_title "
            "FROM interviews ORDER BY started_at DESC LIMIT 10"
        ).fetchall()
    for id_, started, source, asked, reason, role in rows:
        print(f"{id_}  {started:%d %b %H:%M}  {source:<5}  {asked} questions  {reason:<16}  {role[:40]}")


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="interview id (default: the latest)")
    ap.add_argument("--file", type=Path, help="transcript backup JSON instead of the database")
    ap.add_argument("--list", action="store_true", help="list recent interviews")
    args = ap.parse_args()

    if args.list:
        return list_recent()

    t = load_transcript(args.id, args.file)
    print(f"Grading interview {t.id[:8]} ({t.role_title}, {t.questions_asked} questions asked)...")
    t0 = time.time()
    report = evaluate(t)

    out_dir = ROOT / "data" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{t.started_at[:10]}_{t.id[:8]}"
    md, pdf = out_dir / f"{stem}.md", out_dir / f"{stem}.pdf"
    md.write_text(to_markdown(report))
    to_pdf(report, pdf)

    print(f"Done in {time.time() - t0:.0f}s\n")
    for i, e in enumerate(report.evaluations, 1):
        print(f"  {i}. {e.verdict.replace('_', ' '):<18} {e.question[:70]}")
    print(f"\nPDF:      {pdf}\nMarkdown: {md}")
    print(f"\nOpen it:  open {pdf}")


if __name__ == "__main__":
    main()
