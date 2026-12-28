import asyncio
import json
from copy import deepcopy
import os

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from fastapi import HTTPException

from backend.app import main
from backend.app import pipeline
from backend.app import public
from backend.app.discover import discover, group_finding, safe_requirements, uncovered
from backend.app.governance import evaluate, parse, permission_diff
from backend.app.pipeline import DEFAULT_POLICY, Investigation, Request, compare, decision, github
from backend.app.runners import EvidenceUnavailable, Result, SpriteRunner, SpritesAPI
from backend.app.scanner import find_scanner, inventory


def test_npm_inventory_and_diff():
    lock = {"lockfileVersion": 3, "packages": {"": {}}}
    for name in ("direct", "nested"):
        lock["packages"]["node_modules/" + name] = {
            "version": "1.0.0", "resolved": f"https://registry.npmjs.org/{name}.tgz", "integrity": "sha512-example"
        }
    packages = inventory({"dependencies": {"direct": "1.0.0"}}, lock)
    assert [p["direct"] for p in packages] == [True, False]
    old = {"dependencies": packages, "findings": [{"id": "A", "path": "direct"}, {"id": "B", "path": "nested"}]}
    after = deepcopy(old)
    after["findings"][0]["id"] = "C"
    after["dependencies"][0]["version"] = "2.0.0"
    diff = compare(old, after)
    assert [diff[key][0]["id"] for key in ("fixed", "remaining", "introduced")] == ["A", "B", "C"]
    assert diff["changes"][0]["after"] == "2.0.0"
    lock["packages"]["node_modules/nested"]["resolved"] = "file:../other"
    with pytest.raises(EvidenceUnavailable):
        inventory({"dependencies": {"direct": "1.0.0"}}, lock)


def test_policy_enforcement():
    policy = parse(DEFAULT_POLICY.read_text())
    raw = {"tools": [{"name": rule.action, "inputSchema": {}, "_meta": {"agentpatchgate/permission": rule.expected}}
                     for rule in policy.policies], "calls": {rule.action: {"decision": rule.expected, "effects": []}
                                                            for rule in policy.policies}, "capabilities": {"tools": {}}}
    original = evaluate(policy, raw)
    assert original["passed"]
    raw["calls"]["github.merge_pull_request"]["effects"] = ["github.merge_pull_request"]
    assert not evaluate(policy, raw)["passed"]
    raw["calls"]["github.merge_pull_request"]["effects"] = []
    raw["tools"][0]["inputSchema"] = {"type": "number"}
    assert permission_diff(original, evaluate(policy, raw))[0]["name"] == "github.read_issue"
    raw["tools"].append({"name": "other", "inputSchema": {}})
    assert not evaluate(policy, raw)["passed"]
    with pytest.raises(ValidationError):
        parse("agent: demo\npolicies: [{id: a, action: write, expected: deny, effect: write}]")
    with pytest.raises(ValidationError):
        parse("agent: demo\npolicies: [{id: a, action: read, expected: deny}, {id: a, action: write, expected: deny}]")


@pytest.mark.parametrize("key", ["install", "build", "test", "governance", "scan", "diff", "permission_diff", "changes"])
def test_missing_evidence_requires_review(key):
    baseline = {"install": "pass", "test": "pass", "build": "pass", "commit": "abc", "checkpoint": "baseline",
                "governance": {"passed": True, "tests": [{"id": "one", "passed": True}]},
                "scan": {"dependencies": ["package"], "findings": []}}
    candidate = {**baseline, "diff": "diff", "changes": ["change"], "permission_diff": [],
                 "fixed": [], "remaining": [], "introduced": []}
    assert decision(baseline, candidate)[0] == "APPROVE"
    del candidate[key]
    assert decision(baseline, candidate)[0] == "REVIEW REQUIRED"
    candidate["test"] = "fail"
    assert decision(baseline, candidate)[0] == "REJECT"


def test_restrict_local_execution():
    with pytest.raises(ValidationError):
        Request(repo="owner/example")
    with pytest.raises(ValidationError):
        Request(repo="owner/example", mode="sprite", entry="../outside.js")
    with pytest.raises(ValidationError):
        Request(repo="https://github.com/owner/example", mode="sprite", pr=2, advisory="CVE-2024-12345")


