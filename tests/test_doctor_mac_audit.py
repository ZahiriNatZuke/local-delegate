"""`doctor` after the Mac audit of 2026-11-09 (T58, REQ-070 to REQ-073).

The Keychain and `security` are simulated (`keychain.subprocess.run`), the LaunchAgent uses a fake
`runner`, and nothing touches the real data folder: `conftest` points `LOG_DIR` at `tmp_path`.

The `clients.jsonl` lines below copy the shape `clients.record` writes (`ts`, `client`,
`version`, `protocol`, `caps`) and the names a real registry holds: `mcp-remote` writes its own
version into the client's name (`claude-ai (via mcp-remote 0.8.2)`), one name per version.
"""

from __future__ import annotations

import argparse
import json
import subprocess

import pytest
from conftest import make_home
from test_checks import make_ctx, result_for

from local_delegate import (
    attribution,
    checks,
    cli,
    clients,
    config,
    install_state,
    keychain,
    legacy_names,
    service,
    token_source,
    update,
    version,
)


def _obs(client, version_, ts, caps=("elicitation",)):
    return {
        "ts": ts,
        "client": client,
        "version": version_,
        "protocol": "2025-11-25",
        "caps": list(caps),
    }


# --- REQ-070: test clients apart, a client's old versions in one entry -------------------------


MCP_REMOTE_VERSIONS = ("0.8.2", "0.8.5", "0.8.6", "0.13.5", "0.15.2", "0.1.37")


def _observed(tmp_path, observations):
    ctx = make_ctx(make_home(tmp_path), clients_seen=lambda: (observations, None))
    return result_for("client.observed", ctx)


def test_mcp_remote_versions_are_one_entry_with_how_many_older(tmp_path):
    observations = [
        _obs(f"claude-ai (via mcp-remote {v})", "0.1.0", f"2026-11-0{i + 1}T10:00:00+00:00", ())
        for i, v in enumerate(MCP_REMOTE_VERSIONS)
    ]
    result = _observed(tmp_path, observations)

    assert result.status == checks.OK
    assert result.detail.count("via mcp-remote") == 1
    # The most recent one by `ts` (the last of the list here), not the highest version number.
    assert "claude-ai (via mcp-remote 0.1.37) 0.1.0" in result.detail
    assert "versiones anteriores: 5" in result.detail


def test_the_same_name_in_several_versions_counts_its_older_versions(tmp_path):
    observations = [
        _obs("claude-code", "2.1.330", "2026-11-20T10:00:00+00:00"),
        _obs("claude-code", "2.1.332", "2026-11-21T10:00:00+00:00"),
        _obs("claude-code", "2.1.332", "2026-11-22T10:00:00+00:00"),
    ]
    result = _observed(tmp_path, observations)

    assert "claude-code 2.1.332" in result.detail
    assert "2.1.330" not in result.detail
    assert "versiones anteriores: 1" in result.detail


def test_a_single_version_has_no_older_versions_note(tmp_path):
    result = _observed(tmp_path, [_obs("claude-code", "2.1.332", "2026-11-22T10:00:00+00:00")])
    assert "versiones anteriores" not in result.detail


def test_known_test_clients_go_on_a_line_apart_and_never_warn(tmp_path):
    observations = [
        _obs("claude-code", "2.1.332", "2026-11-22T10:00:00+00:00"),
        _obs("probe", "0", "2026-11-22T11:00:00+00:00", ()),
        _obs("t", "0", "2026-11-22T11:00:00+00:00", ()),
        _obs("mcp-remote-fallback-test", "0.0.0", "2026-11-22T11:00:00+00:00", ()),
        _obs(clients.CLI_CLIENT, "0.57.0", "2026-11-22T11:00:00+00:00", ()),
        _obs("mcp", "0.1.0", "2026-11-22T11:00:00+00:00", ()),
    ]
    result = _observed(tmp_path, observations)

    assert result.status == checks.OK
    assert not checks.is_warning(result.status)
    main, apart = result.detail.split("; clientes de prueba, no cuentan como uso: ")
    assert main == "claude-code 2.1.332 [2025-11-25] elicitation"
    assert apart == "local-delegate-cli, mcp, mcp-remote-fallback-test, probe, t"


