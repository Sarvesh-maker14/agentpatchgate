"""Read-only dependency discovery for any public repository. No repository code runs."""
import asyncio
import json
import re
import tempfile
from pathlib import Path, PurePosixPath

from .runners import EvidenceUnavailable, Log, must
from .scanner import find_scanner, inventory

# Lockfiles and pinned manifests OSV-Scanner reads, with the manifests each one covers.
LOCKFILES = {
    "package-lock.json": "npm", "npm-shrinkwrap.json": "npm", "yarn.lock": "npm", "pnpm-lock.yaml": "npm", "bun.lock": "npm",
    "go.mod": "Go", "Cargo.lock": "Rust", "mix.lock": "Elixir", "Gemfile.lock": "Ruby", "gems.locked": "Ruby",
    "composer.lock": "PHP", "poetry.lock": "Python", "Pipfile.lock": "Python", "pdm.lock": "Python", "uv.lock": "Python",
    "pylock.toml": "Python", "requirements.txt": "Python", "pom.xml": "Java", "gradle.lockfile": "Java",
    "buildscript-gradle.lockfile": "Java", "pubspec.lock": "Dart", "packages.lock.json": ".NET", "packages.config": ".NET",
    "conan.lock": "C/C++", "renv.lock": "R", "stack.yaml.lock": "Haskell", "cabal.project.freeze": "Haskell",
}
MANIFESTS = {
    "package.json": "npm", "Cargo.toml": "Rust", "mix.exs": "Elixir", "Gemfile": "Ruby", "composer.json": "PHP",
    "pyproject.toml": "Python", "setup.py": "Python", "Pipfile": "Python", "build.gradle": "Java", "build.gradle.kts": "Java",
    "pubspec.yaml": "Dart", "conanfile.txt": "C/C++", "conanfile.py": "C/C++", "Package.swift": "Swift", "deno.lock": "Deno",
}
PATTERNS = [*LOCKFILES, "*requirements*.txt", "/package.json"]
MAX_FILES, MAX_BYTES, BATCH = 1000, 5_000_000, 40

LIST = """import fnmatch,json,os,subprocess,sys
names=set(json.loads(sys.argv[1]))
out=[]
for row in subprocess.check_output(['git','ls-tree','-r','-z','HEAD']).decode('utf-8','replace').split(chr(0)):
    if not row: continue
    meta,path=row.split(chr(9),1)
    name=path.rsplit('/',1)[-1]
    if meta.startswith('100') and (name in names or fnmatch.fnmatchcase(name,'*requirements*.txt') or name.endswith(('.csproj','.fsproj'))):
        out.append([path,os.path.getsize(path) if os.path.isfile(path) else -1])
print(json.dumps(out))"""
READ = """import json,sys
print(json.dumps([open(p,encoding='utf-8',errors='replace').read() for p in json.loads(sys.argv[1])]))"""


def kind(path: str) -> str:
    name = PurePosixPath(path).name
    return "requirements.txt" if re.fullmatch(r".*requirements.*\.txt", name) else name


def safe_requirements(text: str) -> str:
    """Drop include options so a repository cannot make the scanner open controller files."""
    joined = re.sub(r"\\\r?\n", "", text)
    return "\n".join(line for line in joined.splitlines() if not line.lstrip().startswith("-"))


def uncovered(paths: list[str], scanned: list[str]) -> list[str]:
    """Manifests with no scanned lockfile of the same language in their folder or a parent folder."""
    covered = {(LOCKFILES[kind(path)], PurePosixPath(path).parent) for path in scanned}
    result = []
    for path in paths:
        language = ".NET" if path.endswith(("proj",)) else MANIFESTS.get(PurePosixPath(path).name)
        if language and not any((language, parent) in covered for parent in PurePosixPath(path).parents):
            result.append(path)
    return result


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def group_finding(package: dict, group: dict, advisories: dict) -> dict:
    """One finding per vulnerability, although several databases can describe the same one."""
    members = [advisories[i] for i in group["ids"]]
    chosen = next((a for a in members if a["id"].startswith("GHSA-")), members[0])
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", chosen["id"]):
        raise EvidenceUnavailable("Invalid advisory identifier")
    aliases = {i for a in members for i in [a["id"], *a.get("aliases", [])]} - {chosen["id"]}
    fixes = {event["fixed"] for a in members for entry in a.get("affected", [])
             if normal(entry.get("package", {}).get("name", "")) == normal(package["name"])
             for interval in entry.get("ranges", []) if interval.get("type") != "GIT"
             for event in interval["events"] if "fixed" in event}
    severity = next((s for a in members if (s := (a.get("database_specific") or {}).get("severity")) and isinstance(s, str)), None)
    if not severity:
        try:
            score = float(group.get("max_severity") or 0)
        except ValueError:
            score = 0
        severity = next((n for limit, n in ((9, "CRITICAL"), (7, "HIGH"), (4, "MODERATE"), (0.1, "LOW")) if score >= limit), "UNKNOWN")
    summary = next((a["summary"] for a in [chosen, *members] if a.get("summary")), "")
    return dict(id=chosen["id"], aliases=sorted(aliases), name=package["name"], version=package["version"], path=package["path"],
                direct=package["direct"], file=package["file"], summary=summary, fixes=sorted(fixes), severity=severity,
                url=f"https://osv.dev/vulnerability/{chosen['id']}")


