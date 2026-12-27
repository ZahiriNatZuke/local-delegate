"""metrics.py — dashboard de uso/ahorro de local-delegate.

Lee los usage-YYYYMM.jsonl rotados por mes (+ el usage.jsonl legado si existe) y sirve:
  GET /               -> el panel construido (`resources/panel/`; 503 en texto si falta)
  GET /panel/<fichero> -> los ficheros del panel construido
  GET /api/events     -> eventos en [from, to] (más recientes primero) + meta
  GET /api/stats      -> agregados JSON del mismo rango
  GET /api/inflight   -> delegaciones en curso compartidas por usuario (inflight.json)
  GET /api/backend    -> proxy best-effort de /running de llama-swap
  GET /api/backend/stats -> proxy best-effort de /api/metrics/stats de llama-swap (#898, SQLite)
  GET /api/status     -> versión del MCP, modelos del backend con status loaded/unloaded (#901),
                         catálogo y tools
  GET /api/system     -> RAM/VRAM de sistema + consumo por proceso (best-effort, ver sysinfo)
  GET /api/llamaswap/status, POST /api/llamaswap/watch, GET /api/llamaswap/watch/<id>
                      -> estado de llama-swap y vigía de recarga para `llamaswap residency`
                         (siempre tras el token web)
  GET /favicon.svg    -> icono de marca (chip) servido inline

`from`/`to` son ISO 8601 (fecha u datetime); sin parámetros, por defecto los últimos 30 días.
Solo se abren los archivos cuyo mes interseca el rango pedido — releer un rango de un mes no
recorre el histórico completo. Cache en memoria por archivo (mtime+size); solo el archivo del
mes actual cambia entre refrescos.

/api/inflight lee un archivo compartido (LOG_DIR/inflight.json, ver server._inflight_mutate) en
vez de memoria local: ve las delegaciones en curso de TODAS las sesiones de Claude activas en
esta máquina (mismo usuario del SO), no solo la del proceso que sirve esta web.

Tres formas de arrancar:
  0) Recomendada multi-cliente: ``local-delegate serve`` monta esta app junto al MCP HTTP,
     con un único proceso persistente y un único puerto.
  1) Automática: el MCP (server.py) llama a run_in_thread() en un hilo daemon,
     de modo que la web vive y muere con el MCP. Si el puerto ya está ocupado
     (otra instancia de Claude), no monta una segunda.
  2) Manual: ``python -m local_delegate.web.metrics``  (127.0.0.1:9393 por defecto)

Solo LEE los JSONL; no interfiere con el MCP ni con el backend (salvo el proxy best-effort
de /api/backend, una lectura de estado sin efectos).
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta, timezone
from importlib.resources import files as _resource_files
from pathlib import Path
from typing import cast

import httpx2
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from .. import (
    attribution,
    chains,
    clients,
    config,
    cost,
    extensions,
    failures,
    i18n,
    legacy_names,
    llamaswap_api,
    pricing,
    quota,
    recompute,
    server,
    test_windows,
    token_source,
    topology,
    valuation,
)
from ..resources.hooks import hook_common
from . import auth, sysinfo, turn_api

CHARS_PER_TOKEN = config.CHARS_PER_TOKEN  # aproximación: tokens ~ chars / 4
MAX_EVENTS = 5000  # tope de eventos servidos al cliente
_MONTH_FILE_RE = re.compile(r"^usage-(\d{6})\.jsonl$")

# No automatic documentation pages: they load files from a CDN and carry no content policy.
app = FastAPI(title="local-delegate metrics", docs_url=None, redoc_url=None, openapi_url=None)
logger = logging.getLogger(__name__)
# Concurrency PC+Mac, lot 3: `/api/turn/*`, the turn of operations from another machine.
turn_api.install(app)

# Lo que ve el navegador cuando no se abre una vigía: un texto fijo por familia de fallo. El
# detalle de la excepción va al log del daemon, nunca a la respuesta (CodeQL
# py/stack-trace-exposure). Son claves del catálogo: los lee el CLI de residencia, no el panel, así
# que salen en el idioma del proceso del daemon.
WATCH_LIMIT = "panel.watch.limit"
WATCH_REJECTED = "panel.watch.rejected"
WATCH_UNREACHABLE = "panel.watch.unreachable"


def _lang(value: str | None) -> str:
    """El idioma que pide el panel con `?lang=` (D6). Sin él, o si no vale, el del proceso: un JS
    viejo contra un daemon nuevo sigue funcionando."""
    return value if value in i18n.LANGUAGES else i18n.lang()


# {ruta: (mtime, size, filas)} — releer un archivo solo si cambió desde la última lectura.
_FILE_CACHE: dict[str, tuple[float, int, list[dict]]] = {}


def _log_files() -> list[tuple]:
    """Lista (path, ym) de archivos de log candidatos. ym=None = legado, siempre candidato."""
    files: list[tuple] = []
    seen = set()
    log_dir = config.LOG_DIR
    if log_dir.is_dir():
        for p in sorted(log_dir.glob("usage-*.jsonl")):
            m = _MONTH_FILE_RE.match(p.name)
            if m:
                files.append((p, m.group(1)))
                seen.add(p.resolve())
    legacy = config.usage_log()
    if legacy.is_file() and legacy.resolve() not in seen:
        files.append((legacy, None))
    return files


def _read_file_cached(path) -> list[dict]:
    """Lee un JSONL tolerando líneas corruptas; cachea por (mtime, size)."""
    try:
        st = path.stat()
    except OSError:
        return []
    key = str(path)
    cached = _FILE_CACHE.get(key)
    if cached and cached[0] == st.st_mtime and cached[1] == st.st_size:
        return cached[2]
    rows: list[dict] = []
    try:
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    # Formato nuevo aunque la fila sea vieja (REQ-006): todo lo que sale de
                    # aquí (/api/events, /api/stats, «En curso») ya habla con claves en inglés.
                    row = json.loads(line)
                    # Un trozo de una línea partida puede ser JSON válido sin ser una fila (`123`):
                    # se aparta aquí, porque quien lee las filas hace `row.get(...)`.
                    if isinstance(row, dict):
                        rows.append(legacy_names.normalize("usage", row))
                except json.JSONDecodeError:
                    continue
    except OSError as error:
        # Un fichero ilegible se salta con aviso y no tumba el panel (REQ-069).
        logger.warning("unreadable log file %s: %s", path, error)
        return []
    _FILE_CACHE[key] = (st.st_mtime, st.st_size, rows)
    return rows


def _month_span(ym: str) -> tuple[datetime, datetime]:
    year, month = int(ym[:4]), int(ym[4:6])
    start = datetime(year, month, 1, tzinfo=UTC)
    end = datetime(year + (month == 12), (month % 12) + 1, 1, tzinfo=UTC)
    return start, end


def _parse_ts(ts) -> datetime | None:
    if not ts or not isinstance(ts, str):
        return None
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _parse_range_param(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _resolve_range(from_: str | None, to_: str | None) -> tuple[datetime, datetime]:
    """Sin from/to -> últimos 30 días. Con solo uno de los dos, el otro se abre hasta el límite."""
    range_from = _parse_range_param(from_)
    range_to = _parse_range_param(to_)
    if range_from is None and range_to is None:
        range_to = datetime.now(UTC)
        range_from = range_to - timedelta(days=30)
    elif range_to is None:
        range_to = datetime.now(UTC)
    elif range_from is None:
        range_from = datetime(2000, 1, 1, tzinfo=UTC)
    return cast(datetime, range_from), range_to  # a missing end was filled in above


def _load(range_from: datetime, range_to: datetime) -> tuple[list[dict], list[str]]:
    """Eventos en [range_from, range_to], abriendo solo los archivos cuyo mes toca el rango."""
    rows: list[dict] = []
    files_read: list[str] = []
    for path, ym in _log_files():
        if ym is not None:
            m_start, m_end = _month_span(ym)
            if m_start > range_to or m_end <= range_from:
                continue
        file_rows = _read_file_cached(path)
        if not file_rows:
            continue
        files_read.append(str(path))
        # Fusión del relleno y densidad resuelta (coste-api-y-cuota, REQ-006): por fichero y ANTES
        # de filtrar por rango, porque la clave de una línea sin `tool_use_id` lleva su ordinal en
        # el fichero entero. `fundir` copia cada fila: la caché de `_read_file_cached` no cambia.
        for r in cost.merge(file_rows, log_dir=config.LOG_DIR):
            t = _parse_ts(r.get("ts"))
            if t is None or t < range_from or t > range_to:
                continue
            rows.append(r)
    return rows, files_read


def _last_event() -> dict | None:
    """El evento más reciente de TODO el histórico (no del rango elegido).

    El indicador EN CURSO/EN VIVO/EN REPOSO del dashboard tiene que ser independiente del
    selector de rango: mirar solo el rango hacía que "Hoy" (o un mes pasado) apagara el
    indicador aunque el MCP acabara de trabajar. Solo abre el archivo más nuevo y se apoya
    en el cache por (mtime, size), así que sondearlo es barato.

    Devuelve la fila entera —y no solo su `ts`— porque el panel "En curso" enseña la última
    delegación **terminada** cuando no hay ninguna viva: las tareas mecánicas duran 2-4 s y un
    panel que solo muestra lo que corre ahora mismo está vacío casi siempre.
    """
    files = _log_files()
    if not files:
        return None
    # el archivo del mes más reciente primero; el legado (ym=None) al final como respaldo
    ordered = sorted(files, key=lambda f: (f[1] is not None, f[1] or ""), reverse=True)
    for path, _ym in ordered:
        rows = _read_file_cached(path)
        for row in reversed(rows):
            ts = row.get("ts")
            if isinstance(ts, str) and ts:
                return row
    return None


def _last_event_ts() -> str | None:
    """`ts` del evento más reciente, o `None` si el log está vacío."""
    event = _last_event()
    return event.get("ts") if event else None


# La contabilidad por evento vive en `server.py`, junto a `_log_event` que define el formato
# del log: es la ÚNICA implementación, y así `local_status` y el dashboard no pueden dar
# números distintos del mismo log.
_accounting = server._accounting

#: `attribution.caller_column` value → the count field of `/api/stats` (REQ-014). `mod_calls`
#: keeps its meaning: the calls the plugin's mod asked for.
_CALLER_FIELDS = {
    "main": "main_calls",
    "subagent": "subagent_calls",
    "mod": "mod_calls",
    "unknown": "unknown_caller_calls",
    # #669: every row of Codex, in its own column; it never mixes with the Claude threads.
    "codex": "codex_calls",
}


def _aggregate(rows: list[dict]) -> dict:
    by_tool: dict[str, dict] = defaultdict(
        lambda: {
            "calls": 0,
            "backend_calls": 0,
            "chars_in": 0,
            "chars_out": 0,
            "latency_ms": 0,
            "errors": 0,
            "saved": 0,
            "net": 0,
            "tokens_in": 0,
            "tokens_out": 0,
        }
    )
    by_model: dict[str, dict] = defaultdict(
        lambda: {
            "calls": 0,
            "backend_calls": 0,
            "chars_in": 0,
            "chars_out": 0,
            "tokens_in": 0,
            "tokens_out": 0,
            # Operaciones que respondió este modelo en lugar de otro (F3, REQ-013).
            "fallback_calls": 0,
        }
    )
    # Quién PIDIÓ la delegación. Sin esto el KPI acumulado no puede distinguir un mes de smoke
    # tests de un mes de trabajo real: es lo que obligó a cruzar a mano contra los transcripts en
    # la medición del 3-ago. Las líneas anteriores a que existiera el campo caen en "unknown"
    # —una casilla propia, ni repartidas ni descartadas—, que es lo que de verdad se sabe de ellas.
    # `mod_calls`: cuántas de `calls` pidió el mod del plugin y no el modelo (REQ-015 de
    # claude-plugin-and-mods). Siguen siendo uso: se cuentan aparte, no se quitan.
    # The four caller columns (REQ-014 of usage-log-project-and-own-repo-exclusion) come from
    # `attribution.caller_column`, the one rule: they add up to `calls`.
    by_client: dict[str, dict] = defaultdict(
        lambda: {
            "calls": 0,
            **dict.fromkeys(_CALLER_FIELDS.values(), 0),
            "backend_calls": 0,
            "saved": 0,
            "net": 0,
            "tokens_in": 0,
            "tokens_out": 0,
        }
    )
    # Origen del CÓMPUTO: "local" (backend en esta máquina), "remote" (p. ej. esta Mac usando
    # la GPU de la PC) o "unknown" para eventos anteriores a que se registrara el campo.
    by_backend: dict[str, dict] = defaultdict(
        lambda: {
            "calls": 0,
            "backend_calls": 0,
            "chars_in": 0,
            "chars_out": 0,
            "saved": 0,
            "net": 0,
            "tokens_in": 0,
            "tokens_out": 0,
            "hosts": set(),
        }
    )
    total = {
        "calls": 0,  # eventos, o sea delegaciones que pidió Claude
        "backend_calls": 0,  # llamadas REALES al backend: una troceada gasta N
        "chars_in": 0,
        "chars_out": 0,
        "errors": 0,
        # De `errors`, los que no llegaron al backend (`connection_failure`, issue #436).
        "connection_failures": 0,
        "chars_in_path": 0,
        "tokens_in": 0,
        "tokens_out": 0,
        "saved": 0,  # bruto, ya sin fallos
        "returned": 0,  # lo que las tools devolvieron al contexto
        "net": 0,  # bruto − devuelto; puede ser negativo
        # Desglose en caracteres del contrato con `coste-api-y-cuota` (la imagen, en bytes).
        "chars_saved_text": 0,
        "bytes_saved_image": 0,
        "chars_saved_output": 0,
        "chars_returned": 0,
        "estimated_events": 0,  # cuántos no traían token real y hubo que estimar
        "fallback_events": 0,  # respondió un respaldo: la medición pudo contaminarla un swap
        # Issue #793: delegaciones de imagen que respondieron. Su ahorro no se mide (REQ-038), y
        # la banda lo dice en vez de enseñar un 0 a secas.
        "image_calls": 0,
        **dict.fromkeys(_CALLER_FIELDS.values(), 0),
    }
    # Causa de cada fallo o salto (`configuration`, `model`, `cooldown`…): una de configuración
    # tiene que verse en el panel para que alguien la arregle (REQ-019).
    causes: dict[str, int] = defaultdict(int)
    mod_calls = 0

    for r in rows:
        tool = str(r.get("tool", "?"))
        model = str(r.get("model", "?"))
        backend = str(r.get("backend") or "unknown")
        ci = int(r.get("chars_in", 0) or 0)
        co = int(r.get("chars_out", 0) or 0)
        lat = int(r.get("latency_ms", 0) or 0)
        is_path = r.get("source") == "path"
        acc = _accounting(r)
        # REQ-006: un solo predicado de fallo, el de la contabilidad (`ok` exactamente `False`).
        # Antes `bool(r.get("ok", True))` contaba un `ok: null` como error.
        failed = acc["failed"]

        t = by_tool[tool]
        t["calls"] += 1
        t["backend_calls"] += acc["backend_calls"]
        t["chars_in"] += ci
        t["chars_out"] += co
        t["latency_ms"] += lat
        t["tokens_in"] += acc["tokens_in"]
        t["tokens_out"] += acc["tokens_out"]
        t["saved"] += acc["saved"]
        t["net"] += acc["net"]
        if failed:
            t["errors"] += 1
        m = by_model[model]
        m["calls"] += 1
        m["backend_calls"] += acc["backend_calls"]
        m["chars_in"] += ci
        m["chars_out"] += co
        m["tokens_in"] += acc["tokens_in"]
        m["tokens_out"] += acc["tokens_out"]
        if acc["fallback"]:
            m["fallback_calls"] += 1

        b = by_backend[backend]
        b["calls"] += 1
        b["backend_calls"] += acc["backend_calls"]
        b["chars_in"] += ci
        b["chars_out"] += co
        b["tokens_in"] += acc["tokens_in"]
        b["tokens_out"] += acc["tokens_out"]
        b["saved"] += acc["saved"]
        b["net"] += acc["net"]
        host = r.get("backend_host")
        if isinstance(host, str) and host:
            b["hosts"].add(host)

        client = r.get("client")
        c = by_client[client if isinstance(client, str) and client else "unknown"]
        c["calls"] += 1
        caller_field = _CALLER_FIELDS[attribution.caller_column(r)]
        c[caller_field] += 1
        total[caller_field] += 1
        if caller_field == "mod_calls":
            mod_calls += 1
        c["backend_calls"] += acc["backend_calls"]
        c["saved"] += acc["saved"]
        c["net"] += acc["net"]
        c["tokens_in"] += acc["tokens_in"]
        c["tokens_out"] += acc["tokens_out"]

        total["calls"] += 1
        total["backend_calls"] += acc["backend_calls"]
        total["chars_in"] += ci
        total["chars_out"] += co
        total["tokens_in"] += acc["tokens_in"]
        total["tokens_out"] += acc["tokens_out"]
        total["saved"] += acc["saved"]
        for field in (
            "returned",
            "net",
            "chars_saved_text",
            "bytes_saved_image",
            "chars_saved_output",
            "chars_returned",
        ):
            total[field] += acc[field]
        if acc["estimated"]:
            total["estimated_events"] += 1
        if acc["fallback"]:
            total["fallback_events"] += 1
        if acc["cause"]:
            causes[acc["cause"]] += 1
        if failed:
            total["errors"] += 1
        if acc["connection_failed"]:
            total["connection_failures"] += 1
        if not failed and cost.is_image(r):
            total["image_calls"] += 1
        if is_path:
            total["chars_in_path"] += ci

    tools = [
        {
            "tool": name,
            "calls": t["calls"],
            "backend_calls": t["backend_calls"],
            "chars_in": t["chars_in"],
            "chars_out": t["chars_out"],
            "errors": t["errors"],
            "tokens_saved": t["saved"],
            "tokens_net": t["net"],
            "tokens_in": t["tokens_in"],
            "tokens_out": t["tokens_out"],
            "avg_latency_ms": round(t["latency_ms"] / t["calls"]) if t["calls"] else 0,
        }
        for name, t in sorted(by_tool.items(), key=lambda kv: -kv[1]["saved"])
    ]
    models = [
        {"model": n, **v} for n, v in sorted(by_model.items(), key=lambda kv: -kv[1]["calls"])
    ]
    backends = [
        {
            "backend": name,
            "calls": v["calls"],
            "backend_calls": v["backend_calls"],
            "chars_in": v["chars_in"],
            "chars_out": v["chars_out"],
            "tokens_saved": v["saved"],
            "tokens_net": v["net"],
            "tokens_in": v["tokens_in"],
            "tokens_generated": v["tokens_out"],
            "hosts": sorted(v["hosts"]),
        }
        for name, v in sorted(by_backend.items(), key=lambda kv: -kv[1]["calls"])
    ]
    clients = [
        {
            "client": name,
            "calls": v["calls"],
            **{field: v[field] for field in _CALLER_FIELDS.values()},
            "backend_calls": v["backend_calls"],
            "tokens_saved": v["saved"],
            "tokens_net": v["net"],
            "tokens_in": v["tokens_in"],
            "tokens_generated": v["tokens_out"],
        }
        for name, v in sorted(by_client.items(), key=lambda kv: -kv[1]["calls"])
    ]

    return {
        "total": total,
        # Ahorro BRUTO: contenido leído server-side que no entró al contexto de Claude, contado UNA
        # vez por delegación aunque se troceara, más la salida escrita a fichero. Sin fallos.
        "tokens_context_saved": total["saved"],
        # Lo que las tools devolvieron al contexto, y el NETO (bruto − devuelto) que enseña el KPI.
        "tokens_returned": total["returned"],
        "tokens_context_net": total["net"],
        # Desglose en caracteres (contrato con `coste-api-y-cuota`; la imagen, en bytes).
        "chars_saved_text": total["chars_saved_text"],
        "bytes_saved_image": total["bytes_saved_image"],
        "chars_saved_output": total["chars_saved_output"],
        "chars_returned": total["chars_returned"],
        "tokens_generated_local": total["tokens_out"],
        # Coste: lo que gastó de verdad el backend, con el prompt de sistema repetido por trozo.
        "tokens_local_input": total["tokens_in"],
        "backend_calls": total["backend_calls"],
        "estimated_events": total["estimated_events"],
        "fallback_events": total["fallback_events"],
        "causes": dict(causes),
        "by_tool": tools,
        "by_model": models,
        "by_backend": backends,
        "by_client": clients,
        # Delegaciones que pidió el mod del plugin (`toolu_plugin_…`), ya dentro de `total.calls`.
        "mod_calls": mod_calls,
    }


# --- Aggregates for the charts of the panel (panel-redesign-astro, REQ-011, REQ-017) ----------------

#: Widest offset from UTC of any time zone, in minutes (UTC+14); the western end mirrors it.
_MAX_TZ_OFFSET_MIN = 840


def _tz_offset(value: str | None) -> int:
    """`?tz_offset_min=`: minutes east of UTC. Absent or invalid means 0 (UTC)."""
    try:
        offset = int(value or "")
    except (TypeError, ValueError):
        # `TypeError`: a direct call of the route function, whose default is the `Query` marker.
        return 0
    return offset if -_MAX_TZ_OFFSET_MIN <= offset <= _MAX_TZ_OFFSET_MIN else 0


def _series(rows: list[dict], data: dict, tz_offset_min: int) -> dict:
    """The chart series over every row of the range (not the `MAX_EVENTS` of `/api/events`).

    `data` is `_aggregate(rows)`: tools and models come from it and the net of each day from
    `_accounting`, so the sums of the series are the totals shown beside them.
    """
    local = timezone(timedelta(minutes=tz_offset_min))
    by_day: dict[str, dict[str, int]] = {}
    sources: dict[str, int] = defaultdict(int)
    latency = 0
    for r in rows:
        when = _parse_ts(r.get("ts"))
        if when is not None:
            day = when.astimezone(local).date().isoformat()
            bucket = by_day.setdefault(day, {"net": 0, "calls": 0})
            bucket["net"] += _accounting(r)["net"]
            bucket["calls"] += 1
        sources[str(r.get("source") or "unknown")] += 1
        latency += int(r.get("latency_ms", 0) or 0)
    return {
        "by_day": [{"day": day, **by_day[day]} for day in sorted(by_day)],
        "by_tool": [
            {"tool": t["tool"], "net": t["tokens_net"], "calls": t["calls"]}
            for t in data["by_tool"]
        ],
        "by_model": [{"model": m["model"], "calls": m["calls"]} for m in data["by_model"]],
        "by_source": [
            {"source": name, "calls": calls}
            for name, calls in sorted(sources.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "latency_avg_ms": round(latency / len(rows)) if rows else None,
    }


def _include_tests(value: str | None) -> bool:
    """`include_tests=1` (o `true`) enciende el interruptor «Pruebas»; cualquier otra cosa, no."""
    return str(value or "").strip().lower() in {"1", "true"}


def _split_tests(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(uso, pruebas) con la ÚNICA regla de «es una prueba» (`attribution.test_reason`).

    Es el único sitio del panel que separa las pruebas (test-windows-out-of-metrics, REQ-011):
    `/api/events` y `/api/stats` la llaman igual, así que cuentan el mismo conjunto.
    """
    kept: list[dict] = []
    tests: list[dict] = []
    for r in rows:
        (tests if attribution.test_reason(r) else kept).append(r)
    return kept, tests


