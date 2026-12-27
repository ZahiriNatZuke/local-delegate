**English** · [Español](Cloud-or-local.md)

# Local, API, or Rented GPU

`local-delegate` sends mechanical work (summarizing, extracting, lint checking, translating) to a model.
That model can be on your own machine, on a paid API, or on a rented GPU that you
set up yourself. This page helps you choose, explains what leaves the machine in each case, how
the key is stored, how to view costs, and explains how the reliability of the text tools was measured.

## Index

- [When each option is convenient](#when-each-option-is-convenient)
- [What leaves the machine](#what-leaves-the-machine)
- [Local](#local)
- [Paid API: OpenRouter, Scaleway, or custom](#paid-api-openrouter-scaleway-or-custom)
- [Rented GPU: `setup --serve` and `setup --join`](#rented-gpu-setup---serve-and-setup---join)
- [The key remains tied to its host](#the-key-is-tied-to-its-host)
- [Costs and how to view them in the panel](#costs-and-how-to-view-them-in-the-dashboard)
- [Fidelity battery method](#fidelity-battery-method)

## When each option is convenient

| Option | Convenient if | Not convenient if |
|---|---|---|
| **Local** (`setup --local` or your own backend on your PC) | Content is sensitive, your GPU has sufficient VRAM, and you want zero cost per call. | You don't have a capable GPU or you don't want the work to depend on your machine being turned on. |
| **Paid API** (`install --provider openrouter`, `scaleway`, or `custom`) | You don't have a GPU, volume is low, or you want a model your hardware cannot run. | Content cannot leave your control, or volume is high and you pay per token without looking. |
| **Rented GPU** (`setup --serve` on your own server, `setup --join` from your PC) | You want a large model under your name, with your keys and your server, without depending on an API provider. | You don't want to manage a server, nor pay for hours even when you are not using it. |

Rule of thumb: start local. If your hardware cannot keep up, move to a rented GPU that
you control. Use a paid API only when the price per call makes sense and you accept that the
content goes to a third party.

## What leaves the machine

| Case | What leaves | To where |
|---|---|---|
| Local | Nothing. Text and files are read and processed on your PC. | None outside your machine. |
| Paid API | The prompt, the text of the file passed with `path`, and the response. | To the provider you chose (OpenRouter or Scaleway), subject to their retention policy. |
| Rented GPU | The same as with API, but towards a server that you manage, via `https`. | Your server. The person renting it can see the traffic if you do not use end-to-end encryption. |

Before writing a paid API configuration, `install --provider` warns about privacy.
With OpenRouter, you can limit calls to providers that do not retain data (`zero_retention` mode in `providers.py`).
That choice is yours; the tool does not decide it for you.

## Local

Everything is local, with fixed and verified downloads of llama.cpp, llama-swap, and the models:

```bash
local-delegate setup --detect          # read-only: GPU, VRAM, RAM, and proposed profile
local-delegate setup --local --dry-run # shows the steps without executing them
local-delegate setup --local --tier 16 # profile by VRAM in GB (8, 12, 16, 24, or 48)
```

`setup --detect` does not change anything; neither does `--dry-run`. If you already have a local backend,
`install` is enough (see [Integration Installation](Integration-install.en.md)).

**Known limitation of the 8 and 12 GB profiles.** In those profiles the profile's small model serves
the `long` and `code` roles through llama-swap aliases that use the default names. The log and the
panel therefore show `qwen38-27b` and `inkling2-mini` even though `gemma3-4b` or `gemma4-12b` is the
one answering. `local_describe_image` is also unavailable in those profiles.

## Paid API: OpenRouter, Scaleway, or custom

```bash
local-delegate install --provider openrouter --api-key-env
local-delegate install --provider scaleway --api-key-env
local-delegate install --provider custom --base-url https://api.example.com/v1 --api-key-env
```

- `--provider` sets the URL, one model per role (`--model-mechanical`, `--model-long`, `--model-code`,
  `--model-vision`), and saves the key in the system store.
- `--api-key-env` forwards `LOCAL_DELEGATE_API_KEY` from the environment. **It never writes the secret**
  in the configuration or on the command line. Pass it via environment variable.
- `custom` only accepts `https://` to another machine; `http://` is only allowed on loopback.
- An API provider is not marked as a "Paid API" unless you declare it. With `custom`, the type
  is "untyped" until you pass `--backend-kind other`.

To see which models and roles each profile uses, consult the [Tools Catalog](Tools.en.md#which-model-each-profile-uses).

## Rented GPU: `setup --serve` and `setup --join`

The complete workflow, with its options and examples, is in
[Remote Mac → PC Backend](Remote-backend.en.md#serving-and-joining-with-the-assistant-setup---serve-and-setup---join).
Summary of what each part does:

- `setup --serve` leaves your server serving the backend to other machines. It generates `serve.sh` (Docker,
  systemd, and a file-based key with `0600` permissions) and `cloud-init.yaml`. With `--dry-run`, it writes
  nothing. Access is via Tailscale (by default, only within your tailnet) or via Caddy with
  `--tls caddy --domain <your-domain>`.
- `setup --join <URL>` verifies the key via `https`, saves it in the system store, and executes
  `install --base-url` with `--backend-kind llama-swap`. A self-hosted server, also on a public domain, is not confused with a paid API.
- If Caddy already has a `Caddyfile` on the server, `setup --serve` does not overwrite it: it writes its site to
  `/etc/caddy/local-delegate.caddy` and imports it. If `caddy validate` fails, it restores the original.

## The key is tied to its host

Each backend key is saved in the system store with the name
`local-delegate-remote@<scheme://host:port>`. It is only sent to the host it belongs to.

- If you change providers or servers, `install --provider` or `setup --join` will ask for **another** key.
  They do not reuse one from another host.
- A key from a different host never goes to the wrong host. If `BASE_URL` points to another
  host, the program warns and does not send it.
- Old entries without a host are tied to the `BASE_URL` that the MCP uses the first time, with a warning
  on stderr. They are not deleted: other parts of the program still read them.
- If you rotate the key manually, use your operating system's system store; do not paste it into the
  `.env` or a command.

This is verified with `tests/test_backend_key_host.py` (two servers on loopback, provider change, tied key, rotation, and removal).

## Costs and how to view them in the dashboard

- **Actual backend spend**: the dashboard has a "Backend Spend" section. When the provider reports the cost in the response (`usage.cost`, OpenRouter), that figure always prevails. The section explains how it is calculated in its info dialog.
- **Claude API-price equivalent**: the dashboard's savings card measures what it would have cost you at API price for what Claude did not read. It is an estimate and is calculated using `cloud-prices.json`. It is not what you pay the provider, and the dashboard separates it from the actual spend.
- **Local model**: backend spend is zero. The token card counts what the local model consumed, not what Claude consumed.
- Prices change. Before comparing two options, check the provider's current rate and the `cloud-prices.json` data; do not take a fixed figure from this page.

To read savings and quota figures, see [Savings & metrics](Savings-and-metrics.en.md).

## Fidelity battery method

Text tools (`local_summarize`, `local_extract`, `local_lint_summary`) can fail silently: returning a field with another's value, a term that was never in the source, a miscounted figure, a violated word budget, or an unannounced ambiguity. That is why there is a battery that measures these failures with numbers, instead of relying on eye-balling.

**Where it is.** `scripts/fidelity_suite.py`. Each case lives in `tests/fixtures/fidelity/<id>/` with:

- a synthetic input (the file or test text),
- a `case.json` with the tool, arguments, and checks,
- `recorded_bad.txt`: the response the failure gave as reported (the baseline),
- `recorded_good.txt`: a correct response, which serves as a positive control for the tests.

**What it measures.** A counter per tool and per type of silent failure:

| Class | What it means |
|---|---|
| `crossed_fields` | A field receives the value of another, a marker ("N/A"), or data from an empty source. |
| `invented_terms` | Terms that only came from the `focus` appear as facts in the summary. |
| `invented_figures` | Figures that the program can calculate come out wrong in the response. |
| `budget_exceeded` | `max_words` is not respected, the model's complaint message is filtered, or there are degraded sections. |
| `silent_ambiguity` | A candidate is chosen from several without warning. |

**How to run it.**

- `--offline` (default): scores recorded responses, without backend. Provides the baseline. Each case fails by design, because the recorded response is the bad one; it is not a failure rate.
- `--live`: calls the running daemon for each case and scores real outputs. The run goes inside a `test-window`, so the dashboard can separate those calls. Run it when the machine is idle.

```bash
uv run python scripts/fidelity_suite.py --offline --out <evidence>/fidelity-before.json
uv run python scripts/fidelity_suite.py --live --out <evidence>/fidelity-after.json
```

**Result of the last cut.** The offline baseline fails all 7 cases, as expected. The live run scores 8 cases and fails 1: `local_extract`, class `crossed_fields`. The `local_summarize` and `local_lint_summary` cases pass live.

**What it does not test.** The battery does not measure the quality of the model's text, only the verifiable failures against the source. A passing case does not guarantee that the summary is good; it means it did not lie on the points that can be verified.

## See also

- [Remote Mac → PC Backend](Remote-backend.en.md) — `setup --serve` and `setup --join` with examples.
- [Integration installation](Integration-install.en.md) — `install`, `--provider` and `--backend-kind`.
- [Tools catalog](Tools.en.md) — signature of each tool and the model it uses.
- [Configuration](Configuration.en.md) — variables such as `LOCAL_DELEGATE_BASE_URL` and `LOCAL_DELEGATE_API_KEY`.
- [Savings & metrics](Savings-and-metrics.en.md) — savings, spending and quota in the dashboard.
