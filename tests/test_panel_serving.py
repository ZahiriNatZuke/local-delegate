"""panel-redesign-astro, REQ-012 to REQ-016 and REQ-020: the daemon serves the built panel."""

from __future__ import annotations

import base64
import hashlib
import json
import re

import pytest
from fastapi.testclient import TestClient
from panel_fake import APP_CSS, APP_JS, FILES, INDEX, THEME_SCRIPT, install_fake_panel

from local_delegate import i18n, legacy_names
from local_delegate.web import metrics

IMMUTABLE = "private, max-age=31536000, immutable"


@pytest.fixture
def panel(monkeypatch, tmp_path):
    return install_fake_panel(monkeypatch, tmp_path)


def _client() -> TestClient:
    return TestClient(metrics.app, client=("127.0.0.1", 50000))


def _boot(page: str) -> dict:
    found = re.search(
        r'<script type="application/json" id="ld-boot">(.*?)</script>', page, re.DOTALL
    )
    assert found
    return json.loads(found.group(1))


def test_the_page_carries_the_boot_data(panel):
    response = _client().get("/")
    assert response.status_code == 200
    assert metrics.PANEL_BOOT_MARKER not in response.text
    boot = _boot(response.text)
    assert boot["i18n"] == metrics.panel_catalogs()
    assert set(boot["i18n"]) == set(i18n.LANGUAGES)
    assert boot["legacy_values"] == json.loads(json.dumps(legacy_names.PANEL_VALUE_ALIASES))
    assert metrics.render_index() == response.text


def test_a_closing_tag_inside_a_text_does_not_break_the_page(panel, monkeypatch):
    nasty = {"panel.x": "</script><script>alert(1)</script>"}
    monkeypatch.setattr(metrics, "panel_catalogs", lambda: {"es": nasty, "en": nasty})
    page = _client().get("/").text
    assert _boot(page)["i18n"]["en"] == nasty
    assert metrics.inline_scripts(page, executable_only=True) == [THEME_SCRIPT]