# --- The project filter (dashboard-project-filter) -----------------------------------------------
#
# Every usage row and hook event may carry its project as a salted 16-hex hash (`caller_project`
# in the usage log, `project` in the hook telemetry). The panel filters by it with `?project=`:
# a hash keeps that project's rows, `none` keeps the rows without one (older rows, Codex, the
# chat), and anything else filters nothing. The readable names come from the local map
# `LOG_DIR/project-names.json` (`hook_common.read_project_names`), never from the log.

#: `?project=` value of the rows without a project.
NO_PROJECT = "none"


def _project_filter(value: str | None) -> str | None:
    """The hash or `none` of `?project=`, or `None` (no filter) for any other value."""
    text = str(value or "").strip().lower()
    if text == NO_PROJECT or hook_common.is_project_hash(text):
        return text
    return None


def _row_project(row: dict, field: str = "caller_project") -> str:
    """The project of a usage row (or of a hook event, with `field="project"`): its hash, or
    `none` when it has no valid one."""
    value = row.get(field)
    return value if hook_common.is_project_hash(value) else NO_PROJECT


def _of_project(rows: list[dict], project: str | None, field: str = "caller_project") -> list[dict]:
    """The rows of `project` (`None` keeps them all)."""
    if project is None:
        return rows
    return [r for r in rows if _row_project(r, field) == project]


