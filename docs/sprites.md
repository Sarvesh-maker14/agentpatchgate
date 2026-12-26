# Fly.io Sprites setup

The backend uses the [Sprites 2 HTTP API](https://docs.fly.io/sprites/api/2026-12-01) with the `Sprites-Api-Version: 2026-12-01` header. The control Sprite runs only the connector lookup. The disposable worker runs repository code and has no connector access.

## Configure the control Sprite

1. Sign in to Fly.io and use a Sprites 2 organization. Install [flyctl](https://docs.fly.io/sprites/quickstart). Create a new control Sprite with `fly sprites create -o YOUR_ORG patchgate-control --skip-console`.
2. In the Fly dashboard, authorize the GitHub connector for a repository you can read. Under **Sprite access**, grant access only to `patchgate-control`, then save. Fly treats a prefilled Sprite name as a prefix. Use read-only repository metadata and pull request permissions. Where the connector policy allows it, limit the gateway to GET requests for the chosen repository’s `/repos/OWNER/REPO` and `/repos/OWNER/REPO/pulls/*` paths. Exclude all `apg-*` workers and any other connector grants. The control Sprite must not use the `apg-` prefix, or that exclusion would block it too. [Connector setup](https://docs.fly.io/sprites/sprites-2/connectors)
3. Run `fly sprites connectors find github -s patchgate-control --json`. Confirm the match is `connected`. The backend runs `sprite-env connectors find github` and uses the returned gateway URL. The gateway supplies GitHub credentials. The backend extracts only the repository name and default branch, or the PR base and head SHAs.
4. Create a Sprites organization token from the dashboard. When available, restrict it to the control Sprite and ephemeral workers with the necessary create, exec, checkpoint, restore, network-policy and destroy privileges. [Scoped tokens](https://docs.fly.io/sprites/sprites-2/scoped-tokens)
5. Copy `.env.example` to `.env` in the project root. Set `SPRITES_TOKEN` to the Sprites token, `SPRITES_CONNECTOR_SPRITE` to `patchgate-control` and `SPRITES_DEMO_REPO` to the authorized public `owner/repository` used for the demo’s read-only connector check. Keep the token in the controller environment. Restart FastAPI.
6. In **New investigation**, select **Bundled demo** and **Fly.io Sprites**. The GitHub request verifies access to the configured repository. The sample source comes from `demo-app`. For a GitHub investigation, the worker checks out the public repository over HTTPS.

## Execution and cleanup

Each investigation creates a random `apg-<run ID>` worker. The controller checks its backend and verifies the worker cannot use the GitHub connector. The [network policy](https://docs.fly.io/sprites/sprites-2/egress-policies) allows registry reads and, for public GitHub checkouts, the repository’s Git fetch endpoints. Commands stream via [exec](https://docs.fly.io/sprites/api/2026-12-01/exec/run-a-command) with bounded output and timeouts. The worker saves a [checkpoint](https://docs.fly.io/sprites/api/2026-12-01/checkpoints/create-a-checkpoint) and [restores](https://docs.fly.io/sprites/api/2026-12-01/checkpoints/restore-a-checkpoint) it before each candidate. The controller requests worker deletion after completion, cancellation or failure. Deletion can take a few seconds to become visible.

If the controller loses connectivity or is killed, inspect `fly sprites list` and the recorded worker name in the JSON report. Remove only the matching disposable worker with `fly sprites destroy -s WORKER_NAME`. The dedicated control Sprite is persistent.

## Verification status

The actual Fly organization returned an empty connector list. GitHub authorization and the connector-enabled end-to-end path remain pending. The automated contract test exercises the connector call and PR SHA handling with an HTTP mock. Separate live worker tests, run without the connector lookup, verified provisioning, network policy, command streaming, checkpoint restoration and deletion. One of them ran the full bundled demo on a worker. It rejected the simulated candidate and approved the corrected one, matching the local run. The live worker used Node 26.10.0 and npm 11.19.1.
