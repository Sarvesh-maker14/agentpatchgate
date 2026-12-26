import asyncio
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx

from .runners import EvidenceUnavailable, Log

PACKAGE = re.compile(r"(?:@[a-zA-Z0-9_.-]+/)?[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,213}")
VERSION = re.compile(r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?")


def inventory(manifest: dict, lock: dict) -> list[dict]:
    if lock.get("lockfileVersion") not in (2, 3) or not isinstance(lock.get("packages"), dict):
        raise EvidenceUnavailable("Expected an npm v2 or v3 package-lock.json")
    direct = {name for group in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
              for name in manifest.get(group, {})}
    packages = []
    for path, item in lock["packages"].items():
        if not path:
            continue
        name = path.split("node_modules/")[-1]
        version = item.get("version", "")
        source = urlsplit(item.get("resolved", ""))
        if (not path.startswith("node_modules/") or not PACKAGE.fullmatch(name) or
                not VERSION.fullmatch(version) or item.get("name", name) != name or
                source.scheme != "https" or source.netloc != "registry.npmjs.org" or
                not item.get("integrity")):
            raise EvidenceUnavailable("Only standard npm registry packages with integrity metadata are supported")
        packages.append(dict(name=name, version=version, path=path,
                             direct=name in direct and path == f"node_modules/{name}",
                             requires=list(item.get("dependencies", {}))))
    if not packages or not direct.issubset({p["name"] for p in packages if p["direct"]}):
        raise EvidenceUnavailable("Dependency inventory is incomplete")
    return packages


def find_scanner() -> str | None:
    return shutil.which("osv-scanner", path=str(Path(sys.executable).parent)) or shutil.which("osv-scanner")


def finding(package: dict, advisory: dict) -> dict:
    identifier = advisory["id"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", identifier):
        raise EvidenceUnavailable("Invalid advisory identifier")
    fixes = sorted({event["fixed"] for entry in advisory["affected"]
                    if entry["package"]["name"] == package["name"]
                    for interval in entry.get("ranges", []) for event in interval["events"]
                    if "fixed" in event and VERSION.fullmatch(event["fixed"])})
    return dict(id=identifier, aliases=advisory.get("aliases", []), name=package["name"],
                version=package["version"], path=package["path"], direct=package["direct"],
                summary=advisory.get("summary", ""), fixes=fixes,
                severity=advisory.get("database_specific", {}).get("severity", "UNKNOWN"),
                url=f"https://osv.dev/vulnerability/{identifier}")


async def query_osv(packages: list[dict]) -> list[dict]:
    findings = []
    async with httpx.AsyncClient(timeout=40) as client:
        for offset in range(0, len(packages), 100):
            batch = packages[offset:offset + 100]
            queries = [{"package": {"ecosystem": "npm", "name": p["name"]}, "version": p["version"]} for p in batch]
            response = await client.post("https://api.osv.dev/v1/querybatch", json={"queries": queries})
            response.raise_for_status()
            results = response.json()["results"]
            if len(results) != len(batch) or any(not isinstance(r, dict) or r.get("next_page_token") for r in results):
                raise EvidenceUnavailable("Incomplete OSV batch response")
            for package, result in zip(batch, results):
                for row in result.get("vulns", []):
                    detail = await client.get("https://api.osv.dev/v1/vulns/" + quote(row["id"], safe=""))
                    detail.raise_for_status()
                    findings.append(finding(package, detail.json()))
    return findings


async def scan(manifest: dict, lock: dict, log: Log) -> dict:
    packages = inventory(manifest, lock)
    scanner = find_scanner()
    if scanner:
        log(f"OSV-Scanner • {len(packages)} npm packages")
        with tempfile.TemporaryDirectory() as temp:
            Path(temp, "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
            proc = await asyncio.create_subprocess_exec(scanner, "scan", "source", "--format=json",
                                                        "--all-packages", "-L", "package-lock.json", cwd=temp,
                                                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                output, _ = await asyncio.wait_for(proc.communicate(), 120)
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
            if proc.returncode not in (0, 1):
                raise EvidenceUnavailable("OSV-Scanner could not finish the scan")
            data = json.loads(output)
            rows = [row for source in data["results"] for row in source["packages"]]
            scanned = {(r["package"]["name"], r["package"]["version"]): r for r in rows}
            findings = [finding(package, advisory) for package in packages
                        for advisory in scanned[package["name"], package["version"]].get("vulnerabilities", [])]
            if bool(proc.returncode) != bool(findings):
                raise EvidenceUnavailable("OSV-Scanner results disagree with its exit status")
        engine = "OSV-Scanner"
    else:
        log(f"OSV API • {len(packages)} npm packages")
        findings = await query_osv(packages)
        engine = "OSV API"
    log(f"{len(findings)} advisory matches")
    return dict(engine=engine, dependencies=packages, findings=findings)


async def upgrade(name: str, version: str | None) -> str:
    if not PACKAGE.fullmatch(name) or version and not VERSION.fullmatch(version):
        raise EvidenceUnavailable("Invalid npm package or version")
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.get(f"https://registry.npmjs.org/{quote(name, safe='@')}/{version or 'latest'}")
        response.raise_for_status()
        data = response.json()
        if data["name"] != name or not VERSION.fullmatch(data["version"]) or version and version != data["version"]:
            raise EvidenceUnavailable("Registry did not confirm the requested version")
        return data["version"]
