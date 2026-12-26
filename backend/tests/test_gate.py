import asyncio
import json
from copy import deepcopy
import os

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app import main
from backend.app.governance import evaluate, parse, permission_diff
from backend.app.pipeline import DEFAULT_POLICY, Investigation, Request, compare, decision, github
from backend.app.runners import EvidenceUnavailable, SpriteRunner, SpritesAPI
from backend.app.scanner import inventory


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
