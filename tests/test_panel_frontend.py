"""panel-redesign-astro: the panel's front, its own tests and the built page (REQ-005, REQ-010)."""

from __future__ import annotations

import html
import itertools
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from local_delegate import cost, legacy_names
from local_delegate.web import metrics

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "frontend" / "apps" / "panel"
SOURCE = APP / "src"
BUILT = ROOT / "src" / "local_delegate" / "resources" / "panel"
CATALOG = ROOT / "src" / "local_delegate" / "resources" / "i18n"
#: The first line that runs TypeScript without flags, as `frontend/package.json` asks.
MIN_NODE = (22, 23, 4)
#: Without the typeface; the frozen drawing library is not part of the build.
MAX_BUILT_BYTES = 380 * 1024

if not APP.is_dir():
    pytest.skip("frontend/ is not in the tree (sdist)", allow_module_level=True)


def _node() -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    said = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30).stdout
    version = tuple(int(part) for part in re.findall(r"\d+", said)[:3])
    if version < MIN_NODE:
        pytest.skip(f"node {said.strip()} does not run TypeScript; {MIN_NODE} or later is needed")
    return node


def _sources(*suffixes: str) -> list[Path]:
    files = [f for f in sorted(SOURCE.rglob("*")) if f.suffix in suffixes]
    assert files, f"no {suffixes} under {SOURCE}"
    return files


def _page() -> str:
    return (BUILT / "index.html").read_text(encoding="utf-8")


def _built(suffix: str) -> str:
    files = sorted((BUILT / "panel").glob(f"*{suffix}"))
    assert files, f"no {suffix} in the built panel"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


# --- The front's own tests -----------------------------------------------------------------------