def test_the_test_clients_come_from_the_single_list_of_attribution(tmp_path, monkeypatch):
    """No parallel list: a client added to `attribution.TEST_CLIENTS` is set apart here too."""
    monkeypatch.setitem(attribution.TEST_CLIENTS, "new-probe", "tests")
    result = _observed(tmp_path, [_obs("new-probe", "1", "2026-11-22T11:00:00+00:00")])
    assert result.detail == "clientes de prueba, no cuentan como uso: new-probe"


def test_a_real_shaped_registry_line_is_read_through_clients(tmp_path):
    """The default reader, on lines with the exact shape `clients.record` writes."""
    lines = [
        _obs("claude-ai (via mcp-remote 0.8.2)", "0.1.0", "2026-11-01T10:00:00+00:00", ()),
        _obs("claude-ai (via mcp-remote 0.15.2)", "0.1.0", "2026-11-02T10:00:00+00:00", ()),
        _obs("probe", "0", "2026-11-03T10:00:00+00:00", ()),
    ]
    (tmp_path / clients.LOG_FILENAME).write_text(
        "".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8"
    )
    observations, reason = checks._default_clients_seen()
    assert reason is None
    result = _observed(tmp_path, observations)
    assert "claude-ai (via mcp-remote 0.15.2) 0.1.0" in result.detail
    assert "versiones anteriores: 1" in result.detail
    assert result.detail.endswith("clientes de prueba, no cuentan como uso: probe")


# --- REQ-071: an install stamp older than the installed version --------------------------------


def _stamp(tmp_path, monkeypatch, stamped, installed="0.57.0"):
    monkeypatch.setattr(version, "get_version", lambda: installed)
    home = make_home(tmp_path)
    if stamped is not None:
        state = install_state.new_state("plugin", stamped, now="2026-10-22T11:07:06Z")
        install_state.save(home, state, tmp_path)
    return result_for("install.stamp", make_ctx(home, log_dir=tmp_path))


def test_an_old_stamp_warns_and_names_the_command(tmp_path, monkeypatch):
    result = _stamp(tmp_path, monkeypatch, "0.40.0")
    assert result.status == checks.WARN
    assert "0.40.0" in result.detail and "0.57.0" in result.detail
    assert "2026-10-22T11:07:06Z" in result.detail
    assert "local-delegate update" in result.fix_hint
    assert "local-delegate install" in result.fix_hint


def test_a_stamp_of_the_installed_version_is_ok(tmp_path, monkeypatch):
    assert _stamp(tmp_path, monkeypatch, "0.57.0").status == checks.OK


def test_an_empty_stamp_warns(tmp_path, monkeypatch):
    """`new_state(…, "")` (a piece written before any version stamp) is not a match either."""
    assert _stamp(tmp_path, monkeypatch, "").status == checks.WARN


def test_no_state_is_unknown_not_a_warning(tmp_path, monkeypatch):
    result = _stamp(tmp_path, monkeypatch, None)
    assert result.status == checks.UNKNOWN
    assert not checks.is_warning(result.status)


def test_refresh_stamp_moves_version_and_date_and_keeps_first_at(tmp_path):
    home = make_home(tmp_path)
    state = install_state.new_state("plugin", "0.40.0", now="2026-07-01T00:00:00Z")
    install_state.save(home, state, tmp_path)

    install_state.refresh_stamp(home, "0.57.0", tmp_path, now="2026-11-30T12:00:00Z")

    loaded = install_state.load(home, tmp_path)
    assert loaded["version"] == "0.57.0"
    assert loaded["updated_at"] == "2026-11-30T12:00:00Z"
    assert loaded["first_at"] == "2026-07-01T00:00:00Z"
    assert loaded["claude_delivery"] == "plugin"


def test_refresh_stamp_without_a_state_writes_nothing(tmp_path):
    home = make_home(tmp_path)
    assert install_state.refresh_stamp(home, "0.57.0", tmp_path) is None
    assert install_state.load(home, tmp_path) is None


def test_update_stamps_again_even_when_nothing_changed(tmp_path, monkeypatch):
    home = make_home(tmp_path)
    install_state.save(home, install_state.new_state("plugin", "0.40.0"), tmp_path)
    monkeypatch.setattr(cli, "get_version", lambda: "0.57.0")
    monkeypatch.setattr(update, "run_update", lambda opts: 0)
    args = argparse.Namespace(
        home=str(home), dry_run=False, version=None, restart_backend=False, no_restart=True
    )
    assert cli.cmd_update(args) == 0
    assert install_state.load(home, tmp_path)["version"] == "0.57.0"


