import asyncio
import difflib
import hashlib
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import checks
from .discover import PATTERNS, discover
from .governance import Policy, fingerprint, permission_diff, probe
from .runners import EvidenceUnavailable, LocalRunner, Result, SpriteRunner, SpritesAPI, must
from .scanner import scan, upgrade

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "demo-app"
DEFAULT_POLICY = ROOT / "policies" / "repository-assistant.yml"
REPO = r"^[a-zA-Z0-9_-]{1,39}/[a-zA-Z0-9_.-]{1,100}$"
SHA = re.compile("[a-f0-9]{40}")
# Small Fly.io plans refuse more than a few running Sprites, and the control Sprite counts too.
WORKERS = asyncio.Semaphore(2)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["local", "sprite"] = "local"
    repo: str = Field(default="demo", max_length=150)
    pr: int | None = Field(default=None, ge=1, le=2147483647)
    advisory: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_.-]{1,100}$")
    package: str | None = Field(default=None, max_length=214)
    version: str | None = Field(default=None, max_length=64)
    commit: str | None = Field(default=None, pattern="^[a-f0-9]{40}$")
    entry: str | None = Field(default=None, pattern=r"^(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.[cm]?js$", max_length=100)
    scan_only: bool = False
    checks: bool = True
    policy: str = Field(default_factory=lambda: DEFAULT_POLICY.read_text(encoding="utf-8"), max_length=16384)

    @model_validator(mode="after")
    def scope(self):
        if self.repo != "demo":
            self.repo = self.repo.removeprefix("https://github.com/").removesuffix("/").removesuffix(".git")
            if not re.fullmatch(REPO, self.repo) or self.repo.split("/")[1] in (".", ".."):
                raise ValueError("Enter a GitHub owner/repository")
            if self.mode != "sprite":
                raise ValueError("GitHub repositories require a disposable Sprite")
        elif self.pr or self.commit or self.entry:
            raise ValueError("The demo uses its bundled snapshot and MCP entry point")
        if self.pr and (self.advisory or self.version or self.commit or self.package):
            raise ValueError("Choose a pull request or an advisory")
        return self


def decision(baseline: dict, candidate: dict) -> tuple[str, list[str]]:
    failures, missing = [], []
    for label, evidence in (("Baseline", baseline), ("Candidate", candidate)):
        for check in ("install", "build", "test"):
            status = evidence.get(check)
            if status == "fail":
                failures.append(f"{label} {check} failed")
            elif status != "pass":
                missing.append(f"{label} {check} evidence missing")
        governance = evidence.get("governance")
        if not governance:
            missing.append(f"{label} MCP authorization evidence missing")
        elif governance.get("passed") is not True:
            failures.extend(f"{label} {test['id']} failed" for test in governance.get("tests", []) if not test["passed"])
            failures.extend(f"{label} unexpected tool {name}" for name in governance.get("unexpected", []))
            if not governance.get("tests") and not governance.get("unexpected"):
                missing.append(f"{label} policy checks incomplete")
        elif not governance.get("tests"):
            missing.append(f"{label} policy checks incomplete")
    if candidate.get("permission_diff"):
        failures.append("MCP permissions, schemas or declared capabilities changed")
    if candidate.get("introduced"):
        failures.append("New vulnerability findings")
    if candidate.get("remaining"):
        failures.append("Unresolved vulnerability findings")
    if (not all(e.get("scan", {}).get("dependencies") for e in (baseline, candidate))
            or not candidate.get("changes") or not all(key in candidate for key in ("fixed", "remaining", "introduced"))):
        missing.append("Dependency comparison incomplete")
    if "permission_diff" not in candidate:
        missing.append("MCP comparison incomplete")
    if not candidate.get("diff") or not baseline.get("commit") or not baseline.get("checkpoint"):
        missing.append("Source or checkpoint evidence missing")
    if failures:
        return "REJECT", failures + missing
    if missing:
        return "REVIEW REQUIRED", missing
    return "APPROVE", ["All mandatory checks passed", "No remaining or introduced findings", "MCP authorization and tool inventory match the baseline"]


