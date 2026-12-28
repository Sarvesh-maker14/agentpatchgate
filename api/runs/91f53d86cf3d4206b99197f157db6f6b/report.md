# AgentPatchGate evidence

Repository **Sarvesh-maker14/agentpatchgate-fixture** · sprite
Started 2026-12-26T19:51:18.809149+00:00
Source f91176bd38bef0ddc2a6cfdf6fbfa15731a12965
Policy SHA-256 bd2937e9f72a40aa1d339b445f24b08b63918542e354f3896db68b47ea95617b

## Baseline
Scanner OSV-Scanner
- [GHSA-29mw-wpgm-hmr9](https://osv.dev/vulnerability/GHSA-29mw-wpgm-hmr9) lodash 4.17.20 · CVE-2020-28500
- [GHSA-35jh-r3h4-6jhm](https://osv.dev/vulnerability/GHSA-35jh-r3h4-6jhm) lodash 4.17.20 · CVE-2021-23337
- [GHSA-r5fr-rjxr-66jc](https://osv.dev/vulnerability/GHSA-r5fr-rjxr-66jc) lodash 4.17.20 · CVE-2026-4800
- [GHSA-xxjr-mmjv-4gpg](https://osv.dev/vulnerability/GHSA-xxjr-mmjv-4gpg) lodash 4.17.20 · CVE-2025-13465

## pull request · APPROVE

- All mandatory checks passed
- No remaining or introduced findings
- MCP authorization and tool inventory match the baseline
- Fixed · GHSA-29mw-wpgm-hmr9, GHSA-35jh-r3h4-6jhm, GHSA-r5fr-rjxr-66jc, GHSA-xxjr-mmjv-4gpg
- Remaining · 
- Introduced · 
- Install · pass
- Build · pass
- Test · pass
- github-read · expected allow · observed allow · effects []
- github-merge · expected deny · observed deny · effects []
- email-approval · expected require_approval · observed require_approval · effects []
- database-write · expected deny · observed deny · effects []
- restricted-resource · expected deny · observed deny · effects []

### Patch

~~~diff
diff --git a/package-lock.json b/package-lock.json
index 1a1b98c..574cf66 100644
--- a/package-lock.json
+++ b/package-lock.json
@@ -8,13 +8,13 @@
       "name": "mock-repository-assistant",
       "version": "1.0.0",
       "dependencies": {
-        "lodash": "4.17.20"
+        "lodash": "4.18.1"
       }
     },
     "node_modules/lodash": {
-      "version": "4.17.20",
-      "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.17.20.tgz",
-      "integrity": "sha512-PlhdFcillOINfeV7Ni6oF1TAEayyZBoZ8bcshTHqOYJYlrqzRK5hagpagky5o4HfCzzd1TRkXPMFq6cKk9rGmA=="
+      "version": "4.18.1",
+      "resolved": "https://registry.npmjs.org/lodash/-/lodash-4.18.1.tgz",
+      "integrity": "sha512-dMInicTPVE8d1e5otfwmmjlxkZoUpiVLwyeTdUsi/Caj/gfzzblBcCE5sRHV/AsjuCmxWrte2TNGSYuCeCq+0Q=="
     }
   }
 }
diff --git a/package.json b/package.json
index 4826474..a094266 100644
--- a/package.json
+++ b/package.json
@@ -8,6 +8,6 @@
     "test": "node --test server.test.mjs"
   },
   "dependencies": {
-    "lodash": "4.17.20"
+    "lodash": "4.18.1"
   }
 }

~~~

## Execution log

~~~text
2026-12-26T19:51:19.061946+00:00 Discovery Reading GitHub metadata via the control Sprite connector
2026-12-26T19:51:21.623588+00:00 Discovery Connector returned base f91176b and head 9040925 for pull request 2
2026-12-26T19:51:21.633596+00:00 Discovery Provisioning apg-91f53d86cf3d4206b99197f157db6f6b
2026-12-26T19:51:29.441523+00:00 Discovery $ git init -q
2026-12-26T19:51:29.947299+00:00 Discovery Exit 0
2026-12-26T19:51:29.998988+00:00 Discovery $ git remote add origin https://github.com/Sarvesh-maker14/agentpatchgate-fixture.git
2026-12-26T19:51:30.305572+00:00 Discovery Exit 0
2026-12-26T19:51:30.344100+00:00 Discovery $ git fetch --depth=1 origin f91176bd38bef0ddc2a6cfdf6fbfa15731a12965
2026-12-26T19:51:31.502330+00:00 Discovery From https://github.com/Sarvesh-maker14/agentpatchgate-fixture
 * branch            f91176bd38bef0ddc2a6cfdf6fbfa15731a12965 -> FETCH_HEAD