def test_a_dry_run_or_failed_update_does_not_stamp(tmp_path, monkeypatch):
    home = make_home(tmp_path)
    install_state.save(home, install_state.new_state("plugin", "0.40.0"), tmp_path)
    monkeypatch.setattr(cli, "get_version", lambda: "0.57.0")
    args = argparse.Namespace(
        home=str(home), dry_run=True, version=None, restart_backend=False, no_restart=True
    )
    monkeypatch.setattr(update, "run_update", lambda opts: 0)
    cli.cmd_update(args)
    args.dry_run = False
    monkeypatch.setattr(update, "run_update", lambda opts: 1)
    cli.cmd_update(args)
    assert install_state.load(home, tmp_path)["version"] == "0.40.0"


# --- REQ-072: old-named leftovers in the data folder -------------------------------------------


# Through `legacy_names`, the single table of old names, and not written out here again.
OLD_ATTR, NEW_ATTR = legacy_names.ATTRIBUTION_FILE_PREFIXES
OLD_COST, NEW_COST = legacy_names.COST_AGGREGATES_FILE_NAMES
OLD_COOL, NEW_COOL = legacy_names.FILE_NAMES["cooldown_state"]
OLD_EVENTS, NEW_EVENTS = legacy_names.COOLDOWN_EVENTS_FILE_NAMES


def _write(path, size):
    path.write_bytes(b"x" * size)


def _legacy(tmp_path):
    return result_for("metrics.legacy_files", make_ctx(make_home(tmp_path), log_dir=tmp_path))


def test_leftovers_with_their_new_file_warn_with_size_and_command(tmp_path):
    _write(tmp_path / f"{OLD_ATTR}202610.json", 2048)
    _write(tmp_path / f"{NEW_ATTR}202610.json", 10)
    _write(tmp_path / OLD_COST, 1024)
    _write(tmp_path / NEW_COST, 10)
    _write(tmp_path / OLD_COOL, 100)
    _write(tmp_path / f"{OLD_COOL}.lock", 0)
    _write(tmp_path / NEW_COOL, 10)
    _write(tmp_path / OLD_EVENTS, 3 * 1024 * 1024)
    _write(tmp_path / NEW_EVENTS, 10)

    result = _legacy(tmp_path)

    assert result.status == checks.WARN
    for name in (
        f"{OLD_ATTR}202610.json",
        OLD_COST,
        OLD_COOL,
        f"{OLD_COOL}.lock",
    ):
        assert name in result.detail
    # The old cooldown events log is still read by the P-4 measurement: never a leftover.
    assert OLD_EVENTS not in result.detail
    assert "2,0 KB" in result.detail  # in the person's units
    assert "local-delegate doctor --archive-legacy" in result.fix_hint
    assert "no borra nada" in result.fix_hint


def test_an_old_file_without_its_new_one_is_not_a_leftover(tmp_path):
    """The migration is still reading it: warning would push to archive live data."""
    _write(tmp_path / f"{OLD_ATTR}202609.json", 10)
    _write(tmp_path / OLD_COST, 10)
    _write(tmp_path / OLD_COOL, 10)
    result = _legacy(tmp_path)
    assert result.status == checks.OK


def test_the_check_only_reads(tmp_path):
    _write(tmp_path / OLD_COST, 10)
    _write(tmp_path / NEW_COST, 10)
    ctx = make_ctx(make_home(tmp_path), log_dir=tmp_path)
    before = sorted(p.name for p in tmp_path.iterdir())
    result_for("metrics.legacy_files", ctx)
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_archive_moves_them_to_a_dated_folder_and_deletes_nothing(tmp_path):
    _write(tmp_path / f"{OLD_ATTR}202610.json", 7)
    _write(tmp_path / f"{NEW_ATTR}202610.json", 3)
    _write(tmp_path / f"{OLD_ATTR}202611.json", 5)  # no new file: stays

    folder, moved, failed = legacy_names.archive_leftovers(tmp_path, stamp="20261130-120000")

    assert failed == []
    assert folder == tmp_path / legacy_names.LEGACY_ARCHIVE_DIR / "20261130-120000"
    assert [p.name for p in moved] == [f"{OLD_ATTR}202610.json"]
    assert (folder / f"{OLD_ATTR}202610.json").read_bytes() == b"x" * 7
    assert not (tmp_path / f"{OLD_ATTR}202610.json").exists()
    assert (tmp_path / f"{NEW_ATTR}202610.json").exists()
    assert (tmp_path / f"{OLD_ATTR}202611.json").exists()
    assert legacy_names.leftovers(tmp_path) == []


