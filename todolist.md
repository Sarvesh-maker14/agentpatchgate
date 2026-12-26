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
- [ ] Test chat and AI explanations with a real Gemini key

## Owner, before the deadline in docs/hackmas.md

- [ ] Delete the Gemini key that was pasted in chat, create a new one and save it in `.env`
- [ ] Put a scoped Sprites token in `.env`
- [ ] Record the 90-second demo
- [ ] Publish the code, post the demo and submit
- [ ] After judging, delete `patchgate-control` and the connector, and revoke Fly's access in GitHub
