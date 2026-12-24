"""`setup --detect` and the all-local path (REQ-035): simulated detection, wrong hash refused,
resumed download against a local simulated server. Nothing real is ever downloaded."""

from __future__ import annotations

import hashlib
import http.server
import io
import json
import os
import tarfile
import threading
import zipfile
from pathlib import Path

import pytest

from local_delegate import hardware, setup

PROFILES = setup.load_profiles()


def _hw(vram: float | None, ram: float | None = 32.0, os_name: str = "linux") -> hardware.Hardware:
    gpus = (hardware.Gpu("Test GPU", vram),) if vram is not None else ()
    return hardware.Hardware(os=os_name, ram_gb=ram, gpus=gpus)


# ---------------------------------------------------------------- detection


@pytest.mark.parametrize(
    ("vram", "ram", "kind", "tier"),
    [
        (None, 32, "api", None),
        (4, 32, "api", None),
        (8, 16, "local", 8),
        (11.0, 16, "local", 8),
        (12, 16, "local", 12),
        (15.9, 32, "local", 16),  # a 16 GB card reports 15.9
        (24, 32, "local", 24),
        (80, 64, "local", 48),
        (16, 8, "api", None),  # the VRAM fits but the RAM does not
    ],
)
def test_recommendation_by_hardware(vram, ram, kind, tier):
    rec = setup.recommend(_hw(vram, ram), PROFILES)
    assert (rec.kind, rec.tier) == (kind, tier)
    assert rec.rented_gpu is (kind == "api")


def test_parse_nvidia_smi_and_simulated_detect():
    gpus = hardware.parse_nvidia_smi("NVIDIA GeForce RTX 5060 Ti, 16311\nbasura\n")
    assert gpus == (hardware.Gpu("NVIDIA GeForce RTX 5060 Ti", 15.9),)
    hw = hardware.detect(platform="linux", ram_gb=64.0, gpus=gpus)
    assert (hw.os, hw.ram_gb, hw.best_vram_gb) == ("linux", 64.0, 15.9)
    assert hardware.normalize_os("win32") == "windows"
    assert hardware.normalize_os("darwin") == "macos"


def test_detect_without_nvidia_smi_gives_no_gpus():
    hw = hardware.detect(platform="linux", ram_gb=8.0, runner=lambda argv: None)
    assert hw.gpus == ()


def test_detect_is_read_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    d = setup.detect(
        hw=_hw(15.9),
        which=lambda name: None,
        port_check=lambda port: port == 9393,
        ports=(9393, 9292),
    )
    assert list(tmp_path.iterdir()) == []
    assert d.ports == {9393: True, 9292: False}
    assert d.backends == {"llama-server": None, "llama-swap": None}
    data = setup.detection_json(d)
    assert data["recommendation"] == {"kind": "local", "tier": 16, "rented_gpu": False}
    assert json.dumps(data)
    assert "16" in setup.detection_text(d)


def test_every_tier_references_known_models():
    for tier in PROFILES["tiers"].values():
        assert "mechanical" in tier["roles"]
        for role in tier["roles"].values():
            assert role["model"] in PROFILES["models"]
            for key in role.get("files") or []:
                assert key in PROFILES["models"]


# ---------------------------------------------------------------- download