def test_the_front_passes_its_own_tests():
    run = subprocess.run(
        [_node(), "--test", *(str(f) for f in sorted((APP / "test").glob("*.test.ts")))],
        cwd=APP,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert run.returncode == 0, run.stdout[-4000:] + run.stderr[-2000:]
    passed = re.search(r"^\S+ pass (\d+)$", run.stdout, re.MULTILINE)
    assert passed and int(passed.group(1)) >= 55, run.stdout[-1000:]


def _rows() -> list[dict]:
    """The shapes a usage row can have, crossed: each field that changes the accounting."""
    base = {"ts": "2026-12-20T12:00:00+00:00", "tool": "local_summarize", "model": "m"}
    caller = {"caller_model": "claude-opus-5-5", "caller_thread": "main"}
    shapes = itertools.product(
        ({"ok": True}, {"ok": False}, {"ok": False, "connection_failure": True, "chunks": 2}),
        ({"source": "path"}, {"source": "inline"}, {}),
        ({}, {"input_unit": "bytes"}, {"tool": "local_describe_image"}),
        ({}, {"output_to_file": True}, {"coalesced": True}, {"program_only": True}),
        (
            {"chars_in": 40_001, "chars_out": 1_203},
            {
                "chars_in": "9000",
                "chars_out": "x",
                "tokens_in": 2_500,
                "tokens_out": 90,
                "chunks": 4,
            },
            {"chars_in": 10, "chars_out": 9_999, "tokens_in": 0, "tokens_out": 0},
            {},
        ),
    )
    rows = [{**base, **caller, **dict(itertools.chain(*(d.items() for d in s)))} for s in shapes]
    extras = (
        {"model_requested": "a"},
        {"model_requested": "a", "routing": "affinity"},
        {"ok": False, "error_class": "configuracion"},
        {"fallback_class": "timeout"},
    )
    return rows + [{**base, **caller, "source": "path", "chars_in": 8_000, **e} for e in extras]


#: Name in the panel -> name in the server.
SAME_FIGURE = {
    "calls": "backend_calls",
    "tokensIn": "tokens_in",
    "tokensOut": "tokens_out",
    "saved": "saved",
    "returned": "returned",
    "net": "net",
    "estimated": "estimated",
    "fallback": "fallback",
    "cause": "cause",
    "charsSavedText": "chars_saved_text",
    "bytesSavedImage": "bytes_saved_image",
    "charsSavedOutput": "chars_saved_output",
    "charsReturned": "chars_returned",
    "failed": "failed",
    "connectionFailed": "connection_failed",
}


def test_the_detail_of_a_delegation_counts_like_the_server(tmp_path):
    rows = cost.merge(_rows(), log_dir=tmp_path)
    script = f"""
import {{ readFileSync }} from "node:fs";
import {{ loadTexts }} from "{(SOURCE / "lib" / "i18n.ts").as_uri()}";
import {{ acct }} from "{(SOURCE / "lib" / "accounting.ts").as_uri()}";
const {{ rows, legacy }} = JSON.parse(readFileSync(0, "utf-8"));
loadTexts({{ i18n: {{ es: {{}}, en: {{}} }}, legacy_values: legacy }});
console.log(JSON.stringify(rows.map(acct)));
"""
    run = subprocess.run(
        [_node(), "--input-type=module", "-e", script],
        input=json.dumps({"rows": rows, "legacy": legacy_names.PANEL_VALUE_ALIASES}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    seen = json.loads(run.stdout)
    assert len(seen) == len(rows)
    for row, js in zip(rows, seen, strict=True):
        server = metrics._accounting(row)
        assert {k: js[k] for k in SAME_FIGURE} == {k: server[v] for k, v in SAME_FIGURE.items()}, (
            row
        )
    # The sample has to reach the figures, or every comparison is zero against zero.
    assert any(js["net"] > 0 for js in seen)
    assert any(js["net"] < 0 for js in seen)
    assert any(js["cause"] == "configuration" for js in seen)


# --- The source ----------------------------------------------------------------------------------


def test_only_the_client_layer_talks_to_the_network():
    """REQ-010: a section never asks by itself; the scheduler and its cancellation see them all."""
    outside = re.compile(r"\bfetch\s*\(|XMLHttpRequest|EventSource|WebSocket|sendBeacon")
    found = {
        f.relative_to(SOURCE).as_posix()
        for f in _sources(".ts", ".astro")
        if outside.search(f.read_text(encoding="utf-8"))
    }
    assert found == {"api/request.ts"}


def test_the_data_is_painted_as_text():
    """The log carries names of folders and answers of a model: none of it is ever markup."""
    markup = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|set:html|\beval\(")
    # Our own mark, read from the package while building: no data goes through it.
    brand = '<span class="mark" aria-hidden="true" set:html={mark} />'
    for file in _sources(".ts", ".astro"):
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            line = line.replace(brand, "")
            assert not markup.search(line) or line.lstrip().startswith(("//", "*", "/*")), (
                f"{file.name}:{number}: {line.strip()}"
            )


def _keys_in_use() -> set[str]:
    literal = re.compile(r"""\bT\(\s*"([\w.]+)"|data-t(?:-rich|-title|-aria)?="([\w.]+)\"""")
    return {
        one or other
        for file in _sources(".ts", ".astro")
        for one, other in literal.findall(file.read_text(encoding="utf-8"))
    }


@pytest.mark.parametrize("language", ["es", "en"])
def test_every_text_asked_for_is_in_the_catalogue(language):
    texts = json.loads((CATALOG / language / "panel.json").read_text(encoding="utf-8"))
    used = _keys_in_use()
    assert len(used) > 100
    assert sorted(key for key in used if f"panel.{key}" not in texts) == []


def test_every_reason_a_hook_records_has_its_label():
    """With the real log, «mcp_absent» and «step_aside» came out raw: the list was kept by hand."""
    hooks = ROOT / "src" / "local_delegate" / "resources" / "hooks"
    recorded = {
        reason
        for file in hooks.glob("*.py")
        for reason in re.findall(
            r"""["']?reason["']?\s*[=:]\s*["'](\w+)["']""", file.read_text(encoding="utf-8")
        )
    }
    assert {"small", "step_aside", "mcp_absent"} <= recorded
    known = (SOURCE / "lib" / "labels.ts").read_text(encoding="utf-8")
    known = re.search(r"hookReason: \[(.*?)\]", known, re.DOTALL).group(1)
    assert sorted(recorded - set(re.findall(r'"(\w+)"', known))) == []


def test_every_known_value_has_its_text():
    known = (SOURCE / "lib" / "labels.ts").read_text(encoding="utf-8")
    table = re.search(r"const KNOWN.*?= \{(.*?)\n\};", known, re.DOTALL).group(1)
    kinds = re.findall(r"(\w+): \[(.*?)\]", table, re.DOTALL)
    assert len(kinds) >= 8
    for language in ("es", "en"):
        texts = json.loads((CATALOG / language / "panel.json").read_text(encoding="utf-8"))
        for kind, values in kinds:
            for value in re.findall(r'"([\w-]+)"', values):
                assert f"panel.label.{kind}.{value}" in texts


def test_the_markup_has_no_text_of_its_own():
    """REQ-045 for `.astro`: a text for people comes from the catalogue, by its key."""
    allowed = {"local-delegate", "local·delegate", "–", "tok", "0 %", "100 %", "ES", "EN", "/", "%"}
    for file in _sources(".astro"):
        text = file.read_text(encoding="utf-8")
        body = text.split("---", 2)[2] if text.startswith("---") else text
        body = re.sub(r"<script.*?</script>|\{/\*.*?\*/\}|<!--.*?-->", "", body, flags=re.DOTALL)
        # What is inside braces is code; from the inside out, because they nest.
        while (bare := re.sub(r"\{[^{}]*\}", "", body)) != body:
            body = bare
        for piece in re.findall(r">([^<>]+)<", body):
            said = html.unescape(piece).strip()
            assert not said or said in allowed, f"{file.name}: {said!r}"


# --- The built page ------------------------------------------------------------------------------


def test_the_page_has_one_place_for_the_boot_data():
    page = _page()
    assert page.count(metrics.PANEL_BOOT_MARKER) == 1
    assert '<script type="application/json" id="ld-boot">__LD_BOOT__</script>' in page


def test_the_page_asks_nobody_else():
    """REQ-005: neither a font, nor a script, nor an image from another origin."""
    for text in (_page(), _built(".css")):
        links = re.findall(r"""(?:src|href|action)=["']?([^"'\s>]+)|url\(["']?([^"')]+)""", text)
        assert links
        for one, other in links:
            assert re.match(r"[/#](?!/)", one or other), one or other
    # In the program the only absolute address is the one of the SVG namespace, if any.
    absolute = set(re.findall(r"""["'`](https?://[^"'`]*)""", _built(".js")))
    assert absolute <= {"http://www.w3.org/2000/svg", "http://", "https://"}, absolute


def test_the_page_obeys_its_content_policy():
    page, styles = _page(), _built(".css")
    assert not re.search(r"<style|\sstyle=|\son\w+=", page)
    assert "data:" not in page and "data:" not in styles
    # One inline script that runs: the theme, before the first paint. The daemon signs it.
    assert len(metrics.inline_scripts(page, executable_only=True)) == 1


def test_nothing_moves_by_itself_and_whoever_asks_gets_stillness():
    styles = _built(".css")
    assert "infinite" not in styles
    assert "prefers-reduced-motion:reduce" in styles.replace(" ", "")


def test_whoever_has_no_javascript_reads_why():
    """The text is baked at build time: an empty paragraph went out once without a word."""
    page = html.unescape(_page())
    for language in ("es", "en"):
        texts = json.loads((CATALOG / language / "panel.json").read_text(encoding="utf-8"))
        assert f'<p lang="{language}">{texts["panel.noscript.message"]}</p>' in page


def test_the_built_panel_stays_light():
    weight = sum(f.stat().st_size for f in BUILT.rglob("*") if f.is_file() and f.suffix != ".woff2")
    assert weight <= MAX_BUILT_BYTES, f"{weight} bytes"


def test_the_daemon_serves_the_built_page_and_all_it_links(monkeypatch):
    monkeypatch.delenv(metrics.PANEL_ENV, raising=False)  # `conftest.py` asks for the old one
    client = TestClient(metrics.app, client=("127.0.0.1", 50000))
    response = client.get("/")
    assert response.status_code == 200
    assert 'id="ld-boot"' in response.text, "the daemon served the previous panel"
    assert "style-src 'self'" in response.headers["content-security-policy"]
    linked = set(re.findall(r"""(?:src|href)="(/[^"#]+)\"""", response.text))
    linked |= {
        f"/panel/{f.relative_to(BUILT / 'panel').as_posix()}"
        for f in (BUILT / "panel").rglob("*")
        if f.is_file()
    }
    assert {"/favicon.svg", "/vendor/chart.umd.min.js"} < linked
    for address in sorted(linked):
        assert client.get(address).status_code == 200, address
    stats = client.get("/api/stats", params={"tz_offset_min": -180})
    assert stats.status_code == 200
    assert set(stats.json()["series"]) == {
        "by_day", "by_tool", "by_model", "by_source", "latency_avg_ms"
    }  # fmt: skip