def compare(before: dict, after: dict):
    def keys(report):
        return {(f["id"], f["path"]): f for f in report["findings"]}

    old, new = keys(before), keys(after)
    old_versions = {p["path"]: p["version"] for p in before["dependencies"]}
    new_versions = {p["path"]: p["version"] for p in after["dependencies"]}
    return dict(fixed=[old[key] for key in old if key not in new],
                remaining=[new[key] for key in new if key in old],
                introduced=[new[key] for key in new if key not in old],
                changes=[dict(path=path, before=old_versions.get(path), after=new_versions.get(path))
                         for path in sorted(old_versions.keys() | new_versions.keys())
                         if old_versions.get(path) != new_versions.get(path)])


async def public_metadata(repo: str, pr: int | None = None) -> dict:
    """Look up a public repository, and one of its pull requests, without credentials."""
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "AgentPatchGate"}) as client:
        response = await client.get(f"https://api.github.com/repos/{repo}")
        pull = await client.get(f"https://api.github.com/repos/{repo}/pulls/{pr}") if pr and response.status_code == 200 else None
    if response.status_code in (301, 302, 307, 308):
        raise EvidenceUnavailable("This repository was renamed or moved. Enter its current owner/repository")
    if response.status_code == 404:
        raise EvidenceUnavailable("Repository not found, or it is private")
    if any(r.status_code in (403, 429) for r in (response, pull) if r is not None):
        raise EvidenceUnavailable("GitHub is limiting public lookups. Try again within an hour")
    response.raise_for_status()
    data = response.json()
    if data.get("private") is not False:
        raise EvidenceUnavailable("Only public repositories can be scanned")
    found = {"repo": data["full_name"], "branch": data["default_branch"], "via": "public API"}
    if pull is not None:
        if pull.status_code == 404:
            raise EvidenceUnavailable(f"Pull request {pr} was not found")
        pull.raise_for_status()
        found |= {key: pull.json()[key]["sha"] for key in ("base", "head")}
        if not all(SHA.fullmatch(found[key]) for key in ("base", "head")):
            raise EvidenceUnavailable("GitHub returned an unexpected revision")
    return found


async def here(argv: list[str], timeout: int) -> Result:
    """Run a controller command on this machine, when the app itself lives on the control Sprite."""
    process = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    return Result(process.returncode or 0, output.decode(errors="replace"))


async def github(api: SpritesAPI, repo: str, pr: int | None, public: bool = False) -> dict:
    hosted = bool(os.getenv("APG_PUBLIC"))
    control = "here" if hosted else os.getenv("SPRITES_CONNECTOR_SPRITE", "")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", control) or not re.fullmatch(REPO, repo):
        raise EvidenceUnavailable("Configure the GitHub connector control Sprite and repository")
    path = f"/repos/{repo}" + (f"/pulls/{pr}" if pr else "")
    script = """import json,subprocess,sys,urllib.error,urllib.request
info=json.loads(subprocess.check_output(['sprite-env','connectors','find','github']))
assert info['match']=='connected'
url=info['connector']['gateway_base_url'].rstrip('/')+sys.argv[1]
try:
    with urllib.request.urlopen(url,timeout=20) as response:
        data=json.load(response)
except urllib.error.HTTPError as error:
    data={'denied':error.code}
if 'denied' in data:
    print(json.dumps(data))
elif 'base' in data:
    print(json.dumps({'base':data['base']['sha'],'head':data['head']['sha'],'repo':data['base']['repo']['full_name']}))
else:
    print(json.dumps({'repo':data['full_name'],'branch':data['default_branch']}))
"""
    argv = ["python3", "-c", script, path]
    result = await (here(argv, 45) if hosted else api.execute(control, argv, timeout=45))
    metadata = json.loads(await must(result))
    if "denied" in metadata:
        if public and metadata["denied"] in (403, 404):
            metadata = await public_metadata(repo)
        else:
            raise EvidenceUnavailable(f"The GitHub connector refused {path} (HTTP {metadata['denied']}). "
                                      "Allow this path on the connector to test upgrades or pull requests")
    if metadata["repo"].lower() != repo.lower() or pr and not all(SHA.fullmatch(metadata[k]) for k in ("base", "head")):
        raise EvidenceUnavailable("GitHub connector returned an unexpected repository or revision")
    return metadata


