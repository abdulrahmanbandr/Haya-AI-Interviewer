"""Signed passes between Haya's parts, so the API only accepts what it (or the agent) made.

A pass is {"data": "<json>", "sig": "<hex>"}. data holds {"kind", "exp", "body"}. The key comes
from HAYA_SIGNING_SECRET, which the API and the agent must share (set the same value on both
servers). Locally it falls back to LIVEKIT_API_SECRET.
The same code is in agent/signing.py: keep the two copies identical.
"""

import hashlib
import hmac
import json
import os
import time


class BadPass(Exception):
    pass


def _key() -> bytes:
    secret = os.getenv("HAYA_SIGNING_SECRET") or os.environ["LIVEKIT_API_SECRET"]
    return hmac.new(secret.encode(), b"haya-signing-v1", hashlib.sha256).digest()


def sign(kind: str, body: dict, ttl_s: int) -> dict:
    data = json.dumps({"kind": kind, "exp": int(time.time()) + ttl_s, "body": body}, separators=(",", ":"))
    return {"data": data, "sig": hmac.new(_key(), data.encode(), hashlib.sha256).hexdigest()}


def verify(kind: str, signed: dict) -> dict:
    """The body of a valid, unexpired pass of this kind. Raises BadPass otherwise."""
    try:
        data, sig = str(signed["data"]), str(signed["sig"])
    except (KeyError, TypeError):
        raise BadPass("missing pass")
    if not hmac.compare_digest(hmac.new(_key(), data.encode(), hashlib.sha256).hexdigest(), sig):
        raise BadPass("bad signature")
    d = json.loads(data)
    if d.get("kind") != kind:
        raise BadPass("wrong kind of pass")
    if d.get("exp", 0) < time.time():
        raise BadPass("expired")
    return d["body"]


def scramble(text: str) -> str:
    """One-way ID for a device or network: lets us count without knowing who it is."""
    return hmac.new(_key(), text.encode(), hashlib.sha256).hexdigest()[:32]
