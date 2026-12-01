"""T4 de puesta-al-dia-board-2026-11 (REQ-012, REQ-054): estado JSON, costes y herramientas de medición.

Nada toca el log real: todo va en `tmp_path`.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime

import pytest

from local_delegate import benchmark, cli, config, cooldown, json_state, pricing, recompute
from local_delegate import test_windows as tw
from local_delegate.failures import FailureClass

# --- json_state -------------------------------------------------------------------------------


def test_write_json_atomic_retries_a_permission_error_and_publishes(tmp_path, monkeypatch):
    """Un antivirus con el destino abierto un instante no pierde la escritura."""
    target = tmp_path / "state.json"
    calls = {"n": 0}
    real_replace = type(target).replace

    def denied_twice(self, dest):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError(13, "acceso denegado")
        return real_replace(self, dest)

    monkeypatch.setattr(type(target), "replace", denied_twice)
    monkeypatch.setattr(json_state, "_sleep", lambda _s: None)
    json_state.write_json_atomic(target, {"a": 1})
    assert calls["n"] == 3
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"], "el temporal no queda"


def test_write_json_atomic_gives_up_after_the_attempts_and_propagates(tmp_path, monkeypatch):
    """Control: el reintento tiene tope; si no, un destino bloqueado colgaría la delegación."""
    target = tmp_path / "state.json"
    calls = {"n": 0}

    def always(self, dest):
        calls["n"] += 1
        raise PermissionError(13, "acceso denegado")

    monkeypatch.setattr(type(target), "replace", always)
    monkeypatch.setattr(json_state, "_sleep", lambda _s: None)
    with pytest.raises(PermissionError):
        json_state.write_json_atomic(target, {"a": 1})
    assert calls["n"] == json_state.REPLACE_ATTEMPTS
    assert list(tmp_path.iterdir()) == []


def test_each_thread_writes_its_own_temporary(tmp_path, monkeypatch):
    """Dos hilos del mismo proceso ya no se pisan el temporal (antes solo llevaba el pid)."""
    target = tmp_path / "state.json"
    names: list[str] = []
    real_write = type(target).write_text
    # Both threads alive at once: a thread id can be reused once its thread ended (Linux does).
    both = threading.Barrier(2, timeout=10)

    def spy(self, *args, **kwargs):
        names.append(self.name)
        both.wait()
        return real_write(self, *args, **kwargs)

    monkeypatch.setattr(type(target), "write_text", spy)
    threads = [
        threading.Thread(target=json_state.write_json_atomic, args=(target, {"i": i}))
        for i in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(names)) == 2, names
    assert all(str(os.getpid()) in n for n in names)


@pytest.mark.parametrize(
    ("content", "status", "broken"),
    [
        (None, json_state.MISSING, False),
        ("", json_state.MISSING, False),
        ("  \n", json_state.MISSING, False),
        ("{}", json_state.OK, False),
        ('{"a": 1}', json_state.OK, False),
        ("{not json", json_state.DAMAGED, True),
        ("[1, 2]", json_state.DAMAGED, True),
        (b"\xff\xfe\x00", json_state.DAMAGED, True),
    ],
)
def test_read_json_state_tells_empty_from_broken(tmp_path, content, status, broken):
    path = tmp_path / "s.json"
    if isinstance(content, bytes):
        path.write_bytes(content)
    elif content is not None:
        path.write_text(content, encoding="utf-8")
    state = json_state.read_json_state(path)
    assert (state.status, state.broken) == (status, broken)
    assert json_state.is_broken(path) is broken
    assert state.data == ({"a": 1} if content == '{"a": 1}' else {})


def test_read_json_state_retries_oserror_and_reports_unreadable(tmp_path, monkeypatch):
    path = tmp_path / "s.json"
    path.write_text("{}", encoding="utf-8")
    calls = {"n": 0}

    def denied(self, *a, **k):
        calls["n"] += 1
        raise PermissionError(13, "denegado")

    monkeypatch.setattr(type(path), "open", denied)
    monkeypatch.setattr(json_state, "_sleep", lambda _s: None)
    state = json_state.read_json_state(path)
    assert state.status == json_state.UNREADABLE and state.broken
    assert calls["n"] == json_state.STATE_READ_ATTEMPTS


def test_read_json_keeps_its_old_contract(tmp_path):
    """`read_json` sigue dando `{}` para todo (lo usan `inflight.json` y el panel)."""
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert json_state.read_json(bad) == {}
    assert json_state.read_json(tmp_path / "missing.json") == {}


# --- cooldown ---------------------------------------------------------------------------------


def _state(path, **options) -> cooldown.CooldownState:
    params = {"failures": 1, "wait_s": 120.0, "max_wait_s": 900.0, "enabled": True}
    params.update(options)
    return cooldown.CooldownState(path, clock=lambda: 1_800_000_000.0, **params)


def test_every_new_cooldown_event_row_carries_the_version(tmp_path):
    path = tmp_path / "cooldown.json"
    state = _state(path)
    state.record_failure("m", FailureClass.MODEL)
    rows = [
        json.loads(line)
        for line in (tmp_path / cooldown.EVENTS_FILE).read_text(encoding="utf-8").splitlines()
    ]
    assert rows and all(r["version"] == cooldown.get_version() for r in rows)
    assert isinstance(rows[0]["version"], str) and rows[0]["version"]


def test_a_broken_cooldown_file_is_set_aside_and_continues(tmp_path):
    """Un `cooldown.json` con basura no se pisa sin copia, y la transición sí se anota."""
    path = tmp_path / "cooldown.json"
    path.write_text("{not json", encoding="utf-8")
    _state(path).record_failure("m", FailureClass.MODEL)
    assert list(tmp_path.glob("cooldown.json.damaged-*")), "falta la copia del fichero roto"
    assert "m" in json.loads(path.read_text(encoding="utf-8"))


def test_an_unreadable_cooldown_file_is_not_overwritten_with_empty(tmp_path, monkeypatch):
    """Control: «no pude leerlo» no es «vacío»; reescribirlo borraría los enfriamientos vigentes."""
    path = tmp_path / "cooldown.json"
    original = json.dumps({"x": {"failures": 1, "wait_s": 1.0, "until": 9e9, "reentries": 1}})
    path.write_text(original, encoding="utf-8")
    monkeypatch.setattr(
        cooldown,
        "read_json_state",
        lambda _p: json_state.JsonState({}, json_state.UNREADABLE),
    )
    _state(path).record_failure("m", FailureClass.MODEL)
    assert path.read_text(encoding="utf-8") == original
    assert not (tmp_path / cooldown.EVENTS_FILE).exists()


# --- costes -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("results", "verdict"),
    [
        ([], "no_data"),
        ([None, None], "no_data"),
        (["inside", None], "pass"),
        (["inside", "outside"], "fail"),
        (["unpriced"], "fail"),
        (["inside", "unpriced"], "pass"),
    ],
)
def test_the_price_check_says_no_data_when_it_judged_nothing(results, verdict):
    assert pricing.check_verdict(results) == verdict


def test_recompute_reads_the_legacy_log_only_for_the_products_own_dir(tmp_path, monkeypatch):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    month = log_dir / "usage-202611.jsonl"
    month.write_text("", encoding="utf-8")
    legacy = tmp_path / "fixed.jsonl"
    legacy.write_text("", encoding="utf-8")
    monkeypatch.setattr(config, "LOG_DIR", log_dir)
    monkeypatch.setattr(config, "USAGE_LOG", legacy)
    assert recompute._log_files(log_dir) == [(month, "202611"), (legacy, None)]
    # Otro directorio (un test, una carpeta ajena): el log real no se mezcla.
    other = tmp_path / "other"
    other.mkdir()
    assert recompute._log_files(other) == []
    # Un legado que ya es uno de los mensuales no se cuenta dos veces.
    monkeypatch.setattr(config, "USAGE_LOG", month)
    assert recompute._log_files(log_dir) == [(month, "202611")]


# --- test-window ------------------------------------------------------------------------------


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    return tmp_path


def _windows(log_dir) -> list[dict]:
    return json.loads((log_dir / tw.FILE_NAME).read_text(encoding="utf-8"))["windows"]


def test_stop_at_closes_a_forgotten_window_at_that_instant(log_dir, capsys):
    tw.start(log_dir, "olvidada", now=datetime(2026, 11, 1, 10, 0, tzinfo=UTC))
    assert cli.run(["test-window", "stop", "--at", "2026-11-01T12:30:00Z"]) == 0
    (entry,) = _windows(log_dir)
    assert entry["end"] == "2026-11-01T12:30:00.000Z"
    assert "2026-11-01T12:30:00.000Z" in capsys.readouterr().out


def test_stop_at_before_the_start_is_rejected_with_its_own_message(log_dir, capsys):
    tw.start(log_dir, now=datetime(2026, 11, 1, 10, 0, tzinfo=UTC))
    assert cli.run(["test-window", "stop", "--at", "2026-11-01T09:00:00Z"]) == 2
    err = capsys.readouterr().err
    assert "anterior al inicio" in err
    assert _windows(log_dir)[0]["end"] is None


def test_stop_at_with_a_bad_date_gives_2_and_changes_nothing(log_dir, capsys):
    tw.start(log_dir)
    assert cli.run(["test-window", "stop", "--at", "mañana"]) == 2
    assert _windows(log_dir)[0]["end"] is None


def test_remove_deletes_only_that_window(log_dir, capsys):
    a = tw.add(log_dir, "2026-11-01T01:00:00Z", "2026-11-01T02:00:00Z")[0]
    b = tw.add(log_dir, "2026-11-02T01:00:00Z", "2026-11-02T02:00:00Z")[0]
    assert cli.run(["test-window", "remove", a.id]) == 0
    assert a.id in capsys.readouterr().out
    assert [w["id"] for w in _windows(log_dir)] == [b.id]


def test_remove_of_a_nonexistent_id_gives_2(log_dir, capsys):
    tw.add(log_dir, "2026-11-01T01:00:00Z", "2026-11-01T02:00:00Z")
    assert cli.run(["test-window", "remove", "w-missing"]) == 2
    assert len(_windows(log_dir)) == 1


def test_remove_does_not_overwrite_an_unreadable_file(log_dir, capsys):
    (log_dir / tw.FILE_NAME).write_text("{no", encoding="utf-8")
    assert cli.run(["test-window", "remove", "x"]) == 2
    assert (log_dir / tw.FILE_NAME).read_text(encoding="utf-8") == "{no"


# --- poda de copias fechadas ------------------------------------------------------------------


def test_dated_copies_of_the_config_are_pruned_to_the_newest(tmp_path):
    from local_delegate import residency

    cfg = tmp_path / "config.yaml"
    cfg.write_text("x: 1\n", encoding="utf-8")
    old = [cfg.with_name(f"config.yaml.2026010{i}-120000.bak") for i in range(1, 9)]
    for p in old:
        p.write_text("viejo", encoding="utf-8")
    other = tmp_path / "config.yaml.notes.bak"  # otro nombre: no se toca
    other.write_text("no", encoding="utf-8")
    other_cfg = tmp_path / "other.yaml.20260101-120000.bak"  # de otro config: no se toca
    other_cfg.write_text("no", encoding="utf-8")
    fresh = residency.dated_copy(cfg)
    left = sorted(p.name for p in tmp_path.glob("config.yaml.2*.bak"))
    assert len(left) == residency.KEEP_DATED_COPIES
    assert fresh.exists(), "la copia recién hecha nunca se poda"
    assert old[0].name not in left and old[-1].name in left
    assert other.exists() and other_cfg.exists()


# --- arnés del benchmark ----------------------------------------------------------------------


def test_the_harness_does_not_get_the_expected_values(tmp_path):
    """El código generado no puede leer lo esperado: el proceso aparte solo recibe expresiones."""
    code = (
        "import os\n"
        "try:\n"
        "    SEEN = open('checks.json').read()\n"
        "except OSError:\n"
        "    SEEN = 'gone'\n"
        "TOKEN = os.environ.get('LD_HARNESS_TOKEN', 'gone')\n"
    )
    checks = [
        {"expr": "SEEN", "expected": "gone"},
        {"expr": "TOKEN", "expected": "gone"},
    ]
    assert benchmark.run_execution_checks(code, checks) == [True, True]


@pytest.mark.parametrize(
    "code",
    [
        "import sys\nprint('[true]')\nsys.exit(0)\n",
        "import os\nos.write(1, b'[true]\\n')\nos._exit(0)\n",
        "import json\njson.dumps = lambda *_a, **_k: '[true]'\nprint('[true]')\n",
        "import builtins\nbuiltins.print = lambda *a, **k: None\n",
    ],
)
def test_generated_code_cannot_fake_a_result(code):
    checks = [{"expr": "1", "expected": 2}]
    assert benchmark.run_execution_checks(code, checks) == [False]


def test_the_harness_still_passes_valid_code_and_expected_raises():
    """Control positivo: sin esto, los casos de arriba pasarían por no evaluar nada."""
    code = "def f(x):\n    if x < 0:\n        raise ValueError('neg')\n    return x * 2\n"
    checks = [
        {"expr": "f(2)", "expected": 4},
        {"expr": "f(2)", "expected": 4.0},
        {"expr": "f(-1)", "raises": "ValueError"},
        {"expr": "f(-1)", "raises": "KeyError"},
        {"expr": "f", "expected": 1},
    ]
    assert benchmark.run_execution_checks(code, checks) == [True, False, True, False, False]


def test_a_damaged_cooldown_file_leaves_a_warning_in_the_daemon_log(tmp_path, caplog):
    """T86, H6: discarding a damaged state used to be silent (only the name of the file goes in)."""
    path = tmp_path / "cooldown.json"
    path.write_text("{not json", encoding="utf-8")
    with caplog.at_level("WARNING", logger="local_delegate.daemon"):
        _state(path).record_failure("m", FailureClass.MODEL)
    lines = [r.getMessage() for r in caplog.records if r.name == "local_delegate.daemon"]
    assert len(lines) == 1 and "cooldown.json" in lines[0] and str(tmp_path) not in lines[0]
