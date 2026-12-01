"""`setup --serve` and `setup --join` (REQ-036): generated files, the key never in clear in them,
pairing against a simulated loopback server, HOME and credential store simulated."""

from __future__ import annotations

import copy
import http.server
import shutil
import subprocess
import threading
from pathlib import Path
from typing import ClassVar

import pytest
import yaml

from local_delegate import credential_store, keychain, setup

KEY = "test-key-not-a-secret"


def _profiles() -> dict:
    profiles = copy.deepcopy(setup.load_profiles())
    for name, asset in profiles["models"].items():
        asset["sha256"] = (name.encode().hex() * 8)[:64].ljust(64, "0")
    return profiles


class FakeStore:
    def __init__(self, fail: bool = False) -> None:
        self.data: dict[str, str] = {}
        self.fail = fail

    def write(self, service: str, value: str) -> None:
        if self.fail:
            raise credential_store.CredentialStoreError("write_failed")
        self.data[service] = value

    def read(self, service: str) -> str | None:
        return self.data.get(service)


@pytest.fixture(autouse=True)
def _simulated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("LOCAL_DELEGATE_LOG", str(tmp_path / "usage.jsonl"))


@pytest.fixture
def served(tmp_path):
    lines: list[str] = []
    opts = setup.ServeOptions(directory=tmp_path / "serve", profiles=_profiles(), say=lines.append)
    return opts, lines


def test_render_has_hardening_and_no_key(served):
    opts, _ = served
    script = setup.render_serve(opts)["serve.sh"]
    assert "set -euo pipefail" in script and "umask 077" in script
    assert "chmod 600" in script and "$ETC/api-key" in script
    # The key is generated on the server and never goes in a unit, a command line or -e.
    assert "docker run" in script and " -e " not in script and "--env" not in script
    assert KEY not in script
    assert "apiKeys" in script
    assert "--https=443" in script and "tailscale funnel" not in script.lower()
    assert "127.0.0.1:8080:8080" in script
    for name, asset in opts.profiles["models"].items():
        if name in script:
            assert asset["sha256"] in script


def test_unit_has_no_secret_and_mounts_config_read_only(served):
    opts, _ = served
    script = setup.render_serve(opts)["serve.sh"]
    unit = script.split("<<'UNIT_EOF'\n")[1].split("\nUNIT_EOF")[0]
    assert "api-key" not in unit and "apiKeys" not in unit
    assert "config.yaml:/app/config.yaml:ro" in unit


def test_cloud_init_is_valid_yaml_and_carries_the_script(served):
    opts, _ = served
    out = setup.render_serve(opts)
    doc = yaml.safe_load(out["cloud-init.yaml"])
    entry = doc["write_files"][0]
    assert entry["content"].rstrip("\n") == out["serve.sh"].rstrip("\n")
    assert entry["permissions"] == "0700"
    assert "api-key" in entry["content"] and KEY not in out["cloud-init.yaml"]


def test_models_yaml_parses_and_uses_image_paths(served):
    opts, _ = served
    doc = yaml.safe_load(setup.serve_models_yaml(opts.profiles, 24))
    assert doc["models"]
    assert all(m["cmd"].startswith("/app/llama-server") for m in doc["models"].values())


def test_caddy_needs_a_valid_domain_and_uses_it(served):
    opts, _ = served
    opts.tls = setup.TLS_CADDY
    with pytest.raises(setup.SetupError):
        setup.render_serve(opts)
    opts.domain = "ld.example.com"
    script = setup.render_serve(opts)["serve.sh"]
    assert "reverse_proxy 127.0.0.1:8080" in script and "ld.example.com {" in script
    assert "tailscale serve" not in script
    opts.domain = "bad domain; rm -rf /"
    with pytest.raises(setup.SetupError):
        setup.render_serve(opts)


def test_image_and_port_are_validated(served):
    opts, _ = served
    opts.image = "x; rm -rf /"
    with pytest.raises(setup.SetupError):
        setup.render_serve(opts)
    opts.image = setup.SERVE_IMAGE
    opts.port = 80
    with pytest.raises(setup.SetupError):
        setup.render_serve(opts)


