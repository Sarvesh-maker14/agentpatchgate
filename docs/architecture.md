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
    Gate -->|Optional aggregate facts| LLM[Explanation provider]
```

The controller owns policy definitions, scans, version selection, comparisons and release decisions. The worker receives the project, bounded commands and a small MCP adapter. A clean checkpoint precedes baseline script execution. Each candidate restores that checkpoint and verifies the original files before changing the manifest or checking out a PR. The controller compares dependency paths, advisory identifiers, tool schemas, declared permissions and simulated effects. It stores the patch and every stage’s evidence outside the worker.

The local runner uses a temporary directory and a restricted environment for trusted demo code. The Sprite runner uses a fresh microVM, a limited network policy and a separate connector control plane. See [the Sprite guide](sprites.md) for access boundaries.