def test_the_headers_of_the_page(panel):
    headers = _client().get("/").headers
    digest = base64.b64encode(hashlib.sha256(THEME_SCRIPT.encode()).digest()).decode()
    assert headers["content-security-policy"] == (
        f"default-src 'self'; script-src 'self' 'sha256-{digest}'; style-src 'self'; "
        "img-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["cache-control"] == "no-cache"


def test_no_other_page_can_frame_the_panel(panel):
    rules = _client().get("/").headers["content-security-policy"].split("; ")
    assert "frame-ancestors 'none'" in rules


def test_the_hash_is_of_the_newlines_the_browser_sees(monkeypatch, tmp_path):
    script = "const a = 1;\nconst b = 2;"
    crlf = INDEX.replace(THEME_SCRIPT, script).replace("\n", "\r\n")
    install_fake_panel(monkeypatch, tmp_path, crlf)
    response = _client().get("/")
    assert "\r" not in response.text
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in response.headers["content-security-policy"]


@pytest.mark.parametrize(
    ("name", "content_type"),
    [(APP_JS, "text/javascript; charset=utf-8"), (APP_CSS, "text/css; charset=utf-8")],
)
def test_a_built_file_is_served_and_cached_for_long(panel, name, content_type):
    response = _client().get(f"/panel/{name}")
    assert response.status_code == 200
    assert response.content == FILES[name]
    assert response.headers["content-type"] == content_type
    assert response.headers["cache-control"] == IMMUTABLE
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "name", ["app.js", "coin.original.svg", "app.Bx1a2.js", "LICENSE.txt", "sub/deep.js"]
)
def test_a_file_without_a_fingerprint_is_asked_for_again(panel, name):
    target = panel / "panel" / name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(b"x")
    response = _client().get(f"/panel/{name}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


def test_every_file_of_the_built_panel_carries_its_fingerprint():
    """What lives under `/panel/` is kept a year by the browser: a new content needs a new name."""
    files = [f for f in (metrics.PANEL_DIR / "panel").rglob("*") if f.is_file()]
    assert files
    assert [f.name for f in files if not metrics._FINGERPRINT_RE.fullmatch(f.name)] == []
    # Control: the names a hand would give do not pass.
    for plain in ("app.js", "coin.original.svg", "app.min.css", "jost-latin.woff2"):
        assert not metrics._FINGERPRINT_RE.fullmatch(plain), plain


@pytest.mark.parametrize("path", ["/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"])
def test_there_are_no_automatic_documentation_pages(path):
    assert _client().get(path).status_code == 404
    # Control: the same app does answer.
    assert _client().get("/api/status").status_code == 200


@pytest.mark.parametrize(
    ("name", "content_type"),
    [
        ("a.mjs", "text/javascript; charset=utf-8"),
        ("f.woff2", "font/woff2"),
        ("i.svg", "image/svg+xml"),
        ("d.json", "application/json"),
        ("p.png", "image/png"),
        ("LICENSE.txt", "text/plain; charset=utf-8"),
        ("sub/deep.js", "text/javascript; charset=utf-8"),
    ],
)
def test_the_content_type_of_each_kind(panel, name, content_type):
    target = panel / "panel" / name
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(b"x")
    response = _client().get(f"/panel/{name}")
    assert response.status_code == 200
    assert response.headers["content-type"] == content_type


@pytest.mark.parametrize(
    "path",
    [
        "/panel/",
        "/panel/missing.js",
        "/panel/sub",
        "/panel/notes.md",
        "/panel/.hidden.js",
        "/panel/%2e%2e/index.html",
        "/panel/%2e%2e%2findex.html",
        "/panel/..%2findex.html",
        "/panel/..%5cindex.html",
        "/panel/..%5c..%5csecret.js",
        "/panel/sub%2f%2e%2e%2f%2e%2e%2findex.html",
        "/panel//etc/passwd",
        "/panel/%2fetc%2fpasswd",
        "/panel/C:%5cWindows%5cwin.ini",
        "/panel/nul",
        "/panel/NUL.js",
        "/panel/con.json",
        "/panel/com1.js",
        "/panel/app.js%00.png",
        f"/panel/{APP_JS}.",
        f"/panel/{APP_JS}%20",
        f"/panel/{APP_JS}::$DATA",
    ],
)
def test_nothing_else_is_served_under_panel(panel, path):
    (panel / "secret.js").write_bytes(b"secret")
    (panel / "panel" / "sub").mkdir()
    (panel / "panel" / "notes.md").write_bytes(b"notes")
    (panel / "panel" / ".hidden.js").write_bytes(b"hidden")
    assert _client().get(path).status_code == 404


@pytest.mark.parametrize("path", ["../secret.js", "..\\secret.js", "/etc/passwd", "sub/../../x.js"])
def test_the_path_check_refuses_to_leave_the_folder(panel, path):
    (panel / "secret.js").write_bytes(b"secret")
    assert metrics._panel_file(path) is None


def test_a_link_that_leaves_the_folder_is_not_followed(panel, tmp_path):
    outside = tmp_path / "outside.js"
    outside.write_bytes(b"outside")
    try:
        (panel / "panel" / "link.js").symlink_to(outside)
    except OSError:
        pytest.skip("this system does not let the test create a symbolic link")
    assert _client().get("/panel/link.js").status_code == 404


def _assert_not_built(client: TestClient, lang: str = "en") -> None:
    response = client.get("/", params={"lang": lang})
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["cache-control"] == "no-store"
    assert i18n.t_lang(lang, "common.panel_not_built.title") in response.text
    assert "python scripts/build_panel.py" in response.text
    assert client.get("/api/stats").status_code == 200


@pytest.mark.parametrize("lang", ["es", "en"])
def test_without_the_folder_the_root_says_how_to_build_it(monkeypatch, tmp_path, lang):
    install_fake_panel(monkeypatch, tmp_path)
    monkeypatch.setattr(metrics, "PANEL_DIR", tmp_path / "absent")
    _assert_not_built(_client(), lang)
    assert metrics.render_index() is None


@pytest.mark.parametrize(
    "index",
    [INDEX.replace("__LD_BOOT__", "{}"), INDEX + "<!-- __LD_BOOT__ -->", None],
    ids=["no marker", "twice", "no index"],
)
def test_a_wrong_build_is_not_served(monkeypatch, tmp_path, index):
    install_fake_panel(monkeypatch, tmp_path, index)
    _assert_not_built(_client())


def test_chart_js_is_revalidated_with_a_strong_etag():
    client = _client()
    first = client.get("/vendor/chart.umd.min.js")
    etag = first.headers["etag"]
    assert etag == f'"{hashlib.sha256(first.content).hexdigest()}"'
    assert first.headers["cache-control"] == "no-cache"
    for header in (etag, f"W/{etag}", f'"other", {etag}', "*"):
        again = client.get("/vendor/chart.umd.min.js", headers={"If-None-Match": header})
        assert again.status_code == 304
        assert again.content == b""
        assert again.headers["etag"] == etag
    stale = client.get("/vendor/chart.umd.min.js", headers={"If-None-Match": '"other"'})
    assert stale.status_code == 200
    assert stale.content == first.content