def test_dry_run_writes_nothing(served):
    opts, lines = served
    opts.dry_run = True
    assert setup.run_serve(opts) == 0
    assert not opts.directory.exists()
    assert any("serve.sh" in ln for ln in lines)


def test_run_writes_lf_files(served):
    opts, _ = served
    assert setup.run_serve(opts) == 0
    for name in setup.SERVE_FILES:
        raw = (opts.directory / name).read_bytes()
        assert raw and b"\r" not in raw


def test_pending_hash_refused_but_dry_run_allowed(tmp_path):
    profiles = setup.load_profiles()
    profiles["models"]["gemma3-4b"]["sha256"] = "PENDING"
    lines: list[str] = []
    opts = setup.ServeOptions(directory=tmp_path / "s", profiles=profiles, say=lines.append)
    assert setup.run_serve(opts) == 2
    assert not (tmp_path / "s").exists()
    opts.dry_run = True
    assert setup.run_serve(opts) == 0


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")
def test_generated_script_passes_shellcheck(served, tmp_path):
    opts, _ = served
    path = tmp_path / "serve.sh"
    path.write_text(setup.render_serve(opts)["serve.sh"], encoding="utf-8", newline="\n")
    done = subprocess.run(["shellcheck", "-S", "warning", str(path)], capture_output=True)
    assert done.returncode == 0, done.stdout.decode()


# ---------------------------------------------------------------- join


class _Backend(http.server.BaseHTTPRequestHandler):
    seen: ClassVar[list[str]] = []

    def do_GET(self):
        _Backend.seen.append(self.path)
        ok = self.headers.get("Authorization") == f"Bearer {KEY}"
        self.send_response(200 if ok else 401)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


@pytest.fixture
def backend():
    _Backend.seen = []
    server = http.server.HTTPServer(("127.0.0.1", 0), _Backend)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def _join(url, ask=None, store=None, key_env=None, dry_run=False):
    calls: list[list[str]] = []
    lines: list[str] = []
    opts = setup.JoinOptions(
        url=url,
        key_env=key_env,
        dry_run=dry_run,
        runner=lambda argv: calls.append(argv) or 0,
        ask=ask,
        store=store,
        say=lines.append,
    )
    return setup.run_join(opts), calls, lines


def test_join_pairs_stores_key_and_installs_without_key_in_argv(backend):
    store = FakeStore()
    code, calls, lines = _join(backend, ask=lambda _p: KEY, store=store)
    assert code == 0
    # T91, H1: the key is stored bound to the backend's host.
    assert store.data == {keychain.api_key_service(backend): KEY}
    # T91, H3: the joined server is declared a llama-swap (no paid-API mode on a public domain).
    assert calls[0][1:] == [
        "-m",
        "local_delegate",
        "install",
        "--base-url",
        backend + "/v1",
        "--backend-kind",
        "llama-swap",
    ]
    assert KEY not in " ".join(calls[0]) and not any(KEY in ln for ln in lines)
    assert _Backend.seen == ["/v1/models"]


def test_join_wrong_key_stores_nothing(backend):
    store = FakeStore()
    code, calls, _ = _join(backend, ask=lambda _p: "wrong", store=store)
    assert code == 1 and store.data == {} and calls == []


def test_join_key_from_named_variable(backend, monkeypatch):
    monkeypatch.setenv("MY_LD_KEY", KEY)
    store = FakeStore()
    code, _, _ = _join(backend, store=store, key_env="MY_LD_KEY")
    assert code == 0 and store.data[keychain.api_key_service(backend)] == KEY
    monkeypatch.delenv("MY_LD_KEY")
    assert _join(backend, store=FakeStore(), key_env="MY_LD_KEY")[0] == 1


def test_join_refuses_plain_http_to_other_hosts_and_bad_urls():
    store = FakeStore()
    for url in ("http://pc.example.com", "ftp://x", "https://u:p@x.example.com", "nonsense"):
        code, calls, _ = _join(url, ask=lambda _p: KEY, store=store)
        assert code == 2 and calls == [] and store.data == {}