def _display_labels(projects, entries: dict[str, dict]) -> dict[str, str]:
    """The label each project of `projects` shows: its `label`, and where two share one (in any
    case), the parent folder too (`work/webshop`); if that still collides, the whole path (or the
    folder name when the path is unknown)."""
    shown = {p: entries[p]["label"] for p in projects if p in entries}

    def collisions() -> list[list[str]]:
        groups: dict[str, list[str]] = {}
        for project, label in shown.items():
            groups.setdefault(label.lower(), []).append(project)
        return [g for g in groups.values() if len(g) > 1]

    for group in collisions():
        for project in group:
            entry = entries[project]
            if entry["path"]:
                shown[project] = "/".join(hook_common.path_segments(entry["path"])[-2:])
            else:
                shown[project] = entry["name"]
    for group in collisions():
        for project in group:
            shown[project] = entries[project]["path"] or entries[project]["name"]
    return shown


def _by_project(rows: list[dict], entries: dict[str, dict]) -> list[dict]:
    """Delegations and saving per project, most delegations first (the net saving breaks ties).

    `project` is the hash or `none`; `name` is the label to show (`_display_labels`), or `null`
    when the map has none (the panel then says "unnamed project"; for `none`, "no project");
    `path` is the project's real path when the map knows it, else `null`.
    """
    groups: dict[str, dict] = {}
    for r in rows:
        project = _row_project(r)
        acc = _accounting(r)
        g = groups.setdefault(project, {"calls": 0, "saved": 0, "net": 0})
        g["calls"] += 1
        g["saved"] += acc["saved"]
        g["net"] += acc["net"]
    labels = _display_labels(groups, entries)
    return [
        {
            "project": project,
            "name": labels.get(project),
            "path": (entries.get(project) or {}).get("path"),
            "calls": g["calls"],
            "tokens_saved": g["saved"],
            "tokens_net": g["net"],
        }
        for project, g in sorted(
            groups.items(), key=lambda kv: (-kv[1]["calls"], -kv[1]["net"], kv[0])
        )
    ]


#: Per `LOG_DIR`, the hashes the backfill of names already looked for in this process: a hash
#: whose directory is gone is not searched for again on every refresh.
_NAMES_BACKFILL_TRIED: dict[str, set[str]] = {}


def _project_names(rows: list[dict]) -> dict[str, dict]:
    """The local names, after naming once the hashes of `rows` the map lacks (the rows written
    before the map existed): `hook_common.backfill_project_names`, bounded and best effort."""
    names = hook_common.read_project_entries(config.LOG_DIR)
    tried = _NAMES_BACKFILL_TRIED.setdefault(str(config.LOG_DIR), set())
    missing = {_row_project(r) for r in rows} - set(names) - tried - {NO_PROJECT}
    if missing:
        outcome: dict = {}
        added = hook_common.backfill_project_names(
            missing, directory=config.LOG_DIR, outcome=outcome
        )
        # Only a pass that looked everywhere and wrote what it found settles these hashes; after
        # a busy lock or a spent budget the next read tries them again.
        if outcome.get("complete"):
            tried.update(missing)
        if added:
            names = hook_common.read_project_entries(config.LOG_DIR)
    return names


def _usage_rows(
    rows: list[dict], include: bool, project: str | None = None
) -> tuple[list[dict], dict]:
    """Las filas que cuentan como uso y los contadores que lo explican (REQ-011, REQ-012).

    Tests go first and the project after them: `excluded_tests` and `tests_in_range` count the
    whole range, whatever project is chosen, as they did before the filter existed.
    """
    kept, tests = _split_tests(rows)
    after_tests = rows if include else kept
    return _of_project(after_tests, project), {
        "excluded_tests": 0 if include else len(tests),
        "tests_in_range": len(tests),
    }


@app.get("/api/events")
def events(
    from_: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    include_tests: str | None = Query(None),
    project: str | None = Query(None),
):
    # Sin `lang`: las filas son datos del log y se sirven tal cual (REQ-033).
    range_from, range_to = _resolve_range(from_, to)
    rows, files_read = _load(range_from, range_to)
    chosen = _project_filter(project)
    rows, counts = _usage_rows(rows, _include_tests(include_tests), chosen)
    rows.reverse()  # más recientes primero
    return JSONResponse(
        {
            "meta": {
                "chars_per_token": CHARS_PER_TOKEN,
                "log_dir": str(config.LOG_DIR),
                "count": len(rows),
                "project": chosen,
                **counts,
                "files_read": files_read,
                "range_from": range_from.isoformat(),
                "range_to": range_to.isoformat(),
            },
            "events": rows[:MAX_EVENTS],
        }
    )


