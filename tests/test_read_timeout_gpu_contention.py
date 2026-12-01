"""Issue #750: a `read_timeout` says when other compute processes share the backend's GPU.

Measured on 2026-12-01: a lab llama-swap on another port held a big model on the same 16 GB GPU
as the real backend, the first piece of a translation ran out of its 180 s twice and the error did
not say why. The probe is simulated here (process list, `nvidia-smi`, `netstat`/`ss`): no GPU and
no backend are needed.
"""

from __future__ import annotations

import subprocess

import backend_mock
import httpx2
import pytest

from local_delegate import concurrency, config, gpu_contention, i18n, server

APPS = (
    "100, C:/llama/llama-server.exe, 9000 MiB\n200, C:/lab/llama-server.exe, 7000 MiB\n"
).replace("/", chr(92))
PARENTS = {1: 0, 10: 1, 100: 10, 20: 1, 200: 20, 30: 1}
BACKEND_PORT = 9292


def _done(out: str, code: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], code, stdout=out, stderr="")


def _runner(
    apps: str = APPS, used: str = "15800, 16380", parents=PARENTS, calls=None, listeners=None
):
    def run(argv: list[str]):
        if calls is not None:
            calls.append(argv[0])
        head = argv[0]
        if head == "nvidia-smi":
            return _done(apps if "compute-apps" in argv[1] else used)
        if head in {"netstat", "ss"}:
            return _done(
                listeners
                or (
                    f"  TCP    127.0.0.1:{BACKEND_PORT}   0.0.0.0:0   LISTENING   10\n"
                    f'LISTEN 0 4096 127.0.0.1:{BACKEND_PORT} 0.0.0.0:* users:(("x",pid=10,fd=3))\n'
                )
            )
        lines = "".join(f"{p},{pp}\n" for p, pp in parents.items())
        return _done(lines)

    return run


@pytest.fixture(autouse=True)
def local_backend(monkeypatch):
    monkeypatch.setattr(config, "BASE_URL", f"http://127.0.0.1:{BACKEND_PORT}/v1")
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", "auto")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "auto")


def test_names_the_foreign_process_and_says_the_gpu_is_full():
    found = gpu_contention.probe(_runner())
    assert found is not None and found.full and found.used_pct == 96
    assert [(f.pid, f.name, f.mib) for f in found.foreign] == [(200, "llama-server.exe", 7000)]


def test_the_backends_own_children_are_not_foreign():
    assert gpu_contention.probe(_runner(apps="100, llama-server.exe, 9000 MiB\n")) is None


def test_not_full_still_lists_the_foreign_process():
    found = gpu_contention.probe(_runner(used="4000, 16380"))
    assert found is not None and not found.full


@pytest.mark.parametrize(
    "case",
    ["remote", "no_smi", "no_apps", "no_listener_tree", "paid_api"],
)
def test_no_false_alarm_when_it_cannot_be_sure(monkeypatch, case):
    runner = _runner()
    if case == "remote":
        monkeypatch.setattr(config, "BASE_URL", "http://203.0.113.5:9292/v1")
        monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "llama-swap")
    elif case == "paid_api":
        monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "other")
    elif case == "no_smi":
        runner = lambda argv: None
    elif case == "no_apps":
        runner = _runner(apps="")
    else:
        runner = _runner(parents={})
    assert gpu_contention.probe(runner) is None


def test_a_failing_probe_never_raises():
    def boom(argv):
        raise RuntimeError("x")

    assert gpu_contention.probe(boom) is None


def _simulate(monkeypatch, runner):
    real = gpu_contention.probe
    monkeypatch.setattr(gpu_contention, "probe", lambda r=None, url=None: real(runner))


def test_the_timeout_text_carries_the_foreign_process_in_both_languages(monkeypatch):
    _simulate(monkeypatch, _runner())
    for lang, word in (("es", "no son del backend"), ("en", "not the backend's")):
        with i18n.override(lang):
            text = server._with_gpu_contention("base.")
        assert text.startswith("base. ")
        assert "llama-server.exe (PID 200, 7000 MiB)" in text
        assert word in text and "96" in text


def test_the_timeout_text_is_untouched_without_foreign_processes(monkeypatch):
    _simulate(monkeypatch, _runner(apps="100, llama-server.exe, 9000 MiB\n"))
    assert server._with_gpu_contention("base.") == "base."


