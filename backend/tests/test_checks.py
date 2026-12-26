import asyncio
import hashlib
import io
import json
import sqlite3
import tarfile

import pytest
from fastapi.testclient import TestClient

from backend.app import chat, checks, checks_worker as worker, main
from backend.app.runners import EvidenceUnavailable, Result, SpriteRunner

ROOT = "/home/sprite/workspace"
SECRET = "made-up-secret-value"
TOOL = {t["tool"]: t for t in checks.TOOLS}
READY = {t: "" for t in TOOL}

GITLEAKS = [{"RuleID": "aws-access-token", "File": ROOT + "/app/a.py", "StartLine": 3, "Match": SECRET, "Secret": SECRET, "Description": SECRET}]
TRIVY = {"Results": [{"Target": "Dockerfile", "Misconfigurations": [
    {"ID": "DS-0002", "Title": "Image user should not be 'root'", "Severity": "HIGH", "Resolution": "Add USER", "PrimaryURL": "https://avd.aquasec.com/x",
     "Message": SECRET, "Status": "FAIL", "CauseMetadata": {"Code": {"Lines": [{"Content": SECRET}]}}},
    {"ID": "DS-0001", "Title": "Passed", "Severity": "LOW", "Status": "PASS"}]}, {"Target": "clean.yaml"}]}
BANDIT = {"metrics": {"_totals": {}, ROOT + "/a.py": {}}, "errors": [{}], "results": [
    {"test_id": "B105", "test_name": "hardcoded_password_string", "issue_text": "Possible hardcoded password: " + SECRET, "code": SECRET,
     "issue_severity": "LOW", "filename": ROOT + "/a.py", "line_number": 2, "more_info": "javascript:alert(1)"},
    {"test_id": "B602", "test_name": "subprocess_popen_with_shell_equals_true", "issue_text": SECRET, "issue_severity": "MEDIUM",
     "filename": ROOT + "/a.py", "line_number": 9}]}


def summary(tool, data):
    return checks.result(TOOL[tool], json.dumps(worker.summarize(getattr(worker, "parse_" + tool)(data, ROOT))))


def test_findings_never_contain_source_text():
    leaks, settings, code = summary("gitleaks", GITLEAKS), summary("trivy", TRIVY), summary("bandit", BANDIT)
    assert leaks["findings"][0] | {"fix": ""} == dict(id="aws-access-token", title="Possible AWS access token", severity="HIGH", file="app/a.py", line=3, fix="", url="")
    assert (settings["total"], settings["findings"][0]["line"], settings["findings"][0]["url"]) == (1, None, "https://avd.aquasec.com/x")
    assert [f["title"] for f in code["findings"]] == ["Subprocess popen with shell equals true", "Possible hardcoded password"]
    assert code["severities"] == {"MODERATE": 1, "LOW": 1} and "1 file(s) could not be read" in code["note"] and code["findings"][1]["url"] == ""
    assert SECRET not in json.dumps([leaks, settings, code])


def test_nothing_looks_clean_by_accident():
    assert summary("gitleaks", [])["status"] == "done"
    assert summary("trivy", {})["status"] == summary("bandit", {"metrics": {"_totals": {}}, "errors": [], "results": []})["status"] == "not_applicable"
    unread = summary("bandit", {"metrics": {"_totals": {}}, "errors": [{}], "results": []})
    assert unread["status"] == "done" and unread["note"]
    many = summary("gitleaks", GITLEAKS * 300)
    assert many["total"] == 300 and len(many["findings"]) == 200 and "Showing" in many["note"]

    class Runner:
        work = ROOT

        def __init__(self, reply):
            self.reply = reply

        async def write(self, name, data):
            pass

        async def network(self, rules):
            pass

        async def run(self, argv, **_):
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply

    bad = [Result(1, ""), Result(0, "not json"), Result(0, "{}"), Result(0, "[]"), Result(0, '{"error": "it reached its time limit"}'), TimeoutError(), EvidenceUnavailable("x")]
    for reply in bad:
        results = asyncio.run(checks.run_checks(Runner(reply), READY, lambda _: None))
        assert [r["status"] for r in results] == ["not_checked"] * 3 and all(r["note"] and r["total"] is None for r in results)
        assert all(asyncio.run(checks.install(Runner(reply), lambda _: None)).values())
    assert "20,000" in asyncio.run(checks.full_source(Runner(Result(0, "a\n" * 20_001)), lambda _: None))