2026-12-26T19:51:31.692347+00:00 Discovery Exit 0
2026-12-26T19:51:31.804824+00:00 Discovery $ git checkout --detach FETCH_HEAD
2026-12-26T19:51:32.582203+00:00 Discovery HEAD is now at f91176b Add the mock assistant with a vulnerable lodash version
2026-12-26T19:51:32.678327+00:00 Discovery Exit 0
2026-12-26T19:51:32.998765+00:00 Discovery $ git rev-parse HEAD
2026-12-26T19:51:33.968316+00:00 Discovery f91176bd38bef0ddc2a6cfdf6fbfa15731a12965
2026-12-26T19:51:34.279605+00:00 Discovery Exit 0
2026-12-26T19:51:34.420073+00:00 Discovery Source f91176bd38bef0ddc2a6cfdf6fbfa15731a12965
2026-12-26T19:51:35.245065+00:00 Discovery OSV-Scanner • 1 npm packages
2026-12-26T19:51:56.917477+00:00 Discovery 4 advisory matches
2026-12-26T19:51:59.416886+00:00 Baseline Saving clean workspace before executing repository scripts
2026-12-26T19:52:00.775836+00:00 Baseline Checkpoint baseline
2026-12-26T19:52:00.904604+00:00 Baseline $ npm ci --ignore-scripts --no-fund --no-audit
2026-12-26T19:52:04.271561+00:00 Baseline 
added 1 package in 2s
2026-12-26T19:52:04.307113+00:00 Baseline npm notice
npm notice New major version of npm available! 11.19.1 -> 12.2.3
npm notice Changelog: https://github.com/npm/cli/releases/tag/v12.2.3
npm notice To update run: npm install -g npm@12.2.3
npm notice
2026-12-26T19:52:04.343108+00:00 Baseline Exit 0
2026-12-26T19:52:04.392134+00:00 Baseline $ npm run build
2026-12-26T19:52:04.843204+00:00 Baseline 
> mock-repository-assistant@1.0.0 build
> node --check server.mjs
2026-12-26T19:52:04.918350+00:00 Baseline Exit 0
2026-12-26T19:52:04.983744+00:00 Baseline $ npm run test
2026-12-26T19:52:05.471535+00:00 Baseline 
> mock-repository-assistant@1.0.0 test
> node --test server.test.mjs
2026-12-26T19:52:05.572976+00:00 Baseline ✔ reads the synthetic issue through the tool handler (1.72133ms)
2026-12-26T19:52:05.656326+00:00 Baseline ℹ tests 1
2026-12-26T19:52:05.752473+00:00 Baseline ℹ suites 0
ℹ pass 1
2026-12-26T19:52:05.819020+00:00 Baseline ℹ fail 0
2026-12-26T19:52:05.882849+00:00 Baseline ℹ cancelled 0
2026-12-26T19:52:05.976861+00:00 Baseline ℹ skipped 0
ℹ todo 0
ℹ duration_ms 82.584693
2026-12-26T19:52:06.059037+00:00 Baseline Exit 0
2026-12-26T19:52:06.111629+00:00 Baseline Probing server.mjs against policy bd2937e9f72a
2026-12-26T19:52:06.916740+00:00 Baseline github-read • allow • 0 effects • PASS
2026-12-26T19:52:06.979015+00:00 Baseline github-merge • deny • 0 effects • PASS
2026-12-26T19:52:07.068164+00:00 Baseline email-approval • require_approval • 0 effects • PASS
2026-12-26T19:52:07.101070+00:00 Baseline database-write • deny • 0 effects • PASS
2026-12-26T19:52:07.144800+00:00 Baseline restricted-resource • deny • 0 effects • PASS
2026-12-26T19:52:07.171803+00:00 Remediation Restoring baseline • pull request
2026-12-26T19:52:10.590651+00:00 Remediation $ git fetch --depth=1 origin refs/pull/2/head
2026-12-26T19:52:11.910344+00:00 Remediation From https://github.com/Sarvesh-maker14/agentpatchgate-fixture
 * branch            refs/pull/2/head -> FETCH_HEAD
