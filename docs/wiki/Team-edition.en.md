**English** · [Español](Team-edition.md)

# Team edition

**In development, with no published date or price.** If you are interested, write in the
[repository issues](https://github.com/ZahiriNatZuke/local-delegate/issues).

## What it is

A separate, closed-source package under a commercial license that installs next to the core. The core
`local-delegate` stays MIT and complete for one person: the team edition builds on its
[extension points](Extensions.en.md).

## What it adds

- A token per person or per machine, which can be issued and revoked.
- A chained audit log that can be verified.
- «This never leaves» policies over files.
- A team dashboard with usage and savings per person and per project.
- Deployment of the team server with Docker Compose, and `team join` on each machine.
- A license that is checked offline.

## How the work is split

| Where | What it does |
|---|---|
| Each machine | Keeps its local daemon, which reads the files and enforces the policies |
| Team server | Provides the GPU backend, issues and revokes tokens and receives the usage rows, without content |

## Terms and limits

Free for up to 5 users.

It does not include single sign-on (SSO), GPU fleet management or redaction of personal data.
