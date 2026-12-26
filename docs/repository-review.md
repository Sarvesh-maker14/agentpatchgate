# Repository and license review

AgentPatchGate uses original implementations. No code was copied from the workspace repositories.

| Reference | What was reviewed | License and decision |
| --- | --- | --- |
| cve-demo | README, Python requirements and `src/cve_orchestrator.py`, which joins Trivy scanning with OpenHands workspace orchestration | No tracked license found. Reference for separating discovery from remediation. |
| DepGuard-AI | README, Python requirements and `api/main.py` SSE phases | MIT. Reuse the scan, patch and verify sequence as a design pattern. |
| mini-swe-agent | README, Python project and `environments/local.py` | MIT. Use a narrow command runner interface and explicit time limits. |
| OpenHands | Agent Canvas README, Node manifest and `src/api/cloud/sandbox-service.api.ts` | MIT for this checkout. Adopt separate workspace lifecycle and evidence responsibilities. |
| orca-skills | README, Node manifest and security engineer harness | MIT. Use explicit security checks and retain their evidence for review. |
| perjury | README and `src/sprite.ts` | No tracked license found. Checkpoint and restore reference only. This project targets the current Sprites 2 API. |
| tanstack-sprite-agent | README, Node manifest and `src/lib/use-sandbox-chat.ts` | MIT. Use disposable Sprite execution with streamed output. |
| vibe-kanban | README, Rust workspace and `crates/services/src/services/events.rs` | Apache-2.0 in this checkout. Persist execution events for replay and surface them alongside the current task. |

| External project | Evaluation |
| --- | --- |
| [OSV-Scanner](https://github.com/google/osv-scanner) | Apache-2.0. Its npm lockfile model and OSV data source fit the MVP. The controller runs the OSV-Scanner binary when it is installed. Otherwise it calls the official OSV query API with exact npm lockfile versions and retrieves the advisory records. |
| [OWASP Agent Security Regression Harness](https://github.com/OWASP/Agent-Security-Regression-Harness) | Apache-2.0. Reviewed its executable regression model. The MVP uses a small deterministic adapter with synthetic services and keeps room for additional adapters. |
| [Microsoft Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit) | MIT. Runtime enforcement and identity are useful upstream. The gate needs a compact contract for checking an existing enforcement point. |
| [Promptfoo](https://github.com/promptfoo/promptfoo) | MIT. Useful for model evaluation. The MVP asserts authorization responses and observed writes directly. |