async def run_scanner(files: dict[str, str]) -> tuple[dict[int, list[dict]], set[int]]:
    """Scan copies in numbered folders, so repository paths never become controller paths."""
    scanner = find_scanner()
    if not scanner:
        raise EvidenceUnavailable("Install OSV-Scanner v2 to scan GitHub repositories")
    with tempfile.TemporaryDirectory(prefix="apg-scan-") as temp:
        for index, (path, text) in enumerate(files.items()):
            name = kind(path)
            folder = Path(temp, str(index))
            folder.mkdir()
            (folder / name).write_text(safe_requirements(text) if name == "requirements.txt" else text, encoding="utf-8")
        # Resolution and call analysis stay off. Manifests could otherwise direct requests or builds.
        proc = await asyncio.create_subprocess_exec(
            scanner, "scan", "source", "-r", "--no-ignore", "--format=json", "--all-packages", "--no-resolve",
            "--no-call-analysis=all", "--allow-no-lockfiles", ".", cwd=temp,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            output, errors = await asyncio.wait_for(proc.communicate(), 300)
        except TimeoutError as exc:
            raise EvidenceUnavailable("OSV-Scanner exceeded its time limit") from exc
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
    read = {int(i) for i in re.findall(r"[\\/](\d+)[\\/][^\\/\r\n]+ file and found \d+ package", errors.decode(errors="replace"))}
    try:
        data = json.loads(output)
    except ValueError as exc:
        raise EvidenceUnavailable("OSV-Scanner could not finish the scan") from exc
    # 127 also covers an unreadable file, which is reported per file. Anything unread must not look clean.
    if proc.returncode not in (0, 1, 127) or proc.returncode == 127 and len(read) == len(files):
        raise EvidenceUnavailable("OSV-Scanner could not finish the scan")
    rows: dict[int, list[dict]] = {}
    for source in data.get("results") or []:
        rows.setdefault(int(PurePosixPath(source["source"]["path"].replace("\\", "/")).parent.name), []).extend(source["packages"])
    return rows, read


async def discover(runner, log: Log) -> dict:
    names = json.dumps([*LOCKFILES, *MANIFESTS])
    listed = json.loads(await must(await runner.run(["python3", "-c", LIST, names], visible=False)))
    sizes = dict(listed)
    candidates = [p for p in sizes if kind(p) in LOCKFILES]
    usable = [p for p in candidates if 0 <= sizes[p] <= MAX_BYTES][:MAX_FILES]
    skipped = [dict(path=p, reason="Too large or over the file limit") for p in candidates if p not in set(usable)]
    log(f"Found {len(candidates)} dependency files")

    wanted = usable + (["package.json"] if "package-lock.json" in usable and 0 <= sizes.get("package.json", -1) <= MAX_BYTES else [])
    batches, total = [[]], 0
    for path in wanted:
        if batches[-1] and (len(batches[-1]) >= BATCH or total + sizes[path] > MAX_BYTES):
            batches.append([])
            total = 0
        batches[-1].append(path)
        total += sizes[path]
    texts: dict[str, str] = {}
    for batch in filter(None, batches):
        contents = json.loads(await must(await runner.run(["python3", "-c", READ, json.dumps(batch)], visible=False)))
        texts.update(zip(batch, contents, strict=True))

    dependencies, findings, files = [], [], []
    if usable:
        log(f"OSV-Scanner • {len(usable)} dependency files")
        rows, read = await run_scanner({p: texts[p] for p in usable})
        for index, path in enumerate(usable):
            if index not in read:
                skipped.append(dict(path=path, reason="OSV-Scanner could not read this file"))
                continue
            scanned = {}
            for row in rows.get(index, []):
                scanned[row["package"]["name"], row["package"].get("version", "")] = row
            packages = [dict(name=n, version=v, path=f"{path}#{n}@{v}", direct=None, requires=[]) for n, v in scanned]
            if path == "package-lock.json" and "package.json" in texts:
                # Standard root npm projects keep the exact inventory needed to verify an upgrade.
                try:
                    exact = inventory(json.loads(texts["package.json"]), json.loads(texts[path]))
                    if {(p["name"], p["version"]) for p in exact} == set(scanned):
                        packages = exact
                except (EvidenceUnavailable, ValueError, TypeError, AttributeError):
                    pass
            before = len(findings)
            for package in packages:
                package["file"] = path
                row = scanned[package["name"], package["version"]]
                advisories = {a["id"]: a for a in row.get("vulnerabilities", [])}
                findings += [group_finding(package, g, advisories) for g in row.get("groups", []) if advisories]
            dependencies += packages
            files.append(dict(path=path, language=LOCKFILES[kind(path)], packages=len(packages), findings=len(findings) - before,
                              unversioned=sum(not re.search(r"\d", p["version"]) for p in packages)))
    skipped += [dict(path=p, reason="No supported lockfile, so exact versions are unknown")
                for p in uncovered(list(sizes), [f["path"] for f in files])]
    order = ["CRITICAL", "HIGH", "MODERATE", "MEDIUM", "LOW"]
    findings.sort(key=lambda f: order.index(f["severity"]) if f["severity"] in order else len(order))
    log(f"{len(dependencies)} packages in {len(files)} files • {len(findings)} advisory matches • {len(skipped)} files not checked")
    if unversioned := sum(f["unversioned"] for f in files):
        log(f"{unversioned} packages have no exact version and could not be checked")
    if not files:
        log("Nothing was checked. No readable dependency files were found.")
    return dict(engine="OSV-Scanner", dependencies=dependencies, findings=findings, files=files, skipped=skipped)