def archive(tmp_path):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        info = tarfile.TarInfo("tool")
        info.size = 4
        tar.addfile(info, io.BytesIO(b"tool"))
    path = tmp_path / "tool.tar.gz"
    path.write_bytes(data.getvalue())
    return path


def test_wrong_hash_is_refused(tmp_path):
    path = archive(tmp_path)
    spec = dict(tool="tool", binary="tool", url=path.as_uri(), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    assert "hash" in worker.install([spec | {"sha256": "0" * 64}], tmp_path / "tools")["tool"]
    assert not (tmp_path / "tools/tool").exists()
    assert worker.install([spec], tmp_path / "tools") == {"tool": ""} and (tmp_path / "tools/tool").read_bytes() == b"tool"


def test_ignore_comments_are_disabled(tmp_path):
    (tmp_path / "Dockerfile").write_bytes(b"FROM a\n#trivy:ignore:DS-0002\n")
    worker.drop_ignore_comments(tmp_path)
    assert (tmp_path / "Dockerfile").read_bytes() == b"FROM a\n#trivy-ignore:DS-0002\n"


def test_network_rules():
    rules = checks.tool_downloads()
    assert next(r for r in rules if r["domain"] == "github.com")["paths"] == ["/" + t["url"].split("/", 3)[3] for t in checks.TOOLS if "url" in t]
    sent = []

    class API:
        async def operation(self, path, payload):
            sent.append(payload["rules"])

    asyncio.run(SpriteRunner(API(), "apg-x", print).network([]))
    assert sent == [[{"action": "deny", "domain": "*"}]]


def test_sbom_report_and_chat(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DB", tmp_path / "checks.sqlite3")

    class Runner:
        async def run(self, argv, **_):
            return Result(0, json.dumps({"bomFormat": "CycloneDX", "metadata": {"component": {}}, "components": [
                {"type": "library", "purl": f"https://user:{SECRET}@host/x"}]}))

    text, count = asyncio.run(checks.sbom(Runner(), "owner/repo", "abc"))
    assert count == 1 and SECRET not in text and "owner/repo" in text
    baseline = {"checks": [summary("gitleaks", GITLEAKS), checks.skipped(TOOL["trivy"], "It did not run.")]}
    report = dict(id="r1", request={"repo": "owner/repo", "mode": "sprite"}, started="2026-12-26", policy_hash="x", status="scanned",
                  baseline=baseline, candidates=[], events=[])
    with TestClient(main.app) as client:
        main.save(report)
        assert client.get("/api/runs/r1/sbom.json").status_code == 404
        with sqlite3.connect(main.DB) as conn:
            conn.execute("INSERT INTO sboms VALUES ('r1', ?)", (text,))
        assert client.get("/api/runs/r1/sbom.json").json()["bomFormat"] == "CycloneDX"
        page = client.get("/api/runs/r1/report.md").text
        assert "Possible AWS access token" in page and "Not checked" in page and "do not change" in page
    found, note = chat.use_tool("find_issues", '{"run_id": "r1", "area": "Secrets"}', lambda: [report])
    assert note == "1 findings" and found["areas"][0]["findings"][0]["file"] == "app/a.py"
    assert "not_checked" in chat.use_tool("find_issues", '{"run_id": "r1"}', lambda: [report | {"baseline": {}}])[0]


@pytest.mark.parametrize("fields", [{}, {"checks": False}])
def test_demo_never_runs_extra_checks(fields):
    from backend.app.pipeline import Request
    assert Request(**fields).repo == "demo"
