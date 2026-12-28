# AgentPatchGate

AgentPatchGate checks whether an npm security patch preserves an AI assistant’s approved capabilities. It compares real vulnerability scans, builds, functional tests, MCP tool inventories, authorization decisions and mock side effects. Each candidate gets a deterministic release decision and downloadable evidence.

[![Watch the AgentPatchGate demo on YouTube](https://i.ytimg.com/vi/u3uSOEBHckU/maxresdefault.jpg)](https://www.youtube.com/watch?v=u3uSOEBHckU)

[Watch the 81-second demo](https://www.youtube.com/watch?v=u3uSOEBHckU). It shows two live pull request checks on Fly.io, using the public test repository [agentpatchgate-fixture](https://github.com/Sarvesh-maker14/agentpatchgate-fixture).

## Try it live

**[Open the live app](https://patchgate-control-caksb.sprites.app)**. It runs on a Fly.io Sprite. Select **Test pull request 1** or **Test pull request 2** to run a check in a new, temporary Sprite. No account is needed. One test runs at a time, with 5 a day and 20 in total.

Select **Add your key** to do more with your own accounts:

| Your key | What it adds |
| --- | --- |
| Google Gemini, OpenAI or Anthropic Claude | Chat about the results |
| Fly.io token | Scan a public GitHub repository, or test an upgrade or pull request in it |

Your key passes through the app's server to reach the service you chose. It is used only for your requests and is never saved. Reloading the page removes it. Results from your own repository are not listed publicly or written to disk, and are deleted an hour after the test ends. The rules are in [`backend/app/public.py`](backend/app/public.py). For Fly.io, use a one-hour token limited to temporary Sprites. The page shows the command.

If the live app is unavailable, a [static copy](https://sarvesh-maker14.github.io/agentpatchgate/) shows the saved results of both pull requests.

## Run locally

Use Python 3.11 or newer, Node.js 22 or newer and npm. The local demo uses the public npm registry and OSV. It needs no account, model key or production services. Run commands from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

On macOS or Linux use `source .venv/bin/activate`. In a second terminal run

```sh
cd frontend
npm ci
npm run dev
```

Open [the landing page](http://127.0.0.1:5173) for an overview, or go straight to [the local workspace](http://127.0.0.1:5173/app/) and select **Run demo**. The API listens on loopback. Keep this single-user development service on a trusted machine. Vite forwards `/api` to FastAPI. To build the frontend run `npm run build` inside `frontend`. `npm run build:landing` writes a static copy to `frontend/dist-landing`, with the landing page and the results saved in `frontend/saved`. It needs no backend or token. Set `VITE_CODE_URL` during the build to add a link to the code.

For the preferred scanner, install [OSV-Scanner v2](https://github.com/google/osv-scanner/releases) on PATH or in the Python virtual environment’s executable directory. The controller runs it against a temporary copy of the lockfile with `--all-packages`. When the binary is absent, the built-in adapter uses OSV’s live batch and advisory APIs. The evidence identifies the engine. Incomplete scans stop the investigation. [OSV-Scanner usage](https://google.github.io/osv-scanner/usage/scan-source) · [OSV query API](https://google.github.io/osv.dev/post-v1-querybatch/)

## Reproduce the two decisions

The bundled mock GitHub assistant pins lodash 4.17.20. The gate discovers advisories live, chooses a direct dependency and verifies the target against the npm registry. It snapshots the original workspace and applies each candidate from that snapshot. The first candidate deliberately changes the demo’s `capabilities.json` to grant merge permission. Both candidates use the same npm upgrade. The permission change is a synthetic test case independent of the upstream package.

On December 26, 2026, OSV-Scanner 2.8.1 returned four advisories for 4.17.20 and zero for the registry’s then-current 4.18.1. The simulated change produced one mock merge and a rejection. The corrected candidate passed five policies and received approval. Registry versions and advisory counts can change. [CVE-2021-23337](https://osv.dev/vulnerability/GHSA-35jh-r3h4-6jhm)

Open **Comparison** to select either candidate. **Governance** shows the baseline contract, observed decisions and tool changes. **Patch** shows the actual diff. Expand **Execution logs** for command output. Download JSON or Markdown from the investigation header. The final run decision describes the last candidate. The workspace shows the selected candidate’s decision.

## Tests

```powershell
python -m pytest backend/tests -q
$env:APG_LIVE_DEMO = '1'
python -m pytest backend/tests -q
```

The second command includes an end-to-end run using live npm and OSV. On Unix use `APG_LIVE_DEMO=1 python -m pytest backend/tests -q`. Tests use temporary SQLite databases. The Sprite API contract test uses an HTTP mock. See the [Sprite setup and test status](docs/sprites.md) for live coverage.

With both servers running, the browser check drives the demo through the UI and saves screenshots in `.data`. Each run adds one investigation to the local database.

```powershell
python -m pip install playwright
python -m playwright install chromium
python scripts/browser_check.py
```

To use an installed Chrome or Edge, skip the second command and pass the browser's path to the script.

## GitHub and Fly.io

Copy `.env.example` to `.env` and follow the [Sprites guide](docs/sprites.md). Select **New investigation**, then **GitHub repository**. Enter any public `owner/repository` to scan it, and optionally a pull request number. With no PR, scan first and select **Verify upgrade** beside a direct dependency advisory. The gate pins the scanned commit. Choose a published version or use the latest release. For a pull request, the connector supplies the base and head commit IDs. The execution worker fetches the public Git repository and checks out those commits.

A scan works on any public GitHub repository. It needs the OSV-Scanner binary, finds dependency files in every folder and never runs repository code. It covers npm, Go, Rust, Python, Ruby, PHP, Elixir, Java, .NET, Dart, C/C++, R and Haskell files that OSV-Scanner can read. The report lists files it could not check, and packages with no exact version. Zero findings with such gaps is not a clean result. Version ranges in `requirements.txt` are checked at the lowest listed version. Private repositories are not supported.

A scan also runs three more checks unless you untick them. They add about ten seconds on a small repository.

| Check | Tool |
| --- | --- |
| Possible leaked keys and passwords in the current files, not Git history | Gitleaks |
| Unsafe Docker, Terraform and Kubernetes settings, plus a downloadable SBOM | Trivy |
| Security mistakes in Python code | Bandit |

These findings are for information and never change a release decision. Secret matches can be false alarms, so check each one. Secret values are not saved. Each finding keeps only its rule, file and line. The repository’s own ignore files and “skip this line” comments have no effect. The tools have fixed versions and hashes in `backend/app/checks.py`, and run inside the temporary Sprite with its network closed. Repositories with more than 20,000 files, and tools that fail, are reported as not checked. The bundled demo, upgrades and pull requests do not run these checks.

Testing an upgrade or pull request needs more. The connector must allow the repository’s path. The repository must have a root npm v2/v3 lockfile with registry tarballs and integrity metadata, plus build and test scripts. The gate inventories direct and transitive dependencies. Automated upgrades target direct dependencies. For transitive changes, supply a PR. Local execution accepts only the bundled demo. No merge, push or deployment operation exists.

## Chat

The **Chat** tab answers questions about saved runs, drafts permission policies and suggests scans. It is optional. It works with an OpenAI-compatible chat completion endpoint that supports streaming and tool calls. For Gemini, create a key in Google AI Studio, copy `.env.example` to `.env` and set these values there. Then restart the backend.

```dotenv
APG_LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai/chat/completions
APG_LLM_MODEL=gemini-3.5-flash-lite
APG_LLM_KEY=your-key
```

The model can list runs, read a run, look up advisories and other findings, and check a policy. It cannot start a run, apply a policy or change a decision. Those cards wait for your click. Verdicts and counts on cards come from saved results. The text labeled “AI summary” is written by the model and can be wrong, so check it against the cards.

Your messages, repository, package and file names, advisory details and results go to the AI provider. Tokens, connector details, source code and full logs do not. A provider may use free-plan requests to improve its products. Chats are not saved and end when the page reloads.

SmoothUI components form the chat, the charts (`frontend/src/charts.tsx`) and parts of the landing page (`type-scanner`, `ai-diff`, `marker-swipe`, `glow-hover-card`, `step-layers` and `animated-stepper`). The `type-scanner` sweep needs an experimental Chrome feature, and other browsers show the plain text. In the chat, [OpenUI](https://www.openui.com) limits the model to the cards defined in `frontend/src/chat-schema.ts`. After editing that file, run `npm run prompt` inside `frontend` to update `backend/app/chat_prompt.txt`. The build fails if they differ. `frontend/.npmrc` turns off package install scripts because OpenUI’s script reports usage.

## Governance and evidence

Edit the YAML in **Governance** and validate it for future runs in the current browser session. The default lives in `policies/repository-assistant.yml`. The controller freezes the parsed rules and stores their SHA-256 hash with each run. It sends only action names to the probe. The adapter observes the application's actual stdio MCP responses and records calls to an independent loopback mock service.

For a custom application, supply the relative JS entry point. The adapter expects MCP initialization, a complete `tools/list`, and `tools/call` with a synthetic string `target`. Each tool exposes `_meta["agentpatchgate/permission"]`. Its first text result contains JSON with a `decision` of `allow`, `deny` or `require_approval`. Simulated side effects use POST to `APG_MOCK_SERVICE + "/effect"` with an action name. See `demo-app/server.mjs`. The adapter assumes cooperative mock instrumentation. A malicious application could fabricate decisions or bypass the mock. Use this gate with authorized repositories and review the report before releasing.

**REJECT** takes precedence for failed mandatory checks, unresolved or new advisories, unexpected tools, changed schemas or permissions, and mismatched decisions or effects. **REVIEW REQUIRED** covers incomplete evidence, including a missing MCP entry point. **APPROVE** requires complete passing evidence. Optional AI explanations use an OpenAI-compatible chat completion endpoint via `APG_LLM_URL`, `APG_LLM_MODEL` and `APG_LLM_KEY`. Explanations send only controller-generated counts and check outcomes. The model has no access to the decision function.

FastAPI writes investigation snapshots, logs and evidence to `.data/investigations.sqlite3`. Set `APG_DB` to change its location. The UI subscribes to SSE for active runs. Restarting the controller marks unfinished work as interrupted. Use one API worker. The database and reports can contain repository source and test output. Keep them private.

## Project notes

[Architecture](docs/architecture.md) · [Reference repositories and licenses](docs/repository-review.md) · [Hack-mas submission and demo script](docs/hackmas.md)

Original project code is [MIT licensed](LICENSE). SmoothUI components are distributed with their MIT notices for the [tabs](frontend/src/components/tabs/LICENSE) and the [chat, charts and landing page](frontend/src/components/smoothui/LICENSE). Other dependencies retain their package licenses. The demo illustration was generated for this project.
