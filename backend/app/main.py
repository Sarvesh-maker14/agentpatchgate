import asyncio
import json
import os
import re
import sqlite3
import uuid
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request as HTTPRequest
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from .chat import Chat, configured, converse
from .governance import fingerprint, parse
from .pipeline import DEFAULT_POLICY, ROOT, Investigation, Request, decision
from .runners import EvidenceUnavailable

load_dotenv(ROOT / ".env")
DB = Path(os.getenv("APG_DB", ROOT / ".data/investigations.sqlite3"))
jobs: dict[str, asyncio.Task] = {}


def now():
    return datetime.now(timezone.utc).isoformat()


def save(report: dict):
    with closing(sqlite3.connect(DB)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO runs VALUES (?, ?, ?)", (report["id"], report["started"], json.dumps(report)))


def get(run_id: str):
    with closing(sqlite3.connect(DB)) as conn:
        row = conn.execute("SELECT report FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Investigation not found")
    return json.loads(row[0])


def history():
    with closing(sqlite3.connect(DB)) as conn:
        return [json.loads(row[0]) for row in conn.execute("SELECT report FROM runs ORDER BY started DESC")]


@asynccontextmanager
async def lifespan(app: FastAPI):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, started TEXT, report TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS sboms (id TEXT PRIMARY KEY, content TEXT)")
    for report in history():
        if report["status"] == "running":
            report.update(status="interrupted", decision="REVIEW REQUIRED", error="Controller restarted during execution")
            save(report)
    yield
    for task in list(jobs.values()):
        task.cancel()
    await asyncio.gather(*jobs.values(), return_exceptions=True)


app = FastAPI(title="AgentPatchGate", lifespan=lifespan)


@app.middleware("http")
async def protect_local_api(request: HTTPRequest, call_next):
    origin = request.headers.get("origin")
    if request.method == "POST" and (request.headers.get("content-type", "").split(";")[0] != "application/json"
                                    or origin and not re.fullmatch(r"https?://(localhost|127\.0\.0\.1)(:\d+)?", origin)):
        return Response(status_code=403)
    return await call_next(request)


class Definition(BaseModel):
    policy: str = Field(max_length=16384)


def validate(text: str):
    try:
        return parse(text)
    except (ValueError, yaml.YAMLError, RecursionError) as exc:
        detail = str(exc)[:500]
        if isinstance(exc, ValidationError):
            detail = "; ".join(item["msg"] for item in exc.errors())
        raise HTTPException(422, detail) from exc


@app.get("/api/settings")
def settings():
    return {"policy": DEFAULT_POLICY.read_text(encoding="utf-8"),
            "sprite": bool(os.getenv("SPRITES_TOKEN") and os.getenv("SPRITES_CONNECTOR_SPRITE")),
            "chat": configured()}


@app.post("/api/policy")
def check_policy(body: Definition):
    policy = validate(body.policy)
    return {"hash": fingerprint(policy), "rules": len(policy.policies)}


@app.post("/api/chat")
def chat(body: Chat):
    async def stream():
        async for event in converse(body, history):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/runs")
def list_runs():
    return history()


@app.get("/api/runs/{run_id}")
def read_run(run_id: str):
    return get(run_id)


async def execute(report: dict, policy):
    def publish(stage: str, message: str):
        message = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", message)
        for key in ("SPRITES_TOKEN", "APG_LLM_KEY"):
            if secret := os.getenv(key):
                message = message.replace(secret, "[redacted]")
        if len(report["events"]) >= 1000 and stage != "Finished":
            raise EvidenceUnavailable("Execution log exceeded the evidence limit")
        report["events"].append({"time": now(), "stage": stage, "message": message[:4096]})
        save(report)

    try:
        investigation = Investigation(report, policy, publish)
        await investigation.run()
        if investigation.sbom:
            with closing(sqlite3.connect(DB)) as conn, conn:
                conn.execute("INSERT OR REPLACE INTO sboms VALUES (?, ?)", (report["id"], investigation.sbom))
        report["status"] = "scanned" if report["request"]["scan_only"] else "complete"
        if report["candidates"]:
            report["decision"] = report["candidates"][-1]["decision"]
    except asyncio.CancelledError:
        report.update(status="cancelled", error="Investigation cancelled")
    except Exception as exc:
        error = str(exc) if isinstance(exc, EvidenceUnavailable) else f"Incomplete evidence ({type(exc).__name__})"
        if isinstance(exc, httpx.HTTPStatusError):
            error = f"External service returned HTTP {exc.response.status_code}"
        report.update(status="failed", error=error)
    finally:
        if report["status"] in ("failed", "cancelled"):
            report["decision"] = "REVIEW REQUIRED"
            if report["candidates"]:
                candidate = report["candidates"][-1]
                verdict, reasons = decision(report["baseline"], candidate)
                if verdict == "REJECT":
                    report["decision"] = verdict
                candidate.update(decision=report["decision"], reasons=reasons + [report["error"]])
            elif any(report["baseline"].get(k) == "fail" for k in ("build", "test", "install")) or report["baseline"].get("governance", {}).get("passed") is False:
                report["decision"] = "REJECT"
        report["finished"] = now()
        publish("Finished", report.get("error", report.get("decision") or "Discovery complete"))
        jobs.pop(report["id"], None)


@app.post("/api/runs", status_code=202)
async def create_run(request: Request):
    policy = validate(request.policy)
    if len(jobs) >= 3:
        raise HTTPException(429, "Three investigations are already running")
    run_id = uuid.uuid4().hex
    report = dict(id=run_id, request=request.model_dump(), policy_hash=fingerprint(policy),
                  started=now(), status="running", baseline={}, candidates=[], events=[])
    save(report)
    jobs[run_id] = asyncio.create_task(execute(report, policy))
    return report


@app.post("/api/runs/{run_id}/cancel")
async def cancel(run_id: str):
    if run_id not in jobs:
        raise HTTPException(409, "Investigation is no longer running")
    jobs[run_id].cancel()
    return {"status": "cancelling"}


@app.get("/api/runs/{run_id}/events")
async def events(run_id: str, request: HTTPRequest):
    get(run_id)

    async def stream():
        cursor = 0
        while not await request.is_disconnected():
            report = get(run_id)
            if len(report["events"]) > cursor or report["status"] != "running":
                cursor = len(report["events"])
                yield f"id: {cursor}\ndata: {json.dumps(report)}\n\n"
            if report["status"] != "running":
                break
            await asyncio.sleep(0.35)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def markdown(report: dict):
    request = report["request"]
    baseline = report["baseline"]
    lines = ["# AgentPatchGate evidence", "", f"Repository **{request['repo']}** · {request['mode']}",
             f"Started {report['started']}", f"Source {baseline.get('commit', 'Unavailable')}",
             f"Policy SHA-256 {report['policy_hash']}", "", "## Baseline",
             f"Scanner {baseline.get('scan', {}).get('engine', 'Unavailable')}"]
    for item in baseline.get("scan", {}).get("findings", []):
        lines.append(f"- [{item['id']}]({item['url']}) {item['name']} {item['version']} · {', '.join(item['aliases'])}"
                     + (f" · {item['severity']} · {item['file']}" if item.get("file") else ""))
    if "files" in baseline.get("scan", {}):
        lines.extend(["", "## Files checked", ""])
        lines.extend(f"- {f['path']} · {f['packages']} packages · {f['unversioned']} without a version · {f['findings']} findings" for f in baseline["scan"]["files"])
        lines.extend(["", "## Files not checked", ""])
        lines.extend(f"- {f['path']} · {f['reason']}" for f in baseline["scan"]["skipped"])
    if "checks" in baseline:
        lines.extend(["", "## Other checks", "", "These findings are for information. They do not change a release decision."])
    for check in baseline.get("checks", []):
        found = f"{check['total']} findings" if check["status"] == "done" else "Not checked"
        lines.extend(["", f"### {check['area']} · {check['name']} {check['version']} · {found}", ""])
        lines.extend([check["note"], ""] if check["note"] else [])
        lines.extend(f"- {f['severity']} · {f['title']} · `{f['file'].replace('`', '')}`" + (f" line {f['line']}" if f["line"] else "") for f in check["findings"])
    for candidate in report["candidates"]:
        lines.extend(["", f"## {candidate['scenario']} · {candidate.get('decision', 'Pending')}", ""])
        lines.extend("- " + reason for reason in candidate.get("reasons", []))
        for key in ("fixed", "remaining", "introduced"):
            lines.append(f"- {key.title()} · " + ", ".join(f["id"] for f in candidate.get(key, [])))
        for key in ("install", "build", "test"):
            lines.append(f"- {key.title()} · {candidate.get(key, 'missing')}")
        for test in candidate.get("governance", {}).get("tests", []):
            lines.append(f"- {test['id']} · expected {test['expected']} · observed {test['observed']} · effects {test['effects']}")
        lines.extend(["", "### Patch", "", "~~~diff", candidate.get("diff", "").replace("~~~", "~ ~ ~"), "~~~"])
    lines.extend(["", "## Execution log", "", "~~~text"])
    lines.extend(f"{e['time']} {e['stage']} {e['message'].replace('~~~', '~ ~ ~')}" for e in report["events"])
    return "\n".join(lines + ["~~~"])


@app.get("/api/runs/{run_id}/sbom.json")
def download_sbom(run_id: str):
    with closing(sqlite3.connect(DB)) as conn:
        row = conn.execute("SELECT content FROM sboms WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "No SBOM is available for this investigation")
    return Response(row[0], media_type="application/vnd.cyclonedx+json",
                    headers={"Content-Disposition": f'attachment; filename="sbom-{run_id}.cdx.json"'})


@app.get("/api/runs/{run_id}/report.{extension}")
def download(run_id: str, extension: str):
    report = get(run_id)
    if extension not in ("json", "md"):
        raise HTTPException(404)
    content = json.dumps(report, indent=2) if extension == "json" else markdown(report)
    return Response(content, media_type="application/json" if extension == "json" else "text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="agentpatchgate-{run_id}.{extension}"'})
