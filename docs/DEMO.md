# RepoMind placement demo

## Prepare in advance

Use a fresh PowerShell window at the repository root with Docker Desktop, Edge, Node 24.11+, the existing migrated QA project, cached models and installed [web](TESTING.md) and [MCP](INTEGRATIONS.md) packages. For a fresh machine follow the Phase 6 setup in Testing first. Leave the main project in a separate shell.

```powershell
$env:COMPOSE_PROJECT_NAME="repomind-p6"
$env:COMPOSE_FILE="compose.yaml;compose.fixtures.yaml"
$env:RM_WEB_PORT="15176"
$env:RM_API_PORT="18006"
$env:BROWSER_CHANNEL="msedge"
# For stale QA images only, run python infra/compose.py build api web
python infra/compose.py --profile semantic --profile assistant up -d --no-build --wait --wait-timeout 200
python infra/smoke.py

# Optional live GitHub walkthrough. Skip this command when offline.
node web/demo.mjs
```

The optional last command runs headless against QA. It creates a new account and snapshot, prints the actual commit and SDK checks, and refreshes screenshots in `.local/demo9`. The password stays in memory. Existing users and repositories are untouched. The SDK uses a temporary grant on that snapshot and the script revokes it in a finally block. The QA records persist. GitHub access, rate limits, upstream changes and local inference speed can affect the run.

## Walk through the evidence

1. For a live presentation, register a separate demo account at [QA](http://127.0.0.1:15176/register) and sign in. Add `https://github.com/pallets/itsdangerous`, start ingestion on main, analyze the snapshot and build the hybrid index. Prepare this once and select that snapshot again during the interview.
2. Search BM25 for `TimestampSigner`. Open a hit and return to evidence. In Analysis open Graph, choose imports and trace dependencies from `timed.py` to the signing code. Explain which edges are inferred.
3. Ask “What does get_timestamp() return?” Open the citation. In the recorded run the source observation showed integer Unix time at [lines 29–33](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/timed.py#L29-L33) in 8.80 s.
4. Investigate this authored issue. “TimestampSigner.unsign raises SignatureExpired when verifying an older value. Which age check rejects it?” The run produced two candidate branches in 9.62 s. Inspect [lines 139–158](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/timed.py#L139-L158). Both tasks' cited text matched the stored commit. A small local model may abstain or misinterpret the code.
5. Paste this authored proposal into Change review, including the trailing newline. It would reject a signature exactly at the age limit. Check the line and indentation if main has changed.

```diff
--- a/src/itsdangerous/timed.py
+++ b/src/itsdangerous/timed.py
@@ -141 +141 @@
-            if age > max_age:
+            if age >= max_age:
```

6. Run review and expand the file. The recorded static checks flagged validation and missing tests, with two potential consumers and incomplete symbol evidence. Discuss testing just below, at and above the limit. No patch was applied or published.
7. Show the SDK output from preparation. It found a symbol, searched, read source, inspected dependencies and analyzed impact. Wrong scope and invalid ranges were denied. Open **Results** and compare recall with latency. See [measurement scope](TESTING.md).

## Offline fallback

With images, fixtures and models already available, use the same QA environment and startup above. Skip the live GitHub command. Register or sign in at [QA](http://127.0.0.1:15176/register) in a separate browser profile. Under Add repository select approved local source `project`, branch `base`. Analyze and index, search for `tax`, follow the import from `billing/orders.py` and review this fixture instead. Use the saved public screenshots for the assistant segment.

```diff
--- a/billing/rates.py
+++ b/billing/rates.py
@@ -1 +1 @@
-def tax(price):
+def levy(price):
```

Stop QA from the same shell with `python infra/compose.py --profile semantic --profile assistant stop` to retain volumes.

## Recorded Edge views

The 17 December replay used the same public commit. [Mobile search](screenshots/mobile-search.png) shows the new vectors and [pinned source](screenshots/source.png) shows the expiry guard. These timings describe one local run. Public issues and PRs can change or fail screening. Use the authored text above for a repeatable presentation.

[Workspace](screenshots/workspace.png) · [Source observation](screenshots/ask.png) · [Investigation](screenshots/investigate.png) · [Results](screenshots/results.png) at 1440 × 960 and [mobile results](screenshots/mobile-results.png) at 390 × 844. Source excerpts are from ItsDangerous by Pallets under the [BSD 3-Clause license](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/LICENSE.txt).
