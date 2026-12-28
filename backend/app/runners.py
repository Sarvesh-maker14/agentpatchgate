import asyncio
import base64
import json
import os
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

Log = Callable[[str], None]
OUTPUT_LIMIT = 8 * 1024 * 1024


class EvidenceUnavailable(Exception):
    pass


class WorkerRefused(EvidenceUnavailable):
    """Fly.io would not create a worker, so nothing was tested."""


@dataclass
class Result:
    code: int
    output: str


class LocalRunner:
    """Runs the bundled demo in a disposable directory with a minimal environment."""

    def __init__(self, log: Log):
        self.log = log
        self.temp = tempfile.TemporaryDirectory(prefix="apg-")
        self.root = Path(self.temp.name)
        self.work = self.root / "workspace"
        self.work.mkdir()

    async def write(self, name: str, data: bytes):
        (self.work / name).write_bytes(data)

    async def read(self, name: str) -> str:
        return (self.work / name).read_text(encoding="utf-8")

    async def run(self, argv: list[str], *, visible: bool = True, timeout: int = 180) -> Result:
        executable = shutil.which(argv[0])
        if not executable:
            raise EvidenceUnavailable(f"{argv[0]} is unavailable")
        command = [executable, *argv[1:]]
        env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "WINDIR", "PATHEXT", "COMSPEC") if key in os.environ}
        env.update(HOME=str(self.root), USERPROFILE=str(self.root), TEMP=str(self.root), TMP=str(self.root),
                   npm_config_cache=str(self.root / "npm-cache"), npm_config_userconfig=str(self.root / "user.npmrc"),
                   npm_config_globalconfig=str(self.root / "global.npmrc"))
        options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        proc = await asyncio.create_subprocess_exec(*command, cwd=self.work, env=env,
                                                    stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT, **options)
        chunks = bytearray()
        try:
            async with asyncio.timeout(timeout):
                assert proc.stdout
                while chunk := await proc.stdout.read(4096):
                    chunks.extend(chunk)
                    if len(chunks) > OUTPUT_LIMIT:
                        raise EvidenceUnavailable("Command output limit exceeded")
                    if visible and chunk.strip():
                        self.log(chunk.decode(errors="replace").rstrip())
                code = await proc.wait()
        except (asyncio.CancelledError, TimeoutError, EvidenceUnavailable) as exc:
            if proc.returncode is None:
                if os.name == "nt":
                    killer = await asyncio.create_subprocess_exec("taskkill", "/F", "/T", "/PID", str(proc.pid),
                                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    await killer.wait()
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                await proc.wait()
            if isinstance(exc, TimeoutError):
                raise EvidenceUnavailable(f"{argv[0]} exceeded its time limit") from exc
            raise
        return Result(code, chunks.decode(errors="replace"))

    async def checkpoint(self):
        shutil.copytree(self.work, self.root / "baseline")
        return "local-baseline"

    async def restore(self):
        shutil.rmtree(self.work)
        shutil.copytree(self.root / "baseline", self.work)

    async def close(self):
        self.temp.cleanup()


class SpritesAPI:
    def __init__(self, token: str):
        self.client = httpx.AsyncClient(base_url="https://api.sprites.dev/v1/", timeout=60,
                                       headers={"Authorization": f"Bearer {token}", "Sprites-Api-Version": "2026-12-01"})

    async def events(self, path: str, payload: dict, timeout: int = 180):
        async with asyncio.timeout(timeout):
            async with self.client.stream("POST", path, json=payload, timeout=timeout) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        event = json.loads(line)
                        if "error" in event:
                            error = event["error"]
                            code = error.get("code", "unknown") if isinstance(error, dict) else "unknown"
                            raise EvidenceUnavailable(f"Sprites API operation failed ({code})")
                        yield event

    async def operation(self, path: str, payload: dict):
        last = None
        async for event in self.events(path, payload):
            last = event
        if last is None:
            raise EvidenceUnavailable("Sprites API response was empty")
        return last

    async def execute(self, name: str, argv: list[str], log: Log | None = None, *,
                      directory: str = "/home/sprite", timeout: int = 180) -> Result:
        final = None
        body = {"argv": argv, "dir": directory, "stream": bool(log),
                "timeout_ms": timeout * 1000, "max_output_bytes": OUTPUT_LIMIT}
        async for event in self.events(f"sprites/{name}/exec", body, timeout + 20):
            if event.get("type") in {"stdout", "stderr"} and log and event.get("data"):
                log(str(event["data"]).rstrip())
            if event.get("type") == "exec":
                final = event.get("data") if isinstance(event.get("data"), dict) else event
        if final is None or final.get("truncated") is not False or not isinstance(final.get("exit_status"), int):
            raise EvidenceUnavailable("Incomplete Sprite command result")
        return Result(final["exit_status"], final.get("stdout", "") + final.get("stderr", ""))


class SpriteRunner:
    def __init__(self, api: SpritesAPI, name: str, log: Log):
        self.api = api
        self.name = name
        self.log = log
        self.work = "/home/sprite/workspace"

    async def provision(self, repo: str, retries: int = 12):
        for attempt in range(retries + 1):
            try:
                await self.api.operation("sprites", {"name": self.name})
                break
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 401:
                    raise WorkerRefused("Fly.io did not accept the token. It may have expired") from exc
                if exc.response.status_code == 403:
                    raise WorkerRefused("Fly.io refused another Sprite (HTTP 403). The token does not allow it") from exc
                if exc.response.status_code != 402:
                    raise
                # A deleted Sprite counts towards the plan limit for a few seconds.
                if attempt < retries:
                    if not attempt:
                        self.log("Fly.io has no free Sprite yet. Retrying for up to a minute")
                    await asyncio.sleep(5)
                    continue
                raise WorkerRefused("Fly.io refused another Sprite (HTTP 402). Wait for other Sprites to stop, "
                                          "or check the plan limit and credit in the Fly.io dashboard") from exc
        metadata = await self.api.client.get(f"sprites/{self.name}")
        metadata.raise_for_status()
        if metadata.json().get("backend") != "sprites_2":
            raise EvidenceUnavailable("A Sprites 2 worker is required")
        await self.network(self.repository_rules(repo))
        connector = await self.api.execute(self.name, ["sprite-env", "connectors", "find", "github"])
        if json.loads(await must(connector)).get("match") not in ("none", "available", "restricted"):
            raise EvidenceUnavailable("The execution Sprite must have no GitHub connector access")
        await must(await self.api.execute(self.name, ["mkdir", "-p", self.work]))

    @staticmethod
    def repository_rules(repo: str) -> list[dict]:
        rules = [{"action": "allow", "domain": "registry.npmjs.org", "methods": ["GET", "HEAD"]}]
        if repo != "demo":
            rules.append({"action": "allow", "domain": "github.com", "methods": ["GET", "POST"],
                          "paths": [f"/{repo}.git/info/refs", f"/{repo}.git/git-upload-pack"]})
        return rules

    async def network(self, rules: list[dict]):
        """Replace the outbound rules. With no rules given, everything is blocked."""
        rules = rules or [{"action": "deny", "domain": "*"}]
        for attempt in range(5):
            try:
                await self.api.operation(f"sprites/{self.name}/policy/network", {"rules": rules})
                return
            except httpx.HTTPStatusError as exc:
                # Fly.io answers 409 while the Sprite is changing state.
                if exc.response.status_code != 409 or attempt == 4:
                    raise
                await asyncio.sleep(2)

    async def run(self, argv: list[str], *, visible: bool = True, timeout: int = 180) -> Result:
        return await self.api.execute(self.name, argv, self.log if visible else None,
                                      directory=self.work, timeout=timeout)

    async def write(self, name: str, data: bytes):
        # Fly.io limits the length of one argument, so larger files arrive in parts.
        script = "import base64,sys; open(sys.argv[1],sys.argv[2]).write(base64.b64decode(sys.argv[3]))"
        for start in range(0, len(data) or 1, 4000):
            part = base64.b64encode(data[start:start + 4000]).decode()
            await must(await self.run(["python3", "-c", script, name, "ab" if start else "wb", part], visible=False))

    async def read(self, name: str) -> str:
        return await must(await self.run(["cat", name], visible=False))

    async def checkpoint(self):
        await self.api.operation(f"sprites/{self.name}/checkpoint", {"id": "baseline", "comment": "Clean repository baseline"})
        response = await self.api.client.get(f"sprites/{self.name}/checkpoints/baseline")
        response.raise_for_status()
        return "baseline"

    async def restore(self):
        await self.api.operation(f"sprites/{self.name}/restore", {"id": "baseline"})

    async def close(self):
        # Deleting the disposable worker also terminates every active command.
        response = await self.api.client.delete(f"sprites/{self.name}")
        if response.status_code != 404:
            response.raise_for_status()


async def must(result: Result) -> str:
    if result.code:
        raise EvidenceUnavailable(f"Required workspace operation exited with code {result.code}")
    return result.output
