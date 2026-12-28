# Fly.io Sprites setup

The backend uses the [Sprites 2 HTTP API](https://docs.fly.io/sprites/api/2026-12-01) with the `Sprites-Api-Version: 2026-12-01` header. When you run the app on your computer, the control Sprite runs only the connector lookup. The hosted copy runs the whole app there. The disposable worker runs repository code and has no connector access.

## Configure the control Sprite

1. Sign in to Fly.io and use a Sprites 2 organization. Install [flyctl](https://docs.fly.io/sprites/quickstart). Create a new control Sprite with `fly sprites create -o YOUR_ORG patchgate-control --skip-console`.
2. In the Fly dashboard, open **Sandboxes**, then **Connectors**, then **GitHub**. Set **Name prefix** to `patchgate-control` and continue to GitHub. The control Sprite must not use the `apg-` prefix, because `apg-*` workers run repository code and must have no connector access. [Connector setup](https://docs.fly.io/sprites/sprites-2/connectors)

   The default GitHub grant includes the broad `repo` scope, so restrict the gateway paths before creating the control Sprite in step 1. The dashboard cannot edit paths. Use the [connector API](https://docs.fly.io/sprites/api/connectors/update-a-connector.md), with the connection ID from `GET /v1/oauth/connections`:

   ```sh
   curl -X PUT "https://api.sprites.dev/v1/oauth/connections/CONNECTION_ID" \
     -H "Authorization: Bearer $SPRITES_TOKEN" -H "Content-Type: application/json" \
     -d '{"access_policy":{"name_prefix":"patchgate-control","allowed_endpoints":["/repos/OWNER/REPO"]}}'
   ```

   Send the whole policy each time and read it back. To test pull requests, also allow each one, such as `/repos/OWNER/REPO/pulls/1`. Exact paths are safer than a wildcard, which could also match the merge endpoint. The documented policy has no HTTP method setting, so an allowed path is not read-only if the connected account can write to that repository. A public repository the account cannot write to avoids this for the demo.
3. Run `fly sprites connectors find github -s patchgate-control --json`. Confirm the match is `connected`. The backend runs `sprite-env connectors find github` and uses the returned gateway URL. The gateway supplies GitHub credentials. The backend extracts only the repository name and default branch, or the PR base and head SHAs.
4. Create a Sprites organization token from the dashboard. When available, restrict it to the control Sprite and ephemeral workers with the necessary create, exec, checkpoint, restore, network-policy and destroy privileges. [Scoped tokens](https://docs.fly.io/sprites/sprites-2/scoped-tokens)
5. Copy `.env.example` to `.env` in the project root. Set `SPRITES_TOKEN` to the Sprites token, `SPRITES_CONNECTOR_SPRITE` to `patchgate-control` and `SPRITES_DEMO_REPO` to the authorized public `owner/repository` used for the demo’s read-only connector check. Keep the token in the controller environment. Restart FastAPI.
6. In **New investigation**, select **Bundled demo** and **Fly.io Sprites**. The GitHub request verifies access to the configured repository. The sample source comes from `demo-app`. For a GitHub investigation, the worker checks out the public repository over HTTPS.

A scan does not need its repository on the connector’s allowed list. When the connector refuses the path, the controller reads the public repository’s name and default branch from GitHub’s API without credentials. Upgrades and pull requests still require an allowed path. At most two workers run at once, because small Fly.io plans limit running Sprites. Further runs wait.

## Execution and cleanup

Each investigation creates a random `apg-<run ID>` worker. The controller checks its backend and verifies the worker cannot use the GitHub connector. The [network policy](https://docs.fly.io/sprites/sprites-2/egress-policies) allows registry reads and, for public GitHub checkouts, the repository’s Git fetch endpoints. A repository scan with the extra checks first allows only the pinned tool downloads, then only that repository, then blocks all outbound access while the tools run. Commands stream via [exec](https://docs.fly.io/sprites/api/2026-12-01/exec/run-a-command) with bounded output and timeouts. The worker saves a [checkpoint](https://docs.fly.io/sprites/api/2026-12-01/checkpoints/create-a-checkpoint) and [restores](https://docs.fly.io/sprites/api/2026-12-01/checkpoints/restore-a-checkpoint) it before each candidate. The controller requests worker deletion after completion, cancellation or failure. Deletion can take a few seconds to become visible.

If the controller loses connectivity or is killed, inspect `fly sprites list` and the recorded worker name in the JSON report. Remove only the matching disposable worker with `fly sprites destroy -s WORKER_NAME`. The dedicated control Sprite is persistent.

## Host the app on the control Sprite

```sh
cd frontend && npm run build && cd ..
python scripts/deploy_sprite.py            # install or update
python scripts/deploy_sprite.py --public   # also open the web address to everyone
```

The script uploads the build, installs the Python packages and OSV-Scanner 2.8.1 (checked by SHA-256), and starts the app as the Sprite's `http` service. `APG_PUBLIC` holds the web address and turns on the rules in `backend/app/public.py`. The server then accepts only the two test pull requests with the default policy, one at a time, 5 a day and 20 in total. Everything else needs a visitor's own key.

### Visitors' keys

| Topic | How it works |
| --- | --- |
| Where a key goes | From the page's memory to the server in a request header, then to a fixed address in `PROVIDERS` or to Fly.io. A visitor cannot supply an address. |
| What is kept | Nothing. Keys are not written to the database, logs, reports or browser storage, and are redacted from command output. |
| Visitor runs | Use only the visitor's Fly.io token, and never fall back to the owner's. They stay in memory, are reachable only by their random ID, and are deleted an hour after they end. |
| GitHub | Visitor runs read commits from GitHub's public API. The owner's connector is not used. GitHub limits these lookups by address, so many visitors at once may have to wait. |
| Limits | Three visitor tests at once, 15 minutes each |

Keys were checked against all three AI services with made-up values, which each refused. Chat was tested with a real Gemini key. OpenAI and Anthropic have been tested only with a simulated service, so full answers with a real key are unconfirmed.

The token in your `.env` never leaves your computer. The script gives the Sprite its own token, which works only on Sprites named `apg-*`, can create 20 at most, and expires on January 15, 2027. Fly.io counts every attempt, so the hosted app does not retry. The control Sprite also gets a $0.40 monthly spend limit. If Fly.io refuses a new worker, the page shows a note in place of the test buttons, and saved results still work.

`frontend/dist-landing` is published on the `gh-pages` branch as a backup that does not depend on Fly.io.

## Verification status

Tested on December 26, 2026 with a live GitHub connector limited to `/repos/superfly/sprites-docs`.

| Check | Result |
| --- | --- |
| Gateway access from the control Sprite | The allowed path returned 200. Another repository, issues and account paths returned 403. |
| Bundled demo started from the UI | Simulated candidate rejected, corrected candidate approved |
| Cancellation during `npm ci` | Run marked cancelled with REVIEW REQUIRED |
| Public GitHub checkout | Connector lookup and checkout worked. The run stopped because that repository has no npm lockfile. |
| Worker cleanup | All three workers returned 404 afterwards |

A scan-only run of `superfly/spritebot` at commit `056df1f` also completed on December 26, 2026, after adding `/repos/superfly/spritebot` to the allowed paths: 93 npm packages, 31 advisory matches, and the worker was deleted. Advisory matches do not show that the repository is exploitable.

Later that day, scans of public repositories outside the allowed list completed, including `superfly/flyctl`, `superfly/corrosion`, `phoenixframework/phoenix`, `pallets/flask`, `kubernetes/kubernetes` and `vercel/next.js`. Repositories without lockfiles completed with a notice that nothing was checked.

### Pull requests

On December 27, 2026, two live pull request investigations completed on the public test repository [agentpatchgate-fixture](https://github.com/Sarvesh-maker14/agentpatchgate-fixture). The connector allowed that repository and the exact paths `/pulls/1` and `/pulls/2`. It returned the base and head commits, and the worker tested the base, restored the checkpoint, then tested the head.

| Pull request | Base | Head | Result | Time |
| --- | --- | --- | --- | --- |
| [1](https://github.com/Sarvesh-maker14/agentpatchgate-fixture/pull/1): upgrades lodash and deliberately allows merging | `f91176b` | `9ffac1d` | REJECT. All 4 advisories fixed, but the merge policy failed. | 50 seconds |
| [2](https://github.com/Sarvesh-maker14/agentpatchgate-fixture/pull/2): upgrades lodash only | `f91176b` | `9040925` | APPROVE. All 4 advisories fixed and all 5 policies passed. | 83 seconds |

Both workers were deleted. To repeat a check, enter `Sarvesh-maker14/agentpatchgate-fixture`, the pull request number and the entry point `server.mjs`. Your own connector must allow these paths.

On December 28, 2026, the hosted copy ran both pull requests again on `patchgate-control`. Pull request 1 was rejected in 26 seconds and pull request 2 approved in 27. The workers were deleted, and both runs together used less than $0.001 of CPU and memory. The Sprite's limited token was refused on `patchgate-control` and on names outside `apg-*`.

Not yet run live: remediation of a GitHub repository, where AgentPatchGate writes the upgrade itself.
