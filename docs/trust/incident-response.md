# Incident response plan

> **DRAFT. Not reviewed by an external party. Not legal advice.** On 2026-12-26 the maintainer accepted
> its times as targets, not guarantees, and decided who is told; the rest is pending their review. One
> person maintains this project in their spare time, with no SLA. If this page and
> [`SECURITY.md`](../../SECURITY.md) differ, `SECURITY.md` prevails.

## Scope

Covers the `local-delegate-mcp` package, its repository and publishing chain, and the signing key of the
team edition (in development). There is no hosted service: the maintainer cannot see, stop or update an
installation. The customer leads an incident on its own machines or team server. Based on
[NIST SP 800-61r3](https://doi.org/10.6028/NIST.SP.800-61r3).

## Severity

| Level | Examples here | Target: contain | Target: public notice |
| --- | --- | --- | --- |
| Critical | Malicious release; GitHub or PyPI account taken over; flaw being exploited | Same day it is known | 24 h after confirming |
| High | Flaw that reads files or runs code across a documented limit; license key leaked | 3 days | With the fix, or 72 h if exploited |
| Lower | Flaw that needs an unusual setup | Next release | With the fix |

## Who does what

The maintainer does everything, from a device that is not under suspicion. **Nobody stands in when the maintainer is
away**: the PyPI project has one owner and the repository one administrator. This is a known gap, accepted
for now. Anyone can still use *Report
project as malware* on [PyPI](https://pypi.org/project/local-delegate-mcp/); PyPI administrators can then
[quarantine](https://docs.pypi.org/project-management/troubleshooting/) it without the maintainer.

## Who is told

- **Free core:** no commitment to notify anyone directly. There is no list of users; the notice is public
  (see [Notice](#notice)), with the targets of the table above.
- **Paying customers of the team edition** (in development): direct notice within 72 hours of becoming
  aware of an incident that affects them, as a term of their contract (the start its template sets). Until a contract with that term is signed, this
  is the intended term and not an obligation.

## Steps

1. **Detect.** Private reports, issues, GitHub and PyPI e-mails, or a version or workflow run nobody
   started. Open a draft [security advisory](https://github.com/ZahiriNatZuke/local-delegate/security/advisories/new):
   it is the private record. Note the time: legal deadlines count from there.
2. **Contain.** Follow the guide below. Keep copies and logs before deleting anything.
3. **Eradicate.** Close the way in; rotate every credential it could reach.
4. **Recover.** Publish a new version from a reviewed commit and verify it.
5. **Notify.** See [Notice](#notice). Do not wait for every fact, nor for steps 3 and 4.

## Guide 1: malicious or compromised version on PyPI

1. Stop publishing: `gh workflow disable publish.yml -R ZahiriNatZuke/local-delegate`. Cancel live runs:
   `gh run list -w publish.yml -R ZahiriNatZuke/local-delegate`, then `gh run cancel <id> -R ZahiriNatZuke/local-delegate`.
2. Keep evidence, without installing or importing it:
   `pip download local-delegate-mcp==X.Y.Z --no-deps --only-binary :all: -d evidence`, and
   `gh release download vX.Y.Z -R ZahiriNatZuke/local-delegate -D evidence-release`. Save the sdist from the PyPI page.
3. Check the origin: `gh attestation verify <wheel> --repo ZahiriNatZuke/local-delegate`. From 0.58.0, a
   failure suggests an upload outside the workflow. **A pass does not mean it is clean**: the workflow may
   be what was abused.
4. Report it as malware on its PyPI page, write to `security@pypi.org`, and
   [delete the release](https://pypi.org/manage/project/local-delegate-mcp/releases/). Deleting is permanent and
   the files cannot be uploaded again. [Yanking](https://docs.pypi.org/project-management/yanking/) is for a vulnerable version,
   not a malicious one: an exact pin still installs it.
5. Hide it in the MCP registry (`mcp-publisher login github` first):
   `mcp-publisher status --status deleted --message "Compromised" io.github.ZahiriNatZuke/local-delegate X.Y.Z`.
   Then `gh release delete vX.Y.Z -R ZahiriNatZuke/local-delegate`, which keeps the tag as evidence.
6. Do Guide 2. Only then `gh workflow enable publish.yml -R ZahiriNatZuke/local-delegate` and publish a **higher** version.
7. Notify. Whoever ran the bad version must treat that machine's credentials as stolen.

## Guide 2: leaked secret or publishing account

Releases use [trusted publishing](https://docs.pypi.org/trusted-publishers/), with no stored PyPI token, so
**control of the GitHub account is enough to publish**.

1. Disable `publish.yml` (Guide 1, step 1) and remove the
   [trusted publisher](https://pypi.org/manage/project/local-delegate-mcp/settings/publishing/) on PyPI.
2. GitHub: change the password, check two-factor methods, and revoke [sessions](https://github.com/settings/sessions),
   [tokens](https://github.com/settings/tokens), [authorized apps](https://github.com/settings/applications) and
   [keys](https://github.com/settings/keys). Do the same for the e-mail account.
3. PyPI: change the [password, two-factor methods and API tokens](https://pypi.org/manage/account/); there
   should be none of the latter.
4. Look for changes: the [security log](https://github.com/settings/security-log), `gh secret list`,
   `gh release list` and `gh run list` (with `-R`), and `gh api repos/ZahiriNatZuke/local-delegate/keys` (also
   `/hooks`, `/collaborators`). A version on PyPI without its tag and run is Guide 1.
5. If the maintainer's machine was the way in, wipe it before creating new credentials on it.
6. Revoke a secret pushed to git; deleting it from the history is not enough. Restore the trusted publisher last.

## Guide 3: leaked license signing key (team edition)

It allows forging licenses, not reading customer data or publishing code.

1. In the private repository, create a new key: `pwsh -NoProfile -File tools/new_signing_key.ps1 -Replace`.
2. Replace the old public key in `PUBLIC_KEYS`; do not keep both, or forged licenses stay valid.
3. Issue every valid license again with `tools/issue_license.py issue`.
4. Publish, and send each customer its new license with the version to install: update first, then install
   the license. The new version rejects the old one; existing tokens keep working meanwhile.
5. Do Guide 2 if the maintainer's machine was reached.

**Limit:** licenses are checked offline with no revocation list, so an old version keeps accepting forged ones.

## A vulnerability somebody reports

Acknowledge it within a few days (`SECURITY.md`), reproduce it, and give it a level. Agree on a publication
date (target: at most 90 days, as in the [OpenSSF guide](https://github.com/ossf/oss-vulnerability-guide/blob/main/maintainer-guide.md)).
Fix it in private, release, yank the affected versions if using them is dangerous, then publish the advisory
with the fixed version and credit, and request a CVE there. If it does
not reach PyPI's [advisory database](https://github.com/pypa/advisory-database), open a pull request there.

## Notice

Publish the GitHub advisory, a pinned issue and a changelog entry. There is no list of users
and the program does not warn about a bad version.

> **[Security] local-delegate-mcp X.Y.Z: [what happened]**
> Affected: [versions, dates and hours in UTC]. Not affected: [versions].
> What we know: […]. What we do not know yet: […].
> Do now: check with `uv tool list` or `pip show local-delegate-mcp` (do not run it); install [version];
> [if malicious: rotate every credential that machine could reach]. Next update: [date and time].

**Legal deadlines to check with a lawyer in each case:**

- **Personal data.** A controller usually has 72 h to tell the authority
  ([GDPR](https://eur-lex.europa.eu/eli/reg/2016/679/oj), arts. 33 and 34); a processor tells the controller.
  It could apply to reports, contacts or a support service; installations send the maintainer no data.
- **EU Cyber Resilience Act** ([2024/2847](https://eur-lex.europa.eu/eli/reg/2024/2847/oj), art. 14, since 11 September 2026). The free core is not monetised, and
  under the Commission's non-binding [guidance](https://eur-lex.europa.eu/eli/C/2026/6013/oj) looks out of scope. The team edition would be in scope once sold in the EU: early
  warning in 24 h, notification in 72 h and a final report through ENISA's
  [platform](https://www.enisa.europa.eu/cra-srp/), **and notice to affected users**.

## Record and review

In the advisory: UTC timeline, versions, hashes, decisions, notices and credentials rotated (never their
values). Target: a public review within 14 days of closing a critical or high incident, with the cause and
an issue for each change.

Review this plan after each incident, before the team edition goes on sale, when publishing changes, and
yearly with a dry run of Guide 1.

## Known gaps

- A `v*` tag publishes with no manual approval: the `pypi` environment has no required reviewer. GitHub
  Releases are not immutable. Since 2026-12-26 a repository rule lets only the repository administrator
  create, move or delete `v*` tags. It does not close everything: a credential of the administrator
  can still create one, and the `pypi` environment is not restricted to `v*` tags, so a branch with
  a changed workflow may be able to publish without a tag.
- Nobody stands in when the maintainer is away.
- No automatic alert for a version published outside the workflow, and no dry run done yet.
