**English** · [Español](Tools.md)

# Tools Catalog

The **eleven** `local_*` tools exposed by the MCP server, with their exact signature, what they return, and the fine print that was only in the code. The [README](../../README.md) has a glance at the table; this page is the reference.

## The rule that governs them all: pass `path`, not the content

Almost all of them accept `text` (or `code`, or `diff`) **and** `path`. They are not equivalent:

- With **`text`**, the content passes through your context before reaching the tool. You have already paid for it.
- With **`path`**, the file is read by the **server**, and the content never enters your context.
  That is where the savings are, and that is why everything below insists on the same thing.

With a remote backend (the Mac delegating to the PC), the path is resolved **on the machine where the MCP is running**, not where the model is. See [Remote backend](Remote-backend.en.md).

**File encoding (since #672).** The server reads the `path` as UTF-8. If it is not, it no longer replaces characters it doesn't understand as before: a file with a UTF-16 BOM (what PowerShell 5 redirection writes) is read as UTF-16, and any other is read as Windows-1252 (Latin-1 plus `€`, `…` and typographic quotes), or as Latin-1 if it contains one of the five bytes that Windows-1252 does not define. The six tools that read `path` with text (`local_summarize`, `local_extract`, `local_explain_code`, `local_lint_summary`, `local_commit_msg` and `local_translate`) report it with a `[local-delegate warning: the file is not valid UTF-8 and was read as cp1252; …]` before the response, and `local_extract` in `_local_delegate.warning` and in `_local_delegate.input_encoding`. A backend error preserves its `[local-delegate error]` prefix at the beginning. If the text looks strange (it was another encoding, like cp1251), convert the file to UTF-8 and call again.

**Binary files (since #693).** Before decoding, those six tools look at the bytes: a file with an image signature (PNG, JPEG, GIF, WebP), PDF, ZIP, gzip, or 7z, with more than 1% null bytes (except UTF-16 with BOM) or with more than 10% control bytes in its first 64 KiB (and at least 8) is not text
and gives an error, without calling the model. For an image, the error refers to `local_describe_image`; for a PDF, convert it to text beforehand (for example with `pdftotext`). It decides based on content, not extension. A UTF-16 without BOM falls into this category due to its null bytes: save it as UTF-8.

## At a glance

| Tool | What it does | Model | If input doesn't fit |
|---|---|---|---|
| [`local_summarize`](#local_summarize) | Summarizes text or file | mechanical / long (auto) | **map-reduce** |
| [`local_classify`](#local_classify) | Returns ONE label from a list | mechanical | truncates |
| [`local_extract`](#local_extract) | Extracts fields → already validated object | mechanical / long (auto; a small table, long) | **map-reduce** (with schema) |
| [`local_boilerplate`](#local_boilerplate) | Generates code and **writes it to disk** | code | (the spec is short) |
| [`local_delegate`](#local_delegate) | Generic text→text escape | mechanical, or whatever you pass | **piece by piece** |
| [`local_lint_summary`](#local_lint_summary) | Summarizes lint/tests/CI output | mechanical / long (auto) | **map-reduce** |
| [`local_commit_msg`](#local_commit_msg) | Commit message from a diff | code | **map-reduce** |
| [`local_translate`](#local_translate) | Translates text or file | mechanical / long (auto) | **piece by piece** |
| [`local_explain_code`](#local_explain_code) | Explains code in prose | code | **map-reduce** (by definitions) |
| [`local_describe_image`](#local_describe_image) | Image → text | vision | — |
| [`local_job`](#local_job) | Runs a read tool with `path` in the background | the tool's | the tool's |
| [`local_status`](#local_status) | Read-only diagnosis | — | — |

The two ways of chunking are **not** the same, and the difference is noticeable in the result:

- **map-reduce** — summarizes each chunk and merges the summaries. It is used to *reduce*: the result is
  shorter than the input.
- **piece by piece** — transforms each chunk and concatenates. It is used to *transform* while preserving
  the size (translate, rewrite); merging here would lose content.

The budget for each chunk is measured in **characters** and comes from the target model
(`LOCAL_DELEGATE_MAX_CHARS_*`, see [Configuration](Configuration.en.md)).

---

## `local_summarize`

```python
local_summarize(text=None, path=None, max_words=150, focus=None) -> str
```

Summarizes a text or file. Prefer it over reading the file with `Read` when it exceeds ~200 lines or ~10 KB and you only need the gist, not the literal content.

| Parameter | | |
|---|---|---|
| `text` | optional | The text to summarize. Use this **or** `path`. |
| `path` | optional | Path to the file, read by the server. **Preferred.** |
| `max_words` | `150` | Word limit for the summary. |
| `focus` | optional | What interests you (e.g., `"configuration figures"`): the summary prioritizes it and preserves its specific data literally. It is sanitized to a single line of 200 characters. |

**A small input with a table goes to the long model** (#650), using the same rule and the same detector as `local_extract` (HTML, ARIA, Markdown/GFM, CSV, or TSV; see below): the mechanical model filled an empty CSV cell with its neighbor. The summary ends with a `[local-delegate warning: …]` naming the detected format; the usage log entry carries `role_reason: "table"`, and that summary does not take the section-based path even if `LOCAL_DELEGATE_STRUCTURED_SUMMARY=1` (that path is only opened by size). It costs the same as in `local_extract`: more latency and potentially loading the long model. `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG=0` in the server environment turns it off (read at startup).

It automatically routes to the long-context model when the input is large. If it still does not fit, it performs map-reduce: the dashboard log saves **one** entry with `chunks: N`, not N entries. If any chunk is cut off due to `max_tokens`, it is split and retried (since 0.43.0; previously, the partial cut-off was accepted as valid). If any chunk remains cut off, the result notifies you with the chunk and its lines ("affected chunks: 2 (lines 41-80)") and the log records it (`finish_reason: length`, `truncated_out`). Since 0.49.0 (#580), the output limit leaves about 3 tokens per requested word, and the summary ends on the last full sentence or line, not mid-word; and with `focus` (#558), the message to the model names the Markdown sections dealing with the focus, and if the summary does not mention any of its words even though the input contains them, the output carries a warning. Since 0.50.0, with an input of more than 16,000 characters, that limit grows with the input (884 tokens for 23,400 characters with the default `max_words`), without exceeding `LOCAL_DELEGATE_CHUNK_MAX_TOKENS` or what the context allows after the input, also in the section-based summary (#580); and a summary title containing the focus term with its own content below counts as a mention, so it no longer triggers the warning (#593).

Since 0.51.0 (#630), the server compares the summary with the entire input, programmatically and across all paths (single call, map-reduce, and section-based), and warns with `[local-delegate warning: …]` when the summary contains something that the input does not have exactly as is:

- an expanded acronym in parentheses ("SDD (Dynamic Diagnostic System)", or vice versa) whose words form the acronym and which the input does not expand in such a way;
- a word with letters that are not from the language of the summary (`ç`, `ã`, `ê`… in a Spanish summary; any accent in an English one) and which does not appear in the input ("deviações"). Only letters count: `m²` or `m³` are not words from another language (#672), and an accent written as a letter plus a combining accent counts the same as the composite letter;
- only if the input contains an HTML, ARIA, or Markdown table (also GFM; a CSV or a TSV, such as a CI log with tabs, does not trigger this review, #650), a figure that the input does not contain in any spelling (`2 862` = `2862`, `2,5` = `2.5`, "three" = `3`). Outside of tables, it is not checked: a summary counts on its own ("3 errors" from a log) and the warning would be noise. Figures written as words, from zero to a hundred, in Spanish and English, are checked like digits ("twenty-six", "a hundred", "treinta y dos"); "one", "uno", "una" and "un" on their own, ordinals, anything above a hundred and set phrases ("from zero", "desde cero", "los dos") are left out (#817);
- a count of table rows that is not the real one. The program counts the data rows (Markdown/GFM, HTML and ARIA tables; a CSV or TSV only when the whole input is one), gives them to the model already counted and, if the summary states another total ("the table has twenty-six elements" over 30 rows), the warning gives the right one. A count of a part ("3 rows with errors") is not judged (#817);
- a proper name or technical term that the input does not hold. The plural of an acronym it does hold (`GPUs` with "GPU") is not treated as made up (#818).

The summary is not changed (a figure may be a calculation and an acronym may be correctly expanded): the warning says what to check against the source. What is between backticks is not judged. What it does not see: a changed cause or a figure from the table placed in another row, if the figure exists in the input.

**Test output (#684).** If the input contains the totals line of a runner (pytest `750 passed, 2 skipped in 81.33s`, jest `Tests: 1 failed, 10 passed, 11 total`, `cargo test` `test result: …; 2 ignored; …` or the lines `--- FAIL:`/`--- SKIP:` from `go test -v`) and a sentence in the summary denies a category that the runner counts as above zero ("No failures or skips reported", "without failures", "0 skipped"), the warning names the sentence and the runner line. A negation counts if it comes before the word in the same sentence, less than six words away, and without a figure (also in words: "two", "two"), a comma, or an "and"/"but" in between. "Errors" is only compared with the runner's `error`/`errors`; "failures" is compared with failures and errors together (#714). The summary does not change. For test output, the indicated tool is `local_lint_summary`.

**Totals and version per program (#714).** With a totals line from pytest, jest, or cargo in the input, the response from `local_summarize` and `local_lint_summary` includes, immediately after the summary and before the warnings, a line written by the program: "Test output totals (read by program, override text): 216 passed, 3 skipped · Python 3.11.15, pytest 8.3.4." (the version, only with the pytest header). The model used to change these figures ("Python 3.11.5", "Twenty-eight" tests instead of 216); what the program knows how to read is not requested of it. If the summary names a different Python version than the header, a warning is also issued. Figures in the prose are not compared (a "3 failures in test_a.py" from a file is legitimate): the program line is provided alongside.

### Data with their line (T65, REQ-083)

At the end of the summary, the program adds the **«Data with their line»** block: each figure, path or
identifier in the summary that appears in the input, with the number of its line and the literal text of
that line (cut to 160 characters). At most 8 entries. What the input does not contain is not cited.
The program sets the numbers by searching the text in the file, never the model. Only entries read with
`path` are cited: with `text` there are no lines to give. Lines are counted from 1 and split only on LF.
It is turned off with `LOCAL_DELEGATE_CITATIONS=0`; it is on by default.

### Transcripts from Claude Code and Codex (REQ-088)

If the input is a JSONL transcript from Claude Code or Codex, the program recognizes it by its shape
(it looks at the first 40 lines) and condenses it before the model reads it. It keeps the turns (600
characters each), the tool names, the files touched and the errors (200 characters each). It drops the
tool results and the large blocks. If there are more than 300 turns, it keeps the first 60 and the last
240, with a marker for the ones omitted. The warning in the summary says that the transcript was condensed
and how large it was before and after. A file without that shape is summarized like any other text.

### Summary by sections (experimental, disabled)

With `LOCAL_DELEGATE_STRUCTURED_SUMMARY=1` and a Markdown document sent to the long model, the
summary follows the structure: one line `## <title>` per section, in order, including the introduction and
subsections, and the server completes those that the model skips. It is **disabled by default**:
it greatly improves the output (100% of titles in test documents, compared to 0–11% in prose),
but in the measurement with `claude -p`, it did not reduce the number of times Claude re-reads the file, which
it does to verify data. Details in `.sdd/changes/resumen-por-secciones/verification.md`.

Since 0.47.0 (issue #499), a unified diff (`git diff`, `git show`, `gh pr diff`,
`git format-patch`, `diff -u`/`-r`, `svn diff`, with its hunk `@@`) never has a document structure: even if it contains a `CHANGELOG.md` whose context lines look like titles, it is summarized in
prose, and the prompt explains to the model how to read it (header of each file, `+`/`-` against the
context).

Since 0.48.0 (issue #539), a `path` with a code extension never goes through the summary by
sections, and if a summary title copies a line from a multiline string literal that is data (a Markdown fixture within a test, for example), the response warns with
`[local-delegate warning: …]`.

Since 0.54.0 (issue #691), in a chunked document, the sections that the
model skipped or left without content are requested again, **only once**, in an additional call of the same operation (`sections_retry` step in the log), and they are placed in their position. Anything still missing is not filled with "(unsummarized)" in the body: the warning states how many there are and names each title once.
Nor is its title left empty in the body when the section came out empty in its chunk and again in the retry.
With a single call (without chunking), the summary remains the same as before.

## `local_classify`

```python
local_classify(text, labels) -> str
```

Returns **one** of the `labels`, without surrounding prose. Both parameters are
mandatory. Always one call: if the text does not fit, it is truncated.

## `local_extract`

```python
local_extract(fields, text=None, path=None) -> dict
```

Extracts structured fields. **Returns a pre-validated object**, with exactly the keys you requested — not a string that needs to be parsed.

| Parameter | | |
|---|---|---|
| `fields` | **required** | Field names, which are the JSON keys. |
| `text` / `path` | optional | The source. `path` does not consume context. |

Two things worth knowing that were only in the code:

- **Anything that is not data goes in the object itself**, under the reserved key `_local_delegate`
  (`truncated`/`warning` if a call ended due to `max_tokens`, `read_server_side`, `fallback`,
  `error`/`raw`; contract and old name table in
  [Configuration](Configuration.en.md#local_extract--json-with-schema)). Previously, this warning went as text
  before the JSON, which forced cleaning the string before it could be parsed.
- Requests a JSON restricted by schema from the backend (`LOCAL_DELEGATE_JSON_SCHEMA=auto`); if the backend
  does not support it, it retries in free mode.
- **Reads the entire input** (since 0.36.0). If it does not fit in the role, it extracts a partial
  object from each chunk (`null` for what does not appear) and a final step, also with a schema, which combines them. If only
  one partial brings data, that is the result and there is no final step. Previously, it truncated at the limit of the role.
  A field that the final step leaves as `null` takes the first non-null value from the partials, in order.
  If after chunking a field remains `null` in all chunks, `_local_delegate.chunked` reports it
  (`pieces`, `null_fields` and `notice`) and `warning` carries that notice if there is no other: that `null` can
  mean "not seen", not "does not exist" (#473).
- **If a fallback model responded**, it is stated in `_local_delegate.fallback` (which model
  responded, instead of which one and why), never within the requested fields.
- **Exactly the requested keys, even in free mode** (since 0.48.0, #541). If the model
  omits one, it returns as `null` (`_local_delegate.missing_keys`); if it writes it differently
  (`Name` ~ `name`, `endDate` ~ `end_date`) and the mapping is unique, it is renamed
  (`renamed_keys`); the extra one is removed from the data and its value remains in `_local_delegate.dropped`
  (`dropped_keys`). An empty `fields` or one containing only whitespace gives an error without calling the backend.
- **A "no data" marker is not passed as a value** (#586). If the model responds with a full
  `N/A`, `unknown`, `desconocido`, `no consta`, `-`, `?` or an empty string, the key returns as `null`,
  enters `missing_keys`, and its original text remains in `_local_delegate.placeholder_keys`, with
  a notice. Also the strings `"null"` and `"undefined"` (their text remains in `placeholder_keys`).
  `none`, `NA`, `0`, `"."`, `"--"`, `"..."` or text that only contains a marker are not touched.
- **The inflated count of a list is corrected by the program** (#586). If the input is a JSON object
  and the count of a top-level list is requested (`number_of_comments`, `num_comments`,
  `commentCount` with `"comments": [...]`), and the model gave nothing or gave a figure GREATER than the
  list, the value is its length and the model's figure remains in `_local_delegate.recounted_keys`,
  with a notice. A smaller figure is respected. It is not recounted if the JSON already contains a number whose name
  matches the list (`total_comments`, `meta.file_count`) or a generic total (`total_count`,
  `total`, `count`), if the list is nested, or if two keys match.
- **A root JSON array has a program-counted length** (#773). An unqualified field such as
  `number_of_items` (or `number_of_rules` when every record declares the type `rule`) is recounted
  even if the model gave too few; `recounted_keys` records the correction with `source: "$"`.
  If a different count disagrees with the array length and could refer to a subset, its value is
  kept with a warning and an entry in `_local_delegate.unverified_count_keys` containing the
  model's answer and `root_length`.
- **Type by field** (since 0.54.0, #692). Each field has its type in the JSON schema according
  to its name: a question (`tiene_tests`, `is_public`, or a name ending in `?`) is yes/no; a
  count (`number_of_comments`, `total_lines`, `commentCount`) is a number; a name that asks for
  several things (a numeral like `tres_reglas`, a quantifier like `todos_los_autores` or a
  plural like `licensed_user_limits`) is a list or a number, **never** a boolean; the rest
  accepts text, number, or boolean. If a value does not match its type, there is **one** retry that tells the model which field failed; if it fails again, the field becomes `null` and goes into `_local_delegate.type_mismatch_keys` (`{field: {"expected", "got"}}`) with a warning. When chunking, there is no retry: the value of the non-matching chunk is discarded before joining and is reported the same way. The output limit is calculated per field (512 minimum, 4096 maximum) instead of a fixed 512.
  With a JSON larger than the cap, a field whose key the prefilter finds whole (a single path, an object or a list) is returned with the shape it has in the source, without going through the model or the name-based type rule, and is listed in `_local_delegate.prefilter.exact` (#748).
- **Prefilter for block-style YAML (REQ-096).** The same prefilter serves a block-style YAML larger than
  the role's window: the program indexes its keys by indentation, with no new dependencies, and sends the
  model only the subtrees of the requested fields. A YAML with several documents (`---`) prefixes each
  path with its document number, so repeated paths do not overwrite each other. A flow-style YAML does not
  enter the prefilter: it follows the usual path, with a warning.
- **Data with their line (REQ-084).** With `path`, `local_extract` adds `_local_delegate.citations`: for
  each scalar value that appears literally in the file, `{field: {"line": N, "text": "..."}}`, computed by
  the program. A value that does not appear as is carries no citation. It is turned off with
  `LOCAL_DELEGATE_CITATIONS=0`.
- **Lines with `path`: the program always calculates them** (since 0.54.0, #694, #696, #697, #698; **breaking change**). If a field requests lines by its name (`sections_with_lines`, `funciones_con_lineas`, `heading_line`, `REQ_012_linea`…; not `location` nor a quantity like `total_lines`), its value is a **list** of `{"name", "start", "end"}` in file order (also with a singular name: a single-element list), or `null` if there are none. To read an element: `offset=start`, `limit=end-start+1`. No number written by the model reaches the value:
  - a **file index** (Python via `ast`, TS/JS, Markdown headings, unified diff files, ids like `REQ-012`) answers alone, without calling the model, when the name specifies what it wants in plural (`funciones_con_lineas`, `clases_con_lineas`, `secciones_con_lineas`, `requisitos_con_lineas`, `ficheros_con_lineas`, `lista_de_ficheros_con_sus_lineas`); if all fields are answered this way, there is no backend call and the panel row is `program_only`;
  - if the name adds a filter (`funciones_que_validan_entrada_con_lineas`) or requests a single element (`heading_line`), the model **chooses names** from the index catalog and the program provides its lines;
  - in the rest, the model **copies a literal chunk** of a line (an anchor) and the program searches for it exactly (case and accents matter; spaces are normalized). If the line is inside a table, a list item, or a code block, or starts a declaration or a section, the value covers that block.

  `_local_delegate.located` indicates how each field was answered (`{field: {"by": "program"|"selection"|"anchor", "index", "items", "unlocated"}}`). An element that could not be located remains with `null` lines and goes into `_local_delegate.unlocated` with its reason (`not_found`, `ambiguous` with up to 5 `candidates`, `too_short`, `in_comment`, `not_in_index`), with a warning: search for it with `grep -n`. The model no longer sees line numbers in the content or in the catalog. A location field that requires the model goes to the `code` role (Python, TS/JS) or `long`, never to the mechanical one (`role_reason` with `"reason": "location"`). If a field requests elements (`tareas_con_lineas`) and only section ranges arrive, it goes into `section_only_keys` (#633). A `.patch` without file headers reports this in `warning`. `lines_unverified`, `outline_copies`, and `diff_files` no longer exist in extract. With `text=`, a location field is just another field.

  Before and after:

  ```json
  "functions_with_lines": "StepsPanel.onSaveOrder: lines 317-321"
  "functions_with_lines": [{"name": "StepsPanel.onSaveOrder", "start": 317, "end": 321}]
  ```
- **A line response cut off by `max_tokens` is remade in halves** (#666). If a single call with a lines field is cut off, it is repeated in chunks (and the chunking again starts from whatever is still cut off), and the elements are joined by the program. If it still does not result in JSON, the error states that the cutoff was due to `max_tokens`. When chunking, each chunk cuts at the boundaries of the index blocks and an anchor is first sought within its chunk.
- **Table or list fields, and a cut response** (#819). A field whose name asks for a table, its rows or a list gets a larger output budget. If the response for a field that is not a lines field (list or text) is cut off by `max_tokens` and leaves no JSON, it is repeated once with the ceiling (4096). If it is still cut, the result carries the error, `truncated` and its warning.
- **Value from another row** (#650). If the value of a key only appears in a single row or line labeled in the input (HTML table, Markdown, CSV or TSV, JSON key, `label: value`) whose label best matches another requested key, the key goes into `_local_delegate.cross_filled_keys` (`{key: {"row", "other_key"}}`) with a warning. The value is not touched. The value must be the cell (with or without unit) or consist of cells from the row, not a fragment or surrounding prose. Remain silent if the value is repeated in the input, if no other key truly matches the row (two words, or one if one contains the other), in case of ties, with trivial values (booleans, yes/no, a single digit), and with location fields.
- **Changed negation** (#667). If a phrase in a value contains a negation (`no`, `not`, `don't`, `never`, `nunca`, `ni`, `evitar`...) that its input phrase does not have, or lost the one the input has, the key goes into `_local_delegate.polarity_flipped_keys` (`{key: {"value", "source", "flip"}}`, with `flip` = `added` or `removed`) with a warning. The value is not touched. The phrase of the value is searched for in the input by the first four letters of its words (at least two and 60%), so it also finds it translated between Spanish and English (`revisar`/`review`); and the word that negates the negation must be in the other phrase and not count among the two shared words. A line break within a paragraph does not cut the phrase; a blank line, a list item, a header, or a table cell does. Remain silent if the phrase does not appear, if the input says both things, if the input's negation comes from earlier in the same sentence ("don't review X, the adapters") or from a header or a `...:` line above its list ("## Do not do"), with a double negation ("do not mix without green CI"), with keys whose names contain a negation or a prohibition (`no_reintentar`, `do_not_retry`), with phrases of less than three words with content, with inputs of more than 400,000 characters, and with location fields. It does not see a phrase that the model joins with another until it resembles none of the input, nor languages that do not share roots with the input language.
- **A small entry with a table goes to the long model** (#586). Below `LOCAL_DELEGATE_LONG_INPUT_CHARS`, if the input contains a `<table` or `<tr` tag (followed by whitespace, `>` or `/`) or a line with two or more `|` followed by its separator line (with `--`), the call goes to the `long` role, also with a single field. Reason: the mechanical model answered with the value from another row in 8 of the 16 small tables measured (and in 7 of 8 keys requested alone); measured by the tool itself, the length did not exceed in any of those 8 (0 of 8 cases) nor failed.
  none of the 44 keys of the clean ones. From #650, a GFM table also counts as a table without external pipes (`Seats | Domains` over `--- | ---`), the compact separator `|-|-|`, an ARIA `role="table"`/`"grid"`/`"row"`, and three or more consecutive CSV rows (with commas or semicolons, two or more per row) or TSV, with the same number of separators outside of quotes and without any appearance of prose or code. The response states it in `_local_delegate.role_reason` (`{"role": "long", "reason": "table", "format": "html"|"aria"|"markdown"|"csv"|"tsv", "notice": …}`), also in an `error`/`raw` response; it is not included if the input was already going to `long` due to size and does not trigger a `warning`. The usage log row carries `role_reason: "table"`. The prompt is the same; the call uses the `long` role parameters and its fallback.
  - **What it costs**: inference median of 2.944 s with the long model versus 0.84 s with the mechanical one; 10 to 13 s more if the long model was not loaded (historical p90 of waiting with model change: 31.9 s), and the next mechanical call pays the price (about 5 s). If the long model fails, the `code` model responds, which has the most expensive load. While the backend changes models, other clients sharing it see it starting up.
  - **How to turn it off**: `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0` in the server environment, which it reads at startup.
  - **What it does not see**: a two-column CSV (one comma per line is half-prose), rows with quoted cells spanning several lines, a TSV row starting with an empty cell, a CSV written with whitespace after each comma and the last cell empty, a row with `=`, `[` or `: ` outside of quotes (a URL with `?id=5`) or with a cell of more than 8 words, a GFM table behind `> ` or the `+` of a diff, tables aligned with spaces, and `<div>` grids that only state it with classes (`row`, `cell`, `grid`, which also layout pages without tables) remain in the mechanical model and can cross over. On the side of over-triggering: a `<tr` in a JSON string, a code block or a diff also triggers it, and a short enumeration in prose (`Red, green, blue, and pink.` on three consecutive lines) can pass as CSV, and a page that only names `role="row"` passes as ARIA. A comma between two digits (`4,2`, `1,234`) does not count as CSV style, so prose with figures does not trigger it.
  - **What remains unresolved**: the case that opened #586 (33 KB, was already going to `long`, the value of a row that no one asked for) is not fixed, and there is no cross-value warning (its detector gave a false warning in the test and goes back to design). Any cross-over that remains occurs silently.

## `local_boilerplate`

```python
local_boilerplate(spec, language, target, overwrite=False) -> str
```

Generates code from a specification. **Writes the result to `target` and returns only a
receipt** of two lines (path, size, and the tokens that did not fit into the context). If a
fallback model responded, the notice is in the receipt, at the end; the file only contains what the model generated.

| Parameter | | |
|---|---|---|
| `spec` | **required** | What the code should do. |
| `language` | **required** | `python`, `typescript`, … |
| `target` | **required** | **Absolute** file path. Missing directories will be created. |
| `overwrite` | `False` | Overwrite `target` if it exists. Without it, it **fails before generating anything**. |

`target` is required **on purpose**: as an optional parameter, the savings would depend on the caller
remembering to use it, and there have been three consecutive measurements with zero adoption regarding that. The
generated code does not return to your context; to see it, open the file.

Since 0.48.0 (#542), with `overwrite=False`, writing is exclusive creation: if `target`
appears while the model is generating, the tool gives the "already exists" error and does not truncate it.

> **Changed in 0.27.0.** It used to return the code. If you have an old integration that expected
> to receive it, it now receives the receipt.

## `local_delegate`

```python
local_delegate(task, input, output_format, model=None, chunk="auto") -> str
```

The escape tool: any text→text task that does not have its own tool.

| Parameter | | |
|---|---|---|
| `task` | **required** | What to do, in one sentence. |
| `input` | **required** | The input text. |
| `output_format` | **required** | What form the output should take. **It is not decorative**: it is what makes the result reviewable. |
| `model` | auto | Forces a model from the permitted catalog. |
| `chunk` | `"auto"` | How to chunk if it does not fit. |

Chunks **piece by piece**, because a generic task can be a transformation and merging the
pieces would lose content.

## `local_lint_summary`

```python
local_lint_summary(path=None, text=None, max_words=200) -> str
```

Summarizes lint, test, or CI output: what failed, where, and why, without the thousand lines of noise. It is the tool for when a command spits out more than what fits — dump the output to a file and pass `path`. Map-reduce if necessary.

With a long log (the one going to the long role, in a single call or chunked), the program puts at the front the list of files and rule codes mentioned in the log, and if the summary leaves out any of the ten most mentioned files or codes, it adds them at the end in a "Not mentioned: ..." line.

With a log that does not fit in a single call (chunked), the summary has entries only for the **ten most mentioned files**; the program adds at the end how many more files the log mentions ("And N other files..."). The figures come from the program: the total for each of those files when the format allows it (ruff, tsc) and the occurrences of each code in the entire log; with logs that do not provide figures per file (pytest, eslint), the summary provides none. This way, a log of 150–210k characters no longer leaves the final summary cut off nor invents test counts per file. Some intermediate step might still end up cut off, and in that case, the response warns about it; whatever is lost there is covered by the program's list.

**Counts per file and per code per program (#717).** With a log that specifies the file for each code (concise ruff/flake8, full ruff, tsc), the response carries, at any size, a line written by the program, after the test totals line and before the warnings: "Log counts (read by program, override the text): pkg/core.py 3 (E501 2, E741 1) | pkg/util.py 1 (F401 1) · by code: E501 2, E741 1, F401 1." (up to ten files and ten codes, and how many more there are). If the summary gives a different total for a file, a different figure for a code (within a file's entry or outside the entries), or assigns a code to a file that the log does not provide, it also outputs `[local-delegate warning: the summary gives different figures than the log: "pkg/core.py": F401 (the log does not have it in that file); ...]`. Line and column numbers do not count as figures. A non-indented paragraph under a file title (`### a.py`) and its contents are not judged; a line naming log files mid-line only warns if its figure is neither that of those files nor that of the entire log. With other formats (eslint stylish, pytest, CI), nothing is added.

**Pytest log with failures.** If the log contains the pytest summary (`FAILED ...`/`ERROR ...`) and its lines match the totals line ("1 failed, 660 passed in ..."), the program reads the actual failures from there, with the `file:line` of each traceback, and provides them to the model instead of the list of files from the log: a file that only appears cited in a failure message is context for that failure, and files without failures have no entry (nor do they appear in "Not mentioned" or "And N other files..."). It then checks the response against those failures: if it provides an entry for a file without failures, fails to name a file with failures, or miscounts its failures, the response ends with `[local-delegate warning: the summary does not match the failures the program read in the log (N in total: ...). ...]`, along with the actual failures. If it matches, it is output as is.

**Input with nothing to summarize.** If the input is empty, contains only spaces, is a JSON report without diagnostics (`[]`, `{}`, `null`, the ESLint `[{"filePath": …, "messages": []}]`, the Semgrep or Bandit `{"results": [], "errors": []}`, or the Biome `"diagnostics": []`), or only contains known "no problems" lines ("All checks passed!", "0 problems", "✔ No problems found", "0 errors", "Success: no issues found...", a pytest where everything passed), the program responds without calling the model: "No findings: the input contains no errors, warnings, or failed tests to summarize", citing the log line when available, and with the usual read receipt if `path` was passed. Since no model is run, it is not recorded as a delegation (the same as with the open backend cutoff). Anything else goes to the model, and if the summary names files that do not appear in the input, the response ends with `[local-delegate warning: the summary names files that do not appear in the input and may be invented: …]`.

**Pytest files in green (#688).** A file that pytest only names in progress lines without failures (`tests/test_a.py .... [ 10%]`, also with colors, with `-v` and with `-v -n N`) is not included in the list of files given to the model. If the summary still provides an entry for it (the model reads this in the log itself), the response ends with `[local-delegate warning: the summary provides an entry for files in which the log reports no problems …]`, naming those files and those that the log does report. With failures in the log, that case is already flagged by the pytest failure check.

**Long lines without spaces.** Since 0.50.0, the search for inventory files and the search for counters in JSON report keys run in linear time: the dotted line from `python -m unittest` (20,000 dots used to cost about 40s of CPU) no longer blocks the daemon, and the files found are the same.

## `local_commit_msg`

```python
local_commit_msg(diff=None, path=None, style="conventional") -> str
```

Commit message from a diff.

| Parameter | | |
|---|---|---|
| `diff` / `path` | optional | The diff. For a large one, dump it to a file and pass `path`. |
| `style` | `"conventional"` | Message style. |

Performs map-reduce on the diff, and this matters more than it seems: a diff that does not fit and is **truncated** produces a message that only describes the beginning of the change.

**Language.** The prompt asks for the entire message (first line and body) in the language set by `LOCAL_DELEGATE_COMMIT_LANGUAGE` (`es`, `en`…; see [Configuration](Configuration.en.md)). Without the variable, it asks for the current language of the product (since 0.36.0; with `diff`, the predominant language of the texts in the diff, the previous rule, which in bilingual repos chose one or the other). Previously, it didn't ask for any and the model chose: measured over 30 commits of a repo documented in Spanish, one of the models wrote 17 in English. Since 0.44.0, the precedence is: `LOCAL_DELEGATE_COMMIT_LANGUAGE` → the language of the last commits of the repo containing the `path` (the last 20 subjects are read, without running `git`, and it only counts if at least 5 can be classified and 70% match in Spanish or English) → the product language. A diff passed as `diff=` or dumped in a temporary folder has no repo to infer from. Since 0.48.0, with `path`, if the language fell back to the product because there was no repo or its commits did not make it clear, the message carries a `[local-delegate warning: …]` suffix stating which language was used and how to change it (#546). In a newly created worktree, whose reflog does not yet have commits, the common git dir's reflog is also read (#548). Since 0.49.0, subjects are taken from the last 20 commits of HEAD (following the first parent), read from the git object store (loose or in packs, also as deltas) without running `git`; the reflog completes the votes if the objects cannot be read or provide too few. From a merge commit, it counts the first line of the body (where GitHub puts the PR title), not the subject written by the tool ("Merge pull request #N from..."). The reflog only stores what was typed in that copy: a copy receiving `main` with `git pull` has `pull: Fast-forward` lines without a subject and a few old `commit:` lines, and voted "language not clear" in a repo with English history (#548, reopened). The `/local-commit` command of the mod saves the diff inside the repo's git dir (deleted upon completion), so it takes the repo's language.

**Anchored to the diff.** Since 0.44.0, in the map-reduce, the final step receives—calculated without a model—the list of files with their status (A/M/D/R) and the top-level definitions added, removed, or touched, and it is asked not to mention anything outside of that and the notes: previously, a vague note allowed it to invent concepts that were not in the diff.

**Body.** Since 0.36.0, the message always carries a body of 2 to 6 bullet points stating what changes and why, also in the final step of the map-reduce. Limits: 700 tokens in the single call and 250 words in the final step. Previously, the body was optional, with 256 tokens and 90 words, and the model stopped after the first line (measured: 53–66 characters in 8 out of 10 calls).

**Time budget (since 0.50.0, #596).** With a very large diff, if reading all its parts does not fit within 95 s (the MCP client cuts off around 120 s), it stops reading parts, and stops repeating cut pieces or regrouping notes when time runs out, and drafts the message with what was read and the complete file inventory. The message warns how much was read.

**Changed conditions and diff type (since 0.51.0, #636).** In the map-reduce, the final step also receives the `-`/`+` lines of the changed conditions, copied literally from the diff (the code before its tests), and the type indicated by the diff itself: a `fix/…` branch, a diff of only tests or only documentation, or the CHANGELOG section where the entry belongs (`### Fixed`, `### Added`…) when its header appears in the diff. If the message brings another type, it is changed and a warning is issued. Every message drafted in parts ends with a notice stating this and listing those conditions, to allow reviewing it without having the diff in front. Previously, with the condition in a single part, the message could say the opposite of what the change did. A diff that fits in one call does not change.

## `local_translate`

```python
local_translate(target_lang, text=None, path=None) -> str
```

Translates. `target_lang` is mandatory; the source goes in `text` or `path`. Chunk it **piece by piece**,
which is the correct way to translate: the result must preserve the size of the original.

## `local_explain_code`

```python
local_explain_code(code=None, path=None, question=None) -> str
```

Explains code in prose, using the code model. With `question`, it answers something specific instead of providing a general explanation. If the file fits within the code role, a single call is made. If not (since 0.36.0; previously it was truncated), map-reduce: it splits it by top-level `def`/`class` without cutting any definition (decorators go with their respective definition), takes notes per function in each chunk, and drafts the explanation based on the notes, the `question`, and the **top-level name inventory**, calculated on the server, so it doesn't treat a list as complete if pieces are missing. Since 0.43.0, the notes for each chunk have their own output limit, proportional to the chunk and up to `LOCAL_DELEGATE_CHUNK_MAX_TOKENS`, instead of the common 764 tokens that used to cut them off. A file without such definitions is split by paragraphs and lines.

**Line numbers (since 0.44.0).** With `path`, the model sees each line as `N| line`, with its real number in the file, also within each map-reduce chunk; the notes say `name (line N)` and the final step preserves `name: line`. This allows asking "on which line is X?" and then reading only that range with `Read` (`offset`/`limit`) instead of the entire file. When using `code=` inline, it is not numbered. Since 0.47.3 (issue #531), if the model copies that `N| ` prefix at the beginning of a prose line in the response, the server removes it before verifying and returning it; it is preserved within fenced code blocks and in a line that reproduces line N of the file exactly as it is, because there it is a citation.

**The question reaches every step (since 0.47.0, issue #504).** In a chunked file, each chunk notes only what is useful to answer the `question` (or "Nothing relevant in this fragment") and the final step answers it or clearly states that the notes are insufficient. With a question, the response no longer includes the line of registered names not mentioned. Without a question, nothing changes.

**Checking of cited lines (since 0.47.0, issue #460).** With `path` and `question`, the server checks the response against the entire file at the end: the cited lines (`line N`, `lines N-M`, `L123`, `name: 123`, `228/233/236`) in which nothing mentioned by the citing phrase appears—neither in those lines nor in any line immediately before or after—are issued in a doubtful lines warning. Additionally, each code identifier from the question receives a line "Occurrences of `x` in the file (exact search): 233, 270, ...", with a limit of 20. The model's prose remains untouched. With `code` or without `question`, the output does not change. Since 0.50.0 (#616), if the file links another name to the cited one (`TOOL = 'local_summarize'`, `summarize_fn = readSummarize`, `import … as`), a line using that alias confirms the citation; a comparison or a longer expression does not create aliases. "The phrase that cites them" is literal (#627): a citation is checked against what its phrase names and the question identifiers, not against the rest of the paragraph (neither a `;` nor "e.g." breaks the phrase); a citation in parentheses is checked against its clause: what the parentheses note and what follows them until the first comma, `;`, `:`, or conjunction. If there is no code identifier there and the question does not name any either, the citation remains unchecked and does not appear in the warning. A word without backticks just before the parentheses counts only if the file writes it as a call, attached to a `(`.

**Truncated note combination (since 0.50.0, #598).** When chunked and with a question, a note-combining step truncated by `max_tokens` that cannot be split is repeated once with double the output margin (within what the backend accepts). If it remains truncated, the warning states that it occurred during note combination and that a claim that something does not happen may be due to the truncation.

**A "no information available" that contradicts the exact search triggers a warning (issue #527).** With `path` and `question`, in a chunked file, each chunk receives the lines where the question identifiers appear (calculated by the program) and cannot be dismissed with "Nothing relevant"; the final step receives those lines from the entire file. If, even so, the response says there is insufficient information while the exact search finds one of those identifiers, a `[local-delegate warning: …]` is added: the response is not considered valid and it is advisable to read those lines.

**Premise without support (since 0.48.0, issues #538 and #553).** With `path` and `question`, if the response asserts a word from the question that the file does not contain (by root, without accents, also as an English cognate), without denying it in any phrase or supporting it in a cited line or a file identifier, it triggers a warning: it may be confirming the premise of the question. A response that denies the premise ("there is no retention: it never deletes") does not trigger a warning. This is a programmatic safeguard; the prompt does not change. Nominalizations ("retention", "rotation") are compared and, since the reopened #538, nouns ending in -ente/-ante ("subagent", "client"). If the response takes one of those nouns for granted only in phrases that are indeed supported by real code ("partitioning by subagent is done in `by_side` (line 9)"), it instead receives a note: the file does not name that word and it is advisable to check those lines to ensure the code actually does that.

**Chunked diff (since 0.49.0, #582).** With `path` and a unified diff, the model knows that the `@@` header numbers are not patch lines; when chunking, each chunk knows by program which files it contains and on which lines, a note is taken per file and the response ends with the complete index of files and lines, calculated without the model.

## `local_describe_image`

```python
local_describe_image(path, question=None, max_words=200) -> str
```

Describes an image or answers a question about it using the vision model. `path` is
mandatory — the server reads the image; you do not attach it.

It is **image→text** and nothing else: it does not generate or edit images. The size limit is set by
`LOCAL_DELEGATE_MAX_IMAGE_MB` (8 MB by default).

**It does not measure (since #663).** It is used for content and general composition, not for verifying
alignment, sizes, distances, spacing, or whether text wraps to a new line at the pixel level: the
vision model claimed a button was misaligned between two bars and that a value was split into two
lines, but the DOM measurements (`getBoundingClientRect`, `Range.getClientRects`) disproved it.
That is measured. When the question or answer uses common words like alignment,
centering, pixels, distances, margins, offsets, compared sizes, spacing, or line breaks (in Spanish or in English), behind the model's response follows a
`[local-delegate warning: a vision model does not measure: …]`, before the savings receipt. It is a
programmatic guard based on words: the `vision` role prompt does not change, the model's response is returned as it came, and a description that uses those words without measuring anything ("a wide margin")
also carries the warning.

## `local_job`

```python
local_job(action, tool=None, arguments=None, job_id=None, wait_s=20) -> str
```

Runs a read tool in the background, so a long read (a huge file, many pieces) does not leave you waiting or
get cut off by the client's time limit. One tool with three actions:

- `action="start"`: `tool` is a read-only tool that accepts `path` (`local_summarize`, `local_extract`,
  `local_lint_summary`, `local_commit_msg`, `local_translate`, `local_explain_code`,
  `local_describe_image`) and `arguments`, its arguments as in a direct call. It returns at once
  `{"job_id", "state": "running"}`.
- `action="status"`: waits at most `wait_s` seconds (20 at most) for it to end and returns its `state`:
  `running` with `progress` and `inflight` (the phase: turn, slot, piece), `done` with `result` (the same
  thing a direct call would return), or `failed`/`cancelled` with `error`.
- `action="cancel"`: stops the job at its next stopping point and frees its turn and its slot.

A job lives in the daemon: it runs with the same turn, the same slot and the same deadline
(`LOCAL_DELEGATE_CALL_MAX_S`) as a direct call, and it is kept 30 minutes after it ends. It does not start
with delegation turned off. At most 8 at a time. It writes **a single row** in the usage log, the one of
its tool, with the `job` field; checking it writes nothing, so the saving is not counted twice. It does not
accept tools that write (`local_boilerplate`) or arguments with `target`.

## `local_status`

```python
local_status() -> str
```

Read-only diagnosis: backend, model catalog, log path, system VRAM and RAM,
resolved fallback strings (with the `loaded` step, and "non-resident" or "resident: X" depending
on whether llama-swap config has any model with effective TTL 0) and cooled models, with the
remaining time and how many consecutive times they have re-entered. Additionally, the **turn** of the
daemon ("Turn: yes (collisions: …; in use: …; waiting: N)" or "Turn: no (<reason>)") and the **reference rate**
of each model (the median tok/s used to decide "slow", and how many samples it has).
**It does not call the chat backend**, so it serves to know if the backend responds, but **does not**
test if the credential works — for that, a tool that actually exercises the model is needed.
For a complete installation diagnosis, use `local-delegate doctor` (see
[Installation](Integration-install.en.md)).

---

## If the model falls into a loop

Sometimes a model ends its answer repeating the same line, sentence or block until it runs out of
`max_tokens` (#807). The text tools do not hand that out:

- If the end repeats the same thing four times or more, it is trimmed and the result carries a notice.
- If the output was cut by `max_tokens` or the repetition takes more than a third, the call is retried
  once with a repetition penalty (`frequency_penalty`), and that answer is used if it comes out clean.
- The input says how much repetition is legitimate. What it repeats is kept as many times as it
  repeats it, and in `local_translate` and `local_delegate` the output may hold as many equal rows in
  a row as the input, even with another text.
- In `local_boilerplate` and `local_describe_image`, where ten equal rows may be what was asked for,
  only an answer that ran out of `max_tokens` while repeating counts as a loop.
- `local_extract` and `local_classify` do not go through this: their output is JSON and has its own
  validation.

## Which model each profile uses

Four profiles, all changeable by environment (see [Configuration](Configuration.en.md)):

| Profile | Variable | Default | Used by |
|---|---|---|---|
| mechanical | `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | summarize, classify, extract, translate, delegate |
| long context | `LOCAL_DELEGATE_MODEL_LONG` | `qwen38-27b` (fallback: `gemma4-26b-a4b`) | the same, when the input is large |
| code | `LOCAL_DELEGATE_MODEL_CODE` | `inkling2-mini` (previous: `qwen36-35b-a3b`) | boilerplate, commit-msg, explain code, `local_extract` line fields in code |
| vision | `LOCAL_DELEGATE_MODEL_VISION` | `qwen36-35b-a3b-vision` (light: `gemma4-12b`) | describe images |

Vision uses Qwen3.6 35B-A3B with `--mmproj` by default since 0.55.0: in the #699 measurement it
did not invent any layout defects (gemma4-12b, 5 of 9). On a machine with less VRAM, `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b`.

The switch from mechanical to long is **automatic** and is decided by probing the size: file bytes
for `path`, characters for `text`.

## Turn: two tools that don't remove the model

In the daemon, with a local llama-swap and readable `LLAMASWAP_CONFIG`, each delegation **requests turn**
before its concurrency slot. Two models **collide** if loading one evicts the other, with the
same rule as llama-swap (same group with `swap: true`, or one `exclusive` and the other not
`persistent`). A delegation whose model collides with what is in use **waits**, in a queue; one with
a compatible model passes without waiting if it doesn't also collide with what the ones ahead are requesting. Thus, a
summary and a commit message launched at the same time no longer evict the model for each other: the
second waits and then loads its own.

- The panel shows that wait as **local wait** ("waiting for daemon turn (in use: …)"), and the
  log saves how long it lasted (`turn_wait_ms`).
- A fallback jump **releases** its slot and requests turn for the new model, at the end of the queue.
- Safety net: if the first in the queue has `LOCAL_DELEGATE_TURN_MAX_S` (600 s) waiting
  **and** the daemon has the same amount of time without starting or finishing any backend calls, it is granted the same (`turn: "forced"` in the log).
- Without topology (without `LLAMASWAP_CONFIG`, matrix router, remote backend…) there is no turn and everything goes
  as before; `local_status` says why. Processes that don't go through the daemon (a loose `stdio`, the Mac) don't request turn.
- A turn wait plus inference can exceed your MCP client's deadline: see
  [MCP client deadlines](Integration-install.en.md#mcp-client-timeouts).

## Affinity: Using the Loaded Model

If the large model is already in memory, it's sometimes better to use it for a mechanical task rather than displacing it to load the smaller one. The daemon does this **only** where a previous measurement approved it: a "tool → alternative model" cell that passed, against the role model, the approval criterion written before measuring (`benchmarks/afinidad-2026-10/veredicto.json`). Today there are **four cells approved** (one for lint, one per language), all against the mechanical role (`gemma3-4b`); the commit cell was measured against the code role:

| Tool | Alternative | Status |
|---|---|---|
| `local_translate` | `gemma4-26b-a4b` | approved |
| `local_translate` | `qwen36-35b-a3b` | approved |
| `local_lint_summary` | `gemma4-26b-a4b` | approved in 0.35, rejected in 0.36.0 (the model stopped naming the rule codes) and **approved again, one cell per language** (`es` and `en`), since the mechanical call carries the log code inventory; the other language cell is not used (`benchmarks/afinidad-2026-10/reevaluation-lint-counts/verdict.json`) |
| `local_delegate` | `gemma4-26b-a4b` | approved |
| `local_classify`, `local_extract` (both alternatives); `local_lint_summary` and `local_delegate` with `qwen36-35b-a3b` | — | rejected |
| `local_commit_msg` | `gemma4-26b-a4b` | rejected, against `qwen36-35b-a3b` (the code role); also, by user decision, without commit affinity |

`local_summarize` is excluded, and never leaves code or gets to the mechanical model or with an explicit `model`. With an approved cell, the alternative is used if it's in use by the daemon itself or **loaded with margin**: `ready` in `/running`, without a model change pending from another client that would displace it, and with a TTL of 0, an in-flight request or at least `LOCAL_DELEGATE_AFFINITY_MARGIN_S` (5s) of TTL ahead. If someone is waiting their turn, affinity doesn't sneak in. If the role is already loaded, the role is used.

- **Footprint.** Each cell was measured with a GGUF, some flags (`-ncmoe`, context, caches, `--reasoning`, `--mmproj`) and specific prompts. If the current configuration differs, the cell is not used and `doctor` warns ("affinity without basis"). On **another machine**, where the measured GGUF paths don't exist, the affinity remains **inert** and `doctor` says this in the details, without `[WARN]`.
- **If the alternative fails**, the role model and its chain are tested, also due to capacity failure (the affinity was chosen by the daemon, not the caller). Outside of affinity, a capacity failure still doesn't have a backup if there's nothing in `loaded` (see [Configuration](Configuration.en.md#model-fallback)).
- With the role model cooling down, there's no affinity: it goes to the role's chain, as always.
- In the log: `routing: "affinity"`, `model_requested` (the role's), `affinity_foreign_flight` and, if the alternative had to be loaded, `affinity_failed`; if the alternative failed, `affinity_dropped` and `affinity_dropped_class`. **This doesn't count as a backup** on the panel. See [Savings & metrics](Savings-and-metrics.en.md#what-is-measured).

## When Not to Delegate

These tools are for mechanical steps with a clear output format. What asks for criteria, architecture, chained reasoning or crossing multiple sources **should not** be delegated: the savings don't compensate for a result that needs to be redone.

## See Also

- **[Savings & metrics](Savings-and-metrics.en.md)** — how savings are counted for each call.
- **[Remote backend](Remote-backend.en.md)** — where `path` is resolved when the model is on another machine.
- **[Troubleshooting](Troubleshooting.en.md)** — what to do when a tool responds with `401` or the backend is not available.
- **[Local, API or rented GPU](Cloud-or-local.en.md)** — when each backend is advantageous, what comes out of the machine, and how the fidelity of text tools was measured.