class _Server:
    """A local HTTP server with Range support; `cut_after` bytes simulate a dropped connection."""

    def __init__(self, payload: bytes, cut_after: int | None = None):
        self.payload = payload
        self.cut_after = cut_after
        self.ranges: list[str | None] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                rng = self.headers.get("Range")
                outer.ranges.append(rng)
                start = int(rng.split("=")[1].rstrip("-")) if rng else 0
                body = outer.payload[start:]
                if start >= len(outer.payload):
                    self.send_response(416)
                    self.end_headers()
                    return
                self.send_response(206 if rng else 200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if outer.cut_after is not None and not rng:
                    self.wfile.write(body[: outer.cut_after])
                    self.wfile.flush()
                    self.connection.close()
                    return
                self.wfile.write(body)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/file.bin"


PAYLOAD = os.urandom(200_000)
GOOD = hashlib.sha256(PAYLOAD).hexdigest()


def test_download_verifies_and_keeps_the_file(tmp_path):
    with _Server(PAYLOAD) as srv:
        dest = setup.download_verified(srv.url, tmp_path / "a.bin", GOOD)
    assert dest.read_bytes() == PAYLOAD
    assert not (tmp_path / "a.bin.part").exists()


def test_wrong_hash_is_refused_and_everything_deleted(tmp_path):
    with _Server(PAYLOAD) as srv, pytest.raises(setup.HashMismatch):
        setup.download_verified(srv.url, tmp_path / "a.bin", "0" * 64)
    assert list(tmp_path.iterdir()) == []


def test_wrong_hash_replaces_nothing_good_that_was_there(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"stale")
    with _Server(PAYLOAD) as srv, pytest.raises(setup.HashMismatch):
        setup.download_verified(srv.url, tmp_path / "a.bin", "1" * 64)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("bad", ["PENDING", "", "abc", "g" * 64])
def test_pending_or_malformed_hash_downloads_nothing(tmp_path, bad):
    # `tmp_path` is also the isolated log directory (`isolate_runtime_logs`), where another thread
    # may leave `inflight.json.lock`: only the download directory says whether something was fetched.
    target = tmp_path / "downloads"
    target.mkdir()
    with _Server(PAYLOAD) as srv, pytest.raises(setup.PendingHash):
        setup.download_verified(srv.url, target / "a.bin", bad)
    assert srv.ranges == []
    assert list(target.iterdir()) == []


def test_download_resumes_from_the_partial(tmp_path):
    with _Server(PAYLOAD, cut_after=50_000) as srv:
        with pytest.raises(setup.SetupError):
            setup.download_verified(srv.url, tmp_path / "a.bin", GOOD)
        part = tmp_path / "a.bin.part"
        assert part.exists() and 0 < part.stat().st_size < len(PAYLOAD)
        have = part.stat().st_size
        dest = setup.download_verified(srv.url, tmp_path / "a.bin", GOOD)
    assert srv.ranges[-1] == f"bytes={have}-"
    assert dest.read_bytes() == PAYLOAD


def test_http_is_refused_unless_loopback(tmp_path):
    with pytest.raises(setup.SetupError):
        setup.download_verified("http://example.com/a.bin", tmp_path / "a.bin", GOOD)


def test_archive_member_escaping_the_target_is_refused(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.txt", "x")
    archive = tmp_path / "a.zip"
    archive.write_bytes(buf.getvalue())
    with pytest.raises(setup.SetupError):
        setup.extract_archive(archive, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


def _tar(tmp_path, mode: int = 0o644) -> Path:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        data = b"#!/bin/sh"
        info = tarfile.TarInfo("bin/llama-server")
        info.size = len(data)
        info.mode = mode
        tf.addfile(info, io.BytesIO(data))
    archive = tmp_path / "a.tar.gz"
    archive.write_bytes(buf.getvalue())
    return archive


def test_tar_extracts_on_a_python_without_the_filter_argument(tmp_path, monkeypatch):
    """T91, H10: Python 3.11.0-3.11.3 have no `filter=` and raise TypeError if it is passed."""
    real = tarfile.TarFile.extractall

    def old_extractall(self, path=".", members=None, *, numeric_owner=False, **kwargs):
        if kwargs:
            raise TypeError(f"unexpected keyword argument {next(iter(kwargs))!r}")
        return real(self, path, members, numeric_owner=numeric_owner, filter="fully_trusted")

    monkeypatch.delattr(tarfile, "data_filter", raising=False)
    monkeypatch.setattr(tarfile.TarFile, "extractall", old_extractall)

    setup.extract_archive(_tar(tmp_path, mode=0o4777), tmp_path / "out")

    out = tmp_path / "out" / "bin" / "llama-server"
    assert out.read_bytes() == b"#!/bin/sh"
    if os.name != "nt":
        assert out.stat().st_mode & 0o7022 == 0  # no setuid, no group/other write


def test_tar_with_a_device_or_fifo_is_refused(tmp_path):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        info = tarfile.TarInfo("bin/pipe")
        info.type = tarfile.FIFOTYPE
        tf.addfile(info)
    archive = tmp_path / "a.tar.gz"
    archive.write_bytes(buf.getvalue())
    with pytest.raises(setup.SetupError):
        setup.extract_archive(archive, tmp_path / "out")


# ---------------------------------------------------------------- the chain


def _fake_profiles(base_url: str, blobs: dict[str, bytes]) -> dict:
    """The real tier table with every artifact pointing at the local server and a real hash."""
    prof = json.loads(json.dumps(PROFILES))

    def fix(asset: dict, name: str, payload: bytes) -> None:
        asset["url"] = base_url
        asset["sha256"] = hashlib.sha256(payload).hexdigest()
        blobs[name] = payload

    server_zip = io.BytesIO()
    with zipfile.ZipFile(server_zip, "w") as z:
        z.writestr("llama-server", "bin")
    for section in ("llama_cpp", "llama_swap"):
        for asset in prof[section]["assets"].values():
            asset["filename"] = f"{section}.zip"
            fix(asset, section, server_zip.getvalue())
    for name, asset in prof["models"].items():
        fix(asset, name, b"gguf-" + name.encode())
    return prof


def test_chain_dry_run_lists_steps_and_runs_nothing(tmp_path):
    lines: list[str] = []
    ran: list[list[str]] = []
    code = setup.run_local(
        setup.LocalOptions(
            directory=tmp_path,
            tier=16,
            os_name="linux",
            dry_run=True,
            runner=lambda argv: ran.append(argv) or 0,
            say=lines.append,
            hw=_hw(15.9),
        )
    )
    assert code == 0 and ran == [] and list(tmp_path.iterdir()) == []
    assert any("download:llama_cpp" in line for line in lines)
    # T91, H6: the port token is a step of its own, between init-llamaswap and the service.
    order = [lines.index(setup.t("setup.local.step", step=n)) for n in ("init-llamaswap", "token")]
    order.append(lines.index(setup.t("setup.local.step", step="service")))
    assert order == sorted(order)


def test_chain_with_pending_hashes_stops_at_the_first_download(tmp_path):
    lines: list[str] = []
    code = setup.run_local(
        setup.LocalOptions(directory=tmp_path, tier=8, os_name="linux", say=lines.append, hw=_hw(8))
    )
    assert code == 1
    assert not any(p.suffix == ".part" for p in tmp_path.rglob("*"))


def test_chain_resumes_and_skips_finished_steps(tmp_path, monkeypatch):
    class _Resp:
        status = 200

        def __init__(self, payload):
            self._buf = io.BytesIO(payload)

        def read(self, n=-1):
            return self._buf.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    # Per-URL payloads: each artifact gets its own URL so the opener can tell them apart.
    blobs: dict[str, bytes] = {}
    prof = _fake_profiles("https://example.invalid/placeholder", blobs)
    by_url: dict[str, bytes] = {}
    for section in ("llama_cpp", "llama_swap"):
        for os_name, asset in prof[section]["assets"].items():
            asset["url"] = f"https://example.invalid/{section}/{os_name}"
            by_url[asset["url"]] = blobs[section]
    for name, asset in prof["models"].items():
        asset["url"] = f"https://example.invalid/models/{name}"
        by_url[asset["url"]] = blobs[name]

    opened: list[str] = []

    def opener(request):
        opened.append(request.full_url)
        return _Resp(by_url[request.full_url])

    ran: list[list[str]] = []
    fail_on = {"doctor"}

    def runner(argv):
        ran.append(argv)
        return 1 if argv[3:4] == ["doctor"] and fail_on else 0

    monkeypatch.setattr(setup, "write_swap_config", lambda *a, **k: tmp_path / "cfg.yaml")
    lines: list[str] = []

    def opts():
        return setup.LocalOptions(
            directory=tmp_path,
            tier=8,
            os_name="linux",
            profiles=prof,
            opener=opener,
            runner=runner,
            call=lambda: True,
            say=lines.append,
            hw=_hw(8),
        )

    assert setup.run_local(opts()) == 1  # doctor fails
    first_downloads = len(opened)
    assert first_downloads == 3  # llama.cpp, llama-swap and the one model of tier 8
    fail_on.clear()
    assert setup.run_local(opts()) == 0  # resumes: nothing is downloaded again
    assert len(opened) == first_downloads
    assert [a[3] for a in ran if a[3:4] == ["init-llamaswap"]] == ["init-llamaswap"]
    # T91, H6: the port token step runs once, before the service is installed.
    commands = [a[3:] for a in ran]
    assert commands.count(["install", "--web-token-env"]) == 1
    assert commands.index(["install", "--web-token-env"]) < commands.index(["service", "install"])
    assert any(line.startswith(("Ya hecho", "Already done")) for line in lines)


_REFERENCE_SWAP_CONFIG = """models:
  gemma3-4b:
    cmd: 'llama-server --port ${PORT} --host 127.0.0.1 --model m/gemma3.gguf --fit off -ngl 99
      --ctx-size 8192 --jinja --reasoning off'
  qwen38-27b:
    cmd: 'llama-server --port ${PORT} --host 127.0.0.1 --model m/qwen38.gguf
      --fit off -ngl 99 --ctx-size 38400 --batch-size 2048 --ubatch-size 2048 --jinja
      --reasoning off --load-mode mmap --cache-ram 1024 -np 1'
  qwen36-35b-a3b-vision:
    cmd: 'llama-server --port ${PORT} --host 127.0.0.1 --model m/qwen.gguf --mmproj m/mmproj.gguf
      --fit off -ngl 99 -ncmoe 18 --ctx-size 8192 --batch-size 2048 --ubatch-size 2048 --jinja
      --reasoning off --load-mode mmap --cache-ram 1024 -np 1'
  inkling2-mini:
    cmd: 'llama-server --port ${PORT} --host 127.0.0.1 --model m/inkling.gguf
      --fit off -ngl 99 -fa on --ctx-size 16384 -np 1 --jinja --load-mode none
      --reasoning-format deepseek --reasoning-effort minimal --reasoning-budget 4096
      --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0'
"""


def _flags_only(cmd: str) -> list[str]:
    """Sorted tokens of a command without the executable and the path-like options."""
    tokens = cmd.split()[1:]
    out: list[str] = []
    skip = False
    for tok in tokens:
        if skip:
            skip = False
        elif tok in ("--port", "--host", "--model", "--mmproj"):
            skip = True
        else:
            out.append(tok)
    return sorted(out)


def test_swap_config_has_the_flags_of_the_real_config(tmp_path):
    from local_delegate import llamaswap_config as lc

    ref = tmp_path / "ref.yaml"
    ref.write_text(_REFERENCE_SWAP_CONFIG, "utf-8")
    expected = lc.load_config(ref)["models"]
    path = setup.write_swap_config(PROFILES, 16, tmp_path / "out", Path("llama-server"))
    got = lc.load_config(path)["models"]
    assert set(expected) <= set(got)
    for mid, entry in expected.items():
        assert _flags_only(got[mid]["cmd"]) == _flags_only(entry["cmd"]), mid
    assert "--mmproj" in got["qwen36-35b-a3b-vision"]["cmd"]
    assert "--reasoning off" not in got["inkling2-mini"]["cmd"]


def test_windows_with_nvidia_also_downloads_the_gpu_runtime_next_to_the_server():
    plan = setup.plan_artifacts(PROFILES, 16, "windows")
    names = [name for name, _, _ in plan]
    assert names[0] == "llama_cpp" and names[2] == "llama_swap"
    assert names[1].startswith("llama_cpp-") and "cuda" in names[1]
    _, asset, rel = plan[1]
    assert asset["filename"].startswith("cu") and asset["filename"].endswith(
        "win-cuda-13.5-x64.zip"
    )
    assert asset["sha256"] == "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba"
    assert rel.parent == plan[0][2].parent  # same folder, so it unpacks beside llama-server


def test_no_gpu_or_other_systems_get_a_single_llama_cpp_asset():
    for os_name, nvidia in (("windows", False), ("linux", True), ("macos", True)):
        plan = setup.plan_artifacts(PROFILES, 16, os_name, nvidia=nvidia)
        assert [n for n, _, _ in plan if n.startswith("llama_cpp")] == ["llama_cpp"], os_name


def test_pending_artifacts_also_checks_the_extra_assets():
    prof = json.loads(json.dumps(PROFILES))
    prof["llama_cpp"]["extra_assets"]["windows"][0]["sha256"] = "PENDING"
    (name,) = setup.pending_artifacts(prof)
    assert name.startswith("llama_cpp.windows.") and name.endswith("win-cuda-13.5-x64.zip")


def test_profiles_have_hash_slots_for_every_artifact():
    for section in ("llama_cpp", "llama_swap"):
        for asset in PROFILES[section]["assets"].values():
            assert {"url", "sha256", "filename", "kind"} <= asset.keys()
    for asset in PROFILES["models"].values():
        assert {"url", "sha256", "filename", "kind"} <= asset.keys()


@pytest.mark.skipif(
    os.environ.get("LOCAL_DELEGATE_RELEASE_GATE") != "1",
    reason="release gate: set LOCAL_DELEGATE_RELEASE_GATE=1 to require real hashes",
)
def test_release_gate_no_pending_hashes_in_profiles():
    """Before a release every SHA-256 in profiles.json must be real (and its URL verified)."""
    assert setup.pending_artifacts(PROFILES) == []
    unverified = [
        a["url"]
        for a in [*PROFILES["models"].values()]
        + [x for s in ("llama_cpp", "llama_swap") for x in PROFILES[s]["assets"].values()]
        + [x for xs in PROFILES["llama_cpp"].get("extra_assets", {}).values() for x in xs]
        if not a.get("url_verified")
    ]
    assert unverified == []


def test_pending_artifacts_lists_only_unfilled_hashes():
    empty = {"llama_cpp": {"assets": {}}, "llama_swap": {"assets": {}}, "models": {}}
    assert setup.pending_artifacts(empty) == []
    one = {**empty, "models": {"m": {"sha256": "PENDING"}, "ok": {"sha256": "a" * 64}}}
    assert setup.pending_artifacts(one) == ["models.m"]


def test_setup_cli_detect_prints_and_changes_nothing(tmp_path, monkeypatch, capsys):
    from local_delegate import cli

    monkeypatch.setattr(
        setup,
        "detect",
        lambda **k: setup.Detection(_hw(15.9), {}, {}, setup.recommend(_hw(15.9), PROFILES)),
    )
    assert cli.run(["setup", "--detect", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["recommendation"]["tier"] == 16
    assert Path(tmp_path).exists()


def _load_release_script():
    import importlib.util

    path = Path(__file__).parents[1] / "scripts" / "release.py"
    if not path.is_file():
        pytest.skip("scripts/ is not in the tree (sdist)")
    spec = importlib.util.spec_from_file_location("release_script_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_release_script_runs_the_profiles_gate_with_the_env_switch(monkeypatch):
    import subprocess

    release = _load_release_script()
    seen: dict = {}

    def fake_run(cmd, **kw):
        seen["cmd"], seen["env"] = cmd, kw["env"]
        return subprocess.CompletedProcess(cmd, 1, stdout="1 failed", stderr="")

    monkeypatch.setattr(release, "_run", fake_run)
    failure = release._release_gate_failures()
    assert failure == "1 failed"
    assert seen["env"]["LOCAL_DELEGATE_RELEASE_GATE"] == "1"
    assert any("test_release_gate_no_pending_hashes_in_profiles" in a for a in seen["cmd"])


def test_release_script_gate_passes_when_pytest_passes(monkeypatch):
    import subprocess

    release = _load_release_script()
    monkeypatch.setattr(
        release, "_run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    )
    assert release._release_gate_failures() is None


# --- T37: every role the client asks for by default is served by every profile ----------------


@pytest.mark.parametrize("tier", sorted(PROFILES["tiers"], key=int))
def test_every_profile_serves_the_default_model_of_each_role(tier, tmp_path):
    """A small profile answers the default ids of `long` and `code` (by alias); vision without an
    image model stays unavailable instead of pointing at a model that does not exist."""
    from local_delegate import checks
    from local_delegate import llamaswap_config as lc

    path = setup.write_swap_config(PROFILES, int(tier), tmp_path, Path("llama-server"))
    data = lc.load_config(path)
    assert data["includeAliasesInList"] is True
    served = set(data["models"])
    for entry in data["models"].values():
        served.update(entry.get("aliases") or [])
    for role, model in checks.role_models().items():
        if role == "vision" and not setup.has_vision(PROFILES, int(tier)):
            assert model not in served, "vision must not be aliased to a text model"
            continue
        assert checks._is_served(model, served), f"{tier} GB: {role} -> {model} is not served"


def test_a_profile_without_vision_says_so_in_the_setup_plan(tmp_path):
    lines: list[str] = []
    opts = setup.LocalOptions(
        directory=tmp_path, tier=8, hw=_hw(8, 16), os_name="linux", dry_run=True, say=lines.append
    )
    assert setup.run_local(opts) == 0
    assert any("local_describe_image" in line for line in lines)


def test_a_profile_with_more_vram_never_gives_long_less_context():
    """T37: the 24 GB profile had 32768 against 38400 of the 16 GB one (an oversight)."""
    tiers = sorted(PROFILES["tiers"], key=int)
    ctx = [PROFILES["tiers"][t]["roles"]["long"]["ctx_size"] for t in tiers]
    assert ctx == sorted(ctx), dict(zip(tiers, ctx, strict=True))
