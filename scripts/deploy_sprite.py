"""Install the hosted copy of AgentPatchGate on its Fly.io Sprite.

    cd frontend && npm run build && cd ..
    python scripts/deploy_sprite.py            # install or update
    python scripts/deploy_sprite.py --public   # also open the web address to everyone

Reads SPRITES_TOKEN and SPRITES_CONNECTOR_SPRITE from .env. That token stays on this computer. The Sprite gets
its own token, which can use only new Sprites named apg-*, and which replaces the one from the last deployment.
"""
import argparse
import io
import json
import os
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ["backend/app", "backend/requirements.txt", "policies", "demo-app", "frontend/dist", "frontend/saved"]
TOKEN_NAME = "agentpatchgate-hosted"
TOKEN_EXPIRES = datetime(2027, 1, 15, tzinfo=timezone.utc)
MAX_WORKERS = 20  # Fly.io counts every attempt, including failed and deleted Sprites.
SPEND_LIMIT_CENTS = 40
OSV = ("https://github.com/google/osv-scanner/releases/download/v2.8.1/osv-scanner_linux_amd64",
       "57f5f728d1d2e5fe74c38e9e900d3ce707316b206360cfc3a798eb997d183b1f")
INSTALL = """set -euo pipefail
cd ~
sudo chown sprite:sprite app.tgz app.env  # Fly.io writes uploads as root.
rm -rf app.new
mkdir -p app.new data
tar xzf app.tgz -C app.new
rm app.tgz
[ -x venv/bin/python ] || python3 -m venv venv
venv/bin/pip install -q --disable-pip-version-check -r app.new/backend/requirements.txt
if ! echo "$2  venv/bin/osv-scanner" | sha256sum -c --status 2>/dev/null; then
  curl -sSfL -o osv.new "$1"
  echo "$2  osv.new" | sha256sum -c --status || { rm osv.new; echo "OSV-Scanner failed its hash check"; exit 1; }
  chmod 755 osv.new && mv osv.new venv/bin/osv-scanner
fi
mv app.env app.new/.env
rm -rf app.old
if [ -d app ]; then mv app app.old; fi
mv app.new app
rm -rf app.old
venv/bin/osv-scanner --version | head -1
"""


def bundle() -> bytes:
    if not (ROOT / "frontend/dist/app/index.html").exists():
        raise SystemExit("Build the frontend first with npm run build")
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for name in CONTENT:
            archive.add(ROOT / name, name, filter=lambda item: None if "__pycache__" in item.name else item)
    return data.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--public", action="store_true", help="open the web address to everyone")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    sprite = "sprites/" + os.environ["SPRITES_CONNECTOR_SPRITE"]
    client = httpx.Client(base_url="https://api.sprites.dev/v1/", timeout=300,
                          headers={"Authorization": "Bearer " + os.environ["SPRITES_TOKEN"], "Sprites-Api-Version": "2026-12-01"})

    def call(method: str, path: str, **options):
        response = client.request(method, path, **options)
        if response.is_error:
            raise SystemExit(f"{method} {path.split('?')[0]} returned HTTP {response.status_code}: {response.text[:300]}")
        return response

    def run(script: str, *values: str) -> str:
        lines = call("POST", f"{sprite}/exec", json={"argv": ["bash", "-c", script, "deploy", *values], "dir": "/home/sprite",
                                                     "stream": False, "timeout_ms": 280_000, "max_output_bytes": 200_000}).text.splitlines()
        result = json.loads(lines[-1])
        result = result["data"] if isinstance(result.get("data"), dict) else result
        if result.get("exit_status") != 0:
            raise SystemExit("A command on the Sprite failed: " + result.get("stderr", "")[-1000:])
        return result.get("stdout", "")

    def upload(path: str, data: bytes, mode: str):
        call("PUT", f"{sprite}/fs/write", params={"path": "/home/sprite/" + path, "mode": mode}, content=data,
             headers={"Content-Type": "application/octet-stream"})

    url = call("GET", sprite).json()["url"]
    call("PUT", sprite, json={"spend_limit": {"amount_cents": SPEND_LIMIT_CENTS}})
    old = run("sed -n s/^SPRITES_TOKEN=//p ~/app/.env 2>/dev/null || true").strip()
    # The prefix covers every action. Adding a list of actions makes Fly.io refuse to restore checkpoints.
    token = call("POST", "tokens", json={
        "description": TOKEN_NAME, "ttl": int(TOKEN_EXPIRES.timestamp() - time.time()), "name_prefix": "apg-", "max_sprites": MAX_WORKERS}).json()

    print("Uploading")
    upload("app.tgz", bundle(), "0600")
    upload("app.env", f"APG_PUBLIC={url}\nAPG_DB=/home/sprite/data/runs.sqlite3\nSPRITES_TOKEN={token['token']}\n".encode(), "0600")
    print("Installing")
    print(run(INSTALL, *OSV).strip())

    call("PUT", f"{sprite}/services/http", json={
        "endpoint": {"port": 8080, "protocol": "http"}, "restart": "always", "process": {
            "argv": ["/home/sprite/venv/bin/python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"],
            "cwd": "/home/sprite/app"}})
    call("POST", f"{sprite}/services/http/restart")
    for _ in range(20):
        time.sleep(1.5)
        try:
            if httpx.get(url + "/api/settings", headers={"Authorization": client.headers["Authorization"]}, timeout=60).json().get("public"):
                break
        except (httpx.HTTPError, ValueError):
            pass
    else:
        raise SystemExit("The app did not start. Read its log with: sprite-env services logs http")
    if old:
        call("POST", "tokens/revoke", json={"token": old})
    if args.public:
        call("PUT", sprite, json={"url_settings": {"auth": "public"}})
    print("Running at", url)


if __name__ == "__main__":
    main()