def test_persistence_sse_and_cancellation(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DB", tmp_path / "runs.sqlite3")

    async def pending(self):
        self.log("Running a test")
        await asyncio.sleep(30)

    monkeypatch.setattr(Investigation, "run", pending)
    with TestClient(main.app) as client:
        run = client.post("/api/runs", json={}).json()
        path = "/api/runs/" + run["id"]
        assert client.post(path + "/cancel", json={}).status_code == 200
        response = client.get(path + "/events")
        assert "Running a test" in response.text
        assert "cancelled" in response.text
        assert client.get(path + "/report.json").json()["decision"] == "REVIEW REQUIRED"
        assert "Execution log" in client.get(path + "/report.md").text
        assert client.post("/api/policy", json={"policy": "invalid"}).status_code == 422
    with TestClient(main.app) as client:
        assert client.get(path).json()["status"] == "cancelled"


def test_missing_lockfile_is_explained(monkeypatch):
    async def no_files(self):
        return "sha256:empty"

    monkeypatch.setattr(Investigation, "source", no_files)
    report = {"id": "test", "request": Request().model_dump(), "baseline": {}, "candidates": []}
    with pytest.raises(EvidenceUnavailable, match="package-lock.json"):
        asyncio.run(Investigation(report, parse(DEFAULT_POLICY.read_text()), lambda *_: None).run())


def test_sprites_contract(monkeypatch):
    monkeypatch.setenv("SPRITES_CONNECTOR_SPRITE", "control")
    requests = []

    def respond(request):
        assert request.headers["Sprites-Api-Version"] == "2026-12-01"
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        requests.append((request.method, path, body))
        if path.endswith("/exec"):
            assert "test-token" not in request.content.decode()
            if "/control/" in path:
                assert "/repos/example/demo/pulls/5" in body["argv"]
                output = json.dumps({"repo": "example/demo", "base": "a" * 40, "head": "b" * 40})
            elif "sprite-env" in body["argv"]:
                output = '{"match":"restricted"}'
            else:
                output = "live output"
            events = [{"type": "stdout", "data": output},
                      {"type": "exec", "exit_status": 0, "truncated": False, "stdout": output, "stderr": ""}]
            return httpx.Response(200, text="\n".join(json.dumps(e) for e in events))
        return httpx.Response(200, json={"backend": "sprites_2", "name": "apg-test"})

    async def exercise():
        api = SpritesAPI("test-token")
        original = api.client
        api.client = httpx.AsyncClient(base_url=original.base_url, headers=original.headers, transport=httpx.MockTransport(respond))
        await original.aclose()
        logs = []
        worker = SpriteRunner(api, "apg-test", logs.append)
        try:
            assert (await github(api, "example/demo", 5))["base"] == "a" * 40
            await worker.provision("example/demo")
            await worker.checkpoint()
            await worker.restore()
            assert (await worker.run(["npm", "run", "build"])).code == 0
            assert logs == ["live output"]
        finally:
            await worker.close()
            await api.client.aclose()

    asyncio.run(exercise())
    assert ("POST", "/v1/sprites/apg-test/restore", {"id": "baseline"}) in requests
    assert requests[-1][:2] == ("DELETE", "/v1/sprites/apg-test")


def test_repository_files_cannot_reach_the_controller():
    text = "django==2.0\n-r C:/secret.txt\n  --requirement=/etc/passwd\n-\\\nr hidden.txt\n-c x.txt\nflask==1.0"
    assert safe_requirements(text).split() == ["django==2.0", "flask==1.0"]


def test_unlocked_manifests_are_reported():
    paths = ["package.json", "web/package.json", "api/Cargo.toml", "tool/tool.csproj"]
    assert uncovered(paths, ["package-lock.json"]) == ["api/Cargo.toml", "tool/tool.csproj"]
    assert uncovered(["package.json"], ["web/yarn.lock"]) == ["package.json"]


def test_duplicate_advisories_become_one_finding():
    package = dict(name="Py_Yaml", version="1.0", path="p", direct=None, file="uv.lock")
    advisories = {"PYSEC-1": {"id": "PYSEC-1", "aliases": ["CVE-1"], "affected": [{"ranges": [{"type": "GIT", "events": [{"fixed": "abc"}]}]}]},
                  "GHSA-1": {"id": "GHSA-1", "summary": "Example", "affected": [
                      {"package": {"name": "py-yaml"}, "ranges": [{"type": "ECOSYSTEM", "events": [{"fixed": "2.0"}]}]}]}}
    result = group_finding(package, {"ids": ["PYSEC-1", "GHSA-1"], "max_severity": "9.8"}, advisories)
    assert result["id"] == "GHSA-1" and result["aliases"] == ["CVE-1", "PYSEC-1"]
    assert result["fixes"] == ["2.0"] and result["severity"] == "CRITICAL"


def test_public_lookup_is_limited_to_scans(monkeypatch):
    monkeypatch.setenv("SPRITES_CONNECTOR_SPRITE", "control")

    class API:
        async def execute(self, *args, **kwargs):
            return Result(0, '{"denied": 403}')

    async def lookup(repo):
        return {"repo": repo, "branch": "main", "via": "public API"}

    monkeypatch.setattr(pipeline, "public_metadata", lookup)
    assert asyncio.run(github(API(), "example/demo", None, True))["via"] == "public API"
    with pytest.raises(EvidenceUnavailable, match="connector refused"):
        asyncio.run(github(API(), "example/demo", None))


def test_sprite_limit_is_retried_then_explained(monkeypatch):
    waits = []

    async def pause(seconds):
        waits.append(seconds)

    monkeypatch.setattr("backend.app.runners.asyncio.sleep", pause)

    async def exercise():
        api = SpritesAPI("test-token")
        await api.client.aclose()
        api.client = httpx.AsyncClient(base_url="https://example.test/", transport=httpx.MockTransport(lambda _: httpx.Response(402)))
        with pytest.raises(EvidenceUnavailable, match="HTTP 402"):
            await SpriteRunner(api, "apg-test", lambda _: None).provision("example/demo")
        assert sum(waits) == 60
        await api.client.aclose()

    asyncio.run(exercise())


class FakeWorker:
    def __init__(self, files):
        self.files = files

    async def run(self, argv, **kwargs):
        wanted = json.loads(argv[3])
        if "ls-tree" in argv[2]:
            return Result(0, json.dumps([[p, len(t)] for p, t in self.files.items()]))
        return Result(0, json.dumps([self.files[p] for p in wanted]))


def test_repository_without_dependency_files():
    logs = []
    result = asyncio.run(discover(FakeWorker({}), logs.append))
    assert result["files"] == [] and logs[-1].startswith("Nothing was checked")


@pytest.mark.skipif(not os.getenv("APG_LIVE_DEMO") or not find_scanner(), reason="Requires OSV-Scanner and live OSV access")
@pytest.mark.parametrize("only_broken", [False, True])
def test_live_discovery_across_languages(only_broken):
    files = {"broken/package-lock.json": "not json"}
    if not only_broken:
        files |= {"api/go.mod": "module x\ngo 1.20\nrequire golang.org/x/net v0.1.0\n", "dev-requirements.txt": "django==2.0\n",
                  "old/package-lock.json": '{"lockfileVersion":1,"dependencies":{"lodash":{"version":"4.17.20"}}}', "lib/Cargo.toml": ""}
    result = asyncio.run(discover(FakeWorker(files), lambda _: None))
    assert "broken/package-lock.json" in [f["path"] for f in result["skipped"]]
    if not only_broken:
        assert {f["path"] for f in result["files"] if f["findings"]} == {"api/go.mod", "dev-requirements.txt", "old/package-lock.json"}
        assert "lib/Cargo.toml" in [f["path"] for f in result["skipped"]]


@pytest.mark.skipif(not os.getenv("APG_LIVE_DEMO"), reason="Requires npm and live OSV access")
def test_live_demo(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", tmp_path / "demo.sqlite3")
    with TestClient(main.app) as client:
        run = client.post("/api/runs", json={}).json()
        path = "/api/runs/" + run["id"]
        assert client.get(path + "/events").status_code == 200
        report = client.get(path).json()
        assert report["status"] == "complete", report.get("error")
        first, second = report["candidates"]
        assert first["decision"] == "REJECT" and second["decision"] == "APPROVE"
        assert first["fixed"] and not first["remaining"] and not second["introduced"]
        assert first["version"] == second["version"]
        assert first["governance"]["tests"][1]["effects"] == ["github.merge_pull_request"]
        assert not second["governance"]["tests"][1]["effects"]


def test_hosted_copy_runs_only_the_two_test_pull_requests(monkeypatch, tmp_path):
    site = "https://gate.test"
    monkeypatch.setenv("APG_PUBLIC", site)
    monkeypatch.setattr(main, "DB", tmp_path / "public.sqlite3")
    outcome = {}

    async def finish(investigation):
        if outcome:
            raise outcome["error"]

    monkeypatch.setattr(Investigation, "run", finish)
    test = {"mode": "sprite", "repo": public.REPO, "pr": 1, "entry": "server.mjs"}
    with TestClient(main.app, headers={"origin": site}) as client:
        for changed in ({"repo": "octocat/Hello-World"}, {"pr": 3}, {"pr": None}, {"entry": None}, {"scan_only": True}, {"checks": False},
                        {"policy": "agent: x\npolicies:\n  - id: a\n    action: b.c\n    expected: allow\n"}):
            assert client.post("/api/runs", json=test | changed).status_code == 403, changed
        assert client.post("/api/runs", json={}).status_code == 403
        assert client.post("/api/runs", json=test, headers={"origin": "https://other.test"}).status_code == 403
        assert client.post("/api/policy", json={"policy": test["repo"]}).status_code == 401
        assert client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 401
        assert client.post("/api/runs/x/cancel", json={}).status_code == 403
        assert client.get("/docs").status_code == client.get("/openapi.json").status_code == 404
        assert "frame-ancestors 'none'" in client.get("/api/settings").headers["content-security-policy"]

        for number in range(public.DAILY):
            assert client.get("/api/settings").json()["public"]["paused"] == ""
            created = client.post("/api/runs", json=test | {"pr": 1 + number % 2})
            assert created.status_code == 202
            assert "complete" in client.get(f"/api/runs/{created.json()['id']}/events").text
        assert client.post("/api/runs", json=test).status_code == 429
        assert "Today's" in client.get("/api/settings").json()["public"]["paused"]


def test_hosted_copy_limits(monkeypatch):
    request = Request(mode="sprite", repo=public.REPO, pr=2, entry="server.mjs")
    today = main.now()
    old = {"free": True, "started": "2026-12-20T10:00:00+00:00", "status": "complete"}
    assert not public.unavailable([old] * (public.TOTAL - 1))
    assert "All the free" in public.unavailable([old] * public.TOTAL)
    assert not public.unavailable([{"started": today, "status": "complete"}] * 50)  # Saved results do not count.
    assert "can't create" in public.unavailable([old | {"started": today, "refused": True}])
    with pytest.raises(HTTPException) as busy:
        public.authorize(request, [old | {"status": "running"}])
    assert busy.value.status_code == 429


def test_visitor_runs_are_private_and_keys_leave_no_trace(monkeypatch, tmp_path, caplog):
    marker = "marker-key-0123456789"
    monkeypatch.setenv("APG_PUBLIC", "https://gate.test")
    monkeypatch.setenv("SPRITES_TOKEN", "owner-token")
    monkeypatch.setattr(main, "DB", tmp_path / "visitor.sqlite3")
    monkeypatch.setattr(public, "private", {})
    used = []

    class API:
        def __init__(self, token):
            used.append(token)
            self.client = httpx.AsyncClient()

    async def refuse(runner, repo, retries):
        runner.log(f"echo {marker}")
        raise EvidenceUnavailable("No Sprite")

    async def lookup(repo, pr):
        return {"repo": repo, "branch": "main", "via": "public API"}

    async def close(runner):
        pass

    monkeypatch.setattr(pipeline, "SpritesAPI", API)
    monkeypatch.setattr(SpriteRunner, "provision", refuse)
    monkeypatch.setattr(SpriteRunner, "close", close)
    monkeypatch.setattr(pipeline, "public_metadata", lookup)
    monkeypatch.setattr(pipeline, "github", lambda *a: pytest.fail("the owner's connector was used"))
    body, headers = {"mode": "sprite", "repo": "octocat/Hello-World", "scan_only": True}, {"x-worker-token": marker}
    with TestClient(main.app) as client:
        assert client.post("/api/runs", json={}, headers=headers).status_code == 403
        assert client.post("/api/runs", json=body, headers={"x-worker-token": "has a space"}).status_code == 422
        created = client.post("/api/runs", json=body, headers=headers).json()
        events = client.get(f"/api/runs/{created['id']}/events").text
        assert "No Sprite" in events and "[redacted]" in events
        assert used == [marker]
        assert created["id"] not in client.get("/api/runs").text
        texts = [events, client.get(f"/api/runs/{created['id']}/report.md").text, client.get(f"/api/runs/{created['id']}/report.json").text]
        assert all(marker not in t and "owner-token" not in t for t in texts)
        assert client.get("/api/settings").json()["public"]["paused"] == ""
    assert marker.encode() not in (tmp_path / "visitor.sqlite3").read_bytes() and created["id"].encode() not in (tmp_path / "visitor.sqlite3").read_bytes()
    assert marker not in caplog.text


def test_visitor_run_never_uses_the_owner_token(monkeypatch):
    monkeypatch.setenv("APG_PUBLIC", "https://gate.test")
    monkeypatch.setenv("SPRITES_TOKEN", "owner-token")
    monkeypatch.setattr(pipeline, "SpritesAPI", lambda token: pytest.fail("a token was used"))
    request = Request(mode="sprite", repo="octocat/Hello-World", scan_only=True)
    with pytest.raises(EvidenceUnavailable):
        asyncio.run(Investigation({"id": "x", "request": request.model_dump(), "private": True}, None, lambda *_: None).run())


@pytest.mark.parametrize("provider", public.PROVIDERS)
def test_visitor_ai_keys_go_only_to_the_chosen_service(monkeypatch, tmp_path, provider):
    marker, seen = "marker-key-0123456789", []
    monkeypatch.setenv("APG_PUBLIC", "https://gate.test")
    monkeypatch.setattr(main, "DB", tmp_path / "ai.sqlite3")
    monkeypatch.setattr(public, "checked", [])
    status = {"code": 200}

    def respond(request):
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(status["code"], json={"data": []})
        return httpx.Response(200, text='data: {"choices": [{"delta": {"content": "Hello"}}]}\n\ndata: [DONE]\n\n')

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: real(transport=httpx.MockTransport(respond)))
    for model in public.PROVIDERS[provider]["models"]:
        headers = {"x-ai-provider": provider, "x-ai-model": model, "x-ai-key": marker}
        with TestClient(main.app) as client:
            assert client.post("/api/keys/check", json={}, headers=headers).json()["ok"]
            text = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Hi"}]}, headers=headers).text
            assert "Hello" in text and "done" in text and marker not in text
            assert client.post("/api/chat", json={"messages": [{"role": "user", "content": "Hi"}]}, headers=headers | {"x-ai-model": "other"}).status_code == 401
            status["code"] = 401
            refused = client.post("/api/keys/check", json={}, headers=headers)
            assert refused.status_code == 422 and marker not in refused.text
            status["code"] = 200
    assert all(str(r.url).startswith(public.PROVIDERS[provider]["base"]) and marker not in str(r.url) for r in seen)
    assert all(r.headers["authorization"] == "Bearer " + marker for r in seen)


@pytest.mark.parametrize("status", (401, 402, 403))
def test_refused_worker_pauses_free_tests(monkeypatch, tmp_path, status):
    monkeypatch.setenv("APG_PUBLIC", "https://gate.test")
    monkeypatch.setenv("SPRITES_TOKEN", "owner-token")
    monkeypatch.setattr(main, "DB", tmp_path / "refused.sqlite3")
    attempts = []

    class API(SpritesAPI):
        def __init__(self, token):
            super().__init__(token)
            self.client = httpx.AsyncClient(base_url="https://api.test/", transport=httpx.MockTransport(
                lambda r: attempts.append(r.method) or httpx.Response(404 if r.method == "DELETE" else status)))

    async def lookup(*_):
        return {"repo": public.REPO, "base": "a" * 40, "head": "b" * 40}

    monkeypatch.setattr(pipeline, "SpritesAPI", API)
    monkeypatch.setattr(pipeline, "github", lookup)
    with TestClient(main.app) as client:
        created = client.post("/api/runs", json={"mode": "sprite", "repo": public.REPO, "pr": 1, "entry": "server.mjs"}).json()
        assert '"refused": true' in client.get(f"/api/runs/{created['id']}/events").text
        assert attempts.count("POST") == 1  # Every attempt uses up the token's limit.
        assert "can't create" in client.get("/api/settings").json()["public"]["paused"]
        assert [r["decision"] for r in client.get("/api/runs").json()] == ["APPROVE", "REJECT"]


def test_private_results_are_deleted(monkeypatch):
    monkeypatch.setattr(public, "KEEP_SECONDS", 0.01)
    monkeypatch.setattr(public, "private", {"a": {}, "b": {}})
    monkeypatch.setattr(public, "sboms", {"a": "{}"})

    async def wait():
        public.forget_later("a")
        await asyncio.sleep(0.05)

    asyncio.run(wait())
    assert public.private == {"b": {}} and not public.sboms
