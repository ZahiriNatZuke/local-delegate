"""#775: explicitly single-slot models queue in the daemon before the read deadline."""

from __future__ import annotations

import threading

import anyio
from mcp import Client
from test_desktop_bridge import _until

from local_delegate import config, i18n, server, topology


def test_same_model_waits_before_http_and_reports_mcp_progress(tmp_path, monkeypatch):
    model = config.MODEL_MECHANICAL
    path = tmp_path / "single-slot.yaml"
    path.write_text(
        f'models:\n  {model}:\n    cmd: "llama-server --parallel 1"\n', encoding="utf-8"
    )
    monkeypatch.setenv("LLAMASWAP_CONFIG", str(path))
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    monkeypatch.setattr(config, "PROGRESS_INTERVAL_S", 0.02)
    monkeypatch.setattr(server, "_chat_slots", threading.BoundedSemaphore(2))
    monkeypatch.setattr(server, "_backend_down_text", lambda: None)
    monkeypatch.setattr(server, "_llamaswap_state", lambda _model: None)
    spec = topology.snapshot()
    assert isinstance(spec, topology.Snapshot) and spec.single_slot_model(model) == model

    first_started, allow_first_to_finish = threading.Event(), threading.Event()
    second_started = threading.Event()
    messages = []

    def post(target_model, _body):
        assert target_model == model
        if not first_started.is_set():
            first_started.set()
            assert allow_first_to_finish.wait(10)
        else:
            second_started.set()
        return server.ChatResult(text="Result.", ok=True, finish_reason="stop")

    async def on_progress(_progress, _total, message):
        messages.append(message or "")

    async def scenario():
        async with Client(server.mcp) as client, anyio.create_task_group() as group:

            async def summary():
                result = await client.call_tool(
                    "local_summarize", {"text": "One small sample for summarizing."}
                )
                assert not result.is_error

            async def translation():
                result = await client.call_tool(
                    "local_translate",
                    {"text": "Different text.", "target_lang": "English"},
                    progress_callback=on_progress,
                )
                assert not result.is_error

            group.start_soon(summary)
            await _until(first_started.is_set, cap=5)
            group.start_soon(translation)
            try:
                await _until(
                    lambda: any(
                        entry["tool"] == "local_translate" and entry.get("local_wait") == "slot"
                        for entry in server.inflight_snapshot()
                    ),
                    cap=5,
                )
                await _until(lambda: any(i18n.t("mcp.progress.slot") in m for m in messages), cap=5)
                assert not second_started.is_set()
            finally:
                allow_first_to_finish.set()
        assert second_started.is_set()

    monkeypatch.setattr(server, "_post_chat", post)
    anyio.run(scenario)
    assert server.inflight_snapshot() == []
    assert server._model_send_lanes == {}


def test_only_explicit_single_slot_aliases_are_limited(tmp_path, monkeypatch):
    path = tmp_path / "capacity.yaml"
    path.write_text(
        """models:
  single:
    aliases: [friendly]
    cmd: llama-server --parallel 2 -np 1
  multi:
    cmd: llama-server -np 1 --parallel=4
  unknown:
    cmd: llama-server
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLAMASWAP_CONFIG", str(path))
    spec = topology.snapshot()
    assert isinstance(spec, topology.Snapshot)
    assert spec.single_slot_model("friendly") == "single"
    assert spec.single_slot_model("multi") is None
    assert spec.single_slot_model("unknown") is None