async def explain(report: dict) -> str:
    url, model = os.getenv("APG_LLM_URL"), os.getenv("APG_LLM_MODEL")
    if not url or not model:
        return ""
    # Only controller-generated counts and decisions cross the model boundary.
    facts = [{key: candidate[key] for key in ("decision", "build", "test", "install")}
             | {"fixed": len(candidate["fixed"]), "remaining": len(candidate["remaining"]),
                "introduced": len(candidate["introduced"]), "permission_changes": len(candidate["permission_diff"]),
                "failed_policies": sum(not t["passed"] for t in candidate.get("governance", {}).get("tests", []))}
             for candidate in report["candidates"]]
    headers = {"Authorization": "Bearer " + os.environ["APG_LLM_KEY"]} if os.getenv("APG_LLM_KEY") else {}
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(url, headers=headers, json={
            "model": model, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": "Explain these release decisions in two or three plain sentences. Reply with one JSON object: {\"explanation\": \"...\"}. Use only these facts. Never change a decision."},
                         {"role": "user", "content": json.dumps({"candidates": facts})}]})
        response.raise_for_status()
        output = json.loads(response.json()["choices"][0]["message"]["content"])
        if isinstance(output, list) and len(output) == 1:
            output = output[0]  # Gemini sometimes wraps the object in a list.
        if not isinstance(output, dict) or set(output) != {"explanation"} or not isinstance(output["explanation"], str):
            raise ValueError("Unexpected model output")
        return output["explanation"][:1500]