def test_archive_never_overwrites_an_earlier_archive(tmp_path):
    _write(tmp_path / OLD_COST, 7)
    _write(tmp_path / NEW_COST, 3)
    folder = tmp_path / legacy_names.LEGACY_ARCHIVE_DIR / "same"
    folder.mkdir(parents=True)
    _write(folder / OLD_COST, 1)

    _folder, moved, failed = legacy_names.archive_leftovers(tmp_path, stamp="same")

    assert moved == [] and len(failed) == 1
    assert (tmp_path / OLD_COST).exists()
    assert (folder / OLD_COST).read_bytes() == b"x"


def test_doctor_archive_legacy_from_the_cli(tmp_path, capsys):
    _write(tmp_path / OLD_COST, 7)
    _write(tmp_path / NEW_COST, 3)
    assert config.LOG_DIR == tmp_path  # `conftest` isolation: never the real data folder

    assert cli.run(["doctor", "--archive-legacy"]) == 0

    out = capsys.readouterr().out
    assert OLD_COST in out
    assert not (tmp_path / OLD_COST).exists()
    moved_files = list((tmp_path / legacy_names.LEGACY_ARCHIVE_DIR).glob(f"*/{OLD_COST}"))
    assert len(moved_files) == 1

    assert cli.run(["doctor", "--archive-legacy"]) == 0
    assert "No hay ficheros" in capsys.readouterr().out


# --- REQ-073: the backend key in two Keychain services; the LaunchAgent log ---------------------

BACKEND = "https://pc.tailnet.example:9292/v1"
BOUND = f"{keychain.API_KEY_SERVICE}@https://pc.tailnet.example:9292"


@pytest.fixture
def mac_keychain(monkeypatch):
    """macOS with a simulated Keychain: the dict says which service holds which value."""
    stored: dict[str, str] = {}

    def fake_run(argv, **_kwargs):
        if "find-generic-password" not in argv:
            raise AssertionError(f"doctor must only read the Keychain: {argv}")
        value = stored.get(argv[argv.index("-s") + 1])
        if value is None:
            return subprocess.CompletedProcess(argv, 44, "", "item not found")
        return subprocess.CompletedProcess(argv, 0, value + "\n", "")

    monkeypatch.setattr(token_source.sys, "platform", "darwin")
    monkeypatch.setattr(keychain.subprocess, "run", fake_run)
    monkeypatch.setattr(checks.config, "BASE_URL", BACKEND)
    keychain._CACHE.clear()
    return stored


def _services(tmp_path):
    return result_for("service.keychain_services", make_ctx(make_home(tmp_path)))


def test_two_services_with_different_values_warn_without_their_values(tmp_path, mac_keychain):
    mac_keychain[BOUND] = "first-value"
    mac_keychain["local-delegate-api-key"] = "second-value"

    result = _services(tmp_path)

    assert result.status == checks.WARN
    assert BOUND in result.detail and "local-delegate-api-key" in result.detail
    assert "security delete-generic-password" in result.fix_hint
    text = result.detail + result.fix_hint
    assert "first-value" not in text and "second-value" not in text


def test_the_key_only_in_the_service_the_daemon_does_not_read_warns(tmp_path, mac_keychain):
    mac_keychain["local-delegate-api-key"] = "only-value"

    result = _services(tmp_path)

    assert result.status == checks.WARN
    assert "no lee" in result.detail
    # The fix saves it where this backend's key is read: the host-bound service of T91.
    assert f"-s {BOUND} -w" in result.fix_hint
    assert "only-value" not in result.detail + result.fix_hint


def test_an_identical_copy_is_ok(tmp_path, mac_keychain):
    mac_keychain[BOUND] = "same-value"
    mac_keychain["local-delegate-api-key"] = "same-value"
    result = _services(tmp_path)
    assert result.status == checks.OK
    assert "same-value" not in result.detail