@app.get("/api/stats")
def stats(
    from_: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    include_tests: str | None = Query(None),
    lang: str | None = Query(None),
    session: str | None = Query(None),
    project: str | None = Query(None),
    tz_offset_min: str | None = Query(None),
):
    language = _lang(lang)
    range_from, range_to = _resolve_range(from_, to)
    rows, _files_read = _load(range_from, range_to)
    if session:
        # The mod's status line (REQ-017 of claude-plugin-and-mods): only that session's lines,
        # for the usage and for the cost alike. Lines without a key (older, other clients) drop.
        rows = [r for r in rows if _session_matches(r, session)]
    include = _include_tests(include_tests)
    chosen = _project_filter(project)
    usage, counts = _usage_rows(list(rows), include, chosen)
    data = _aggregate(usage)
    data.update(counts)
    data["series"] = _series(usage, data, _tz_offset(tz_offset_min))
    # The breakdown per project ignores the project filter (it is what the selector offers) and
    # follows the tests switch, like every other figure.
    data["project"] = chosen
    # The mod's status line (`session=`) gets no breakdown: it neither reads nor backfills the
    # map of names, so nothing is spent on it when nobody opens the panel.
    if session:
        data["by_project"] = []
    else:
        every_project = _usage_rows(list(rows), include)[0]
        data["by_project"] = _by_project(every_project, _project_names(every_project))
    data["open_test_windows"] = [
        {"id": w.id, "start": test_windows.format_instant(w.start)}
        for w in test_windows.load(config.LOG_DIR).open_windows()
    ]
    # Coste equivalente, imágenes y cuota (coste-api-y-cuota). Solo se lee lo que dejó el comando
    # `recompute-cost` en el directorio de logs: el panel nunca abre `~/.claude` (REQ-073).
    # El coste ve SIEMPRE todas las filas del rango y aparta las pruebas él mismo con `exclusion_reason`:
    # no depende del interruptor (REQ-014). Las imágenes son uso: siguen al interruptor.
    # The cost follows the project filter (dashboard-project-filter): a cost of every project
    # beside the KPIs of one would contradict them.
    now = _now()
    aggregates = recompute.read_aggregates(config.LOG_DIR)
    cost_rows = _of_project(rows, chosen)
    data["cost"] = valuation.cost_block(cost_rows, aggregates, now=now, language=language)
    data["images"] = valuation.images_block(usage)
    # REQ-032: with a paid API the cost of the backend (real `usage.cost`, table price when missing)
    # goes beside the value in Claude. With llama-swap there is nothing to pay: no block.
    data["backend_kind"] = server.backend_kind()
    data["backend_spend"] = (
        valuation.backend_spend_block(cost_rows) if data["backend_kind"] == "paid" else None
    )
    # El contenido es `density.json` tal cual (sin las claves `_`): sus claves cambian con su lector.
    data["density_table"] = {
        k: v for k, v in pricing.load_density().items() if not k.startswith("_")
    }
    data["quota"] = _quota_block(aggregates, now, language)
    return JSONResponse(data)


def _session_matches(row: dict, session_id: str) -> bool:
    """Whether the line was asked for by that session: its key, never the id, is in the line."""
    key = hook_common.session_key(session_id)
    return key is not None and row.get("caller_session_key") == key


def _now() -> datetime:
    """El reloj de `/api/stats`, aparte para que un test pueda fijarlo."""
    return datetime.now(UTC)


def _quota_block(aggregates: dict | None, now: datetime, language: str | None = None) -> dict:
    """Estado de cada tipo de ventana con la vigencia aplicada AL LEER (REQ-054, `quota.status`).

    Un tipo `calibrado` lleva el % sobre SU ventana móvil, que termina ahora y no depende del
    rango que elija el panel (REQ-060): A = cota baja de lo delegado en las últimas 5 h (o 7 días)
    ÷ mediana(C) × 100, y B = la estimación de esos mismos eventos ÷ mediana(C) × 100.
    """
    status = quota.status(aggregates, now, language)
    for kind, e in status.items():
        if e.get("status") != "calibrated":
            continue
        rows, _ = _load(now - quota.DURATION[kind], now)
        block = valuation.cost_block(rows, aggregates, now=now, language=language)
        capacity = e.get("median_C")
        figure = block["figure"]
        if figure and capacity:
            e["a_pct"] = round(figure["low_bound"] / capacity * 100, 1)
            e["b_pct"] = round(figure["estimate"] / capacity * 100, 1)
        else:
            e["a_pct"] = e["b_pct"] = None
            e["pct_reason"] = block["reason"]
    return {**status, "has_aggregates": aggregates is not None, "command": valuation.COMMAND}


