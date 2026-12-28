# To do

The approach and background are in [plan.md](plan.md).

## Done

- [x] Commit the work Codex left behind
- [x] Save the plan and this checklist
- [x] Restart the local servers on current code
- [x] Rerun the test suite with the live demo, and the frontend build
- [x] Add `scripts/browser_check.py` and get it passing
- [x] Correct the Sprites guide, repository review and README
- [x] Create `patchgate-control` and authorize the GitHub connector, limited to named repository paths
- [x] Run the bundled demo in Sprite mode from the UI
- [x] Cancel a Sprite run midway
- [x] Confirm all temporary workers are deleted, and record the results in `docs/sprites.md`
- [x] Explain a missing npm lockfile in the error message

## Optional

- [x] Complete a live scan of a GitHub repository with a root npm lockfile (`superfly/spritebot`, scan only)
- [x] Scan any public GitHub repository, across languages and folders, without widening connector access
- [x] Add a landing page with a “How it works” section
- [x] Add the Chat tab with SmoothUI and OpenUI, tested with a simulated AI model
- [x] Test chat and AI explanations with real Gemini
- [x] Add secret, settings and Python code checks to repository scans, for information only
- [x] Add new SmoothUI components to the landing page, with sections for the four checks and Chat
- [x] Add SmoothUI charts to Overview, patch evidence and Checks
- [x] Test two live pull requests on Fly.io, one rejected and one approved (`Sarvesh-maker14/agentpatchgate-fixture`)
- [x] Show run progress with a stepper, and replace the landing page graphic with a step stack

- [x] Host the app on `patchgate-control`, with two free test pull requests and a static backup
- [x] Let visitors use their own AI key and Fly.io token
- [ ] Compare releases of real MCP packages

## Owner, before the deadline in docs/hackmas.md

- [ ] Replace the Gemini key in `.env`, because the current one was pasted in a chat
- [x] Put a separate Sprites token in `.env`
- [x] Record the 90-second demo ([YouTube](https://www.youtube.com/watch?v=u3uSOEBHckU))
- [ ] Publish the code, post the demo and submit
- [ ] After judging, delete `patchgate-control` and the connector, and revoke Fly's access in GitHub