class Investigation:
    def __init__(self, report: dict, policy: Policy, publish: Callable[[str, str], None], visitor_token: str = ""):
        self.report = report
        self.policy = policy
        self.publish = publish
        self.visitor_token = visitor_token
        self.request = Request.model_validate(report["request"])
        self.demo = self.request.repo == "demo"
        self.runner: LocalRunner | SpriteRunner
        self.entry = "server.mjs" if self.demo else self.request.entry
        self.files = ["package.json", "package-lock.json"] + (["capabilities.json"] if self.demo else [])
        self.stage = "Discovery"
        self.sbom = ""

    def log(self, message: str):
        self.publish(self.stage, message)

    def start(self, stage: str, message: str):
        self.stage = stage
        self.log(message)

    async def command(self, *args: str):
        self.log("$ " + " ".join(args))
        result = await self.runner.run(list(args))
        self.log(f"Exit {result.code}")
        return result

    async def source(self):
        if self.demo:
            digest = hashlib.sha256()
            for path in sorted(DEMO.iterdir()):
                if path.is_file() and path.suffix in (".json", ".mjs"):
                    data = path.read_bytes()
                    digest.update(path.name.encode() + b"\0" + data)
                    await self.runner.write(path.name, data)
            return "sha256:" + digest.hexdigest()
        repo = self.request.repo
        await must(await self.command("git", "init", "-q"))
        await must(await self.command("git", "remote", "add", "origin", f"https://github.com/{repo}.git"))
        ref = self.report["github"].get("base") or self.request.commit or "HEAD"
        if self.request.scan_only:
            # Download only dependency files, whatever the size of the repository.
            await must(await self.command("git", "fetch", "--depth=1", "--filter=blob:none", "origin", ref))
            await must(await self.runner.run(["git", "sparse-checkout", "set", "--no-cone", *PATTERNS], visible=False))
        else:
            await must(await self.command("git", "fetch", "--depth=1", "origin", ref))
        await must(await self.command("git", "checkout", "--detach", "FETCH_HEAD"))
        commit = (await must(await self.command("git", "rev-parse", "HEAD"))).strip()
        if not SHA.fullmatch(commit) or ref != "HEAD" and commit != ref:
            raise EvidenceUnavailable("Checkout did not match the requested revision")
        return commit

    async def snapshot(self):
        return {name: await self.runner.read(name) for name in self.files}

    async def verify(self, evidence: dict, manifest: dict):
        install = await self.command("npm", "ci", "--ignore-scripts", "--no-fund", "--no-audit")
        evidence["install"] = "fail" if install.code else "pass"
        if install.code:
            return
        for check in ("build", "test"):
            if check in manifest.get("scripts", {}):
                result = await self.command("npm", "run", check)
                evidence[check] = "fail" if result.code else "pass"
            else:
                self.log(f"Missing npm {check} script")
        if self.entry:
            self.log(f"Probing {self.entry} against policy {fingerprint(self.policy)[:12]}")
            try:
                # Build scripts run in the workspace. Verify the adapter before invoking it.
                expected = Path(__file__).with_name("probe.mjs").read_text(encoding="utf-8")
                if (await self.runner.read("../probe.mjs")).replace("\r\n", "\n") != expected:
                    raise EvidenceUnavailable("MCP adapter integrity check failed")
                evidence["governance"] = await probe(self.runner, self.policy, self.entry)
                for test in evidence["governance"]["tests"]:
                    self.log(f"{test['id']} • {test['observed']} • {len(test['effects'])} effects • {'PASS' if test['passed'] else 'FAIL'}")
            except (EvidenceUnavailable, ValueError, KeyError, TypeError, IndexError) as exc:
                self.log("MCP probe incomplete")
                evidence["probe_error"] = type(exc).__name__
        else:
            self.log("No MCP entry point supplied")

    async def patch(self, scenario: str, target: str, version: str):
        if self.request.pr:
            head = self.report["github"]["head"]
            await must(await self.command("git", "fetch", "--depth=1", "origin", f"refs/pull/{self.request.pr}/head"))
            await must(await self.command("git", "checkout", "--detach", head))
            return
        await must(await self.command("node", "../patch.mjs", target, version, scenario))
        await must(await self.command("npm", "install", "--package-lock-only", "--ignore-scripts", "--no-audit", "--no-fund"))

    async def run(self):
        api = None
        holding = False
        try:
            if self.request.mode == "sprite":
                hosted = bool(os.getenv("APG_PUBLIC"))
                token = self.visitor_token or ("" if self.report.get("private") else os.environ.get("SPRITES_TOKEN"))
                if not token:
                    raise EvidenceUnavailable("SPRITES_TOKEN is required for Sprite execution")
                api = SpritesAPI(token)
                repo = os.environ.get("SPRITES_DEMO_REPO", "") if self.demo else self.request.repo
                if self.visitor_token:
                    self.log("Reading GitHub metadata from GitHub's public API")
                    self.report["github"] = await public_metadata(repo, self.request.pr)
                else:
                    self.log("Reading GitHub metadata via the control Sprite connector")
                    self.report["github"] = await github(api, repo, self.request.pr, self.request.scan_only and not self.demo)
                if self.report["github"].get("via") and not self.visitor_token:
                    self.log("Connector access is limited to other repositories. Used GitHub's public API without credentials")
                if self.request.pr:
                    source = "GitHub" if self.visitor_token else "Connector"
                    self.log(f"{source} returned base {self.report['github']['base'][:7]} and head {self.report['github']['head'][:7]} for pull request {self.request.pr}")
                name = "apg-" + self.report["id"]
                self.report["worker"] = name
                if not hosted:  # The hosted app limits runs before they start.
                    if WORKERS.locked():
                        self.log("Waiting for another Sprite run to finish")
                    await WORKERS.acquire()
                    holding = True
                self.log(f"Provisioning {name}")
                self.runner = SpriteRunner(api, name, self.log)
                # Limited tokens count every attempt, so the hosted app does not keep retrying.
                await self.runner.provision(self.request.repo, 0 if hosted else 12)
            else:
                self.runner = LocalRunner(self.log)
            await self.workflow()
        finally:
            try:
                if hasattr(self, "runner"):
                    await self.runner.close()
                    self.log("Temporary workspace removed")
            finally:
                if holding:
                    WORKERS.release()
                if api:
                    await api.client.aclose()

    async def extra_checks(self, problems: dict[str, str]) -> list[dict]:
        """Report secrets, unsafe settings and code issues. A problem here never loses the dependency results."""
        reason = await checks.full_source(self.runner, self.log)
        if not reason:
            try:
                await self.runner.network([])
            except checks.FAILURES:
                reason = "The network could not be closed first."
        if reason:
            self.log("Other checks did not run. " + reason)
            results = [checks.skipped(tool, reason) for tool in checks.TOOLS]
        else:
            self.log("Network closed for the other checks")
            results = await checks.run_checks(self.runner, problems, self.log)
            if not problems["trivy"]:
                try:
                    self.sbom, count = await checks.sbom(self.runner, self.request.repo, self.report["baseline"]["commit"])
                    self.report["baseline"]["sbom"] = count
                except checks.FAILURES:
                    self.log("No SBOM is available for this scan")
        self.log("Checks finished")
        return results

    async def workflow(self):
        baseline = self.report["baseline"]
        extra = self.request.checks and self.request.scan_only and not self.demo
        if extra:
            problems = await checks.install(self.runner, self.log)
            await self.runner.network(self.runner.repository_rules(self.request.repo))
        baseline["commit"] = await self.source()
        self.log(f"Source {baseline['commit']}")
        if self.request.scan_only and not self.demo:
            baseline["scan"] = await discover(self.runner, self.log)
            if extra:
                baseline["checks"] = await self.extra_checks(problems)
            return
        try:
            original = await self.snapshot()
        except (EvidenceUnavailable, FileNotFoundError) as exc:
            raise EvidenceUnavailable("Could not read " + " and ".join(self.files) + " from the repository root") from exc
        manifest = json.loads(original["package.json"])
        baseline["scan"] = await scan(manifest, json.loads(original["package-lock.json"]), self.log)
        if self.request.scan_only:
            return
        target, version = "", ""
        if not self.request.pr:
            matches = [f for f in baseline["scan"]["findings"]
                       if (not self.request.advisory or self.request.advisory in [f["id"], *f["aliases"]])
                       and (not self.request.package or self.request.package == f["name"])]
            if not matches or not matches[0]["direct"] or not matches[0]["fixes"]:
                raise EvidenceUnavailable("Select a direct dependency advisory with a published fix")
            selected = matches[0]
            target = selected["name"]
            version = await upgrade(target, self.request.version)
            self.report["selected"] = selected
            self.log(f"Registry confirmed {target}@{version}")
        for script in ("probe.mjs", "patch.mjs"):
            await self.runner.write("../" + script, Path(__file__).with_name(script).read_bytes())
        self.start("Baseline", "Saving clean workspace before executing repository scripts")
        baseline["checkpoint"] = await self.runner.checkpoint()
        self.log(f"Checkpoint {baseline['checkpoint']}")
        await self.verify(baseline, manifest)
        scenarios = ["simulate", "corrected"] if self.demo else ["pull request" if self.request.pr else "upgrade"]
        for scenario in scenarios:
            self.start("Remediation", f"Restoring baseline • {scenario}")
            await self.runner.restore()
            if await self.snapshot() != original:
                raise EvidenceUnavailable("Restored files differ from the baseline")
            candidate = {"scenario": scenario, "target": target, "version": version}
            self.report["candidates"].append(candidate)
            await self.patch(scenario, target, version)
            patched = await self.snapshot()
            candidate["diff"] = "".join(line for name in self.files for line in difflib.unified_diff(
                original[name].splitlines(True), patched[name].splitlines(True), "a/" + name, "b/" + name))
            if self.request.pr:
                candidate["diff"] = await must(await self.runner.run(["git", "diff", "--no-ext-diff", "--no-textconv",
                    baseline["commit"], self.report["github"]["head"]], visible=False))
            self.start("Verification", "Rescanning the candidate lockfile")
            updated = json.loads(patched["package.json"])
            candidate["scan"] = await scan(updated, json.loads(patched["package-lock.json"]), self.log)
            candidate.update(compare(baseline["scan"], candidate["scan"]))
            if target and not any(p["name"] == target and p["direct"] and p["version"] == version
                                  for p in candidate["scan"]["dependencies"]):
                raise EvidenceUnavailable("Lockfile does not contain the verified version")
            await self.verify(candidate, updated)
            if await self.snapshot() != patched:
                raise EvidenceUnavailable("Dependency files changed during verification")
            self.start("Evaluation", "Comparing authorization, side effects and tool schemas")
            candidate["permission_diff"] = permission_diff(baseline.get("governance"), candidate.get("governance"))
            candidate["decision"], candidate["reasons"] = decision(baseline, candidate)
            self.log(f"{scenario} • {candidate['decision']}")
        try:
            self.report["analysis"] = await explain(self.report)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            self.log("Optional model explanation unavailable")