def test_join_https_url_gets_v1():
    assert setup.normalize_join_url("https://pc.tail.ts.net/") == "https://pc.tail.ts.net/v1"
    assert setup.normalize_join_url("https://pc.tail.ts.net/api/v1/") == (
        "https://pc.tail.ts.net/api/v1"
    )


def test_join_dry_run_asks_and_changes_nothing(backend):
    store = FakeStore()

    def boom(_p):
        raise AssertionError("must not ask")

    code, calls, lines = _join(backend, ask=boom, store=store, dry_run=True)
    assert code == 0 and calls == [] and store.data == {} and _Backend.seen == []
    assert lines


def test_join_store_failure_does_not_install(backend):
    code, calls, _ = _join(backend, ask=lambda _p: KEY, store=FakeStore(fail=True))
    assert code == 1 and calls == []


def test_join_unreachable_server_reports_and_stores_nothing():
    store = FakeStore()
    code, calls, _ = _join("http://127.0.0.1:1", ask=lambda _p: KEY, store=store)
    assert code == 1 and store.data == {} and calls == []


def test_the_image_is_set_in_the_unit_when_the_script_runs(served):
    """`LOCAL_DELEGATE_IMAGE` on the server wins: the unit carries a marker the script fills in."""
    opts, _ = served
    script = setup.render_serve(opts)["serve.sh"]
    assert "__LD_IMAGE__" in script
    assert "s|__LD_IMAGE__|$IMAGE|" in script
    assert script.index("__LD_IMAGE__|$IMAGE") > script.index("UNIT_EOF")
    assert f'IMAGE="${{LOCAL_DELEGATE_IMAGE:-{setup.SERVE_IMAGE}}}"' in script


# --- T91: H4 (same flags as the local config), H5 (Caddyfile kept), H11 (pinned image) ----------


def test_serve_models_carry_the_same_flags_as_the_local_config(served, tmp_path):
    """H4: the server gets the reference flags of `write_swap_config`, only the paths change."""
    opts, _ = served
    served_doc = yaml.safe_load(setup.serve_models_yaml(opts.profiles, 24))
    local = setup.write_swap_config(opts.profiles, 24, tmp_path / "local", Path("llama-server"))
    local_doc = yaml.safe_load(local.read_text("utf-8"))

    def flags(cmd: str) -> list[str]:
        # Without the server path and the file paths: those are the only differences allowed.
        words = cmd.split()[1:]
        paths = {i + 1 for i, w in enumerate(words) if w in ("--model", "--mmproj")}
        return [w for i, w in enumerate(words) if i not in paths]

    assert served_doc["models"].keys() == local_doc["models"].keys()
    for mid, model in served_doc["models"].items():
        assert flags(model["cmd"]) == flags(local_doc["models"][mid]["cmd"])
        assert "--fit off" in model["cmd"] and "--ctx-size" in model["cmd"]


def test_caddy_never_overwrites_an_existing_caddy_config(served):
    """H5: our site goes in its own file and is imported; the Caddyfile is copied, not replaced."""
    opts, _ = served
    opts.tls = setup.TLS_CADDY
    opts.domain = "ld.example.com"
    script = setup.render_serve(opts)["serve.sh"]
    assert "cat > /etc/caddy/Caddyfile" not in script and "> /etc/caddy/Caddyfile" not in script
    assert 'cat > "$SITE"' in script and "SITE=/etc/caddy/local-delegate.caddy" in script
    assert 'cp -p "$CADDYFILE" "$BACKUP"' in script
    assert "import %s" in script and '"$SITE" >> "$CADDYFILE"' in script  # appended, not replaced
    assert "caddy validate" in script and 'cp -p "$BACKUP" "$CADDYFILE"' in script


def test_server_image_is_pinned_by_tag_and_digest():
    """H11: no moving tag; the default image carries a version tag and a sha256 digest."""
    image = setup.SERVE_IMAGE
    assert not image.endswith((":cuda", ":latest"))
    name, _, digest = image.partition("@")
    assert digest.startswith("sha256:") and len(digest) == len("sha256:") + 64
    assert name.rsplit(":", 1)[1].startswith("v")
