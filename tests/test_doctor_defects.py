"""REQ-013 and the proxy notice of REQ-014: display_url, unreadable JSON, http notice, binary."""

from __future__ import annotations

from pathlib import Path

import pytest

from local_delegate import checks, config, doctor, probes


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://user:secret@host:8080/v1", "http://host:8080/v1"),
        ("https://tok@example.com/v1?key=abc#frag", "https://example.com/v1"),
        ("http://[::1]:9/v1", "http://[::1]:9/v1"),
        ("http://127.0.0.1:8080/v1", "http://127.0.0.1:8080/v1"),
        ("", ""),
        ("http://host:notaport/v1", ""),
    ],
)
def test_display_url_has_no_credentials(url: str, expected: str) -> None:
    shown = config.display_url(url)
    assert shown == expected
    assert "secret" not in shown and "tok@" not in shown and "abc" not in shown


def test_display_url_uses_base_url_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "BASE_URL", "http://u:p@10.0.0.2:1/v1")
    assert config.display_url() == "http://10.0.0.2:1/v1"


def test_huge_number_is_unreadable_json_not_attribute_error(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    # More than 4300 digits: json raises a plain ValueError, which has no `.msg`.
    path.write_text("9" * 5000, encoding="utf-8")
    data, reason = checks.read_json(path)
    assert data is None
    assert reason and str(path) in reason


def test_remote_backend_over_http_is_noticed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "BASE_URL", "http://u:p@10.9.9.9:8080/v1")
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", "auto")
    text = "\n".join(doctor.network_notice_lines(env={}))
    assert "10.9.9.9:8080" in text and "http" in text
    assert "u:p" not in text


@pytest.mark.parametrize(
    ("url", "origin"),
    [("https://10.9.9.9/v1", "auto"), ("http://127.0.0.1:8080/v1", "auto")],
)
def test_no_http_notice_for_https_or_local(
    monkeypatch: pytest.MonkeyPatch, url: str, origin: str
) -> None:
    monkeypatch.setattr(config, "BASE_URL", url)
    monkeypatch.setattr(config, "BACKEND_ORIGIN_OVERRIDE", origin)
    assert doctor.network_notice_lines(env={}) == []


def test_proxy_in_environment_is_noticed_by_name_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:8080/v1")
    lines = doctor.network_notice_lines(env={"https_proxy": "http://me:pw@proxy:3128"})
    assert len(lines) == 1
    assert "HTTPS_PROXY" in lines[0]
    assert "pw" not in lines[0] and "proxy:3128" not in lines[0]
    assert doctor.network_notice_lines(env={"HTTP_PROXY": ""}) == []


def test_binary_comes_from_the_cmd_not_the_first_mention(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "# build with /old/llama-server.exe once\n"
        "models:\n"
        "  a:\n"
        "    name: llama-server-notes\n"
        "    cmd: |\n"
        r"      D:\bin\llama-server.exe"
        "\n"
        "      --port ${PORT}\n",
        encoding="utf-8",
    )
    assert probes._llamaserver_exe_from_config(config_path) == r"D:\bin\llama-server.exe"


def test_binary_is_none_without_a_cmd_mention(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("# llama-server here\nmodels: {}\n", encoding="utf-8")
    assert probes._llamaserver_exe_from_config(config_path) is None
