"""Rules for the copy that anyone can open. APG_PUBLIC holds its web address and turns these rules on."""
import asyncio
import os
import re
import time
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException, Request as HTTPRequest

from .chat import Model
from .pipeline import DEFAULT_POLICY, ROOT, Request
from .runners import SpritesAPI

REPO = "Sarvesh-maker14/agentpatchgate-fixture"
TEST_PRS = (1, 2)
SAVED = ROOT / "frontend/saved/api/runs.json"
DAILY, TOTAL = 5, 20
VISITOR_RUNS, KEPT_RUNS, KEEP_SECONDS = 3, 30, 3600
# Keys go only to these addresses. A visitor chooses a service, never a URL.
PROVIDERS = {
    "gemini": dict(name="Google Gemini", key_url="https://aistudio.google.com/apikey",
                   base="https://generativelanguage.googleapis.com/v1beta/openai",
                   models={"gemini-3.5-flash-lite": "Gemini 3.5 Flash-Lite", "gemini-3.8-flash": "Gemini 3.8 Flash"}),
    "openai": dict(name="OpenAI", key_url="https://platform.openai.com/api-keys", base="https://api.openai.com/v1",
                   models={"gpt-6-luna": "GPT-6 Luna", "gpt-6.2-sol": "GPT-6.2 Sol"},
                   options={"gpt-6-luna": {"reasoning_effort": "none"}}),  # Luna calls tools here only without reasoning.
    "anthropic": dict(name="Anthropic", key_url="https://platform.claude.com/keys/api-keys", base="https://api.anthropic.com/v1",
                      models={"claude-haiku-5-5": "Claude Haiku 5.5", "claude-sonnet-5-6": "Claude Sonnet 5.6"},
                      options={name: {"max_tokens": 8192} for name in ("claude-haiku-5-5", "claude-sonnet-5-6")},
                      headers={"anthropic-version": "2026-10-21"}, can_refuse_tools=False),
}
AI_KEY, FLY_TOKEN = "x-ai-key", "x-worker-token"
private: dict[str, dict] = {}  # Visitors' runs. Never written to disk.
sboms: dict[str, str] = {}
checked: list[float] = []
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


def secret(request: HTTPRequest, header: str) -> str:
    value = request.headers.get(header, "").strip().removeprefix("FlyV1 ")
    if value and not re.fullmatch(r"[\x21-\x7e]{8,4096}", value):
        raise HTTPException(422, "That does not look like a complete key")
    return value


def visitor_model(request: HTTPRequest) -> Model:
    provider, name = PROVIDERS.get(request.headers.get("x-ai-provider", "")), request.headers.get("x-ai-model", "")
    key = secret(request, AI_KEY)
    if not key or not provider or name not in provider["models"]:
        raise HTTPException(401, "Add your own AI key to use Chat")
    return Model(provider["base"] + "/chat/completions", name, key, provider.get("options", {}).get(name, {}),
                 provider.get("can_refuse_tools", True), visitor=True)


async def check_key(request: HTTPRequest) -> dict:
    """Ask the service whether it accepts the key. Reading a list costs nothing and creates nothing."""
    now = time.monotonic()
    checked[:] = [t for t in checked if now - t < 60]
    if len(checked) >= 20:
        raise HTTPException(429, "Too many keys are being checked. Try again in a minute")
    checked.append(now)
    if token := secret(request, FLY_TOKEN):
        service, url, headers = "Fly.io", "https://api.sprites.dev/v1/sprites", {"Sprites-Api-Version": "2026-12-01"}
    else:
        model = visitor_model(request)
        provider = PROVIDERS[request.headers["x-ai-provider"]]
        service, url, headers, token = provider["name"], provider["base"] + "/models", provider.get("headers", {}), model.key
    headers = headers | {"Authorization": "Bearer " + token}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(url, headers=headers)
            # Only an unlimited Fly.io token can list tokens.
            wide = service == "Fly.io" and response.is_success and (await client.get("https://api.sprites.dev/v1/tokens", headers=headers)).is_success
    except httpx.HTTPError:
        raise HTTPException(502, f"{service} could not be reached. Try again") from None
    if response.status_code in (400, 401, 403):
        raise HTTPException(422, f"{service} did not accept this key. Check that you copied all of it and that it has not expired")
    if response.status_code == 429:
        raise HTTPException(429, f"{service} is limiting requests for this key. Try again in a minute")
    if not response.is_success:
        raise HTTPException(502, f"{service} is unavailable. Try again shortly")
    return {"ok": True, "unlimited": wide}


def authorize_visitor(request: Request):
    if request.repo == "demo" or request.mode != "sprite":
        raise HTTPException(403, "Enter a public GitHub repository")
    if sum(r["status"] == "running" for r in private.values()) >= VISITOR_RUNS:
        raise HTTPException(429, "Too many people are testing right now. Try again in a few minutes")
    if len(private) >= KEPT_RUNS:
        oldest = next(key for key, r in private.items() if r["status"] != "running")
        private.pop(oldest), sboms.pop(oldest, None)


def forget_later(run_id: str):
    def forget():
        private.pop(run_id, None)
        sboms.pop(run_id, None)
    asyncio.get_running_loop().call_later(KEEP_SECONDS, forget)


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
            "public": {"repo": REPO, "prs": TEST_PRS, "paused": unavailable(runs), "providers": [
                {"id": key, "name": p["name"], "key_url": p["key_url"], "models": [{"id": m, "name": n} for m, n in p["models"].items()]}
                for key, p in PROVIDERS.items()]}}