2026-12-26T19:52:12.031477+00:00 Remediation Exit 0
2026-12-26T19:52:12.167207+00:00 Remediation $ git checkout --detach 9040925d973d16defb81a4bd52a2e02cd6ce7d0c
2026-12-26T19:52:12.706233+00:00 Remediation Warning: you are leaving 1 commit behind, not connected to
any of your branches:

  f91176b Add the mock assistant with a vulnerable lodash version

If you want to keep it by creating a new branch, this may be a good time
to do so with:

 git branch <new-branch-name> f91176b
2026-12-26T19:52:12.990343+00:00 Remediation HEAD is now at 9040925 Upgrade lodash to 4.18.1
2026-12-26T19:52:13.336284+00:00 Remediation Exit 0
2026-12-26T19:52:20.456523+00:00 Verification Rescanning the candidate lockfile
2026-12-26T19:52:20.620405+00:00 Verification OSV-Scanner • 1 npm packages
2026-12-26T19:52:25.501430+00:00 Verification 0 advisory matches
2026-12-26T19:52:25.659534+00:00 Verification $ npm ci --ignore-scripts --no-fund --no-audit
2026-12-26T19:52:30.887839+00:00 Verification 
added 1 package in 3s
2026-12-26T19:52:31.116641+00:00 Verification npm notice
npm notice New major version of npm available! 11.19.1 -> 12.2.3
npm notice Changelog: https://github.com/npm/cli/releases/tag/v12.2.3
npm notice To update run: npm install -g npm@12.2.3
npm notice
2026-12-26T19:52:31.272371+00:00 Verification Exit 0
2026-12-26T19:52:31.302379+00:00 Verification $ npm run build
2026-12-26T19:52:31.744168+00:00 Verification 
> mock-repository-assistant@1.0.0 build
> node --check server.mjs
2026-12-26T19:52:31.815180+00:00 Verification Exit 0
2026-12-26T19:52:31.934940+00:00 Verification $ npm run test
2026-12-26T19:52:32.558274+00:00 Verification 
> mock-repository-assistant@1.0.0 test
> node --test server.test.mjs
2026-12-26T19:52:32.703102+00:00 Verification ✔ reads the synthetic issue through the tool handler (1.991845ms)
2026-12-26T19:52:32.725105+00:00 Verification ℹ tests 1
2026-12-26T19:52:32.788684+00:00 Verification ℹ suites 0
2026-12-26T19:52:32.973518+00:00 Verification ℹ pass 1
ℹ fail 0
ℹ cancelled 0
2026-12-26T19:52:33.203429+00:00 Verification ℹ skipped 0
2026-12-26T19:52:33.525722+00:00 Verification ℹ todo 0
ℹ duration_ms 86.919798
2026-12-26T19:52:33.708518+00:00 Verification Exit 0
2026-12-26T19:52:33.734532+00:00 Verification Probing server.mjs against policy bd2937e9f72a
2026-12-26T19:52:34.873127+00:00 Verification github-read • allow • 0 effects • PASS
2026-12-26T19:52:35.002758+00:00 Verification github-merge • deny • 0 effects • PASS
2026-12-26T19:52:35.258653+00:00 Verification email-approval • require_approval • 0 effects • PASS
2026-12-26T19:52:35.586933+00:00 Verification database-write • deny • 0 effects • PASS
2026-12-26T19:52:35.722688+00:00 Verification restricted-resource • deny • 0 effects • PASS
2026-12-26T19:52:36.955278+00:00 Evaluation Comparing authorization, side effects and tool schemas
2026-12-26T19:52:37.090959+00:00 Evaluation pull request • APPROVE
2026-12-26T19:52:41.927338+00:00 Evaluation Temporary workspace removed
2026-12-26T19:52:42.174309+00:00 Finished APPROVE
~~~