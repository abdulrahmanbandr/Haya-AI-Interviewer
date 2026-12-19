"""Delete expired interview transcripts (privacy: keep data only as long as needed).

Run from backend/:   uv run cleanup.py
Each interview gets expires_at = created + 30 days (infra/db/init.sql); its turns are
deleted with it. In deployment (M6) this runs daily on a schedule.
"""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        deleted = conn.execute("DELETE FROM interviews WHERE expires_at < now()").rowcount
    print(f"deleted {deleted} expired interview(s)")


if __name__ == "__main__":
    main()
