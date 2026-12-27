# Vendor security questionnaire

> **DRAFT — pending maintainer review; not legal advice.**

Product: `local-delegate` (PyPI package `local-delegate-mcp`), an MIT-licensed tool that the customer
installs and runs on its own machines. Prepared by: `[Maintainer]`. For: `[Customer]`.

Paths are relative to the repository root. "No" means the control does not exist today.

## 1. Company and product

| Question | Answer | Backing |
| --- | --- | --- |
| What is delivered? | Software that runs on the customer's machines. It is not a hosted service. | `README.md`, `docs/wiki/Architecture.en.md` |
| Who maintains it? | One person, in their spare time. No SLA. | `SECURITY.md` |
| License | MIT. | `LICENSE` |
| Security certifications (SOC 2, ISO 27001 or similar) | No. | — (a fact about the maintainer; no file can show it) |
| Cyber insurance | No. | — (a fact about the maintainer; no file can show it) |
| Formal security training or background checks for staff | No. There is no staff beyond the maintainer. | `SECURITY.md` |

## 2. Data handling and privacy

| Question | Answer | Backing |
| --- | --- | --- |
| Does the maintainer receive or store customer data? | No. We found no code that sends telemetry or analytics to the maintainer. A vulnerability report contains what the reporter chooses to send. | `docs/wiki/Security.en.md`, `SECURITY.md` |
| What other outbound connections does it make? | None of these carries delegated content: PyPI (`doctor`, `update`), the GitHub API (`doctor --online`), downloads from GitHub and Hugging Face (`setup`) and the model catalog of the chosen provider (`install --provider`). Those services see the usual request metadata, such as the IP address. An installed extension runs inside the program and receives the events of each call. | `docs/wiki/Security.en.md` (other outbound connections), `docs/wiki/Extensions.en.md` |
| Where is delegated content processed? | By the backend the customer configures, local by default. If it is remote, the content travels there. | `src/local_delegate/config.py`, `docs/wiki/Security.en.md` |
| Does content reach a third-party AI provider? | The tool's answer returns to the customer's AI client, so that client's model provider receives it. A remote backend, if configured, receives the delegated content. | `docs/wiki/Security.en.md` |
| What is logged? | Per call: time, package version, tool, model, sizes and token counts, duration and timings, outcome and error codes, the cost the backend reports, file path (when a file is read), backend host, origin machine (its name, or its IP address when another machine uses the daemon), client, call and job identifiers, client-side attribution (such as the calling model, agent type, effort, a session key and a hashed project identifier) and, with an authentication extension, the user. The input text and the answer are not written. When a fallback model answers, up to 160 characters of the error message of the backend that failed are kept: known secret formats are masked, and a backend may quote part of the request in its message. Local state files next to the log also keep file paths and project folder names and paths. An off-by-default dump option does write generated text, and the optional Claude Code plugin writes short-lived temporary files with text it passes to a tool. | `src/local_delegate/server.py` (`_log_event`, `_dump_chunk_notes`), `src/local_delegate/resources/hooks/hook_common.py`, `docs/wiki/Configuration.en.md` |
| Retention and deletion | The logs are local files. The usage log, the hook telemetry and the dump option (both off by default) and, on macOS, the output files of the service are not deleted automatically; the customer deletes them. The daemon error log rotates and some state files are pruned. A remote backend may keep its own logs, which this project does not control. | `docs/wiki/Security.en.md`, `src/local_delegate/daemon.py` |
| Encryption of logs at rest | No. It depends on the customer's operating system and disk encryption. | `src/local_delegate/server.py` (`_append_log_line`) |
| Encryption in transit | The local port is served over plain HTTP. For a remote backend the program does not force HTTPS; the customer must use HTTPS or a private network. | `docs/wiki/Security.en.md`, `SECURITY.md` |
| Sub-processors of the maintainer | Not applicable: the maintainer processes no customer data. GitHub and PyPI distribute the software. | `.github/workflows/publish.yml` |
| Data residency | Determined by where the customer runs the software and its backend. | `docs/wiki/Security.en.md` |

## 3. Access control

| Question | Answer | Backing |
| --- | --- | --- |
| Authentication of the local port | A shared token, always, on loopback too. The daemon generates it when there is none, keeps it in the credential store of the system (on Linux without one, in a file only the user can read) and does not listen if it cannot; the identity proof route (`GET /api/identity`) is exempt and the three turn routes check the secret themselves. | `src/local_delegate/web/auth.py`, `SECURITY.md` |
| SSO, per-user accounts, roles | No in the core package. It offers extension points for authenticators. | `src/local_delegate/extensions.py`, `src/local_delegate/web/auth.py` |
| Multi-factor authentication for the product | Not applicable: the core package has no user accounts; the port is protected by a shared token. | `src/local_delegate/web/auth.py` |
| Restricting which files the tools can read | A protected list that is always on, plus optional allowed folders and denied paths. By default any other file the user can read is allowed. | `src/local_delegate/resources/hooks/path_rules.py`, `src/local_delegate/path_guard.py` |
| Central policy enforcement | No policy evaluator ships with the package. There is an extension point and a hook for Claude Code and Codex. Until an evaluator is installed or policy is marked as required, a policy file blocks nothing, and a policy in `report` mode does not block reads. Otherwise the hook denies direct reads of blocked files, changes to the policy file and changes by the assistant to the client settings that register the hook, and it denies the call if the evaluation fails while a policy is in sight. It is not a sandbox: the call goes through if the interpreter is missing, the package does not load or the client cuts the hook for time; the `Grep` tool and what a program opens by itself are not covered. It governs reading: writing into a blocked path is not prevented. The full list of gaps is in the Security page. | `docs/wiki/Security.en.md` (policy gate and its limits), `tests/test_policy_gate.py`, `tests/test_policy_gate_escapes.py`, `tests/test_policy_paths.py` |
| Secrets | The backend key is read from the environment or the system keychain. A key stored in the keychain is bound to its host (one stored before that binding existed is bound to the first backend it is used with); a key given in the environment is sent to whatever backend is configured. The program does not write it to the usage log; the backend error excerpts kept there are masked by known formats. `setup --serve` creates a key on the server, in a file only its user can read. | `src/local_delegate/keychain.py`, `src/local_delegate/server.py`, `src/local_delegate/resources/setup/serve/serve.sh.tmpl`, `SECURITY.md` |

