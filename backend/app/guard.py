"""Protects the money: the free-interview counter, one interview per person, rate limits,
and how many interviews may run at once.

Stored (Postgres, DATABASE_URL): only a counter and scrambled device/network IDs with a
count. Never names, CVs, answers or real IP addresses.
"""

import os
import time
from collections import defaultdict, deque

import psycopg
from fastapi import HTTPException, Request

from app.signing import scramble

FREE_INTERVIEWS = int(os.getenv("FREE_INTERVIEWS") or 50)
PER_DEVICE = int(os.getenv("INTERVIEWS_PER_DEVICE") or 1)
PER_NETWORK = int(os.getenv("INTERVIEWS_PER_NETWORK") or 3)  # shared Wi-Fi: a few people
MAX_LIVE = int(os.getenv("MAX_LIVE_INTERVIEWS") or 2)  # Fish allows 5 connections; each call uses 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS haya_usage (name text PRIMARY KEY, n integer NOT NULL);
INSERT INTO haya_usage VALUES ('free_interviews', 0) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS haya_claims (id text PRIMARY KEY, n integer NOT NULL,
                                        created_at timestamptz NOT NULL DEFAULT now());
"""


async def db() -> psycopg.AsyncConnection:
    return await psycopg.AsyncConnection.connect(os.environ["DATABASE_URL"], connect_timeout=10)


async def setup() -> None:
    async with await db() as conn:
        await conn.execute(SCHEMA)


def client_ids(request: Request) -> tuple[str, str]:
    """Scrambled (device, network) IDs. The device ID is a random value the website keeps in
    the browser; the network is the IP address, which is never stored as it is."""
    device = request.headers.get("x-haya-device", "")[:64] or "none"
    ip = (request.headers.get("cf-connecting-ip") or request.headers.get("true-client-ip")
          or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
          or (request.client.host if request.client else "unknown"))
    return scramble("device:" + device), scramble("ip:" + ip)


async def free_left() -> int:
    async with await db() as conn:
        row = await (await conn.execute("SELECT n FROM haya_usage WHERE name = 'free_interviews'")).fetchone()
    return max(0, FREE_INTERVIEWS - (row[0] if row else 0))


async def check_allowed(request: Request) -> None:
    """Before spending anything on a CV: is there a free interview left for this person?"""
    device, network = client_ids(request)
    async with await db() as conn:
        used = await (await conn.execute("SELECT n FROM haya_usage WHERE name = 'free_interviews'")).fetchone()
        claims = dict(await (await conn.execute(
            "SELECT id, n FROM haya_claims WHERE id = ANY(%s)", [[device, network]])).fetchall())
    _refuse_if_not_allowed(used[0] if used else 0, claims.get(device, 0), claims.get(network, 0))


def _refuse_if_not_allowed(used: int, device_n: int, network_n: int) -> None:
    if used >= FREE_INTERVIEWS:
        raise HTTPException(403, "All free interviews have been used. Thank you for your interest in Haya!")
    if device_n >= PER_DEVICE or network_n >= PER_NETWORK:
        raise HTTPException(403, "You've already had your free interview. Thank you for trying Haya!")


class Claim:
    """Takes one free interview for this person, inside a transaction. Use as
    `async with Claim(request):` around starting the call: if starting fails, nothing is taken."""

    def __init__(self, request: Request) -> None:
        self.device, self.network = client_ids(request)

    async def __aenter__(self):
        self.conn = await db()
        await self.conn.execute("BEGIN")
        used = await (await self.conn.execute(
            "SELECT n FROM haya_usage WHERE name = 'free_interviews' FOR UPDATE")).fetchone()
        claims = dict(await (await self.conn.execute(
            "SELECT id, n FROM haya_claims WHERE id = ANY(%s) FOR UPDATE", [[self.device, self.network]])).fetchall())
        try:
            _refuse_if_not_allowed(used[0], claims.get(self.device, 0), claims.get(self.network, 0))
        except HTTPException:
            await self.conn.execute("ROLLBACK")
            await self.conn.close()
            raise
        await self.conn.execute("UPDATE haya_usage SET n = n + 1 WHERE name = 'free_interviews'")
        for cid in (self.device, self.network):
            await self.conn.execute(
                "INSERT INTO haya_claims (id, n) VALUES (%s, 1) ON CONFLICT (id) DO UPDATE SET n = haya_claims.n + 1", [cid])
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.conn.execute("ROLLBACK" if exc_type else "COMMIT")
        await self.conn.close()


class RateLimit:
    """At most `limit` calls per `window_s` seconds per network, kept in memory. The API runs
    as one small server, so memory is enough; a restart simply resets it."""

    def __init__(self, limit: int, window_s: int) -> None:
        self.limit, self.window = limit, window_s
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, request: Request) -> None:
        _, network = client_ids(request)
        now, q = time.monotonic(), self.hits[network]
        while q and q[0] < now - self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "Too many tries. Please wait a while and try again.")
        q.append(now)
