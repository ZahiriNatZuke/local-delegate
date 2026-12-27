---
name: local-delegation
description: Rule and catalog for delegating mechanical steps (summarize, classify, extract, boilerplate, commit message from a diff, translate text or a file, summarize lint/tests/CI output, explain code, describe an image, check whether the local backend is available) to local models through the local_* tools of the local-delegate MCP, to save subscription quota. Consult it when you are about to summarize/classify/extract from long files or text, generate code boilerplate, describe/read an image, or do a first mechanical pass — before generating it yourself.
---

# Delegation to local models (MCP `local-delegate`)

You have an MCP server (`local-delegate`) that exposes the models of an OpenAI-compatible endpoint
(local on your own GPU through llama-swap, Ollama, LM Studio or vLLM, or paid) as
**text/image→text** tools. Delegating to
them **saves subscription quota**: verbose generation and large inputs (or a whole image)
stay out of your context.

## Golden rule

> **Can I describe the step in ONE sentence with an explicit output format?**
> → **yes** → use a `local_*` tool.
> → **no** (it needs reasoning, architecture, judgment, several sources) → **do it yourself**.

## The biggest saving: `path` instead of `text`

For large files/documents, pass **`path`** (do not read the file yourself first). The
tools that accept `path` **read the file server-side**, so the full content **never enters
your context** — you only get the short result.

## The cost of not delegating

Reading a 100 KB file with `Read` costs ≈ 25,000 tokens of your context. The same task
with `local_summarize(path=…)` costs ≈ 200 tokens (only the summary that comes back).
That difference is what is lost every time a large file is read by hand instead of
delegated.

## Tool catalog

| Tool | When | Key args | Returns |
|---|---|---|---|
| `local_summarize` | Summarize a long text or file | `path` **or** `text`, `max_words`, `focus` (what you want to keep) | Summary (prose) |
| `local_classify` | Label into fixed categories | `text`, `labels[]` | One label |
| `local_extract` | Pull out structured fields | `fields[]`, `path` **or** `text` | JSON |
| `local_boilerplate` | Generate repetitive code | `spec`, `language`, `target` (absolute path), `overwrite?` | Receipt: path and size (the code goes to the file, not to your context) |
| `local_delegate` | Generic text→text escape hatch | `task`, `input`, `output_format`, `model?`, `chunk?` | Text |
| `local_lint_summary` | Summarize lint/tests/CI output | `path` **or** `text`, `max_words` | Summary grouped by file |
| `local_commit_msg` | Commit message from a diff | `diff` **or** `path`, `style?` | Message (always review it) |
| `local_translate` | Translate a text or file | `target_lang`, `text` **or** `path` | Translation |
| `local_explain_code` | Explain what some code does | `code` **or** `path`, `question?` | Explanation (prose) |
| `local_describe_image` | Describe an image or answer a question about it | `path`, `question?` | Description (prose) |
| `local_job` | Run a long read tool with `path` in the background | `action` (`start`/`status`/`cancel`), `tool`, `arguments`, `job_id`, `wait_s?` | Job id; when checked, state and progress or the result |
| `local_status` | Read-only diagnostics | — | Backend/catalog/log/VRAM |

The model ids in the catalog (mechanical/long/code/vision) are configurable through
env and can change between machines: check `local_status` to see the active catalog
instead of assuming fixed names. Code defaults to `inkling2-mini`, which reasons before it answers
(explaining code takes ~40 s); without that entry, `LOCAL_DELEGATE_MODEL_CODE=qwen36-35b-a3b`.
Vision defaults to `qwen36-35b-a3b-vision`; on a machine with
less VRAM, `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b`. `local_describe_image` is **image→text only**
(describe, read visible text, answer a specific question) — it never generates or edits
images. And it **does not measure**: use it for content and overall layout, not to verify
alignment, sizes, distances or whether a text wraps; measure that instead (on a web page, in the
DOM with `getBoundingClientRect`).

## Long documents

`local_translate` (and `local_delegate` with long inputs) split the text at natural
boundaries —Markdown headers, paragraphs— and process each chunk in its own call,
concatenating the outputs in order. A document of 20,000+ characters comes back
**complete**, without the truncated-output warning (`[local-delegate warning: …]`). That
strategy is for transforming the whole text (translate, rewrite, reformat); for reduction
tasks over the whole (count, pick the maximum, a single global summary) use
`local_summarize` or `chunk='off'`.

