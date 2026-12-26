"""Secret, settings and code checks for repository scans. Results are for reading only. They never change a decision."""
import json
import re
from pathlib import Path

import httpx
from pydantic import BaseModel, Field, ValidationError

from .runners import EvidenceUnavailable, Log, must

HOME = "/home/sprite"
TOOLS_DIR = f"{HOME}/tools"
WORKER = "checks_worker.py"
REQUIREMENTS = "bandit-requirements.txt"
MAX_SOURCE_FILES = 20_000
SBOM_LIMIT = 7_000_000

# Exact versions with hashes from each project's release. Update a version and its hash together.
TOOLS = [
    dict(tool="gitleaks", name="Gitleaks", version="8.30.1", area="Secrets", binary="gitleaks",
         url="https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz",
         sha256="551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb"),
    dict(tool="trivy", name="Trivy", version="0.77.0", area="Settings", binary="trivy",
         url="https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz",
         sha256="c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6"),
    dict(tool="bandit", name="Bandit", version="1.9.4", area="Python code", requirements=f"{HOME}/{REQUIREMENTS}"),
]
NOT_APPLICABLE = {"trivy": "No Docker, Terraform or Kubernetes files were found.", "bandit": "No Python files were found."}
FAILURES = (EvidenceUnavailable, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError)
BINARY = ["png", "jpg", "jpeg", "gif", "webp", "ico", "bmp", "tif", "tiff", "psd", "mp3", "mp4", "mov", "avi", "webm", "wav", "ogg",
          "zip", "gz", "tgz", "bz2", "xz", "zst", "7z", "rar", "jar", "war", "whl", "exe", "dll", "so", "dylib", "bin", "iso",
          "woff", "woff2", "ttf", "otf", "eot", "parquet", "onnx", "safetensors"]


class Finding(BaseModel):
    id: str = Field(max_length=100)
    title: str
    severity: str = Field(pattern="^(CRITICAL|HIGH|MODERATE|LOW)$")
    file: str
    line: int | None
    fix: str
    url: str


class Summary(BaseModel):
    total: int = Field(ge=0)
    files: int | None
    unread: int = 0
    severities: dict[str, int]
    findings: list[Finding] = Field(max_length=200)


def skipped(tool: dict, reason: str) -> dict:
    return {k: tool[k] for k in ("tool", "name", "version", "area")} | dict(status="not_checked", note=reason, total=None, severities={}, findings=[])


def tool_downloads() -> list[dict]:
    """Network rules that allow only these exact downloads."""
    read = ["GET", "HEAD"]
    return [{"action": "allow", "domain": "github.com", "methods": read, "paths": [t["url"].removeprefix("https://github.com") for t in TOOLS if "url" in t]},
            *({"action": "allow", "domain": d, "methods": read} for d in ("release-assets.githubusercontent.com", "pypi.org", "files.pythonhosted.org"))]


async def install(runner, log: Log) -> dict[str, str]:
    """Install the tools before any repository file arrives. Returns the problem for each tool that is not ready."""
    log("Installing " + ", ".join(f"{t['name']} {t['version']}" for t in TOOLS) + " from verified downloads")
    try:
        await runner.network(tool_downloads())
        for name in (WORKER, REQUIREMENTS):
            await runner.write("../" + name, Path(__file__).with_name(name).read_bytes())
        output = await must(await runner.run(["python3", "-I", f"{HOME}/{WORKER}", "install", json.dumps(TOOLS), TOOLS_DIR], visible=False))
        problems = json.loads(output)
        problems = {t["tool"]: str(problems[t["tool"]])[:200] for t in TOOLS}
    except FAILURES:
        problems = {t["tool"]: "it could not be installed" for t in TOOLS}
    for tool in TOOLS:
        if problems[tool["tool"]]:
            log(f"{tool['name']} is not available because {problems[tool['tool']]}")
    return problems


async def full_source(runner, log: Log) -> str:
    """Dependency scans fetch only a few files. Fetch the rest, or explain why not."""
    try:
        count = len((await must(await runner.run(["git", "ls-tree", "-r", "--name-only", "HEAD"], visible=False))).splitlines())
        if count > MAX_SOURCE_FILES:
            return f"The repository has {count:,} files. These checks stop at {MAX_SOURCE_FILES:,}."
        log(f"Downloading {count} source files for the other checks")
        # Later patterns win, so dependency files stay and large binary files are left out.
        patterns = ["/*", *(f"!*.{end}" for end in BINARY)]
        await must(await runner.run(["env", "GIT_LFS_SKIP_SMUDGE=1", "git", "sparse-checkout", "set", "--no-cone", *patterns], visible=False, timeout=120))
    except FAILURES:
        return "The source could not be downloaded in time."
    return ""


def result(tool: dict, output: str) -> dict:
    data = json.loads(output)
    if "error" in data:
        return skipped(tool, f"{tool['name']} did not finish because {str(data['error'])[:200]}.")
    summary = Summary.model_validate(data)
    if summary.files == 0 and not summary.unread:
        return skipped(tool, NOT_APPLICABLE[tool["tool"]]) | {"status": "not_applicable"}
    notes = []
    if summary.unread:
        notes.append(f"{summary.unread} file(s) could not be read.")
    if summary.total > len(summary.findings):
        notes.append(f"Showing the {len(summary.findings)} most severe of {summary.total}.")
    findings = [f.model_dump() | dict(title=f.title[:200], file=f.file[:300], fix=f.fix[:400],
                                      url=f.url if re.fullmatch(r"https://[\w./#?=&%-]{1,300}", f.url) else "") for f in summary.findings]
    return skipped(tool, " ".join(notes)) | dict(status="done", total=summary.total, severities=summary.severities, findings=findings)


async def run_checks(runner, problems: dict[str, str], log: Log) -> list[dict]:
    results = []
    for tool in TOOLS:
        if problems[tool["tool"]]:
            results.append(skipped(tool, f"{tool['name']} did not run because {problems[tool['tool']]}."))
            continue
        try:
            output = await must(await runner.run(["python3", "-I", f"{HOME}/{WORKER}", "run", tool["tool"], TOOLS_DIR, runner.work],
                                                 visible=False, timeout=280))
            results.append(result(tool, output))
        except (*FAILURES, ValidationError):
            results.append(skipped(tool, f"{tool['name']} did not return a usable result."))
        last = results[-1]
        log(f"{last['name']} • " + (f"{last['total']} findings" if last["status"] == "done" else last["note"]))
    return results


async def sbom(runner, repo: str, commit: str) -> tuple[str, int]:
    """The package list Trivy wrote, without credentials that a dependency address might contain."""
    text = await must(await runner.run(["cat", f"{TOOLS_DIR}/sbom.json"], visible=False))
    if len(text) > SBOM_LIMIT:
        raise EvidenceUnavailable("The SBOM is too large")
    data = json.loads(re.sub(r"://[^/\s\"@]+@", "://", text))
    if data.get("bomFormat") != "CycloneDX":
        raise ValueError("Unexpected SBOM")
    data["metadata"]["component"].update(name=repo, version=commit)
    return json.dumps(data), sum(c.get("type") == "library" for c in data.get("components") or [])
