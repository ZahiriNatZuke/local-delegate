**English** · [Español](Publishing.md)

# Publishing / release process

## Versioning

SemVer. Each release: version bump in `pyproject.toml`, `uv.lock` and **both** versions of
`server.json` (`version` and `packages[0].version`), entry in `CHANGELOG.md`, and tag `vX.Y.Z`.

`tests/test_release_metadata.py` checks that all four match in each PR, and again via the
`check-version` job before publishing anything: forgetting the `server.json` bump would only be noticed
once PyPI already has the version, and on PyPI, you cannot overwrite.

## One tag publishes to both sites

`publish.yml` is triggered by the `v*` tag and chains three jobs:

```
check-version  →  pypi  →  mcp-registry
(tag == pyproject == server.json)   (Trusted Publishing OIDC)   (mcp-publisher login github-oidc)
```

Neither publisher uses secrets: PyPI trusts the workflow's OIDC (Trusted
Publishing) and the MCP registry validates the `io.github.ZahiriNatZuke/*` namespace against that same
token. `mcp-registry` runs **after** `pypi` and waits for PyPI to serve the version, because the
registry checks that the package exists and that its README contains the line `mcp-name:` before
accepting the descriptor.

Single PyPI requirement (once): configure a *trusted publisher* for the
`local-delegate-mcp` project with:

| Field | Value |
|---|---|
| Owner | `ZahiriNatZuke` |
| Repository | `local-delegate` |
| Workflow | `publish.yml` |
| Environment | `pypi` |

Then, to publish a new version:

```bash
# 1. close the `## [Unreleased]` section of the CHANGELOG with the version and date, and bump.
#    `bump_version.py` touches all FOUR places at once and regenerates the lock: getting four
#    things right manually is exactly what failed in 0.8.1, where the lock fell behind.
#    From the SDD ci-root-cause, it also ALWAYS regenerates what depends on the version: it joins
#    today's fingerprint of each hook to the "after" set of adoption measurements
#    (`scripts/data/hook_hashes_after.json`; only adds, never removes) and remakes the two captures
#    of the README against the tree metrics app. It requires Playwright (`uv sync --group ui` and
#    `uv run playwright install chromium`); `--no-capture` skips it intentionally.
uv run python scripts/bump_version.py X.Y.Z
uv run python scripts/bump_version.py --check     # all four declare the same
uv run python scripts/check_local.py             # fingerprints, capture, names, and catalog up to date

uv run ruff check .
uv run ruff format --check .
uv run pytest -q          # test_release_metadata.py validates the full bump
uv build

# 2. the bump enters via PR (main is protected) and waits for ci.yml to turn green
gh pr create --title "chore: release vX.Y.Z" --fill
gh pr merge --squash

# 3. only then does it publish; one command does the rest
git checkout main && git pull
uv run python scripts/release.py X.Y.Z --dry-run   # checks and shows the plan
uv run python scripts/release.py X.Y.Z

# 4. verify both publications
uvx --from local-delegate-mcp==X.Y.Z local-delegate --help
curl -s "https://registry.modelcontextprotocol.io/v0/servers?search=io.github.ZahiriNatZuke/local-delegate" | jq '.servers[] | select(._meta."io.modelcontextprotocol.registry/official".isLatest) | .server.version'
```

## SBOM and attestations of every release

Since 0.58.0, `publish.yml` leaves the proof of what was published and where it came from:

- **CycloneDX 1.5 SBOM** of the runtime dependencies, generated from `uv.lock` with
  `uv export --format cyclonedx1.5 --frozen --no-dev` (no new project dependencies). It is attached
  to the GitHub Release as `local-delegate-mcp-X.Y.Z.cdx.json`.
- **CycloneDX 1.5 SBOM of the web panel** that travels inside the wheel (from 0.59.0), made by
  `scripts/panel_sbom.py`: the npm packages it is built with, read from `frontend/pnpm-lock.yaml`
  without installing anything, plus Chart.js and the Jost font, which are copied into the repository.
  It is attached as `local-delegate-mcp-panel-X.Y.Z.cdx.json`.
- **Signed attestations**, made with the workflow's OIDC identity, over the wheel and the sdist: the
  build provenance and each SBOM.

To check a file downloaded from PyPI or, from 0.59.0, from the GitHub Release (in the 0.58 series the
wheel and the sdist of the Release are a separate local build, not signed):

```bash
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate \
  --predicate-type https://cyclonedx.org/bom
