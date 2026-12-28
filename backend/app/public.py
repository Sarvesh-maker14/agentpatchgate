"""Rules for the copy that anyone can open. APG_PUBLIC holds its web address and turns these rules on."""
import asyncio
import os
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException

from .pipeline import DEFAULT_POLICY, ROOT, Request
from .runners import SpritesAPI

REPO = "Sarvesh-maker14/agentpatchgate-fixture"
TEST_PRS = (1, 2)
SAVED = ROOT / "frontend/saved/api/runs.json"
DAILY, TOTAL = 5, 20
RUN_SECONDS = 900
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
HEADERS = {"Content-Security-Policy": CSP, "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}


def origin() -> str:
    return os.getenv("APG_PUBLIC", "").rstrip("/")


def is_test(request: Request) -> bool:
    """Only the two test pull requests, exactly as published, run on the owner's account."""
    return any(request == Request(mode="sprite", repo=REPO, pr=pr, entry="server.mjs") for pr in TEST_PRS)


def unavailable(runs: list[dict]) -> str:
    """Why no free test can start now, or an empty string. Runs are newest first."""
    now = datetime.now(timezone.utc)
    free = [r for r in runs if r.get("free")]
    if free and free[0].get("refused") and now - datetime.fromisoformat(free[0]["started"]) < timedelta(hours=6):
        return "Live tests are paused because Fly.io can't create a new Sprite on this account. The saved results still work."
    if len(free) >= TOTAL:
        return "All the free live tests have been used. The saved results still work."
    if sum(r["started"][:10] == now.date().isoformat() for r in free) >= DAILY:
        return "Today's free live tests have been used. More open at midnight UTC. The saved results still work."
    return ""


def authorize(request: Request, runs: list[dict]):
    if not is_test(request):
        raise HTTPException(403, "Only the two test pull requests can run here")
    if reason := unavailable(runs):
        raise HTTPException(429, reason)
    if any(r.get("free") and r["status"] == "running" for r in runs):
        raise HTTPException(429, "A live test is already running. Open it to watch, or try again in two minutes")


async def keep_awake(on: bool):
    """The host Sprite sleeps when nobody is connected, so a run holds a lease until it finishes."""
    try:
        process = await asyncio.create_subprocess_exec("sprite-env", "keep-awake", *(["--for", "16m"] if on else ["--release"]),
                                                       stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        await process.wait()
    except OSError:
        pass  # Not on a Sprite.


async def remove_worker(name: str):
    """Delete a worker left behind when the app stopped during a run."""
    api = SpritesAPI(os.getenv("SPRITES_TOKEN", ""))
    try:
        await api.client.delete(f"sprites/{name}")
    except httpx.HTTPError:
        pass
    finally:
        await api.client.aclose()


def settings(runs: list[dict]) -> dict:
    return {"policy": DEFAULT_POLICY.read_text(encoding="utf-8"), "sprite": True, "chat": False,
            "public": {"repo": REPO, "prs": TEST_PRS, "paused": unavailable(runs)}}