@pytest.mark.parametrize(
    "entries",
    [
        # T91's normal shapes: the host-bound key alone…
        {BOUND: "k1"},
        # …plus the old one bound to another host, and the one put aside without a host…
        {
            BOUND: "k1",
            keychain.API_KEY_SERVICE: "k2",
            keychain.API_KEY_HOST_SERVICE: "https://other.example:443",
            keychain.UNBOUND_API_KEY_SERVICE: "k3",
        },
        # …or the old entry bound to this host, which the daemon reads.
        {
            keychain.API_KEY_SERVICE: "k1",
            keychain.API_KEY_HOST_SERVICE: "https://pc.tailnet.example:9292",
        },
        # Nothing at all is not this check's business (`service.credential` says it).
        {},
    ],
)
def test_the_t91_scheme_is_not_reported(tmp_path, mac_keychain, entries):
    mac_keychain.update(entries)
    result = _services(tmp_path)
    assert result.status == checks.OK


def test_the_old_entry_without_host_is_compared_without_binding_it(tmp_path, mac_keychain):
    """The daemon would adopt the old one for this host; `doctor` compares it and writes nothing."""
    mac_keychain[keychain.API_KEY_SERVICE] = "old-value"
    mac_keychain["local-delegate-api-key"] = "other-value"

    result = _services(tmp_path)

    assert result.status == checks.WARN
    assert keychain.API_KEY_SERVICE in result.detail
    # The fake raises on anything but a read, so reaching here means nothing was written.


def test_outside_macos_the_check_is_ok_and_reads_nothing(tmp_path, monkeypatch):
    def no_run(*_args, **_kwargs):
        raise AssertionError("no Keychain outside macOS")

    monkeypatch.setattr(token_source.sys, "platform", "win32")
    monkeypatch.setattr(keychain.subprocess, "run", no_run)
    assert _services(tmp_path).status == checks.OK


class FakeRunner:
    def __init__(self):
        self.calls: list[list[str]] = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")


def test_the_launch_agent_logs_go_to_their_own_log_folder(tmp_path):
    runner = FakeRunner()
    assert (
        service.install(
            runner=runner, platform="darwin", home=tmp_path, python="/venv/bin/python3", env={}
        )
        == 0
    )
    plist = tmp_path / "Library" / "LaunchAgents" / f"{update.LAUNCH_LABEL}.plist"
    text = plist.read_text("utf-8")
    logs = tmp_path / "Library" / "Logs" / "local-delegate"
    assert logs.is_dir()  # launchd does not create it, and without it the job cannot start
    assert f"<string>{logs}/local-delegate.log</string>" in text
    assert f"<string>{logs}/local-delegate.err</string>" in text
    assert text.count("<key>Standard") == 2  # both outputs, and only into that folder


def test_the_old_cooldown_events_log_is_never_a_leftover_while_measure_cooldown_reads_it(tmp_path):
    # P-4 (cut on 2026-12-14) reads both cooldown event logs: archiving the old one drops episodes.
    _write(tmp_path / OLD_EVENTS, 10)
    _write(tmp_path / NEW_EVENTS, 10)
    assert legacy_names.leftovers(tmp_path) == []
    _folder, moved, _failed = legacy_names.archive_leftovers(tmp_path, stamp="p4")
    assert moved == []
    assert (tmp_path / OLD_EVENTS).is_file()


def test_mcp_remote_carries_test_clients_and_one_entry_for_all_wrapped_clients(tmp_path):
    """Issue #760: `t (via mcp-remote X)` is a test client, and `mcp-remote` shows up once."""
    observations = [
        _obs("t (via mcp-remote 0.8.2)", "0", "2026-11-01T10:00:00+00:00", ()),
        _obs("probe (via mcp-remote 0.8.5)", "0", "2026-11-01T11:00:00+00:00", ()),
        _obs("claude-ai (via mcp-remote 0.8.2)", "0.1.0", "2026-11-02T10:00:00+00:00", ()),
        _obs("claude-desktop (via mcp-remote 0.15.2)", "0.1.0", "2026-11-03T10:00:00+00:00", ()),
    ]
    result = _observed(tmp_path, observations)

    assert result.status == checks.OK
    main, apart = result.detail.split("; clientes de prueba, no cuentan como uso: ")
    assert apart == "probe, t"
    assert main.count("via mcp-remote") == 1
    assert "claude-desktop (via mcp-remote 0.15.2)" in main
    assert "versiones anteriores: 1" in main