def _aggregate_hooks(rows: list[dict]) -> dict:
    """Agrega la telemetría de los hooks. Función pura: todo el criterio se prueba con esto.

    **Qué mide y qué NO mide**, porque confundirlo sería el peor resultado posible aquí: cuenta
    las veces que un hook consultivo **sugirió** delegar, no las veces que se delegó. El hook
    sugiere y el usuario decide; desde este lado no hay forma de saber si la sugerencia se siguió.
    Cruzarlo con el log de uso sería inventar una correlación —dos registros que no comparten
    identificador— y presentarla como un dato.
    """
    total = len(rows)
    suggested_total = 0
    by_event: dict[str, dict[str, int]] = {}
    by_category: dict[str, dict[str, int]] = {}
    by_day: dict[str, dict[str, int]] = {}
    # Puntería del hook de lectura: de todo lo que vio, en qué avisó y por qué descartó el resto.
    # Esto NO es conversión —nada enlaza una sugerencia con la delegación que vino después— sino
    # selectividad, que vive entera dentro de este mismo fichero y no hay que cruzarla con nada.
    #
    # Sólo entran los eventos de lectura: `reason` y `ext` los escribe ese hook y nadie más, así
    # que meter los de `lint` o `summarize` daría un denominador que no es y la tarjeta diría
    # que el hook descarta sin motivo la mitad de las veces.
    by_reason: dict[str, int] = {}
    by_ext: dict[str, int] = {}

    for raw in rows:
        # Filas viejas (`motivo`, `bloqueo`… en español) y nuevas dan lo mismo (REQ-006).
        row = legacy_names.normalize("hook_telemetry", raw)
        # `suggested` puede faltar en eventos viejos; su ausencia se cuenta como «no sugirió», que
        # es lo que significaba antes de que el campo existiera.
        suggested = bool(row.get("suggested"))
        suggested_total += suggested

        for key, target in (
            (row.get("event") or "?", by_event),
            (row.get("category") or "no_category", by_category),
        ):
            bucket = target.setdefault(str(key), {"total": 0, "suggested": 0})
            bucket["total"] += 1
            bucket["suggested"] += suggested

        if row.get("category") == "read":
            # Un evento sin `reason` es o bien un aviso, o bien uno de antes del PR #146, que no
            # lo escribía. Se separan porque decir «descartado sin motivo» de una telemetría
            # vieja sería inventarle una razón que nunca tuvo.
            if suggested:
                key = "suggested"
            else:
                key = str(row.get("reason") or "unrecorded")
            by_reason[key] = by_reason.get(key, 0) + 1

            ext = row.get("ext")
            by_ext[str(ext) if ext else "no_extension"] = (
                by_ext.get(str(ext) if ext else "no_extension", 0) + 1
            )

        ts = _parse_ts(row.get("ts"))
        if ts is not None:
            bucket = by_day.setdefault(ts.date().isoformat(), {"total": 0, "suggested": 0})
            bucket["total"] += 1
            bucket["suggested"] += suggested

    def _as_list(data: dict[str, dict[str, int]], key: str) -> list[dict]:
        return [
            {key: name, **values}
            for name, values in sorted(data.items(), key=lambda kv: (-kv[1]["total"], kv[0]))
        ]

    return {
        "total": total,
        "suggested": suggested_total,
        # Ratio y no porcentaje: el formato es cosa de quien pinta, no del dato.
        "rate": (suggested_total / total) if total else 0.0,
        "by_event": _as_list(by_event, "event"),
        "by_category": _as_list(by_category, "category"),
        "by_day": sorted(
            ({"day": day, **values} for day, values in by_day.items()),
            key=lambda d: d["day"],
        ),
        # Sólo de los eventos de lectura; su total NO es el `total` de arriba.
        "read_total": sum(by_reason.values()),
        "by_reason": [
            {"reason": name, "total": n}
            for name, n in sorted(by_reason.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "by_ext": [
            {"ext": name, "total": n}
            for name, n in sorted(by_ext.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }


@app.get("/api/hooks")
def hooks(
    from_: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    include_tests: str | None = Query(None),
    lang: str | None = Query(None),
    project: str | None = Query(None),
):
    """Lo que los hooks consultivos han sugerido, en el mismo rango que el resto del panel.

    `enabled` distingue las dos formas de no tener datos: el usuario no activó la telemetría, o la
    activó y todavía no hay eventos. Sin esa distinción, un panel vacío se lee como «los hooks no
    sugieren nada», que es una conclusión falsa sacada de un fichero que no existe.
    """
    path = config.HOOK_TELEMETRY_LOG
    if path is None:
        return JSONResponse(
            {
                "enabled": False,
                "reason": i18n.t_lang(_lang(lang), "panel.hooks.disabled"),
                "excluded_tests": 0,
                "project": _project_filter(project),
                **_aggregate_hooks([]),
            }
        )

    range_from, range_to = _resolve_range(from_, to)
    # El fichero único viejo y solo los meses que toca el rango (REQ-068, REQ-069).
    rows = [
        row
        for file in config.hook_telemetry_files(path, range_from, range_to)
        for row in _read_file_cached(file)
        if (ts := _parse_ts(row.get("ts"))) is not None and range_from <= ts <= range_to
    ]
    # La telemetría no lleva `client`: de la regla de pruebas solo le aplican las ventanas (REQ-013).
    excluded = 0
    if not _include_tests(include_tests):
        windows = test_windows.load(config.LOG_DIR)
        if windows.windows:
            now = datetime.now(UTC)
            before = len(rows)
            rows = [f for f in rows if windows.find(f.get("ts"), now=now) is None]
            excluded = before - len(rows)
    # The project after the tests, as in `/api/stats` (dashboard-project-filter). An event without
    # `project` (older, or a hook input without a transcript) belongs to `none`.
    chosen = _project_filter(project)
    rows = _of_project(rows, chosen, field="project")
    return JSONResponse(
        {
            "enabled": True,
            "log": str(path),
            "exists": path.is_file(),
            "excluded_tests": excluded,
            "project": chosen,
            **_aggregate_hooks(rows),
        }
    )


@app.get("/api/inflight")
def inflight(session: str | None = Query(None)):
    """Delegaciones en curso de todas las sesiones + señales de actividad del dashboard.

    `last_event_ts` es el evento más reciente de TODO el histórico y `now` la hora del
    servidor: con esos dos el cliente decide EN CURSO / EN VIVO / EN REPOSO sin depender del
    rango seleccionado ni de la hora (posiblemente desajustada) del navegador.

    Con `?session=<id>` (issue #442, la banda del mod) la lista sigue siendo la de TODAS las
    sesiones, pero cada entrada lleva `mine` y la respuesta `mine_count`: solo las de esa sesión
    son suyas. Una entrada sin sesión conocida (cliente sin el hook, entrada vieja) no es de nadie.
    La clave de sesión de cada entrada nunca sale de aquí.
    """
    snapshot = server.inflight_snapshot()
    key = hook_common.session_key(session) if session else None
    for entry in snapshot:
        entry_key = entry.pop("caller_session_key", None)
        if session:
            entry["mine"] = key is not None and entry_key == key
    last = _last_event()
    extra = {"mine_count": sum(1 for e in snapshot if e["mine"])} if session else {}
    return JSONResponse(
        {
            "inflight": snapshot,
            "count": len(snapshot),
            **extra,
            "last_event_ts": (last or {}).get("ts"),
            # Resumen de la última delegación TERMINADA, para que el panel diga algo cuando no
            # hay nada corriendo. Solo los campos que se pintan: el log entero no hace falta.
            "last_event": {
                k: last.get(k)
                for k in ("ts", "tool", "model", "backend", "chars_in", "latency_ms", "ok")
            }
            if last
            else None,
            "now": datetime.now(UTC).isoformat(),
        }
    )


@app.get("/api/backend")
def backend(lang: str | None = Query(None)):
    """Estado del backend para el poll rápido (2s) del dashboard: modelos montados y su status.

    Combina dos señales, ambas refrescadas en el mismo ciclo de 2s para que el dashboard marque
    "montado"/loaded sin desfase (antes el status loaded/unloaded solo llegaba vía /api/status,
    que refresca cada 60s):
      - `running`: proxy best-effort de GET {base}/running de llama-swap (estado de montaje).
      - `models`: `[{id, status}]` de /v1/models (#901, loaded/unloaded); [] si el backend no lo da.

    Con un fallo, `cause`/`label`/`detail` dicen por qué (REQ-012, textos de `failures.py`) y
    `models` es la última lista buena de esta URL con `models_stale: true` (REQ-021). `/running`
    solo se pide si `/models` respondió (REQ-013) o si falló con el backend atendiendo la conexión
    (`_CAUSES_WORTH_RUNNING`, issue #628), y `running_ok` dice si respondió (REQ-022).
    """
    language = _lang(lang)
    probe = server.probe_backend()
    ask_running = probe.available or probe.cause in _CAUSES_WORTH_RUNNING
    running, running_ok = _running() if ask_running else ([], False)
    return JSONResponse(
        {
            "available": probe.available,
            "base_url": config.display_url(),
            "running": running,
            "running_ok": running_ok,
            "backend_kind": server.backend_kind(),
            "models": probe.models,
            "models_stale": probe.models_stale,
            # The model of each role with the daemon's config, for `doctor`'s `service.role_models`:
            # the variables may be only in the daemon's launcher, not in the console of `doctor`.
            "role_models": {role: getattr(config, variable) for role, variable in _ROLES},
            **_cause_json(probe.cause, _probe_detail(probe, language), language),
            "origin": config.backend_origin(),
            "host": config.backend_host(),
        }
    )


#: Causes of a failed `/v1/models` probe in which the backend's port DID take the connection: it
#: gave no answer in time, an HTTP error, or a body that is not the list. `/running` is still worth
#: asking then (issue #628): llama-swap may be loading a model, and the band of the mod says so
#: instead of «down». `available` stays false: it only speaks of `/v1/models`. Left out on purpose:
#: `credential` (`/running` asks for the same key) and every cause of a backend that is not there
#: (refused, connect timeout, no route, DNS, transport), which keep costing one deadline (REQ-013).
_CAUSES_WORTH_RUNNING = frozenset(
    {
        failures.ConnectionCause.NO_RESPONSE.value,
        failures.ConnectionCause.HTTP_ERROR.value,
        failures.ConnectionCause.INVALID_RESPONSE.value,
    }
)


def _cause_json(cause: str | None, detail: str | None, language: str | None = None) -> dict:
    """Las claves de la causa para el panel. La etiqueta corta sale de `failures.py`, como el detalle:
    el JS no redacta los textos de una causa (REQ-011), y llegan en el idioma del visitante (D6)."""
    return {
        "cause": cause,
        "label": failures.label(cause, language=language) if cause else None,
        "detail": detail,
    }


#: El nombre de la excepción que `failures.detail` deja entre paréntesis (`type_suffix`).
_EXCEPTION_SUFFIX = re.compile(r" \(([A-Za-z_][A-Za-z0-9_]*)\)")


def _probe_detail(probe: server.BackendState, language: str) -> str | None:
    """El `detail` del sondeo en el idioma del visitante (D6).

    `server.probe_backend` lo redacta en el idioma del proceso y no guarda la excepción; si el
    visitante pide el otro idioma, se vuelve a redactar con los mismos datos: el código HTTP, o el
    endpoint y el nombre de la excepción, que se saca del propio texto.
    """
    if probe.cause is None or language == i18n.lang():
        return probe.detail
    exception = None
    match = _EXCEPTION_SUFFIX.search(probe.detail or "")
    if match:
        exception = type(match.group(1), (Exception,), {})()
    by_status = probe.status_http is not None
    return failures.detail(
        probe.cause,
        host=config.backend_host(),
        status=probe.status_http if by_status else None,
        endpoint=None if by_status else f"{config.display_url()}/models",
        exception=exception,
        language=language,
    )


def _running() -> tuple[list, bool]:
    """`GET {base sin /v1}/running` de llama-swap: (entradas, ¿respondió?). Con el plazo de sondeo.

    Nunca lanza, como `server.probe_backend`: desde el issue #628 también se pide tras un sondeo de
    `/v1/models` fallido, y una sorpresa aquí no puede convertir en un 500 la respuesta que dice
    por qué falló.

    Con una API de pago (no llama-swap) no hay petición: no tiene `/running`.
    """
    if not config.backend_is_llamaswap():
        return [], False
    base = config.BASE_URL.removesuffix("/v1")
    try:
        with httpx2.Client(timeout=server._probe_timeout(), trust_env=False) as c:
            r = c.get(f"{base}/running", headers=config.backend_headers())
        if not r.is_success:
            return [], False
        data = r.json()
    except Exception:  # best-effort: lo que no se espera es «no respondió», no una excepción
        return [], False
    entries = data.get("running") if isinstance(data, dict) else None
    if entries is None:
        entries = []  # «ningún modelo montado»: llama-swap manda `null` o nada
    if not isinstance(data, dict) or not isinstance(entries, list):
        return [], False
    return entries, True


@app.get("/api/backend/stats")
def backend_stats(lang: str | None = Query(None)):
    """Proxy best-effort de GET {base sin /v1}/api/metrics/stats de llama-swap (#898, timeout 1s).

    Métricas de actividad agregadas (histogramas/percentiles/tokens-por-segundo) que llama-swap
    persiste en SQLite. Requiere llama-swap >= v236; para que sobrevivan a reinicios necesita
    `store.path` en su config.yaml. Con otro backend o versión vieja responde 404/error y aquí
    degrada a {available: false} sin romper el dashboard.

    Sin datos, dice por qué (REQ-020): `cause`, `label`, `detail` y `status_http` (este último
    solo con una respuesta HTTP). El panel solo culpa a la versión de llama-swap con un 404.
    """
    language = _lang(lang)
    if not config.backend_is_llamaswap():
        # REQ-032: a paid API has no `/api/metrics/stats`, and the request would carry its key.
        return JSONResponse({"available": False, "backend_kind": "paid", "stats": None})
    base = config.BASE_URL.removesuffix("/v1")
    endpoint = f"{base}/api/metrics/stats"
    loopback = server._backend_on_loopback()
    try:
        with httpx2.Client(timeout=server._probe_timeout(), trust_env=False) as c:
            r = c.get(endpoint, headers=config.backend_headers())
        if not r.is_success:
            cause = failures.connection_cause(r.status_code, loopback=loopback)
            text = failures.detail(
                cause, host=config.backend_host(), status=r.status_code, language=language
            )
            return JSONResponse(_no_stats(cause.value, text, r.status_code, language))
        data = r.json()
    except Exception as exc:  # como el sondeo: lo que no se espera también tiene causa
        cause = failures.connection_cause(exc, loopback=loopback)
        text = failures.detail(
            cause, host=config.backend_host(), endpoint=endpoint, exception=exc, language=language
        )
        return JSONResponse(_no_stats(cause.value, text, None, language))
    return JSONResponse({"available": True, "stats": data})


def _no_stats(cause: str, detail: str, status_http: int | None, language: str) -> dict:
    return {"available": False, **_cause_json(cause, detail, language), "status_http": status_http}


#: Roles del catálogo de modelos, en el orden del panel; la etiqueta sale de `panel.role.<rol>`.
_ROLES = (
    ("mechanical", "MODEL_MECHANICAL"),
    ("long", "MODEL_LONG"),
    ("code", "MODEL_CODE"),
    ("vision", "MODEL_VISION"),
)


def _tool_summary(name: str, description: str | None, language: str) -> str:
    """El resumen de una tool para el panel, del catálogo en el idioma del visitante (REQ-027). Una
    tool sin resumen en el catálogo enseña la primera línea de su descripción (en inglés)."""
    key = f"panel.tool.{name}"
    text = i18n.t_lang(language, key)
    if text != key:
        return text
    lines = (description or "").strip().splitlines()
    return lines[0][:160] if lines else ""


def _served_names(model: str) -> list[str]:
    """Every id the backend may list for the entry a role's `model` names.

    The role says `model` (an id or an alias of llama-swap); `/models` may list the real id and
    each alias (`includeAliasesInList`), so the panel pairs a row with its role by any of them.
    Without topology (remote backend, no config) the role's own name is all there is.
    """
    names = [model]
    snapshot = topology.snapshot()
    if model and isinstance(snapshot, topology.Snapshot):
        real = snapshot.resolve(model)
        if real:
            names += [real, *(a for a, target in snapshot.alias.items() if target == real)]
    return list(dict.fromkeys(names))


@app.get("/api/status")
def status(lang: str | None = Query(None)):
    """Identidad y disponibilidad: versión del MCP, modelos reales del backend, catálogo, tools.

    Los modelos salen de GET {BASE_URL}/models (lo que el backend de verdad expone), no del
    log de eventos — así el dashboard enseña también los modelos aún sin uso registrado.
    """
    # Modelos reales del backend con su estado loaded/unloaded (#901): el mismo sondeo que
    # /api/backend, con su causa (REQ-012) y la lista guardada cuando falla (REQ-021).
    language = _lang(lang)
    probe = server.probe_backend()
    catalog = [
        {
            "role": role,
            "label": i18n.t_lang(language, f"panel.role.{role}"),
            "model": getattr(config, variable),
            "names": _served_names(getattr(config, variable)),
        }
        for role, variable in _ROLES
    ]
    # Models of each text role's fallback chain (#756): the tools do use them when the main model
    # fails, so the panel must not call them «no role». `loaded` has no fixed model: left out.
    fallback = [
        {
            "role": role,
            "label": i18n.t_lang(language, f"panel.role.{role}"),
            "model": model,
            "names": _served_names(model),
        }
        for role, _variable in _ROLES
        for model in chains.resolve(role).models
    ]
    tools: list[dict] = []
    try:
        tools = [
            {"name": t.name, "summary": _tool_summary(t.name, t.description, language)}
            for t in server.mcp._tool_manager.list_tools()
        ]
    except Exception:
        pass  # la lista de tools es informativa; nunca rompe el endpoint
    return JSONResponse(
        {
            "version": server._get_version(),
            "base_url": config.display_url(),
            "backend": {
                "available": probe.available,
                "models": probe.models,
                "models_stale": probe.models_stale,
                **_cause_json(probe.cause, _probe_detail(probe, language), language),
                # dónde corre la inferencia de ESTE proceso MCP: loopback = local, si no remoto
                "origin": config.backend_origin(),
                "host": config.backend_host(),
                "kind": server.backend_kind(),
            },
            "catalog": catalog,
            "fallback": fallback,
            "tools": tools,
            # Clientes MCP observados en ESTA ejecución del daemon (el histórico está en
            # clients.jsonl). Se reinicia con el proceso a propósito: aquí interesa con quién se
            # está hablando ahora, no con quién se habló en marzo.
            "clients": clients.snapshot(),
            "log_dir": str(config.LOG_DIR),
        }
    )


@app.get("/api/system")
def system():
    """RAM/VRAM de sistema y consumo por proceso del backend local (best-effort).

    `platform`, `origin` y `host` (REQ-025) le dicen al panel por qué puede no haber procesos:
    el cómputo corre en otra máquina, o esta plataforma no los lista todavía.
    """
    # REQ-032: the VRAM and the processes of this machine say nothing of a paid API.
    llamaswap = config.backend_is_llamaswap()
    return JSONResponse(
        {
            "ram": sysinfo.ram_stats(),
            "vram": sysinfo.vram_stats() if llamaswap else None,
            "processes": sysinfo.interesting_processes() if llamaswap else [],
            "backend_kind": server.backend_kind(),
            "platform": sys.platform,
            "origin": config.backend_origin(),
            "host": config.backend_host(),
            "panel_url": config.remote_panel_url(),
        }
    )


# --- llama-swap para el CLI de residencia (T13: REQ-034, REQ-039) ---------------------------
#
# El CLI no tiene la key de llama-swap (vive en el lanzador del daemon), así que pregunta aquí.
# Tras el token web dos veces: la puerta del puerto (`auth.protect`, en `daemon.build_app`) y una
# dependencia propia de cada ruta, porque esta app también se sirve sola (`run_in_thread`, el
# modo manual) y ahí no hay puerta. Sin token configurado, como el resto del panel: abiertas.


def _require_web_token(request: Request) -> None:
    if auth.is_admin_request(request.scope):
        return  # the port's gate already knows who it is (the port token or an extension)
    token = token_source.daemon_token()
    if not token:
        if extensions.load().gate_required:  # REQ-017 a: served without the gate
            raise HTTPException(status_code=401, detail=i18n.t("panel.token.missing"))
        return
    if auth.is_request_authorized(request.headers.get("authorization"), token):
        return
    if auth.valid_session(request.cookies.get(auth.COOKIE), token) is not None:
        return
    raise HTTPException(status_code=401, detail=i18n.t("panel.token.missing"))


_WITH_WEB_TOKEN = [Depends(_require_web_token)]


def _require_panel_origin(request: Request) -> None:
    """A browser page must come from the panel itself: `http://localhost|127.0.0.1|[::1]:<port>` or
    `https://<name>.ts.net`. The session cookie is not isolated by port (`auth._set_cookie`), so a
    page on another local port, or a DNS-rebinding page, would otherwise act with it. A request with
    no `Origin` (the CLI, a script) is not a browser page and passes: it still needs the token."""
    origin = request.headers.get("origin")
    if origin is not None and not auth.is_panel_origin(
        origin, request.headers.get("host"), config.WEB_PORT
    ):
        raise HTTPException(status_code=403)


_WITH_WEB_TOKEN_AND_ORIGIN = [Depends(_require_web_token), Depends(_require_panel_origin)]


@app.get("/api/identity")
async def daemon_identity(nonce: str = ""):
    """The identity proof of this daemon (REQ-017): HMAC-SHA256 of the caller's nonce keyed with the
    port token, never the token. `PortToken` lets it through without the token (`auth.IDENTITY_ROUTE`)
    because the answer is what only a holder of the token can compute. 404 with no token configured
    (nothing to prove), 400 with a nonce that is not 16 to 64 lower-case hex characters. Never cached."""
    token = token_source.daemon_token().strip()
    if not token:
        return JSONResponse({"error": "no_token"}, status_code=404)
    proof = auth.identity_proof(token, nonce)
    if proof is None:
        return JSONResponse({"error": "bad_nonce"}, status_code=400)
    return JSONResponse({"proof": proof}, headers={"Cache-Control": "no-store"})


@app.get("/api/llamaswap/status", dependencies=_WITH_WEB_TOKEN)
def llamaswap_status():
    """Estado de llama-swap para la comprobación previa: modelos con su estado y TTL, peticiones
    en vuelo por modelo (de cualquier cliente), delegaciones propias vivas y la config que usa
    el daemon, y si tiene turno (para `doctor`, REQ-036). Nunca devuelve `cmd`, cabeceras ni
    claves. El campo de la ruta es `residency.CONFIG_PATH_FIELD` (lo pone `Status.to_json`)."""
    status = llamaswap_api.query_status(
        llamaswap_api.local_backend(), own_delegations=len(server.inflight_snapshot())
    )
    status.config_path = config.llamaswap_config_path() or None
    status.watch_config = config.llamaswap_watch_config()
    status.autostart = config.AUTOSTART
    photo = server._topology()
    status.turn_active = not isinstance(photo, topology.NoTopology)
    if isinstance(photo, topology.NoTopology):
        status.turn_reason, status.turn_detail = photo.reason, photo.detail or ""
    else:
        status.turn_detail = server._clashes_by_groups(photo)
    return JSONResponse(status.to_json())


@app.post("/api/llamaswap/watch", dependencies=_WITH_WEB_TOKEN_AND_ORIGIN)
def llamaswap_watch_open():
    """Abre una vigía de recarga con la key del daemon. Responde con su id cuando ya se tragó la
    carga inicial de `/api/events`: lo que se escriba después, la vigía lo ve."""
    try:
        wid = llamaswap_api.watches.open(llamaswap_api.local_backend())
    except (llamaswap_api.QueryError, httpx2.HTTPError) as e:
        logger.warning("llama-swap watch not opened: %r", e)
        if isinstance(e, llamaswap_api.TooManyWatches):
            message = WATCH_LIMIT
        elif isinstance(e, llamaswap_api.QueryError):
            message = WATCH_REJECTED
        else:
            message = WATCH_UNREACHABLE
        return JSONResponse({"error": i18n.t(message)}, status_code=502)
    return JSONResponse({"id": wid})


@app.get("/api/llamaswap/watch/{wid}", dependencies=_WITH_WEB_TOKEN)
def llamaswap_watch_result(wid: str):
    """La salida de la vigía (`outcome`, `null` mientras no se sabe) y la línea que la decidió."""
    result = llamaswap_api.watches.result(wid)
    if result is None:
        return JSONResponse({"error": i18n.t("panel.watch.not_found")}, status_code=404)
    return JSONResponse(result)


# --- El clasificador del mod de lectura (F4-classify-daemon) -----------------------------------------
#
# El mod de lectura pregunta aquí en vez de arrancar `python -I -m local_delegate.hook classify` en
# cada llamada (~120 ms en Windows). La respuesta es la del CLI, byte a byte: las dos salen de
# `hook_entry.classify_text`/`config_text`. El daemon no tiene el entorno de Claude Code, así que el
# mod manda las variables que lee el clasificador (`hook_entry.CLASSIFY_ENV`) y aquí se usan esas y
# solo esas, sin mirar ni tocar `os.environ` (el proceso atiende peticiones a la vez).
#
# Tras el token web, como el resto de lo que pide el CLI, y además solo desde loopback aunque el
# panel se publique en la red: la respuesta dice si existe un fichero y cuánto pesa. Nunca registra
# el contenido de la petición (el comando, las rutas).


def _require_loopback(request: Request) -> None:
    import ipaddress

    host = request.client.host if request.client else ""
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback:
        raise HTTPException(status_code=403)


# Loopback no basta: un navegador de esta máquina también es loopback, y una web cualquiera puede
# mandar un POST «simple» (`text/plain`, `mode: "no-cors"`) sin preflight. El mod y los hooks no son
# un navegador: mandan `application/json` y nunca `Origin`. Exigir lo primero obliga a un navegador
# a pedir preflight, que este servidor no concede; rechazar lo segundo corta cualquier página,
# también la del propio panel. Las dos valen aunque no haya token (revisión de seguridad 2026-10-23).
def _require_hook_client(request: Request) -> None:
    if request.headers.get("origin") is not None:
        raise HTTPException(status_code=403)
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        raise HTTPException(status_code=415)


_HOOK_CHECKS = [
    Depends(_require_web_token),
    Depends(_require_loopback),
    Depends(_require_hook_client),
]


async def _hook_body(
    request: Request, names: tuple[str, ...] | None = None
) -> tuple[dict, dict[str, str]]:
    """(`payload`, entorno) de la petición: `{"payload": {...}, "env": {NOMBRE: valor}}`.

    Del entorno solo pasan las variables de `names` (por defecto `CLASSIFY_ENV`) con valor de texto;
    una que no viene no se toma del daemon. Un cuerpo que no es ese objeto es un 400, sin traza ni
    contenido."""
    from .. import hook_entry

    allowed_names = hook_entry.CLASSIFY_ENV if names is None else names

    try:
        body = json.loads(await request.body())
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HTTPException(status_code=400)
    env = body.get("env", {})
    payload = body.get("payload", {})
    if not isinstance(env, dict) or not isinstance(payload, dict):
        raise HTTPException(status_code=400)
    allowed = {
        name: value
        for name, value in env.items()
        if name in allowed_names and isinstance(value, str)
    }
    return payload, allowed


@app.post("/api/hook/classify", dependencies=_HOOK_CHECKS)
async def hook_classify(request: Request):
    """`hook classify` para la entrada de un `PreToolUse` en `payload`, con el entorno de `env`."""
    from starlette.concurrency import run_in_threadpool

    from .. import hook_entry

    payload, env = await _hook_body(request)
    text = await run_in_threadpool(hook_entry.classify_text, payload, env)
    return Response(text, media_type="application/json")


@app.post("/api/hook/classify-config", dependencies=_HOOK_CHECKS)
async def hook_classify_config(request: Request):
    """`hook classify --config` con el entorno de `env` (el umbral bajo viene de ahí)."""
    from .. import hook_entry

    _payload, env = await _hook_body(request)
    return Response(hook_entry.config_text(env), media_type="application/json")


# `hook record-read` del mod de lectura (F4-read-fixes). En la 0.41.0 el mod registraba sus decisiones
# solo con `$.process.run`, y tras el diálogo (`$.ui.ask`) esa vía se perdía en silencio: ninguna
# línea `summarized`, `read_whole` ni `dismissed` llegó nunca a la telemetría. Ahora el mod pide aquí
# primero y el proceso queda de respaldo. La línea es la del CLI: las dos salen de
# `hook_entry.record_read`, con el entorno que manda el mod (`RECORD_ENV`), incluido el destino.
#
# El destino viene de la petición, pero el endpoint solo escribe en la telemetría que el propio daemon
# conoce (`config.HOOK_TELEMETRY_LOG`, la del lanzador): hasta la 0.41.1 aceptaba cualquier `.jsonl`
# absoluto, y una web abierta en esta máquina podía añadir una línea a cualquier `.jsonl` del disco
# (el log de uso del mes, transcripts) y crear las carpetas que faltaran. Un destino distinto, o un
# daemon sin telemetría, es un 403 sin escribir nada: el mod registra entonces por el proceso, con su
# propio entorno. Sin destino no se escribe nada (como en el CLI). Los textos de la entrada tienen
# tope. Nunca registra el contenido de la petición.

#: Tope de los textos de la entrada de `record-read`: lo que manda el mod son nombres cortos
#: (`via`, `scope`, `decision`, el id de la sesión) y una ruta, que solo se resume en un hash.
RECORD_TEXT_MAX = 256
RECORD_PATH_MAX = 4096


def _telemetry_destination_ok(value: str) -> bool:
    text = value.strip()
    own = config.HOOK_TELEMETRY_LOG
    if not text or own is None or not Path(text).is_absolute():
        return False
    return os.path.normcase(os.path.abspath(text)) == os.path.normcase(os.path.abspath(own))


def _record_entry_ok(payload: dict) -> bool:
    for key, value in payload.items():
        limit = RECORD_PATH_MAX if key == "path" else RECORD_TEXT_MAX
        if isinstance(value, str) and len(value) > limit:
            return False
    return True


@app.post("/api/hook/record-read", dependencies=_HOOK_CHECKS)
async def hook_record_read(request: Request):
    """`hook record-read` para la línea de `payload`, con el entorno de `env`. 204 si se atendió;
    500 if the line could not be written (`hook_common.record_or_raise`), so the mod tries again."""
    from starlette.concurrency import run_in_threadpool

    from .. import hook_entry

    payload, env = await _hook_body(request, hook_entry.RECORD_ENV)
    if not _record_entry_ok(payload):
        raise HTTPException(status_code=400)
    destination = env.get("LD_HOOK_TELEMETRY_LOG")
    if destination is not None and not _telemetry_destination_ok(destination):
        raise HTTPException(status_code=403)
    try:
        await run_in_threadpool(hook_entry.record_read, payload, env)
    except Exception as exc:
        # Como el CLI: solo el tipo, en `hook-failures.jsonl`; el mod prueba entonces el proceso.
        hook_entry._log_failure("record-read", exc, payload)
        raise HTTPException(status_code=500) from None
    return Response(status_code=204)


@app.post("/api/hook/record-failure", dependencies=_HOOK_CHECKS)
async def hook_record_failure(request: Request):
    """The `ModRecordLost` line of `hook-failures.jsonl` for a decision the mod could not record
    (REQ-065): the mod does not rewrite that file, it asks here. 204 when written (or the file is
    at its cap); 500 when it could not be, so the mod tries the process. Only the decision's name
    is taken from `payload`; no environment is read from the request."""
    from starlette.concurrency import run_in_threadpool

    from .. import hook_entry

    payload, _env = await _hook_body(request, ())
    if not _record_entry_ok(payload):
        raise HTTPException(status_code=400)
    try:
        await run_in_threadpool(hook_entry.record_failure, payload)
    except Exception:
        raise HTTPException(status_code=500) from None
    return Response(status_code=204)


# Icono de marca: un corchete de terminal abrazando el chevrón de delegación — «lo que entra
# aquí, se queda aquí». El corchete de cierre va a menos opacidad para que el chevrón sea lo
# primero que se lee; a 16px la silueta son dos formas con aire entre ellas, que es lo que
# aguanta el tamaño mínimo.
#
# NO se escribe aquí: vive en `resources/brand/favicon.svg`, y la landing (`frontend/apps/site/public/`)
# sirve **el mismo fichero**. Tenerlo dos veces es exactamente la clase de verdad duplicada que
# este repo ya ha pagado varias veces; hay un test que compara las dos copias byte a byte.
def _load_favicon() -> str:
    try:
        return (
            Path(str(_resource_files("local_delegate"))) / "resources" / "brand" / "favicon.svg"
        ).read_text(encoding="utf-8")
    except OSError:
        # Un icono ausente no puede tumbar el dashboard: se sirve un SVG vacío y ya.
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"></svg>'


FAVICON = _load_favicon()


@app.get("/favicon.svg")
def favicon():
    return Response(FAVICON, media_type="image/svg+xml")


# Chart.js se sirve DESDE EL PAQUETE, no desde un CDN: el dashboard de una herramienta
# local-first tiene que funcionar en una máquina sin salida a internet (y sin anunciar a un
# tercero cada vez que abres tu panel de uso). Copia exacta de la distribución npm (MIT,
# licencia junto al archivo). Se cachea en memoria tras la 1ª lectura.
#
# La versión NO se anota aquí a propósito: la declara `resources/vendor/vendor.json`, que es su
# fuente de verdad y lo que comprueba `scripts/check_vendor.py`. Dos sitios con el número se
# contradicen tarde o temprano, y el que se queda viejo es siempre el comentario.
_CHART_JS: str | None = None


def _etag_matches(header: str | None, etag: str) -> bool:
    """`If-None-Match` against `etag`, with the weak comparison RFC 9110 asks for it."""
    tags = [tag.strip().removeprefix("W/") for tag in (header or "").split(",")]
    return etag in tags or "*" in tags


@app.get("/vendor/chart.umd.min.js")
def vendor_chart_js(request: Request):
    global _CHART_JS
    if _CHART_JS is None:
        try:
            _CHART_JS = (
                Path(str(_resource_files("local_delegate")))
                / "resources"
                / "vendor"
                / "chart.umd.min.js"
            ).read_text(encoding="utf-8")
        except OSError:
            _CHART_JS = ""  # sin gráficos, pero el resto del panel sigue funcionando
    # The name carries no fingerprint: the browser revalidates each time, so an upgraded package
    # never keeps the old library (panel-redesign-astro, REQ-020).
    etag = '"' + hashlib.sha256(_CHART_JS.encode("utf-8")).hexdigest() + '"'
    headers = {"Cache-Control": "no-cache", "ETag": etag}
    if _etag_matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    return Response(_CHART_JS, media_type="application/javascript", headers=headers)


def panel_catalogs() -> dict[str, dict[str, str]]:
    """Las claves `panel.*` del catálogo en los dos idiomas, para inyectarlas en el panel: el
    selector cambia de idioma sin volver a pedir la página (REQ-020)."""
    return {
        language: {k: v for k, v in i18n.catalog(language).items() if k.startswith("panel.")}
        for language in i18n.LANGUAGES
    }


def _script_json(value: object) -> str:
    """JSON para un `<script>`: un `</` dentro de un texto (`</b>`) cerraría el script."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


# --- The built panel (panel-redesign-astro) ------------------------------------------------------
#
# `resources/panel/` holds the output of the Astro build (`scripts/build_panel.py`): `index.html`,
# served at `/`, and every other file under `panel/`, served at `/panel/<name>`.

PANEL_DIR = Path(str(_resource_files("local_delegate"))) / "resources" / "panel"

#: Replaced in the built `index.html` by the JSON the page starts with.
PANEL_BOOT_MARKER = "__LD_BOOT__"


def render_index() -> str | None:
    """The page of `/` with its boot data, or `None` when there is no usable build: no
    `index.html` (a clone that was never built, a broken package) or a wrong data marker."""
    try:
        page = (PANEL_DIR / "index.html").read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeError):
        return None
    if page.count(PANEL_BOOT_MARKER) != 1:
        return None
    # The browser normalizes newlines before it hashes an inline script (CSP).
    page = page.replace("\r\n", "\n").replace("\r", "\n")
    boot = {"i18n": panel_catalogs(), "legacy_values": legacy_names.PANEL_VALUE_ALIASES}
    return page.replace(PANEL_BOOT_MARKER, _script_json(boot))


# Content-Security-Policy of the panel (security review 2026-10-23): a log text that slipped into the
# HTML unescaped cannot run. Only the panel's own scripts run (the inline ones by their hash,
# computed over the filled page), and nothing is loaded from another origin.
#: `type` values of an inline script that the browser runs, so the policy has to allow them.
_EXECUTABLE_SCRIPT_TYPES = frozenset(
    {"", "module", "text/javascript", "application/javascript", "importmap"}
)


def inline_scripts(page: str, *, executable_only: bool = False) -> list[str]:
    """El texto de cada `<script>` sin `src` de `page`, tal cual lo hashea el navegador.

    `executable_only` leaves out the data blocks (`type="application/json"`)."""
    from html.parser import HTMLParser

    class _Scripts(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=False)
            self.bodies: list[str] = []
            self._open: list[str] | None = None

        def handle_starttag(self, tag, attrs):
            if tag == "script" and not any(name == "src" for name, _ in attrs):
                kind = (dict(attrs).get("type") or "").strip().lower()
                if not executable_only or kind in _EXECUTABLE_SCRIPT_TYPES:
                    self._open = []

        def handle_data(self, data):
            if self._open is not None:
                self._open.append(data)

        def handle_endtag(self, tag):
            if tag == "script" and self._open is not None:
                self.bodies.append("".join(self._open))
                self._open = None

    parser = _Scripts()
    parser.feed(page)
    parser.close()
    return parser.bodies


def _script_hashes(bodies: list[str]) -> list[str]:
    return [
        "'sha256-" + base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode() + "'"
        for body in bodies
    ]


def content_security_policy(page: str) -> str:
    """The policy of the panel: everything from this origin, plus its own inline scripts."""
    hashes = _script_hashes(inline_scripts(page, executable_only=True))
    rules = [
        ["default-src", "'self'"],
        ["script-src", "'self'", *hashes],
        ["style-src", "'self'"],
        ["img-src", "'self'"],
        ["font-src", "'self'"],
        ["connect-src", "'self'"],
        ["object-src", "'none'"],
        ["base-uri", "'none'"],
        ["form-action", "'none'"],
        # `default-src` does not cover framing: without this another site could embed the panel.
        ["frame-ancestors", "'none'"],
    ]
    return "; ".join(" ".join(parts) for parts in rules)


@app.get("/", response_class=HTMLResponse)
def index(lang: str | None = Query(None)):
    page = render_index()
    if page is None:
        # Plain text: nothing to run or to load, and `/api/*` keeps answering.
        language = _lang(lang)
        message = "\n\n".join(
            (
                i18n.t_lang(language, "common.panel_not_built.title"),
                i18n.t_lang(language, "common.panel_not_built.fix"),
            )
        )
        return PlainTextResponse(
            message + "\n",
            status_code=503,
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )
    return HTMLResponse(
        page,
        headers={
            "Content-Security-Policy": content_security_policy(page),
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-cache",
        },
    )


#: `name.<fingerprint of the content>.ext`, as the build names its files: eight characters, not
#: all lowercase letters, so that a plain word in the middle of a name does not pass for one.
_FINGERPRINT_RE = re.compile(r".+\.(?![a-z]{8}\.)[A-Za-z0-9_-]{8}\.[a-z0-9]+")
#: A file with a fingerprint never changes under its name; any other one is asked for again.
#: Joined because the guard of uncatalogued texts reads the whole header value as prose.
_IMMUTABLE_CACHE = ", ".join(("private", "max-age=31536000", "immutable"))  # noqa: FLY002
#: The files the built panel may hold, by suffix. Anything else is not served.
_PANEL_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".json": "application/json",
    ".png": "image/png",
    ".webp": "image/webp",
    # The licence of the bundled font, which the page links.
    ".txt": "text/plain",
}
#: One segment of a `/panel/` path: no leading dot (so no `..`), no `\`, no `:`, no spaces.
_PANEL_SEGMENT_RE = re.compile(r"[A-Za-z0-9_@-][A-Za-z0-9._@-]*")
#: Names Windows opens as a device, whatever the folder and the extension.
_WINDOWS_DEVICES = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"{port}{n}" for port in ("com", "lpt") for n in range(10)}
)


def _panel_file(path: str) -> Path | None:
    """The file of `resources/panel/panel/` that `path` names, or `None`."""
    segments = path.split("/")
    for segment in segments:
        if not _PANEL_SEGMENT_RE.fullmatch(segment) or segment.endswith("."):
            return None
        if segment.split(".", 1)[0].lower() in _WINDOWS_DEVICES:
            return None
    try:
        root = (PANEL_DIR / "panel").resolve()
        found = root.joinpath(*segments).resolve()
        # `resolve` follows links, so one that leaves the folder is caught here.
        return found if found.is_relative_to(root) and found.is_file() else None
    except (OSError, ValueError):
        return None


@app.get("/panel/{path:path}")
def panel_file(path: str):
    """A file of the built panel. A route of the core and not a `Mount` at `/`, which would cover
    the routes of the extensions. The same guards as the page apply: they wrap the whole app."""
    found = _panel_file(path)
    media_type = _PANEL_TYPES.get(found.suffix.lower()) if found else None
    if found is None or media_type is None:
        raise HTTPException(status_code=404)
    try:
        content = found.read_bytes()
    except OSError:
        raise HTTPException(status_code=404) from None
    return Response(
        content,
        media_type=media_type,
        headers={
            "Cache-Control": _IMMUTABLE_CACHE
            if _FINGERPRINT_RE.fullmatch(found.name)
            else "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


def run_in_thread(host: str | None = None, port: int | None = None):
    """Arranca uvicorn en un hilo daemon (muere con el proceso del MCP).

    Devuelve el Thread, o None si el puerto ya está ocupado (otra instancia ya sirve la web).
    No instala signal handlers (solo válidos en el hilo principal) y nunca propaga excepciones.
    """
    import threading

    host = config.bare_host(host or config.WEB_HOST)
    port = port or config.WEB_PORT
    try:
        # The same refusal as the daemon, and before the port is looked at.
        token = token_source.daemon_token()
        if auth.refuses_to_listen(host, token):
            logger.warning(i18n.t("cli.daemon.refuse_open_host", host=host))
            return None
        if config.port_answers(host, port):
            return None  # ya hay algo escuchando: no montamos una segunda web
        # A store that does not answer takes its time, and the client waits for this process to
        # start: with no token yet, everything goes in the thread.
        work = _web_server(host, port, token).run if token else lambda: _serve_making(host, port)
        t = threading.Thread(target=work, daemon=True, name="metrics-web")
        t.start()
        return t
    except Exception:
        return None


def _serve_making(host: str, port: int) -> None:
    """On loopback, as the daemon: the port always demands a token, made here if missing."""
    try:
        outcome = token_source.ensure_port_token()
        token = token_source.daemon_token()
        if outcome not in token_source.READY or not token:
            if outcome in token_source.READY:
                outcome = token_source.STORE_UNREADABLE
            reason = i18n.t(f"cli.daemon.no_token.{outcome}")
            logger.warning(i18n.t("cli.daemon.no_token", reason=reason))
            return
        _web_server(host, port, token).run()
    except Exception:
        logger.exception("the panel could not start")


def _web_server(host: str, port: int, token: str) -> uvicorn.Server:
    # La misma guarda del `Host` que el daemon (`web/host_guard.py`): la web del modo stdio
    # sirve el mismo panel en el mismo puerto y el DNS rebinding la alcanza igual.
    from . import host_guard

    # Y el mismo token del puerto, envuelto igual que en `daemon.build_app`: el token por dentro
    # y el `Host` por fuera. Sin esto, una sesión stdio que ganaba el puerto servía todo el panel
    # y `/api/*` sin credencial aunque `LOCAL_DELEGATE_WEB_TOKEN` estuviera puesta. Sus clientes
    # (el mod, el CLI, `doctor`, el navegador) ya mandan ese token: no saben qué proceso tiene
    # el puerto.
    guarded = host_guard.protect(auth.protect(app, token, config.WEB_SESSION_SECONDS), host)
    cfg = uvicorn.Config(guarded, host=host, port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(cfg)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    return server


if __name__ == "__main__":
    _port = int(os.environ.get("PORT") or os.environ.get("METRICS_PORT") or str(config.WEB_PORT))
    _reload = os.environ.get("METRICS_RELOAD") == "1"
    if not config.listens_on_loopback(config.WEB_HOST):
        # This entry point is for development and mounts no port gate, so a token would not be
        # asked for: beyond loopback it does not listen, with a token or without one.
        raise SystemExit(i18n.t("panel.dev.refuse_open_host", host=config.WEB_HOST))
    if extensions.load().gate_required:
        # REQ-017 a: this entry point has no gate, and an extension asks for one.
        raise SystemExit(i18n.t("extensions.http.dev_refused"))
    print(
        f"local-delegate metrics -> {config.http_base(config.WEB_HOST, _port)}  (reload={_reload})"
    )
    if _reload:
        uvicorn.run(
            "local_delegate.web.metrics:app",
            host=config.WEB_HOST,
            port=_port,
            reload=True,
            log_level="warning",
        )
    else:
        uvicorn.run(app, host=config.WEB_HOST, port=_port, log_level="warning")