```

The job that runs the build (`pypi`) can only read the repository: signing and writing to the
Release belong to the `attest` job, which receives the same files that were uploaded to PyPI and attaches
them to the Release, which starts empty: until `attest` ends it has no files. pnpm runs apart, in `panel-sbom`, with
no access to the PyPI token, and PyPI waits for it. If
`attest` fails, the version is already on PyPI and the job can be rerun on its own;
`tests/test_publish_workflow.py` checks that those steps stay in the workflow, with the actions
pinned by commit.

## The plugin mod is generated in each build

`register.js`, the hooks module of the Claude Code plugin mod, **is not versioned**
(`.gitignore`): `scripts/build_mod.py` assembles it from `mod/*.js`. To ensure no wheel is released without
it, the hatchling hook in [`hatch_build.py`](../../hatch_build.py) calls the same `build()` in
**every** wheel build: `uv build` (and therefore `release.py` and `publish.yml`), `uv tool install .`,
`pip install .`, and the wheel built from the sdist. The sdist does not include `scripts/`, but it does include
`build_mod.py` in its root as `_build_mod.py`, which is what the hook needs to regenerate it.

- **There is no step to remember** before `uv build`. `publish.yml` also checks, before uploading
  anything to PyPI, that the wheel carries `register.js` with its pieces.
- **The source tree** (for `claude plugin validate|test` or `--plugin-dir`): the `uv sync` editable
  also writes it, and `[tool.uv] cache-keys` ensures uv rebuilds when `mod/**`, `hatch_build.py`, or `build_mod.py` change. If you deleted `register.js` manually, uv won't notice:
  `uv run python scripts/build_mod.py` remakes it (which is what the CI `plugin` job does).
- **Installing the code without publishing**: `uv tool install --force --reinstall --no-cache ".[llamaswap]"`
  remains the safe way to ensure uv does not reuse an old wheel from the cache.

## `scripts/release.py`

A single command for the entire release: builds, creates the **GitHub Release** as a draft with notes pulled from the `## [X.Y.Z]` section of `CHANGELOG.md` and creates the tag — which is what triggers `publish.yml` → PyPI → MCP registry. `publish.yml` attaches the wheel, the sdist and the two SBOMs, already signed, and **publishes the Release as its last step**. So it works with the *immutable releases* of GitHub, where a published one cannot be touched any more, and if something fails halfway no half version is seen: the draft stays, and running the failed jobs again is enough. A new run over one already published only checks that it is complete.

It exists because manual tagging left out a step that had to be remembered every time: creating the Release, **which `publish.yml` does not create**.

It aborts before touching anything remote if: the version does not follow the `X.Y.Z` format; `pyproject.toml` or either of the two `server.json` files do not declare it; you are not on `main`; local `main` and `origin/main` differ; the tag or the release already exist; or the `CHANGELOG.md` does not have its section. **PyPI is immutable**: publishing incorrectly cannot be undone; it can only be covered up by another version.

It is a local script and not a GitHub Action on purpose: it creates the tag using your credentials and that is why it triggers `publish.yml`. A tag pushed by a workflow using the `GITHUB_TOKEN` would not trigger anything — GitHub blocks it to prevent loops between workflows.

**When verifying, watch out for the cache**: the simple index and the package JSON are served via different paths and **either of them can lag behind** for a few minutes. Checking too soon shows the old version and makes it look like the release failed. This happened in both directions: with 0.12.2, the index brought the newly published 0.12.1, and with 0.13.0 it was the opposite — the index was already serving the new one while the JSON was still announcing the previous one. Wait a couple of minutes and repeat with `--refresh`.

**The README capture is regenerated with the bump**, because the image shows the version badge: `bump_version.py X.Y.Z` remakes it for both themes, and `release.py` refuses to publish if the manifests or the hook fingerprints are not from that version. The manual steps below are for regenerating it without bumping the version. And it doesn't depend on you remembering: `docs/assets/dashboard.json` declares which version was used to generate it and `tests/test_capture.py` compares it with `pyproject.toml`, so **the bump PR fails until you regenerate it**. Previously, this was only requested verbally, and out of 25 releases, only 5 regenerated it — 0.16.0 was published with the badge saying `v0.15.0`.

**Capture against the repo, not against the daemon**, which serves whatever version is installed and, after the bump, is no longer the one in the tree. And `local-delegate serve --port 9494` **is not valid** —it is a singleton and the lock is held by the 9393 daemon—, just like `python -m local_delegate.web.metrics`, which tries to bind to that same port and does not accept another. You must only mount the metrics app:

```bash
# in one terminal
uv run python -c "import uvicorn; from local_delegate.web import metrics; \
uvicorn.run(metrics.app, host='127.0.0.1', port=9494)"

# in another
uv run python scripts/dev/capture_dashboard.py --url http://127.0.0.1:9494/
uv run python scripts/dev/capture_dashboard.py --url http://127.0.0.1:9494/ --theme light
```

There are **two captures**: `dashboard.png` in dark theme (the usual one, with the name linked by other sites) and `dashboard-light.png` in light theme, which the README serves via `<picture>` to those who have the system in light mode. The script sets `color_scheme` according to `--theme` (defaulting to `dark`): since 0.39.0, the panel follows the system theme and headless Chromium presents itself as light, so between 0.39.0 and 0.46.0, the README capture came out light. Each manifest saves its `theme` and `tests/test_capture.py` checks both.

The script writes the PNG **and** its manifest. Even if you capture against the daemon, nothing slips through: the manifest records the old version—the one the image actually shows—and the test continues to fail.

It uses deterministic example data, so it does not publish your real activity; the README footer declares this, and that footer is part of the deal.

`publish.yml` uses `uv publish --check-url https://pypi.org/simple/`, so re-running on an existing tag is idempotent (it skips what has already been uploaded).

The registry descriptor preserves `stdio` transport because it describes how the package runs on any host; the local HTTP daemon is an additional operational mode.

**The native wiki is no longer touched manually.** `.github/workflows/wiki.yml` synchronizes it on every push to `main` that changes `docs/wiki/**`, so it documents what is in `main` and not the latest published version: tying it to the tag would leave it outdated between releases.

Two consequences worth keeping in mind:

- **The wiki is a generated artifact.** Editing it from the GitHub website is of little use: the next push to `docs/wiki/` overwrites the page, and any page deleted from the repo disappears from the wiki.
- **Links are rewritten upon publishing.** `scripts/sync_wiki.py` converts those originating from `docs/wiki/`—`../recipes/...`, `../../README.md`—into absolute repo URLs, because the tree they point to does not exist in the wiki. Links between sibling pages are left relative on purpose, which is what maintains navigation within the wiki.

You can see what it would do, without writing anything, with `uv run --no-project python scripts/sync_wiki.py --check`.

## Official MCP Registry

This is done by the `mcp-registry` job in `publish.yml`; **nothing needs to be run manually**. If the descriptor ever needs to be published outside the workflow (a `server.json` correction without a new package version), use the
[`mcp-publisher`](https://github.com/modelcontextprotocol/registry/releases) binary:

```bash
mcp-publisher login github     # device-code auth (authorize in the browser)
mcp-publisher publish          # publishes server.json (from the repo root)
```

- The `name` is `io.github.ZahiriNatZuke/local-delegate` (authentication via GitHub).
- **PyPI↔registry verification:** the README published on PyPI includes the line
  `mcp-name: io.github.ZahiriNatZuke/local-delegate` (HTML comment at the beginning of the README).
- The `description` in `server.json` must be **≤ 100 characters** (validated by the registry).

## CI

[`ci.yml`](../../.github/workflows/ci.yml) on every push/PR:

| Job | What it does |
|---|---|
| `lint` | `uv lock --check`, `ruff check`, `ruff format --check` and `node --check` of the dashboard `<script>` |
| `test` | `pytest` on a **three-system matrix** (ubuntu, windows, macOS): paths, inter-process locks, and ctypes behave differently on each |
| `install-smoke` | the **only** one that does not use `uv.lock`: builds the wheel, installs it with free resolution, and requires an MCP handshake. It catches major dependency changes that break the import |
| `plugin` | `claude plugin validate --strict` and `plugin test` of the plugin on all three systems, with the minimal CLI; builds sdist and wheel (from the sdist) and requires the wheel to include `register.js` with its components even if the sdist does not carry them |
| `secrets` | gitleaks |

Additionally, in its own workflows: [`codeql.yml`](../../.github/workflows/codeql.yml) (static analysis, also on a weekly cron) and [`vendor-audit.yml`](../../.github/workflows/vendor-audit.yml), which monitors vendorized JavaScript —integrity, CVEs in OSV, and published version— on every PR and on cron. Details for both can be found in [Repo hardening](Repo-hardening.en.md).
