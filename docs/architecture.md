# Architecture

```mermaid
flowchart LR
    UI[React workspace] -->|Run, cancel, export| API[FastAPI controller]
    API -->|SSE snapshots| UI
    API --> DB[(SQLite evidence)]
    API -->|Read-only metadata| Control[Control Sprite]
    Control --> Gateway[GitHub Sprites Connector]
    API -->|Provision, execute, restore, delete| Worker[Disposable Sprite]
    API -->|Bundled demo only| Local[Local temporary directory]
    Worker --> NPM[npm build and tests]
    Worker --> Agent[Dependency patch agent]
    Worker --> Probe[MCP probe and loopback mock]
    API --> Scan[OSV-Scanner or OSV API]
    API --> Registry[npm registry]
    API --> Gate[Deterministic release gate]
    Gate --> DB
    Gate -->|Optional aggregate facts| LLM[AI provider]
    UI -->|Chat messages| Chat[Chat endpoint]
    Chat -->|Read-only lookups| DB
    Chat <-->|Questions, trimmed results, answers| LLM
```

On the hosted copy, the controller and the control Sprite are the same machine, so it calls the connector directly. Workers stay separate. A visitor can add their own AI key for Chat, or a Fly.io token that creates workers in their account. Those runs are held in memory and never reach SQLite.

The controller owns policy definitions, scans, version selection, comparisons and release decisions. The worker receives the project, bounded commands and a small MCP adapter. A clean checkpoint precedes baseline script execution. Each candidate restores that checkpoint and verifies the original files before changing the manifest or checking out a PR. The controller compares dependency paths, advisory identifiers, tool schemas, declared permissions and simulated effects. It stores the patch and every stage’s evidence outside the worker.

A repository scan can also run Gitleaks, Trivy and Bandit. `backend/app/checks.py` installs them before any repository file arrives, with network rules that allow only those downloads. The rules then switch to the one repository, and to no access at all while the tools run. `backend/app/checks_worker.py` runs in the Sprite and returns only rule names, files, lines and advice, because raw output can quote secrets. The results are stored beside the dependency scan and are not an input to the release decision.

Chat is separate from the release gate. `backend/app/chat.py` gives the model five read-only tools and streams its reply. The reply is OpenUI Lang, which the browser turns into a fixed set of cards. Cards carry run IDs, and the browser fills in verdicts and counts from saved results. Starting a run or applying a policy goes through the normal API after a click. Text from repositories and advisories reaches the model marked as untrusted data, trimmed to a size limit.

The local runner uses a temporary directory and a restricted environment for trusted demo code. The Sprite runner uses a fresh microVM, a limited network policy and a separate connector control plane. See [the Sprite guide](sprites.md) for access boundaries.
