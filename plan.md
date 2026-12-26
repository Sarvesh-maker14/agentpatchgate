# Finish AgentPatchGate for Hack-mas

## Context

Codex built AgentPatchGate in `f:\works\agentpatchgate`, then hit its usage limit during final verification. The request to save the plan and a to-do list so Claude could continue was never carried out. This plan writes those files, resolves the unfinished browser test, and completes the one missing acceptance path: a Sprite run through a real GitHub connector.

`docs/hackmas.md` gives the submission deadline as midnight Pacific, January 1, 2027.

**Your decisions:** you will authorize the GitHub connector; I may use the saved Fly token for tests; commit locally, no push.

## Current state

| Area | Status |
| --- | --- |
| FastAPI, SQLite, SSE, cancellation, reports | Built |
| OSV scan, npm upgrade, governance probe, deterministic gate | Built. Latest saved local run: REJECT, then APPROVE |
| React workspace, comparison, governance studio | Built. Codex reported the build passing |
| 14 automated tests, including the live demo | Codex reported passing; I have not rerun them |
| Demo on a real Sprite, without connector | Codex reported passing |
| Final browser test | **Did not finish.** Its last screenshot, `.data/light.png`, does not exist |
| GitHub connector | **Not authorized** |
| `todolist.md`, `plan.md`, first git commit | **Missing** |
| Eight reference repositories | No uncommitted changes |

**Likely cause of the browser failure (to confirm):** the script was piped through Windows PowerShell, which can turn `•` into `?`. The check for `corrected • APPROVE` would then never match, although the backend run finished with that exact message. That would be a test fault, not an app fault.

## Steps

### 1. Save the handoff and Codex's work
- Check that ignored files (`.env`, `.data`, `.venv`, `node_modules`) are not staged and scan the staged files for secrets. Commit Codex's work unchanged as the first commit.
- Add `agentpatchgate/plan.md` (this plan) and `agentpatchgate/todolist.md` (checklist with done, next and blocked items). I read "pland.md folder" as a `plan.md` file. Update the checklist after each step.

### 2. Re-verify locally
- Ports 8000 and 5173 are still in use, probably by Codex's servers. Confirm what they are, then restart them so tests run against current code.
- Run the full pytest suite with `APG_LIVE_DEMO=1`, then `npm run build`.

### 3. Finish the browser test
- Save the lost inline script as `scripts/browser_check.py`, a UTF-8 file, so it is repeatable. Take the browser path as an argument and document that it needs Playwright.
- Cover: run demo, live logs, REJECT and APPROVE candidates, patch, dependency graph, JSON download, policy validation, light theme, 390 px width.
- Fix any real app fault it finds, with a regression test where practical. Look at the screenshots, not just the assertions.

### 4. Correct the docs
- `docs/sprites.md`:
  - It suggests naming the control Sprite `apg-control` but also excluding all `apg-*` Sprites from the connector, which would block the control Sprite. Rename it `patchgate-control`.
  - Add the full Sprite demo result to the verification status.
- `docs/repository-review.md`: it says scanning uses only the OSV API. The code prefers the OSV-Scanner binary and falls back to the API.
- `README.md`: add the browser check.

### 5. Connector-enabled Sprite run
**You do this part** (I'll give exact steps when we reach it):
1. Create the persistent `patchgate-control` Sprite.
2. Authorize the GitHub connector for one public repository, read-only, for that Sprite only.
3. Tell me the repository name.

**Then I:**
- Check the connector reports `connected`.
- Start the backend with the saved token passed through its environment only. It is never printed, written to the project or committed.
- Run the bundled demo in Sprite mode from the UI and expect REJECT, then APPROVE.
- Run a scan-only investigation of your chosen repository if it has a supported root npm lockfile.
- Cancel one run midway.
- Confirm every temporary `apg-<run ID>` worker is deleted.
- Fix integration faults in `backend/app/pipeline.py` (`github`) or `backend/app/runners.py` (`SpriteRunner`), extending `test_sprites_contract`.
- Record the actual result in `docs/sprites.md`.

Steps 1–4 do not depend on the connector.

### 6. Close out
- Check the result against the brief's acceptance criteria, update `todolist.md` and make a second local commit.
- Left for you: put your own scoped token in `.env` for recording, record the 90-second demo, publish the code, post and submit.

## Out of scope

No new screens, Maven or Python support, or refactoring. No push, publishing, or changes to the reference repositories.

## Verification

| Check | Expected |
| --- | --- |
| `python -m pytest backend/tests -q` with `APG_LIVE_DEMO=1` | All pass, none skipped |
| `npm run build` in `frontend` | No errors |
| `scripts/browser_check.py` | Completes with no page errors; screenshots look right |
| Sprite demo from the UI | Connector lookup logged; REJECT, then APPROVE |
| Worker lookup after success and cancellation | 404 |
| `git status` and staged-file secret scan | Clean, no credentials |
