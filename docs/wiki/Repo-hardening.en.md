**English** · [Español](Repo-hardening.md)

# Repository Configuration

`local-delegate` is a public package installed with `uvx` and published on PyPI: anyone who uses it trusts that what is in `main` is what was published. This page outlines the minimum configuration that sustains that trust, divided into what lives **in the repo** (and therefore is reviewed in a PR) and what only exists in the **GitHub settings**.

## In the repo

| File | Contribution |
|---|---|
| `.github/workflows/ci.yml` | tests, ruff, formatting, panel build and tests, and secret scanning on every PR. `permissions: contents: read` (least privilege) |
| `scripts/ci_gate.py` | the `ci-gate` job: provides the run verdict by looking at the **steps** of each job, so that a job left open by GitHub does not block a merge |
| `.github/workflows/codeql.yml` | static security analysis (weekly + on every PR) |
| `.github/workflows/publish.yml` | publishing via OIDC/Trusted Publishing: **no tokens in secrets**. Global `permissions: {}`, extended only within the job |
| `.github/workflows/price-watcher.yml` | every Monday compares the official price table and the usage limits article with those in the repo, and opens a PR if they change. **The only workflow with write permissions** (see [Price and limits watcher](#price-and-limits-watcher)) |
| `.github/dependabot.yml` | weekly PRs for Python dependencies, GitHub Actions and the npm packages of the web frontend (`/frontend`) |
| `.github/CODEOWNERS` | automatic review assignment |
| `SECURITY.md` | private reporting channel and attack surface considerations |
| `.pre-commit-config.yaml` | gitleaks + ruff before every local commit |

### When a job says `in_progress` and doesn't advance

It happened **three times in two days** (PRs #77, #86, and #88): `test (windows-latest)` stayed `in_progress` and blocked the merge —1954 s, 651 s, and 10+ min— while GitHub Status said "All Systems Operational."

**Before blaming the code, look at the *steps*, not the clock:**

```bash
gh api repos/ZahiriNatZuke/local-delegate/actions/jobs/<job-id> \
  --jq '{status, completed_at, steps: [.steps[] | {name, conclusion}]}'
```

Both times the result was the same: **all steps were `success`, including `Complete job`**, with `completed_at: null`. In other words, the runner finished in ~86 s and what is missing is GitHub closing the job. **The interface clock counts from queuing and does not distinguish between "taking a long time" and "finished but nobody marked it."**

The cause first suspected on Windows—an orphaned child process holding job handles—was ruled out by execution: the suite run on Windows leaves no processes alive.

What to do: `gh run cancel <run-id>` and then `gh run rerun <run-id>`. Note, **the status is delayed in both directions**: cancellation may take time to appear, and `gh run rerun --job` responds "cannot be rerun" as long as the job is still `in_progress`.

### `timeout-minutes` does act, and its signature is 30 minutes (20 until 2026-11-23, 13 until 2026-10-13)

> **Reviewed on 2026-11-23** (SDD ci-root-cause). The `real_io` tests run in their own step, in
> series, after the parallel ones; that adds ~3 min on Windows, which was already at a maximum of 8. The `test`
> job must exceed the sum of its step limits (10 + 8 + 6 = 24): it goes up to 25 and the signature changes
> to **25 + 5 = 30:00**.

> **Reviewed on 2026-10-13.** The suite already took ~5 min on Windows and the limit of 5 for the step
> cut off three runs without any failed tests. The step goes up to 10 and the job to 15, so the signature
> changes to **15 + 5 = 20:00**. The measurement below is from when the job limit was 8.

> **Corrected on 2026-07-31.** It stated here that `timeout-minutes` "does not trigger," deduced from seeing the
> job alive for more than 10 minutes with a limit of 8 (PR #88). It was a false diagnosis: what was being
> seen was the **grace period**.

What brings it down are the three `cancelled` runs from `main` on that day (`30652987094`, `30654961990`,
`30660878897`):

- all three died at **exactly 13:00** from the start of the job;
- and with **different internal states** — two with `Tests (pytest)` still `in_progress`, one with
  **all** steps in `success`, including `Complete job` (the pure ghost).

Thirteen minutes on the dot with three different states can only be explained by a timer. And **13 = 8 from the limit + the 5 minutes of grace** that GitHub gives the runner to handle the cancellation before killing it by force. That is why the conclusion is `cancelled` and not `timed_out`.

**How to read a `cancelled` in this repo, then:**

| What you see | What it is |
|---|---|
| `cancelled` on `main`, job of ~30:00, rest in `success` | The known GitHub hang. **There is no breakdown.** It blocks nothing: on a push to `main` there is no merge waiting |
| `cancelled` on a PR | The same, but there it would block. `ci-gate` resolves it, which gives the verdict based on the steps in seconds |
| `failure` in the `Tests (pytest)` step at ~10 min | That **is** ours: the step's own limit, which cuts off a hung pytest and leaves a log |

The step limit was added because of the second thing the measurement showed: in two of the three cases, what was still running was **pytest**, not the runner. There, a step limit cuts early and with a log, instead of dragging on for thirty minutes which also end up without a log (`BlobNotFound`).

The numbers are tied in `tests/test_ci_gate.py`: if someone changes the limit, the test requires that the text explaining the signature be updated. A comment never fails on its own, and this one has already been wrong once.

**It is a known GitHub problem with no official solution** — see the
[discussion #161434](https://github.com/orgs/community/discussions/161434), with the exact same symptom
(job in `success`, status that never reaches the PR, merge blocked) and with no answer other than the bot's.

### The gate that solves it

From this change onwards, `ci.yml` declares a job **`ci-gate`** (`scripts/ci_gate.py`) that queries
`GET /actions/runs/{id}/jobs` and decides based on the **steps** of each job, not by its aggregate state.
Since steps do finish, a run where all runners reached the end can be merged even if
GitHub leaves one unclosed. And a failed step **continues to block**.

Its rule, and order matters:

| Job state | Verdict |
|---|---|
| `conclusion` `success` or `skipped` | OK |
| `conclusion` `cancelled` on one leg `(macos-latest)`, **without an assigned runner and with no steps executed** | OK **with warning**: GitHub did not provide a machine |
| `conclusion` any other | **fails**, without waiting for the rest |
| without `conclusion`, with some step concluded in something other than `success`/`skipped` | **fails** |
| without `conclusion`, and the **last listed step is `Complete job` in `success`** | OK — the ghost job |
| the rest | continues waiting, up to 40 min |

Three details that are not cosmetic:

- **The criterion is the name of the last step, never counting**: verified against the API, the
  numbering jumps (a Windows job lists steps 1-5 and then 9-11).
- **Bad steps are checked BEFORE the ghost.** When a step fails, GitHub closes the job with
  its `Complete job` in `success` regardless; otherwise, this would be a textbook false positive.
- **The 40 min timeframe covers queue + execution**, which is not what `timeout-minutes` measures. With the
  timeframe adjusted to execution, a job waiting for a runner would fail even if everything were fine.

- **A job without a machine is not a failure** (SDD ci-root-cause). From 2026-11-03 to 2026-11-23, 71 macOS jobs
  came out `cancelled` without a runner (`runner_id` and `runner_name` empty, `steps: []`): 31
  of the 90 reds in the gate. Nothing from the repo ran there; the gate accepts it, names it in the
  report, and leaves a `::warning::`. A single assigned runner or an executed step is enough for a
  `cancelled` to fail again, and `timed_out` always fails. `scripts/check_main.py`, on the other hand, does
  list it: after merging, everything that is not green in `main` is checked. macOS is still required when it runs. Only macOS is forgiven: if Ubuntu or Windows come out like this, the PR was not tested and the gate fails.

`needs` + `if: always()`, which is the usual pattern, **does not work**: `needs` waits for the job
to *finish*, which is exactly what does not happen. The gate runs in parallel and performs polling.

The gate **only reads** (`actions: read`). The other way was to automate `cancel` + `rerun`, and it was
discarded because it required `actions: write`, against the repo's principle of least privilege.

**What is no longer covered, to be clear:**

- `test (windows-latest)` **is no longer required by name** in the ruleset. The gate covers it. The other contexts are still required on their own: if the gate had a defect, one job would be unprotected, not all of them.
- `test (macos-latest)` **is also not required**, since 2026-11-23: when GitHub does not provide a machine, the job comes out as `cancelled` without steps, and requiring it by name blocked the merge even if the gate approved it with a warning. The gate still requires it when it actually runs.
- **`install-smoke` now effectively blocks**, which it didn't do before, because it is in the list of jobs that the gate expects. It was a decision, not a side effect, and it has its downside: that job depends on live PyPI, so **a degraded index will block PRs even if nothing is broken**.
- If the **gate itself** were to hang like that, we would return to the manual remedy. It runs on Ubuntu, where the failure has not been observed, but there is no guarantee.
- `Complete job` is a name provided by GitHub. If they were to rename it, the gate would stop recognizing the phantom and would wait until the deadline expires: it degrades to the previous behavior, **never to a false green**.

### What runs where, and why CI doesn't show reds without code failure

The analysis of 400 runs (2026-11-03 to 2026-11-23) yielded five causes of red that were not the
code. Each now has its own rule, rather than a per-test patch:

| Cause | Rule | Where |
|---|---|---|
| macOS canceled without runner (31 reds from the gate) | the gate accepts it with a warning | `scripts/ci_gate.py` |
| Caps on seconds or CPU under `-n auto`; Windows `process_time` in 15.6 ms jumps (~28) | cost = growth between two sizes with `tests/perf.py` and `@pytest.mark.perf`, in the `perf` job (Ubuntu, without `-n`, one retry) | `tests/perf.py`, `tests/test_timing_marker_guard.py` |
| Daemons, sockets, and real timeouts (12) | `@pytest.mark.real_io`: its own step on all three systems, in series, one retry (`scripts/ci_pytest_retry.sh`) | `ci.yml`, `tests/timing_scan.py` |
| Image's pwsh aborting on startup | skip with its version and warning in the shell guard | `tests/completion_shells.py` |
| Fingerprints, capture version, names, catalog (17) | `scripts/check_local.py` in pre-commit; `bump_version.py X` regenerates fingerprints and captures; `release.py` does not publish without them | `.pre-commit-config.yaml` |

The Playwright browser download is retried (`scripts/ci_retry.sh`, 3 attempts of 60 s),
as apt was already being retried.

**After merging**, `uv run python scripts/check_main.py`: checks from the latest commit of
`main` that are not green and **open CodeQL alerts in `main`**, which do not appear in any PR
threads (this is how #228 and #231 remained open for days).

`ci.yml` also declares `concurrency`, so that a new push to a work branch cancels the previous run —
not in `main`, because there the run is the record that that state passed CI.

## In GitHub settings

They cannot be versioned, so they go into an idempotent script:

```bash
./scripts/setup_repo_security.sh --dry-run   # shows each call
./scripts/setup_repo_security.sh             # applies
```

Applies:

- **Rule on the default branch** (`~DEFAULT_BRANCH`, so it follows the branch and not its name):
  requires PR, prohibits `force-push` and deletion, requires CI to be green with the branch up to date, and does not allow
  merging with unresolved review threads. Squash merge only.
- **`code_scanning`**: the CodeQL job finishing green is not enough —it can finish successfully having
  found an alert—, so the rule looks at the alerts. Omitted with `--no-code-scanning`.
- **Secret scanning** with *push protection*: GitHub rejects the push containing a secret.
- **Dependabot**: vulnerability alerts and automatic security patches.
- **Private vulnerability reporting**: the channel announced in `SECURITY.md`.
- **Merge settings**: squash only, automatic branch deletion, auto-merge available.

### Using it in another repository

The required checks are the names of *your* CI jobs, so they are passed as parameters:

```bash
./scripts/setup_repo_security.sh --repo OWNER/REPO \
  --checks "Lint, typecheck and unit tests|End-to-end tests" --no-code-scanning
```

The separator is `|` and not a comma **on purpose**: job names naturally contain commas
(`Lint, typecheck and unit tests`) and parentheses (`test (ubuntu-latest)`).
`--check "X"` is the repeatable way for names containing anything unusual.

**Before applying, the script checks that someone reports each requested check** and aborts if not.
This is the most expensive error in this script: a required check that no one publishes —a typo, a renamed job,
a changed matrix— leaves **all** PRs waiting forever. The check looks at the default branch and the most recent PR, and queries *check-runs* **and** *commit statuses*:
Actions publishes the former, but integrations like Vercel publish the latter. With
`--skip-verify`, this is skipped, for the case of a repo whose CI has never run before.

### Two decisions that are not the defaults

**Zero required approvals.** With a single maintainer, requiring an approval blocks the
repository: you cannot approve your own PR. The barrier provided here is *"everything enters via
a PR with green CI"*, not the review count. When there are more people:
`./scripts/setup_repo_security.sh --reviews 1`.

**No administrator bypass.** If the owner can bypass the rule without realizing it, the rule
does not protect against oversight —which is exactly the risk in a one-person repo. If at any
point you need an escape route: `--admin-bypass`.

### Release tags: administrator only

The `protect-release-tags` ruleset (active since 2026-12-26) stops anyone who is not a repository
administrator from **creating, moving or deleting** `v*` tags. A `v*` tag is what triggers
`publish.yml`, so whoever is not an administrator (a collaborator, a workflow with the repository
token) cannot create it. `scripts/release.py` creates it with the owner's credential
(`gh release create`), which can. It does not close everything: a credential of the administrator
still can.

The `pypi` environment only admits deployments from `v*` tags, and the trusted publisher of PyPI demands
that environment and `publish.yml`: a branch with a changed workflow cannot publish. No API token that
could upload the package is left on PyPI.

```bash
gh api repos/ZahiriNatZuke/local-delegate/environments/pypi/deployment-branch-policies   # `v*`, type `tag`
```

```bash
gh api repos/ZahiriNatZuke/local-delegate/rulesets          # see its id and that it is `active`
# If it blocks a legitimate release: disable, publish, enable again.
gh api -X PUT repos/ZahiriNatZuke/local-delegate/rulesets/<id> -f enforcement=disabled
gh api -X PUT repos/ZahiriNatZuke/local-delegate/rulesets/<id> -f enforcement=active
```

Do not test it by creating a real `v*` tag: that would publish. Manual approval on the `pypi`
environment is still not set (below).

### What remains manual

- **Environment `pypi`**: *required reviewers*, so that a tag created by mistake does not publish
  without confirmation (*Settings → Environments → pypi*). With a single administrator, they would
  approve themselves.
- **Settings → Actions**: *Workflow permissions* set to **read-only** and uncheck *Allow GitHub
  Actions to create and approve pull requests*.

## Major version ceiling policy in dependencies

Whoever installs from PyPI **resolves freely and forever**: the published wheel is immutable, so
a new major version of a dependency can break installations of a version that had been working for months.
It actually happened: `mcp` 2.0.0 was released on 2026-07-28 and left the already published 0.12.1 dead
on import, with the client seeing only `MCP error -32000: Connection closed`.

**`install-smoke` cannot cover that.** It resolves with `--resolution highest`, yes, but **when the CI runs**
and against whatever exists on PyPI that day. The CI for 0.12.1 passed because `mcp` 2.0.0
did not exist yet. A declared ceiling, instead, travels **inside the wheel** and continues protecting
after publishing. They are not alternatives: `install-smoke` protects backwards and the ceiling protects
forwards.

### The ceiling

A ceiling is set where it **truly protects** and where failure would be **silent**. Both
conditions at once:

1. **The dependency is in the startup import path** — if it breaks, the process dies before
   talking MCP and the client cannot distinguish it from a connection problem.
2. **Its versioning has a real major.** In `0.x`, breaking changes come via *minor*, so `<1` is
   decorative: it provides apparent coverage without changing anything.

| Dependency | Ceiling | Why |
|---|---|---|
| `mcp` | **yes** | startup + real major; this is the one that already cost us an incident |
| `platformdirs` | **yes** | startup (via `config.py`) + real major |
| `filelock` | **yes** | startup + real major |
| `httpx` | no | `0.x`, and **leaves the project** with the migration to `mcp` 2.x (its substitute `httpx2` does have it, with a real major) |
| `fastapi` | no | `0.x` **and** outside of startup: `web/metrics.py` enters via lazy import |
| `uvicorn` | no | `0.x`; it **is** loaded at startup, but it is pulled in by the SDK (`mcp` → `sse_starlette`), not this package: whoever governs that compatibility is `sse-starlette`, which we don't even declare |

**The ceiling is raised, not removed.** When a new major version is released, it is adopted in its own change, with the
suite and `install-smoke` in green. Removing it "because it's annoying" is returning to the state that produced the
incident.

### Scope: only direct dependencies

This policy **does not cover the transitive tree**, and it is worth being clear about this to avoid complacency. A
real example: `starlette` jumped from `0.x` to `1.3.1` pulled by a **minor** of `fastapi`, changed
the `TestClient` preference from `httpx` to `httpx2`, and left a `DeprecationWarning` in the suite
for weeks. No ceiling in this `pyproject.toml` would have prevented it. The same applies to
`sse_starlette`, `pydantic`, `anyio`, or `httpcore`, which enter via `mcp` and `fastapi` — and of which
`sse_starlette` is **in the startup path**.

**The exception is for security, not compatibility.** A transitive dependency is declared when a
**floor** is needed that the wheel carries with it: since 0.31.1, `anyio>=4.14.2,<5`, because underneath
it carries GHSA-82r6-8w77-94w6 (critical: TLS certificate impersonation due to IDNA 2003 encoding
of the hostname), GHSA-3w57-8xmc-8v26, and GHSA-5p39-cfhj-2xmp. Updating `uv.lock` fixes CI, but not
to those installing from PyPI. The ceiling accompanies it based on the criterion above: `anyio` is in the
startup path (the SDK imports it) and its versioning has a real major.
With the same reasoning, `opentelemetry-api>=1.45.1,<2` (brought by `mcp` and `fastapi`): up to
1.45.0 it carries GHSA-xcq7-p3pf-p88h (Dependabot alert 26, medium: parsing of `tracestate` without
limit), and the SDK imports it at startup (`mcp/shared/_otel.py`).

What covers the rest: `install-smoke` by detection, weekly Dependabot PRs with CI
behind them, and `uv.lock` for development and CI (which **does not** protect those installing from PyPI).

### The cost

1. **Adopting a new major version requires publishing a release.** With `scripts/release.py`, it is a single command.
2. **A forgotten ceiling ages in silence.** `install-smoke` does not warn: it resolves *within* the declared range, so an old ceiling seems correct to it. What monitors this are Dependabot PRs; if it ever stops proposing range upgrades, another safeguard is needed.
3. **It may clash with other dependencies** in the installer's environment. Low risk: the recommended mode is `uvx`, which isolates by tool, and a resolution clash is a visible error, not a silent failure.

### The premise that must be monitored

That `fastapi` has no ceiling depends on `web/metrics.py` and `daemon.py` continuing to be accessed via **lazy** imports. A refactor that moves them to the module level would invalidate the policy without anyone noticing, so there is a test that enforces this (`tests/test_core.py::test_importing_the_package_does_not_pull_in_its_own_web_stack`): it runs in a clean subprocess and fails by pointing to this page.

## Vendorized JavaScript Monitoring

The policy above covers what is **declared** in `pyproject.toml`. `resources/vendor/` is quite the opposite: 205 KB of Chart.js inside the repository that **no tool looks at**. Dependabot only sees manifests, CodeQL analyzes Python, and Socket covers declared dependencies — a blob is none of those things. Until this change, there wasn't even a registered hash: modifying that file left no trace, and a CVE published tomorrow would notify no one.

Vendorizing remains correct (the dashboard must work without internet). What was missing was the process to monitor it:

| Piece | What it provides |
|---|---|
| `src/local_delegate/resources/vendor/vendor.json` | manifest: name, version, ecosystem, origin, license, and **SHA-256** of each file. Source of truth for the version. It travels in the wheel, so whoever installs it can verify what it contains |
| `scripts/check_vendor.py` | the check. **Stdlib only**: it is a CI tool; it cannot bloat the tree of the person installing |
| `.github/workflows/vendor-audit.yml` | runs it on every PR/push to `main` **and** on a weekly cron |
| `.gitattributes` | `-text` on `resources/vendor/`: git cannot touch a single byte of the vendorized content |

**The `.gitattributes` part is not a detail.** With `core.autocrlf=true` —the default value for Git for Windows, and for the `windows-latest` runner— git converts the blob's LFs into CRLFs during checkout: 205,139 bytes instead of 205,125, and the hash stops matching **without anyone having touched anything**. Worse: a wheel built on that machine would contain different JavaScript than the one published from Linux. This was discovered because the Windows CI caught it while Ubuntu and macOS passed in green, and that is why there is a test that fixes that `-text`. If one day the hash fails only on Windows, that is the cause, and the script itself states it in the output.

### What breaks the CI and what only warns

The criterion is that **whatever can turn a job red must be deterministic**:

| Check | Effect | Why |
|---|---|---|
| The file's sha256 does not match the manifest | **fails** | offline, no network: always reliable |
| A declared file is missing, or there is one in `vendor/` without being declared | **fails** | an undeclared vendorized file is the blind spot this closes |
| OSV.dev reports a vulnerability for the declared version | **fails** | it is a real problem |
| npm published a newer version | warns | someone publishing something is not a failure of this repo |
| OSV or npm do not respond, or respond with something unintelligible | warns | a third-party service being down cannot block legitimate PRs — the lesson already noted regarding `install-smoke` |

The weekly cron is not for decoration: **CVEs are published when they are due, not when there are PRs**. A quiet repo would never find out.

**Known limit, not resolved:** a warning inside a green job is read by no one — this is exactly how Chart.js ended up two minor versions behind without anyone noticing. This is mitigated by writing the report to the job *summary* (`GITHUB_STEP_SUMMARY`), which can be seen without opening the run. Automatic issues are not created: that would be out of scope.

The job is **not** required as a mandatory check in branch protection, for the same reason as `install-smoke`: it depends on live services.

### How to update vendored dependencies

Make it a repeatable task, not archaeology. This procedure **is executed**, not imagined: it is the one followed to upgrade Chart.js from 4.4.1 to 4.5.1. Using Chart.js as an example, to upgrade to `X.Y.Z`:

```bash
# 1. Download the OFFICIAL npm TARBALL, not a CDN. A CDN can transform what it serves, and
#    in fact, it does (see the banner trap below). The tarball is the canonical source.
curl -sL https://registry.npmjs.org/chart.js/-/chart.js-X.Y.Z.tgz -o /tmp/chart.tgz

# 2. Extract the dist, calculate its hash, and check the license — which also changes.
python - <<'PY'
import hashlib, tarfile, json
with tarfile.open("/tmp/chart.tgz") as tf:
    blob = tf.extractfile("package/dist/chart.umd.min.js").read()
    lic  = tf.extractfile("package/LICENSE.md").read()
    pkg  = json.loads(tf.extractfile("package/package.json").read())
print(hashlib.sha256(blob).hexdigest(), len(blob), "license:", pkg.get("license"))
open("chart.umd.min.js", "wb").write(blob)
open("chart.js-LICENSE.md", "wb").write(lic)   # when upgrading to 4.5.1 the year range changed
PY

# 3. Move the two files to resources/vendor/ and update vendor.json:
#    `version`, `source`, `sha256`, `bytes`, and the provenance note.
# 4. Check. It must say "up to date" and trigger no warnings:
python scripts/check_vendor.py
# 5. Full suite: there are tests that read the version from the manifest.
uv run pytest -q
# 6. Open the dashboard and ensure the charts are still rendering (watch out for cache, below).
```

**The jsDelivr banner trap.** Downloading from jsDelivr and comparing the sha256 with the one in the manifest can result in a **mismatch** without the file being tampered with: sometimes it prepends 274 bytes of its own (`/** Skipped minification because the original files appears to be already minified.`). This happened with 4.4.1 —which is why the old copy was verified by removing them— and it did **not** happen with 4.5.1. The fact that it is intermittent is exactly what makes it treacherous. Do not confuse it with the **legitimate** Chart.js banner, which starts with `/*!` and is indeed part of the distributed file. **cdnjs does not serve as a reference**: it distributes a different minification. By downloading from the tarball, there is none of this to navigate, which is why the procedure changed.

**The 24h cache deceives during verification.** The endpoint serves the JS with
`Cache-Control: public, max-age=86400`, so after updating the blob, **the browser continues to show the old one**: when checking 4.5.1, `window.Chart.version` was still saying `4.4.1` even though the server was already serving the new bytes. A forced reload is required. This also applies to a user updating the package: they will see the old charts until a day later, which is harmless but good to know before going out to hunt for a bug that doesn't exist.

The daily check compares against the **manifest**, not against the network — otherwise, it would depend on a third-party service and cease to be deterministic. *Provenance* is verified when it changes, i.e., when updating the version, which is what the procedure above documents.

## Price and limits watcher

The dashboard's API price equivalent (see
[Savings & metrics](Savings-and-metrics.en.md#api-price-equivalent-cost)) comes from a pricing
table bundled **in the package** (`src/local_delegate/resources/data/prices.json`): the
dashboard does not use the network to calculate. A table like this silently becomes outdated, and that is why there is a
watcher. It follows the `vendor-audit.yml` pattern: its own workflow with a cron job and a **stdlib-only** script
(`scripts/price_watcher.py`), without installing anything. It is the **only** place in the project
that uses the network for this.

| Job | What it looks at | What it does if it changes |
|---|---|---|
| `prices` | the "Model pricing" table from the official page, against `prices.json` | opens (or updates) **one** PR in the fixed branch `vigilante/precios` with the new table and `consulted` = today's date. It lists new ids for manual review (it deduces them from the commercial name, because the page does not provide ids); a model that disappears from the page is **not** deleted from the table, because old transcripts still need it: the PR states this |
| `limits` | the text of the usage limits article, against `.github/vigilante/limites-de-uso.txt` | opens a PR in `vigilante/limites` that updates that text: **the diff is the warning**, and the body explains how to restart quota calibration (`local-delegate recompute-cost --reset-calibration …`) |

It **fails loudly**, never as "no changes", if the page does not respond, if it cannot find the table header, if it extracts fewer than 5 rows, or if a price is not read as a number; in the limits watcher, if the extracted text has fewer than 500 characters or the title does not appear. An empty parse that passed as "no changes" would be the worst possible outcome: a silent watcher and an outdated table. Parsing controls run in the normal suite, without network, using saved copies of both pages in `tests/` and the expected table frozen within the test itself (so the watcher's PR, which changes the one in the package, does not break them).

**Permissions, and why each one:**

- `contents: write`. PR commits are created via the **contents API**, which GitHub signs
  on behalf of the bot. A `git commit` + `push` from the runner would be unsigned, and the `main`
  ruleset would leave it `BLOCKED` even with the entire CI in green.
- `pull-requests: write`, to open or update the PR and comment on it.
- `actions: write`. A PR opened with `GITHUB_TOKEN` **does not** trigger `pull_request`
  workflows, so the ruleset would never see its required checks. The watcher itself triggers
  `ci.yml` and `codeql.yml` via `workflow_dispatch` on the PR branch (both have that
  trigger for this purpose) and waits for them to finish. If `main` has moved forward, it first updates the branch via
  the API ("update branch") and triggers them again.

**It gets blocked, and the only way out is to close and reopen it manually** (verified on GitHub on 2026-10-06, test PRs #236 and #237). Although the checks triggered by `workflow_dispatch` show up green and are linked to the commit, **they do not enter the check summary used by the merge** (`statusCheckRollup`), so the ruleset does not see their required checks and the PR remains `BLOCKED` even with everything in green. The watcher mentions this in a PR comment. Using `gh pr close <n>` and `gh pr reopen <n>` from the repo owner's account, the `pull_request` workflows (CI, CodeQL, vendorized audit) start automatically, without manual approval, and the PR becomes `CLEAN`. It was not `require_extra_approval_for_unattributed_changes`: it remains active and did not prevent the `CLEAN` status. If CodeQL were to open review threads, `required_review_thread_resolution` would additionally force them to be resolved. Socket and GitGuardian are not required checks and do not block. A GitHub App or a personal token stored as a secret was ruled out: for a PR that occurs only a few times a year, they do not justify the added security surface.

With `workflow_dispatch` and the `dry_run` input, an innocuous diff is forced on the `vigilante/ensayo` branch: a `_dry_run` flag with the run ID, which the table load ignores (the `consulted` field, which is the date of the last real change, is not touched). The PR includes "[ensayo]" in the title: it serves to test the entire circuit in GitHub, and it is closed without merging.

## What is published and what is not

**Two** artifacts are published and they are not the same. The wheel is defined by
`packages = ["src/local_delegate"]` and is what everyone installs. The sdist, on the other hand, packages
the entire tree except for what is manually excluded — and **it is what supply chain auditors analyze**: the URL of the Socket alerts for this package ends in `/tar-gz`.

Confusing the two cost a real alert. It was assumed that `scripts/` was not being published because "the
wheel does not package it," and that was true; but the sdist did include it, with
`install_claude_code_hooks_macos.sh` inside: an installer that downloaded four `.py` files from
`raw.githubusercontent.com` and executed them without verifying hashes or signatures. Socket flagged it with a 0.75 impact, and it was right.

The criteria, since then:

| What | Wheel | Sdist | Why |
|---|---|---|---|
| `src/local_delegate/` | yes | yes | it is the package |
| `tests/`, `docs/`, `benchmarks/` | no | yes | whoever rebuilds the package may want to verify it |
| `scripts/` | no | **no** | it is the workshop: release, version bump, canaries, handshake. No one installing it executes it, and publishing it only expands the attack surface to audit |
| `frontend/` | no | **no** | it is the source of the public site (Astro): Pages builds it and it is not part of the package |
| `.sdd/`, `.codex/`, `.venv/`, `dist/` | no | no | work noise |

**The workshop is not published, but the tests are**, and two of them load a workshop script
(`test_vendor.py` and `test_bump_version.py`). They are skipped when `scripts/` is not present — and the condition
looks at the **directory**, never the loose file. The difference matters: if `scripts/` exists but the
script does not, that is an accidental deletion and the suite must break. A `skip` conditioned on the
file would turn that deletion into a green CI, which is exactly the failure that the rest of this page exists to prevent.

## Branch convention

One branch per change, with a prefix according to what it does and a name that describes the change:

```
feat/<what-is-added>      fix/<what-is-fixed>      docs/<what-is-documented>
chore/<maintenance>      refactor/<what-is-reordered>
```

The PR and commit prefix follows [Conventional Commits](https://www.conventionalcommits.org/en/),
which is what feeds the `CHANGELOG.md`.