## 4. Application security

| Question | Answer | Backing |
| --- | --- | --- |
| Threat model | Yes, brief. | `docs/wiki/Security.en.md` |
| Cross-site and DNS rebinding defenses of the web panel | `Host` and `Origin` checks (not applied if the port listens on all interfaces without `LOCAL_DELEGATE_WEB_ALLOWED_HOSTS`, or if that list contains `*`), `HttpOnly` and `SameSite=Lax` session cookie, Content-Security-Policy on the panel page. | `src/local_delegate/web/host_guard.py`, `src/local_delegate/web/auth.py`, `src/local_delegate/web/metrics.py` |
| Inbound rate limiting | No: the port gate checks the token and limits nothing else. | `src/local_delegate/web/auth.py` |
| Automated tests in CI | Yes, on Linux, Windows and macOS (a failure in any of them blocks the merge; macOS is excused only when GitHub provides no machine for it). | `.github/workflows/ci.yml` |
| Static analysis | Yes, for the Python code: CodeQL and ruff. The JavaScript of the web panel and of the Claude Code plugin has tests but no static security analysis. | `.github/workflows/codeql.yml`, `.github/workflows/ci.yml` |
| Secret scanning | gitleaks in CI; GitHub push protection is part of the documented repository setup. | `.github/workflows/ci.yml`, `docs/wiki/Repo-hardening.en.md` |
| Independent penetration test or external audit | No. | — (a fact about the maintainer; no file can show it) |
| Code review by a second person | No. The documented branch rule requires a pull request with green CI and zero approvals. | `docs/wiki/Repo-hardening.en.md` |

## 5. Supply chain

| Question | Answer | Backing |
| --- | --- | --- |
| Dependency updates | Dependabot, weekly, for Python packages, GitHub Actions and the npm packages of the web frontend (`/frontend`). A separate weekly workflow checks the vendored Chart.js for integrity and known vulnerabilities. | `.github/dependabot.yml`, `.github/workflows/vendor-audit.yml`, `scripts/check_vendor.py` |
| Dependency acceptance rule | Project policy: no new direct dependency with a Socket score below 0.7 in any of its five dimensions. It is not a required CI check. `pywin32`, pulled in on Windows by the `mcp` SDK and not a direct dependency, is close to the threshold (license 70, supply chain 73) and is documented. | `SECURITY.md`, `docs/wiki/Repo-hardening.en.md` |
| Publishing credentials | PyPI trusted publishing (OIDC); no stored publishing tokens. | `.github/workflows/publish.yml` |
| SBOM | CycloneDX 1.5 of the Python runtime dependencies, from version 0.58.0, and of the web panel inside the wheel (the npm packages it is built with, Chart.js and the font), from version 0.59.0. | `.github/workflows/publish.yml`, `docs/wiki/Publishing.en.md` |
| Build provenance | Signed attestations for the wheel and the sdist published on PyPI, from version 0.58.0. The files attached to the GitHub Release are the same ones from version 0.59.0; in the 0.58 series they are a separate local build and are not attested. | `docs/wiki/Security.en.md` (how to verify a release) |
| Are all CI actions pinned to a commit? | Every action of the release workflow is. One tool is not: the job that lists the release in the MCP registry downloads the latest `mcp-publisher` without a checksum (it runs after the PyPI upload, and does not publish or sign the package). The other workflows use version tags. | `.github/workflows/publish.yml`, `tests/test_publish_workflow.py` |

## 6. Vulnerability and incident management

| Question | Answer | Backing |
| --- | --- | --- |
| Private disclosure channel | Yes, GitHub private vulnerability reporting. | `SECURITY.md` |
| Supported versions | Latest published version only. | `SECURITY.md` |
| Guaranteed response or fix times | No. | `SECURITY.md` |
| Written incident response plan | Yes, a draft. Not reviewed by an external party; no dry run done yet. Its times are targets, accepted as such by the maintainer. | `docs/trust/incident-response.md` |
| Customer notification of incidents | Free core: no commitment; the plan sets targets for a public notice (GitHub advisory, pinned issue, changelog) and there is no user list for direct notice. Paying customers of the team edition (in development): direct notice within 72 hours of becoming aware of an incident that affects them, as a term of their contract; not an obligation until a contract with that term is signed. | `docs/trust/incident-response.md`, `SECURITY.md` |
| Bug bounty | No. | `SECURITY.md` |

## 7. Continuity

| Question | Answer | Backing |
| --- | --- | --- |
| Backups, disaster recovery | Not applicable: there is no hosted service; everything runs on the user's machine. | `SECURITY.md`, `docs/wiki/Architecture.en.md` |
| Who stands in for the maintainer? | Nobody: there is a single maintainer and no one covers an absence. A known gap. | `docs/trust/incident-response.md` |
| What if the project stops? | The source and published versions remain under the MIT license. No support commitment. | `LICENSE`, `SECURITY.md` |
