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
| Security certifications (SOC 2, ISO 27001 or similar) | No. | — |
| Cyber insurance | No. | — |
| Formal security training or background checks for staff | No. There is no staff beyond the maintainer. | `SECURITY.md` |

## 2. Data handling and privacy

| Question | Answer | Backing |
| --- | --- | --- |
| Does the maintainer receive or store customer data? | No. We found no code that sends telemetry or analytics to the maintainer. A vulnerability report contains what the reporter chooses to send. | `docs/wiki/Security.en.md`, `SECURITY.md` |
| Where is delegated content processed? | By the backend the customer configures, local by default. If it is remote, the content travels there. | `src/local_delegate/config.py`, `docs/wiki/Security.en.md` |
| Does content reach a third-party AI provider? | The tool's answer returns to the customer's AI client, so that client's model provider receives it. A remote backend, if configured, receives the delegated content. | `docs/wiki/Security.en.md` |
| What is logged? | Per call: time, tool, model, sizes, duration, file path, backend host, machine name and client. Not the input text or the answer. An off-by-default dump option does write generated text. | `src/local_delegate/server.py` (`_log_event`, `_dump_chunk_notes`), `docs/wiki/Configuration.en.md` |
| Retention and deletion | The logs are local files. They are not deleted automatically; the customer deletes them. | `docs/wiki/Security.en.md` |
| Encryption of logs at rest | No. It depends on the customer's operating system and disk encryption. | `src/local_delegate/server.py` (`_append_log_line`) |
| Encryption in transit | The local port is served over plain HTTP. For a remote backend the program does not force HTTPS; the customer must use HTTPS or a private network. | `docs/wiki/Security.en.md`, `SECURITY.md` |
| Sub-processors of the maintainer | Not applicable: the maintainer processes no customer data. GitHub and PyPI distribute the software. | `.github/workflows/publish.yml` |
| Data residency | Determined by where the customer runs the software and its backend. | `docs/wiki/Security.en.md` |

## 3. Access control

| Question | Answer | Backing |
| --- | --- | --- |
| Authentication of the local port | None by default (loopback only). Optional shared token for the whole port. | `src/local_delegate/web/auth.py`, `SECURITY.md` |
| SSO, per-user accounts, roles | No in the core package. It offers extension points for authenticators. | `src/local_delegate/extensions.py`, `src/local_delegate/web/auth.py` |
| Multi-factor authentication for the product | Not applicable. | — |
| Restricting which files the tools can read | A protected list that is always on, plus optional allowed folders and denied paths. By default any other file the user can read is allowed. | `src/local_delegate/resources/hooks/path_rules.py`, `src/local_delegate/path_guard.py` |
| Central policy enforcement | No policy evaluator ships with the package. There is an extension point and a hook for Claude Code and Codex. It denies direct reads of blocked files, changes to the policy file and, while a policy evaluator is installed or policy is marked as required, changes by the assistant to the client settings that register the hook. It denies the call if the evaluation fails. It is not a sandbox: the call goes through if the interpreter is missing or the client cuts the hook for time, and what a program opens by itself is not covered. | `docs/wiki/Security.en.md` (policy gate and its limits), `tests/test_policy_gate.py`, `tests/test_policy_gate_escapes.py`, `tests/test_policy_paths.py` |
| Secrets | The backend key is read from the environment or the system keychain and bound to its host. It is not written to the usage log. | `src/local_delegate/keychain.py`, `SECURITY.md` |

## 4. Application security

| Question | Answer | Backing |
| --- | --- | --- |
| Threat model | Yes, brief. | `docs/wiki/Security.en.md` |
| Cross-site and DNS rebinding defenses of the web panel | `Host` and `Origin` checks, `HttpOnly` and `SameSite=Lax` session cookie, Content-Security-Policy. | `src/local_delegate/web/host_guard.py`, `web/auth.py`, `web/metrics.py` |
| Inbound rate limiting | No. | — |
| Automated tests in CI | Yes, on Linux, Windows and macOS. | `.github/workflows/ci.yml` |
| Static analysis | Yes, CodeQL and ruff. | `.github/workflows/codeql.yml`, `ci.yml` |
| Secret scanning | gitleaks in CI; GitHub push protection is part of the documented repository setup. | `.github/workflows/ci.yml`, `docs/wiki/Repo-hardening.en.md` |
| Independent penetration test or external audit | No. | — |
| Code review by a second person | No. The documented branch rule requires a pull request with green CI and zero approvals. | `docs/wiki/Repo-hardening.en.md` |

## 5. Supply chain

| Question | Answer | Backing |
| --- | --- | --- |
| Dependency updates | Dependabot, weekly, for Python packages and GitHub Actions. | `.github/dependabot.yml` |
| Dependency acceptance rule | No new direct dependency with a Socket score below 0.7; one inherited exception (`pywin32`) is documented. | `SECURITY.md` |
| Publishing credentials | PyPI trusted publishing (OIDC); no stored publishing tokens. | `.github/workflows/publish.yml` |
| SBOM | CycloneDX 1.5 of runtime dependencies, from version 0.58.0. | `.github/workflows/publish.yml`, `docs/wiki/Publishing.en.md` |
| Build provenance | Signed attestations for wheel and sdist, from version 0.58.0. | `docs/wiki/Security.en.md` (how to verify a release) |
| Are all CI actions pinned to a commit? | No. Some are (for example the attestation actions); others use version tags. | `.github/workflows/` |

## 6. Vulnerability and incident management

| Question | Answer | Backing |
| --- | --- | --- |
| Private disclosure channel | Yes, GitHub private vulnerability reporting. | `SECURITY.md` |
| Supported versions | Latest published version only. | `SECURITY.md` |
| Guaranteed response or fix times | No. | `SECURITY.md` |
| Written incident response plan | No. | — |
| Customer notification of incidents | No commitment beyond public releases and advisories. | `SECURITY.md` |
| Bug bounty | No. | `SECURITY.md` |

## 7. Continuity

| Question | Answer | Backing |
| --- | --- | --- |
| Backups, disaster recovery | Not applicable: there is no hosted service. | — |
| What if the project stops? | The source and published versions remain under the MIT license. No support commitment. | `LICENSE`, `SECURITY.md` |