def test_the_timeout_text_survives_a_probe_that_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(gpu_contention, "probe", boom)
    assert server._with_gpu_contention("base.") == "base."


@backend_mock.mock
def test_a_real_read_timeout_through_send_names_the_foreign_process(monkeypatch, reload_config):
    """The whole path: a send that runs out of time ends with the foreign process in its error."""
    reload_config()
    concurrency.reset_cache()
    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", "local")
    monkeypatch.setattr(config, "BACKEND_KIND_OVERRIDE", "llama-swap")
    monkeypatch.setattr(gpu_contention, "_port", lambda url: BACKEND_PORT)
    monkeypatch.setattr(server, "_resolved_model_name", lambda model: model)
    _simulate(monkeypatch, _runner())
    backend_mock.get("http://test-backend/running").mock(
        return_value=httpx2.Response(200, json={"running": []})
    )

    def effect(_request):
        raise httpx2.ReadTimeout("timed out")

    backend_mock.post("http://test-backend/v1/chat/completions").mock(side_effect=effect)
    body = {"model": config.MODEL_CODE, "messages": [{"role": "user", "content": "hola"}]}

    result = server._send(config.MODEL_CODE, body)

    assert result.error == "read_timeout"
    assert "llama-server.exe (PID 200, 7000 MiB)" in result.text


WDDM = (
    "5120, C:/Windows/System32/CrossDeviceResume.exe, [N/A]\n"
    "5232, C:/Windows/explorer.exe, [N/A]\n"
    "5300, C:/Windows/SystemApps/StartMenuExperienceHost.exe, [N/A]\n"
    "5400, C:/Windows/SystemApps/SearchHost.exe, [N/A]\n"
    "5500, C:/Program Files/Microsoft/EdgeWebView/msedgewebview2.exe, [N/A]\n"
)


def test_wddm_desktop_processes_with_unknown_memory_are_not_competitors():
    """The real output of a Windows (WDDM) PC: desktop processes, memory `[N/A]`: no alert."""
    assert gpu_contention.probe(_runner(apps=WDDM)) is None


def test_a_foreign_inference_server_with_unknown_memory_does_warn():
    lab = "6000, C:/lab/llama-server.exe, [N/A]\n"
    found = gpu_contention.probe(_runner(apps=WDDM + lab))
    assert found is not None
    assert [(f.pid, f.name, f.mib) for f in found.foreign] == [(6000, "llama-server.exe", None)]


def test_a_small_known_memory_is_not_a_competitor():
    assert gpu_contention.probe(_runner(apps="200, C:/x/app.exe, 120 MiB\n")) is None


#: Two owners of the backend's port, as `netstat -ano` and `ss` print them: the llama-swap on
#: loopback and Tailscale (another process) on the tailnet IP. The first one found is NOT the
#: backend (measured on 2026-12-01: `tailscaled` came first and the real llama-server child
#: showed up as foreign).
TWO_OWNERS = (
    f"  TCP    100.64.1.5:{BACKEND_PORT}      0.0.0.0:0              LISTENING       30\n"
    f"  TCP    127.0.0.1:{BACKEND_PORT}       0.0.0.0:0              LISTENING       10\n"
    f'LISTEN 0 4096 100.64.1.5:{BACKEND_PORT} 0.0.0.0:* users:(("tailscaled",pid=30,fd=3))\n'
    f'LISTEN 0 4096 127.0.0.1:{BACKEND_PORT} 0.0.0.0:* users:(("llama-swap",pid=10,fd=3))\n'
)


def test_a_second_listener_on_the_port_does_not_hide_the_backends_children():
    apps = "100, C:/llama/llama-server.exe, [N/A]\n".replace("/", chr(92))
    assert gpu_contention.probe(_runner(apps=apps, listeners=TWO_OWNERS)) is None


def test_with_two_owners_a_real_foreign_server_still_warns():
    apps = "100, llama-server.exe, [N/A]\n200, llama-server.exe, [N/A]\n"
    found = gpu_contention.probe(_runner(apps=apps, listeners=TWO_OWNERS))
    assert found is not None and [f.pid for f in found.foreign] == [200]
