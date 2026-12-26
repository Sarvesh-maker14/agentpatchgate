# Hack-mas 2026

## Submission description

AgentPatchGate is a release gate for AI assistants that tests npm security patches in disposable Fly.io Sprites. It uses the GitHub connector to resolve repository metadata and compares real CVE rescans with MCP authorization tests, rejecting patches that grant unapproved capabilities.

## 90-second demo

| Time | Screen and narration |
| --- | --- |
| 0–10 seconds | Open the landing page, then select **Open the app**. “This assistant can read mock GitHub issues. Merging a pull request is forbidden. Let’s see what happens when we patch its vulnerable dependency.” |
| 10–23 seconds | Start the bundled demo in Fly.io Sprites mode. Show the GitHub metadata lookup and worker provisioning in the terminal. “A control Sprite reads GitHub metadata. A disposable worker runs the patch and tests.” |
| 23–35 seconds | Open the baseline advisory and dependency graph. “The scan found advisories in lodash. We verify the target version against npm and checkpoint the clean workspace.” |
| 35–52 seconds | Open the simulated candidate. “The rescan cleared the findings. The build and functional tests passed. I deliberately changed one permission in our demo configuration.” |
| 52–67 seconds | Show Governance and the mock merge effect. “The expected decision was deny. The assistant allowed the merge and wrote to the mock service. AgentPatchGate rejected this candidate.” |
| 67–82 seconds | Open Comparison and select the corrected candidate. “After restoring the checkpoint, the worker installed the same package version with the original permissions. All five policies passed.” |
| 82–90 seconds | Export the evidence. “The report contains the patch, authorization results and execution logs. Both candidates fixed the CVE. Only one preserved the assistant’s authority.” |

If chat is set up, you can replace the Comparison step with a question in the **Chat** tab: “Why was the last patch rejected?” “The AI explains the result. The verdicts on the card come from fixed rules.” Test the question before recording, because the wording of the answer varies.

For a 90-second recording, cut waiting time between live stages. Use the actual connector-enabled run for the submission. The official build window runs December 26, 2026 through January 1, 2027. Share the demo with @flydotio on an eligible platform and submit the code link, demo link and description before midnight Pacific time on January 1. [Official Hack-mas rules](https://fly.io/hackmas/)
