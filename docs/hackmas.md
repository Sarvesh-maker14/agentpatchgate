# Hack-mas 2026

## Submission description

AgentPatchGate is a release gate for AI assistants. It tests npm security pull requests in disposable Fly.io Sprites. A control Sprite uses Fly's GitHub connector to get a pull request's exact base and head commits. A fresh worker Sprite, with a limited network and no connector access, tests the base, restores a checkpoint, then tests the head. The gate compares vulnerability scans, builds, tests and the assistant's permissions, and rejects a patch that grants unapproved access even when it fixes every known vulnerability.

## Live app

[Open it on Fly.io](https://patchgate-control-caksb.sprites.app), or see the [static copy](https://sarvesh-maker14.github.io/agentpatchgate/) of the saved results. The whole app, including the vulnerability scanner, runs on the control Sprite. Pull request code runs only in temporary worker Sprites.

## Demo video

[Watch it on YouTube](https://www.youtube.com/watch?v=u3uSOEBHckU).

The video uses two live runs on the public test repository [agentpatchgate-fixture](https://github.com/Sarvesh-maker14/agentpatchgate-fixture). The permission change in pull request 1 is deliberate and labelled on screen.

| Time | Screen | Point |
| --- | --- | --- |
| 0:00 | The failed merge row and REJECT | The patch fixes every known vulnerability and is still rejected |
| 0:09 | Pull request 1 on GitHub | One permission changed from deny to allow |
| 0:18 | Diagram | How the control Sprite, worker Sprite and connector fit together |
| 0:33 | New investigation, with Fly.io Sprites selected | Repository and pull request number |
| 0:38 | Pull request 1 running, with Fly.io steps from the run log | Connector commits, new worker, checkpoint, restore, deletion |
| 0:51 | Evidence and Governance | Build and tests pass, merge policy fails |
| 0:58 | Pull request 2 running, then APPROVE | The same upgrade without the permission change |
| 1:09 | Fly.io recap and repository link | |

The official build window runs December 26, 2026 through January 1, 2027. Share the demo with @flydotio on an eligible platform and submit the code link, demo link and description before midnight Pacific time on January 1. [Official Hack-mas rules](https://fly.io/hackmas/)