## When to delegate (examples)
- Summarize a large log/file to know what it contains → `local_summarize(path=…)`.
- Classify an issue/message as bug/feature/question → `local_classify`.
- Extract `{name, error, endpoint}` from a text → `local_extract`.
- Generate the skeleton of a CLI/argparse, a dataclass, a parser → `local_boilerplate(target=…)`,
  which writes it to the file instead of returning the code to you.
- Summarize the output of a long lint/test/build dumped to a file → `local_lint_summary(path=…)`.
- Write the commit message from a `git diff` → `local_commit_msg`.
- Translate a text or file → `local_translate`.
- Explain what a code file does before touching it → `local_explain_code(path=…)`.
- Describe a screenshot or read text from an image → `local_describe_image(path=…)`.
- Check that the local backend is alive before delegating in bulk, or diagnose a
  failure → `local_status`.
- A first mechanical pass before your fine review.

## Subagents

A subagent does not load this skill nor the `local_*` tools by itself (they are deferred): if
its prompt does not tell it to, it reads files whole with `Read`.

**An agent with a closed list** (`tools:` in its definition) only sees what that list names:
without `ToolSearch` or `mcp__local-delegate__local_*` it cannot load anything. For that case,
whoever orchestrates delegates first and passes it the result in the prompt, or launches a type
that inherits the session's tools (`disallowedTools` instead of `tools:` to take away writing) or
that names the `local_*` tools. A subagent that finds itself like this reads by ranges with
`offset`/`limit` and says so in its report, without insisting. The hooks recognize it by its
definition (`agent_type` → `.claude/agents/`) and neither remind it to load the tools nor block its
read.

**If you orchestrate** and a subagent's task requires reading a file of more than ~200 lines or
a long output (lint, tests, CI, logs), step 1 of its prompt is a concrete delegation. The
condition is a fact that holds or not, not an «if it helps»; when it does not hold (a short diff,
a few small files, running a command), do not add the step: it saves nothing and lengthens the
task.

1. Load the tools: `ToolSearch("select:mcp__local-delegate__local_extract,mcp__local-delegate__local_explain_code")`.
2. One call with tool, `path` and question.

**If you are the subagent**, for a large file locate and read the range: ask `local_extract`
or `local_explain_code` (with `path`) for the lines you need and read only that range with
`Read(offset=…, limit=…)`. Quoting `file:line` or editing justifies reading the range, not the
whole file. With `local_extract`, the field name must ask for lines (`…_with_lines`, `line_number`,
`start_line`); a field without such a word gives no lines. The lines are always computed by the
program, never by the model, and the value is a list of `{"name", "start", "end"}`: read with
`offset=start` and `limit=end-start+1`. It works best when the name says what you want from a
file with an index (`functions_with_lines` of a `.py` or `.ts`, `sections_with_lines` or
`requirements_with_lines` of a Markdown file, `files_with_lines` of a diff): then the index
answers, with no model (`_local_delegate.located` says by which path). An item listed in `_local_delegate.unlocated` is found with `grep -n`,
not by reading the whole file. A deterministic failure (a cut JSON, a type that does not fit in
`type_mismatch_keys`) gives the same if you repeat the same call.

**Review** example (step 1 of a reviewer's prompt):

> 1. Load the tools with `ToolSearch("select:mcp__local-delegate__local_extract,mcp__local-delegate__local_explain_code")`.
> 2. `local_extract(path="src/api/orders.py", fields=["functions_that_validate_input_with_lines"])`.
> 3. Read only those ranges with `offset`/`limit` and quote `file:line`.

**Implementation** example (step 1 of the prompt of whoever programs):

> 1. Load the tools as above.
> 2. `local_explain_code(path="src/billing/invoice.py", question="Which lines compute the total and where are discounts applied?")`.
> 3. Read only that part with `offset`/`limit` and edit it.

## When NOT to delegate
- Design/architecture, trade-off decisions, broad refactors.
- Multi-source research or chained reasoning.
- Anything where the quality of the result depends on judgment, not on format.
- Critical or subtle code: use it as a draft and **always review it**.

## Notes
- The tools return **text only**; the local model does not use tool-calling.
- If a tool returns `[local-delegate error] …`, the backend did not respond; fall back
  to doing it yourself and say so. Use `local_status` to diagnose why.
- The first call to a model can take a few seconds (swap cold-load).
- The dashboard (`http://127.0.0.1:9393`) shows the accumulated savings, the delegations in
  progress and whether the compute ran on the local backend or on a remote one.
