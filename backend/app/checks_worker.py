"""Runs inside the temporary Sprite. Installs pinned tools, runs one, and prints a short summary.

Raw tool output can quote source lines, so it never leaves the Sprite. Standard library only.
"""
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

LIMIT = 200
ORDER = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "LOW": 3}
IGNORE_COMMENT = b"trivy:ignore"


def download(tool: dict, tools: Path):
    with urllib.request.urlopen(tool["url"], timeout=90) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != tool["sha256"]:
        raise ValueError("the download did not match its expected hash")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        member = archive.extractfile(tool["binary"])
        path = tools / tool["binary"]
        path.write_bytes(member.read())
        path.chmod(0o755)


def install(specs: list[dict], tools: Path) -> dict:
    """Return the problem for each tool, or an empty string when it is ready."""
    tools.mkdir(exist_ok=True)
    # Our own settings, so a repository cannot supply its own.
    (tools / "gitleaks.toml").write_text("[extend]\nuseDefault = true\n[allowlist]\npaths = ['''/\\.git/''']\n")
    (tools / "bandit.yaml").write_text("skips: [B101]\n")
    (tools / "bandit.ini").write_text("[bandit]\n")
    (tools / "empty").write_text("")
    result = {}
    for spec in specs:
        try:
            if "url" in spec:
                download(spec, tools)
            else:
                subprocess.run([sys.executable, "-m", "venv", str(tools / "python")], check=True, capture_output=True, timeout=60)
                subprocess.run([str(tools / "python/bin/pip"), "install", "--quiet", "--disable-pip-version-check", "--require-hashes",
                                "--only-binary", ":all:", "-r", spec["requirements"]], check=True, capture_output=True, timeout=90)
            result[spec["tool"]] = ""
        except ValueError as exc:
            result[spec["tool"]] = str(exc)
        except Exception as exc:
            result[spec["tool"]] = f"it could not be installed ({type(exc).__name__})"
    return result


def level(value: str) -> str:
    value = str(value).upper()
    return "MODERATE" if value == "MEDIUM" else value if value in ORDER else "LOW"


def relative(path: str, root: str) -> str:
    return path.removeprefix(root).lstrip("/")


def readable(rule: str) -> str:
    words = {"aws": "AWS", "api": "API", "github": "GitHub", "gitlab": "GitLab", "gcp": "Google Cloud", "jwt": "JWT", "pat": "access token",
             "url": "URL", "openai": "OpenAI", "npm": "npm"}
    return "Possible " + " ".join(words.get(w, w) for w in rule.split("-"))


def parse_gitleaks(data: list, root: str) -> dict:
    # Only the rule and position are read. Values are redacted by Gitleaks and dropped here as well.
    return dict(files=None, findings=[dict(
        id=f["RuleID"], title=readable(f["RuleID"]), severity="HIGH", file=relative(f["File"], root), line=f["StartLine"],
        fix="Check whether this is a real credential. If it is, revoke it, because removing it leaves it in the Git history.", url="") for f in data])


def parse_trivy(data: dict, root: str) -> dict:
    results = data.get("Results") or []
    return dict(files=len({r["Target"] for r in results}), findings=[dict(
        id=m["ID"], title=m["Title"], severity=level(m["Severity"]), file=r["Target"], line=(m.get("CauseMetadata") or {}).get("StartLine"),
        fix=m.get("Resolution") or "", url=m.get("PrimaryURL") or "")
        for r in results for m in r.get("Misconfigurations") or [] if m.get("Status", "FAIL") == "FAIL"])


def parse_bandit(data: dict, root: str) -> dict:
    def title(f: dict) -> str:
        if f["test_id"] in ("B105", "B106", "B107"):
            return "Possible hardcoded password"
        # Bandit's message can quote source text. Only its import and call lists use fixed wording.
        return f["issue_text"].split(". ")[0] if f["test_id"][:2] in ("B3", "B4") else f["test_name"].replace("_", " ").capitalize()

    return dict(files=len([k for k in data["metrics"] if k != "_totals"]), unread=len(data["errors"]), findings=[dict(
        id=f["test_id"], title=title(f), severity=level(f["issue_severity"]),
        file=relative(f["filename"], root), line=f["line_number"], fix="", url=f.get("more_info") or "") for f in data["results"]])


def summarize(parsed: dict) -> dict:
    findings = sorted(parsed["findings"], key=lambda f: (ORDER[f["severity"]], f["file"], f["line"] or 0))
    counts = {name: sum(f["severity"] == name for f in findings) for name in ORDER}
    return parsed | {"total": len(findings), "severities": {k: v for k, v in counts.items() if v}, "findings": findings[:LIMIT]}


def drop_ignore_comments(root: Path):
    """Trivy has no switch for these. The length stays the same, so line numbers do too."""
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink() and ".git" not in path.relative_to(root).parts and path.stat().st_size < 5_000_000:
            data = path.read_bytes()
            if IGNORE_COMMENT in data:
                path.write_bytes(data.replace(IGNORE_COMMENT, b"trivy-ignore"))


def run(tool: str, root: Path, tools: Path) -> dict:
    output = tools / f"{tool}.json"

    def call(*args: str, codes=(0,)):
        code = subprocess.run([str(tools / args[0]), *map(str, args[1:])], cwd=tools, capture_output=True, timeout=120).returncode
        if code not in codes:
            raise RuntimeError(f"it stopped with code {code}")

    trivy = ("--config", tools / "empty", "--quiet", "--disable-telemetry", "--skip-version-check")
    if tool == "gitleaks":
        call("gitleaks", "dir", root, "--config", tools / "gitleaks.toml", "--gitleaks-ignore-path", tools / "empty", "--ignore-gitleaks-allow",
             "--redact=100", "--no-banner", "--exit-code", "0", "--report-format", "json", "--report-path", output)
        parse = parse_gitleaks
    elif tool == "trivy":
        drop_ignore_comments(root)
        call("trivy", "config", *trivy, "--skip-check-update", "--ignorefile", tools / "empty", "--format", "json", "--output", output, root)
        call("trivy", "fs", *trivy, "--offline-scan", "--skip-db-update", "--format", "cyclonedx", "--output", tools / "sbom.json", root)
        parse = parse_trivy
    else:
        call("python/bin/bandit", "--recursive", root, "--ignore-nosec", "--configfile", tools / "bandit.yaml", "--ini", tools / "bandit.ini",
             "--quiet", "--format", "json", "--output", output, codes=(0, 1))
        parse = parse_bandit
    return summarize(parse(json.loads(output.read_text(encoding="utf-8")), str(root)))


if __name__ == "__main__":
    action, argument, folder = sys.argv[1:4]
    if action == "install":
        print(json.dumps(install(json.loads(argument), Path(folder))))
    else:
        try:
            print(json.dumps(run(argument, Path(sys.argv[4]), Path(folder))))
        except subprocess.TimeoutExpired:
            print(json.dumps({"error": "it reached its time limit"}))
        except RuntimeError as problem:
            print(json.dumps({"error": str(problem)}))
        except Exception as problem:
            print(json.dumps({"error": f"its result could not be read ({type(problem).__name__})"}))
