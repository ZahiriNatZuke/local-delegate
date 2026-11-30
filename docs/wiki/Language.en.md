**English** · [Español](Language.md)

# Language

Since version 0.36.0, `local-delegate` speaks in Spanish or English: the CLI (with its `--help`),
`doctor`, the outputs of the MCP tools and `local_status`, the hooks, `install`/`update`/`uninstall`,
the skill `local-delegation`, the memory block of `CLAUDE.md`/`AGENTS.md` and the catalog that is
inserted into the subagents. The web panel has its own selector (see
[Savings & metrics](Savings-and-metrics.en.md#language)). Command names, options, variables,
tools and JSON keys are not translated.

## How to choose (precedence)

Each process resolves its language once, in this order; the first step that yields a result decides:

1. **`LOCAL_DELEGATE_LANG`** — `es` or `en`, with or without region (`es-MX`, `en_US`, `es-419`), case-insensitive. An invalid value (`fr`, `english`) is ignored with a warning. Origin: "variable".
2. **The saved preference** — the `language.json` file in the data directory (the same one used for logs: `%LOCALAPPDATA%\local-delegate` on Windows, `~/Library/Application Support/local-delegate` on macOS, `~/.local/share/local-delegate` on Linux, or `LOCAL_DELEGATE_LOG_DIR`). Origin: "preference".
3. **The system** — on Windows, the interface language (not the regional format); on Linux and
   macOS, `LC_ALL`, `LC_MESSAGES`, `LANG` and `LANGUAGE`. `C`/`POSIX` do not declare language. Origin: "system".
4. **The reserve** — English. Origin: "reserve".

What starts with `es` is Spanish; anything else, English.

## Why there is a preference file

The daemon (scheduled task, `launchd`, `systemd`) and the hooks do not see your terminal environment,
so a `LOCAL_DELEGATE_LANG` set in the shell does not reach them. That's why **`install` and `update`
save the session language in `language.json`**, with its origin
(`{"lang": "es", "source": "variable"}`). That file reaches the CLI, the MCP server, the daemon
and the hooks, without touching launchers or `settings.json`.

Writing rule:

- if the session has `LOCAL_DELEGATE_LANG`, it is saved (an explicit choice);
- if the language comes from the system, it is saved only if there was no file or the saved one also came from the system: **an explicit choice is never overwritten**;
- if the session does not declare language (reserve), the file is not touched.

`uninstall` (complete) deletes `language.json`. With `--home` pointing to a test HOME, it is not touched, unless you also set `LOCAL_DELEGATE_LOG_DIR`.

## Choosing Spanish (or English)

```bash
LOCAL_DELEGATE_LANG=es local-delegate install      # or update
```

In PowerShell: `$env:LOCAL_DELEGATE_LANG = "es"; local-delegate install`. Restart the daemon
(`local-delegate update` does it) to take the new language.

## Going back to following the system

An explicit choice remains even if you change the system language. To go back to following it,
**delete `language.json` and run `install`** without the variable: it will save
`{"lang": "<the system's>", "source": "system"}`. `doctor` will remind you of the exact path when the current language comes from an explicit choice.

## What is Installed in Each Language

`install` writes in the current language (the one that remains after saving the preference):

- the skill: `SKILL.md` is the version in that language (in the package, `SKILL.md` in Spanish and `SKILL.en.md` in English, with the same tools and the same arguments);
- the managed block of `CLAUDE.md`/`AGENTS.md`: reinstalling it in the other language replaces it and leaves only one;
- with `--agents`, the catalog block of subagents. The delegation section is recognized by its header in Spanish ("Delegación a modelos locales") or in English ("Delegation to local models").

`update` does not change language what is already up-to-date: a block or a catalog in Spanish or in English that matches the packaging gives `OK` in `doctor` and is not rewritten. To pass the block and the skill to the other language, use `install`.

The shell completion script (`install --shell-completion`) is the exception: its descriptions come out in the configured language when it is generated, and `update` **does** regenerate it in the current language. `local-delegate completion <shell>` manually comes out in the session language. See [Shell Completion](Integration-install.en.md#shell-autocompletion).

## How to See the Current Language

- `local-delegate doctor` shows in the header `Language: <lang> (<origin>; <language.json path>)`.
- `local_status` shows the same for the server process (the daemon included).

If the two do not match, the daemon started before saving the preference: restart it.

## Model Response Language

Aside from the interface language, `LOCAL_DELEGATE_OUTPUT_LANGUAGE` and `LOCAL_DELEGATE_COMMIT_LANGUAGE` choose in what language the local model responds in the free text tools and in `local_commit_msg`; see [Configuration](Configuration.en.md).
