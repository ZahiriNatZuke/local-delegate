#!/usr/bin/env python3
"""Regenera `docs/assets/dashboard.png`, la captura del dashboard que enseña el README.

Hay dos: `dashboard.png` en tema oscuro (la de siempre, la que enlazan otros sitios) y
`dashboard-light.png` en claro, que el README sirve con `<picture>` a quien tiene el sistema en
claro. `--theme dark|light` elige cuál (por defecto `dark`). Desde la 0.39.0 el panel sigue el
tema del sistema, y Chromium headless se presenta como claro: sin fijar `color_scheme`, la
captura «oscura» salía clara.

La captura tiene que lucir el panel **completo** —todos los gráficos con datos, un modelo
montado y procesando, otro montado en reposo, VRAM ocupada de verdad— y eso no se consigue
esperando a que tu log real tenga la forma adecuada. Se interceptan las respuestas de `/api/*`
con datos de ejemplo **deterministas**, así que:

- la imagen es reproducible: la misma semilla da la misma captura;
- **no se publica tu actividad real** (rutas de archivos, nombres de proyectos, horarios);
- `/api/status` se pide de verdad, para que la versión, el catálogo de roles y el número de
  tools que aparecen sean los reales; solo se sustituyen su estado del backend (el mismo que
  `/api/backend`, así la captura no necesita la clave) y `log_dir`.

Que la segunda promesa se cumpla **no depende de acordarse**: `tests/test_capture.py` compara los
`/api/*` que el panel pide (`frontend/apps/panel/src/api/`) con las claves de `MOCKS`, y un endpoint
nuevo sin interceptar rompe el test. Además, el script corta toda petición a `/api/*` que no tenga
respuesta de ejemplo y sale con error. Se añadió después de descubrir que `/api/hooks` y `/api/stats` llevaban tiempo escapándose y
publicando el log real de quien capturaba.

El README avisa de que son «datos de ejemplo». Mantener ese pie es parte del trato.

Junto al PNG se escribe un **manifiesto** (`dashboard.json`) con la versión que sirvió el
dashboard capturado y el hash de la imagen. `tests/test_capture.py` lo compara con
`pyproject.toml`, así que una captura que se quede vieja deja de pasar en silencio: durante 20 de
las 25 releases del proyecto nadie la regeneró, y la 0.16.0 se publicó con el badge diciendo
`v0.15.0`.

Requiere Playwright, que **no** es dependencia del proyecto:

    uv pip install playwright && uv run python -m playwright install chromium

**Captura contra el repo, no contra el daemon instalado.** El daemon sirve la versión que tenga
instalada, que tras un bump ya no es la del árbol, y la versión sale del `/api/status` real. Ojo:
`local-delegate serve --port 9494` **no** vale para esto —es singleton y el lock lo tiene el
daemon del 9393—, hay que montar solo la app de métricas:

    uv run python -c "import uvicorn; from local_delegate.web import metrics; \
uvicorn.run(metrics.app, host='127.0.0.1', port=9494)"
    uv run python scripts/dev/capture_dashboard.py --url http://127.0.0.1:9494/

Si se captura contra el daemon igualmente, no se cuela nada: el manifiesto registra la versión
vieja —la que la imagen enseña de verdad— y el test sigue fallando.

Códigos de salida:

    0  captura y manifiesto escritos
    1  el panel no se pobló como se esperaba
    2  falta Playwright
    3  el dashboard no dice qué versión sirve
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).parents[2]
#: `locale` del navegador de la captura: el del README que la enseña (en español).
README_LOCALE = "es-ES"
#: Tema de cada captura y su fichero por defecto. La oscura conserva el nombre de siempre para
#: no romper los enlaces externos a `dashboard.png`.
THEME_FILES = {"dark": "dashboard.png", "light": "dashboard-light.png"}
#: Clave con la que el panel guarda el tema elegido a mano; se borra antes de cargar la página
#: para que mande `color_scheme` y no una elección guardada.
THEME_STORAGE_KEY = "ld-theme"

ABOUT_MANIFEST = [
    "Manifiesto de la captura del README. Es la FUENTE DE VERDAD de con qué versión se generó.",
    "Lo escribe `scripts/dev/capture_dashboard.py` al capturar, NUNCA a mano y nunca el bump de",
    "versión: si lo actualizara quien sube la versión, el check se cumpliría sin que nadie",
    "regenerara la imagen, que es justo lo que se quiere evitar.",
    "La versión es la que sirvió el dashboard capturado (`/api/status`), no la de pyproject.toml:",
    "así, capturar contra el daemon instalado en vez de contra el repo deja constancia en vez de",
    "colar un badge viejo.",
    "Lo comprueba `tests/test_capture.py`. Procedimiento: docs/wiki/Publishing.md.",
]


def _dashboard_version(url: str) -> str:
    """Versión que sirve el dashboard que se va a capturar, leída de `/api/status`.

    Se lee **antes** de capturar y a propósito: si no se puede, el script falla sin haber tocado
    ni el PNG ni el manifiesto. Un manifiesto con la versión vacía sería un manifiesto que miente,
    que es exactamente lo que este vigilante existe para impedir.
    """
    endpoint = url.rstrip("/") + "/api/status"
    with urllib.request.urlopen(endpoint, timeout=5) as resp:
        data = json.load(resp)
    version = data.get("version")
    if not version:
        raise RuntimeError(f"{endpoint} no declara `version`: {sorted(data)}")
    return str(version)


def _write_manifest(png: Path, version: str, lang: str, theme: str) -> Path:
    """Deja junto al PNG el manifiesto que lo describe. Devuelve su ruta.

    `lang` es el `<html lang>` de la página capturada: desde la 0.36.0 el panel sigue al idioma
    del navegador, y el README que la enseña está en español (`README_LANG`).
    """
    blob = png.read_bytes()
    dest = png.with_suffix(".json")
    dest.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "_about": ABOUT_MANIFEST,
                "file": png.name,
                "version": version,
                "lang": lang,
                "theme": theme,
                "sha256": hashlib.sha256(blob).hexdigest(),
                "bytes": len(blob),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return dest


# Datos de ejemplo. La semilla fija hace la captura reproducible; los nombres de archivo y el
# host remoto son inventados a propósito para no filtrar nada de la máquina real.
BUILD_MOCKS = """({DENSITY, PRICES_CHECKED}) => {
  const TOOLS = ['local_summarize','local_translate','local_extract','local_classify',
    'local_lint_summary','local_boilerplate','local_commit_msg','local_explain_code',
    'local_describe_image','local_delegate'];
  const MODELS = {local_summarize:'gemma4-26b-a4b',local_translate:'gemma4-26b-a4b',
    local_extract:'gemma3-4b',local_classify:'qwen35-2b',local_lint_summary:'gemma3-4b',
    local_boilerplate:'qwen36-35b-a3b',local_commit_msg:'qwen36-35b-a3b',
    local_explain_code:'qwen36-35b-a3b',local_describe_image:'qwen36-35b-a3b-vision',
    local_delegate:'gemma3-4b'};
  let seed = 20260728;
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;

  // `/api/events` entrega las filas ya fundidas y con la densidad resuelta (`resolve_density`
  // en Python); el panel solo divide. Sin `density`, `claudeTokens` da 0 y las series por
  // día saldrían planas. Esta es una resolución de juguete para los datos de ejemplo —familia
  // `new`, clase por la tool o por la extensión `.md`— con los valores de la tabla del paquete.
  const DENS = DENSITY.families.new;
  const TOOL_CLASS = {local_lint_summary: 'log', local_commit_msg: 'diff',
    local_explain_code: 'code'};
  const cell = (column, kind) => {
    if (DENS[column][kind]) return [DENS[column][kind], 'measured'];
    return [DENS.unnumbered[kind], 'unnumbered'];
  };
  const densityOf = (tool, byPath) => {
    if (tool === 'local_describe_image') return {text: null, returned: null, output: null};
    const kind = TOOL_CLASS[tool] || 'prose';
    const returned = tool === 'local_extract' ? 'structured'
      : (tool === 'local_boilerplate' ? 'code' : 'prose');
    return {
      text: byPath ? cell('read_format', kind) : [DENS.unnumbered[kind], 'measured'],
      returned: [DENS.unnumbered[returned], 'measured'],
      output: [DENS.unnumbered[tool === 'local_boilerplate' ? 'code' : 'prose'], 'measured'],
    };
  };
  const aTokens = (amount, c) => (c ? Math.floor(amount * 100 / c[0]) : 0);

  const now = new Date();
  const events = [];
  for (let d = 11; d >= 0; d--) {
    const perDay = 24 + Math.floor(rnd() * 20);
    for (let i = 0; i < perDay; i++) {
      const tool = TOOLS[Math.floor(rnd() * TOOLS.length)];
      const ts = new Date(now.getTime() - d * 864e5 + (9 + rnd() * 11) * 36e5);
      const path = rnd() > 0.28;
      const remote = rnd() > 0.72;
      const chars = path ? 4000 + Math.floor(rnd() * 46000) : 300 + Math.floor(rnd() * 2500);
      const chunks = chars > 20000 ? 2 + Math.floor(rnd() * 12) : 1;
      events.push({
        ts: ts.toISOString(), tool, model: MODELS[tool],
        source: path ? 'path' : 'inline',
        chars_in: chars, chars_out: 200 + Math.floor(rnd() * 1200),
        latency_ms: 600 + Math.floor(rnd() * 9000),
        ok: rnd() > 0.03,
        backend: remote ? 'remote' : 'local',
        backend_host: remote ? 'pc.tailnet.ts.net:9292' : '127.0.0.1:9292',
        v: '0.11.0', finish_reason: 'stop',
        tokens_in: Math.floor(chars / 4), tokens_out: 120 + Math.floor(rnd() * 400),
        raw_len: chars, ...(chunks > 1 ? {chunks} : {}),
        ...(path ? {path: 'D:\\\\docs\\\\informe-' + (i % 7) + '.md'} : {}),
        family: 'new', density: densityOf(tool, path),
      });
    }
  }
  // Espera frente a lentitud (T14): unos eventos locales llevan la inferencia y la espera por
  // separado, y uno de cada nueve, la marca «lento». Se derivan de los campos que ya hay, sin
  // gastar `rnd()`: la serie de ejemplo sigue siendo la misma de antes.
  events.forEach((e, i) => {
    if (e.backend !== 'local' || !e.ok || i % 3) return;
    const slow = i % 9 === 0;
    e.inference_ms = Math.round(e.latency_ms * (slow ? 0.9 : 0.7));
    e.wait_ms = e.latency_ms - e.inference_ms;
    e.tok_s = slow ? 15.2 : 41.3;
    e.prefill_tok_s = 1850.4;
    if (slow) Object.assign(e, {pace_rel: 0.37, slow: true, free_ram_mb: 7680});
  });
  events.sort((a, b) => a.ts.localeCompare(b.ts));

  // Las gráficas salen de `series` de `/api/stats`, que el daemon suma sobre todo el rango: aquí se
  // suma igual sobre los eventos de ejemplo, con el día en la zona del navegador de la captura.
  const netOf = (e) => (e.ok === false || e.source !== 'path' || e.tool === 'local_describe_image')
    ? 0 : aTokens(e.chars_in, e.density.text) - aTokens(e.chars_out, e.density.returned);
  const dayOf = (e) => new Date(e.ts).toLocaleDateString('en-CA');
  const grouped = (keyOf, name, withNet) => {
    const out = new Map();
    events.forEach((e) => {
      const key = keyOf(e);
      const row = out.get(key) || {[name]: key, ...(withNet ? {net: 0} : {}), calls: 0};
      if (withNet) row.net += netOf(e);
      row.calls += 1;
      out.set(key, row);
    });
    return [...out.values()];
  };
  const SERIES = {
    by_day: grouped(dayOf, 'day', true).sort((a, b) => a.day.localeCompare(b.day)),
    by_tool: grouped((e) => e.tool, 'tool', true),
    by_model: grouped((e) => e.model, 'model', false),
    by_source: grouped((e) => e.source, 'source', false),
    latency_avg_ms: Math.round(events.reduce((a, e) => a + e.latency_ms, 0) / events.length),
  };

  // Los cuatro KPIs grandes NO se calculan sobre `events`: el panel los pide a `/api/stats`,
  // porque `/api/events` viene topado y sumar ahí subestimaría. Así que este mock no es opcional
  // —sin él la cabecera del panel enseña el log real de quien captura— y tampoco puede llevar
  // números a mano: se derivan de los mismos eventos de ejemplo, con las reglas de
  // `_accounting()`. Cuando no cuadraban, la imagen se contradecía a sí misma: el pie decía
  // «390 eventos» y el KPI de al lado «120 delegaciones».
  const stats = events.reduce((a, e) => {
    const chunks = e.chunks || 1;
    // `chars_in` de local_describe_image son BYTES, no caracteres. Una imagen sale entera del
    // neto (no hay forma de saber sus tokens de Claude) y se cuenta aparte, en «Imágenes».
    const isImage = e.tool === 'local_describe_image';
    a.calls += 1;
    a.backend_calls += chunks;
    a.tokens_in += e.tokens_in;
    a.tokens_out += e.tokens_out;
    // Un fallo (`ok` exactamente false) no ahorra ni devuelve nada: solo cuenta como error y
    // con los tokens que gastó el backend.
    if (e.ok === false) { a.errors += 1; return a; }
    if (isImage) {
      if (e.source === 'path') {
        a.img_n += 1; a.img_bytes += e.chars_in;
        if (e.tokens_in > 0) a.img_returned += e.chars_out;
      }
      return a;
    }
    // Solo `source: 'path'` ahorra contexto: si el input viajó inline, ya pasó por Claude.
    if (e.source === 'path') {
      a.saved += aTokens(e.chars_in, e.density.text);
      // Lo que la tool devolvió al contexto se resta: el KPI enseña el NETO.
      if (e.chars_in > 0) a.returned += aTokens(e.chars_out, e.density.returned);
    }
    return a;
  }, {calls: 0, backend_calls: 0, tokens_in: 0, tokens_out: 0, saved: 0, returned: 0,
      errors: 0, img_n: 0, img_bytes: 0, img_returned: 0});

  // Coste equivalente y cuota de ejemplo. Salen de correr `valuation.cost_block` y
  // `quota.status` de verdad sobre un log y un `cost-aggregates.json` sintéticos (sin datos de
  // nadie): así la forma es la que sirve `/api/stats` y las cifras cuadran entre sí (la cifra es
  // la suma del desglose, la barra suma las valoradas). La cuota sale «sin calibrar», que es lo
  // que verá casi todo el mundo: nunca se enseña un % sin calibración.
  const COST = {figure: {low_bound: 6.87, estimate: 27.4}, reason: null, events: 98,
    T: 1241362,
    bar: {excluded: 22, at_call: 94, backfilled: 0, pending: 4, assumed: 0,
      valued: 98, with_assumed_model: 4,
      excluded_by_reason: {not_claude: 15, tests: 7}, cleanup_days: 30},
    fallback: {model: 'claude-opus-5-5', name: 'Opus 5.5', thread: 'subagent',
      invalid: false, variable: 'LOCAL_DELEGATE_COST_FALLBACK'},
    n_origin: {backfill: 0, aggregate: 0, declared: 98}, n_declared: {main: 127, subagent: 40},
    density: {origin: {measured: 74, unnumbered: 24, conservative: 0}, families: {new: 98},
      assumed_family: 0, family_density: 0},
    unpriced: {n: 0, ids: []},
    outside_base: {images: stats.img_n, output_to_file: 0},
    breakdown: [
      {model: 'claude-opus-5', name: 'Opus 5', thread: 'main', effort: 'high', cases: 17,
       T: 191044, low_bound: 1.91, estimate: 14.04},
      {model: 'claude-opus-5-5', name: 'Opus 5.5', thread: 'subagent', effort: 'high',
       cases: 69, T: 880897, low_bound: 4.4, estimate: 11.45},
      {model: 'claude-sonnet-5-5', name: 'Sonnet 5.5', thread: 'subagent', effort: 'medium',
       cases: 8, T: 117678, low_bound: 0.29, estimate: 1.24},
      {model: 'claude-opus-5-5', name: 'Opus 5.5', thread: 'subagent', effort: 'no_data',
       cases: 4, T: 51743, low_bound: 0.26, estimate: 0.67},
    ],
    table: {consulted: PRICES_CHECKED,
      source: 'https://platform.claude.com/docs/en/about-claude/pricing'},
    command: 'local-delegate recompute-cost'};
  const QUOTA = {
    five_hour: {drift: false, points: 1, status: 'uncalibrated',
      reason: 'faltan 2 puntos del statusline', rejection_points: 1,
      discards: {contaminated: 1, small_delta: 2}, reset: null},
    seven_day: {drift: false, points: 0, status: 'uncalibrated',
      reason: 'faltan 3 puntos del statusline', rejection_points: 0,
      discards: {small_delta: 3}, reset: null},
    has_aggregates: true, command: 'local-delegate recompute-cost'};

  const MOCKS = {
    '/api/events': {meta: {chars_per_token: 4, log_dir: 'D:\\\\datos\\\\local-delegate',
      count: events.length, excluded_tests: 0, tests_in_range: 0,
      project: null, files_read: ['usage-202607.jsonl'],
      range_from: events[0].ts, range_to: events[events.length - 1].ts},
      // Como el daemon: lo más reciente primero.
      events: [...events].reverse()},
    // Un modelo procesando (sale en inflight), otro montado en reposo, el resto frío. Sin
    // `running_ok: true` las filas caerían en «montado»/«frío» (backend que no es llama-swap) y la
    // captura no enseñaría «procesando»; `cause`, `label` y `detail` van a null cuando está
    // conectado, como los devuelve el daemon.
    '/api/backend': {available: true, running: [{model: 'gemma4-26b-a4b', state: 'ready'},
      {model: 'qwen36-35b-a3b', state: 'ready'}], running_ok: true, models_stale: false,
      cause: null, label: null, detail: null,
      origin: 'local', host: '127.0.0.1:9292',
      models: [{id:'gemma3-4b',status:'unloaded'},{id:'gemma4-26b-a4b',status:'loaded'},
        {id:'qwen36-35b-a3b',status:'loaded'},{id:'qwen35-2b',status:'unloaded'},
        {id:'qwen36-35b-a3b-vision',status:'unloaded'},{id:'gemma4-12b',status:'unloaded'}]},
    // Una traducción por chunks a media faena: es lo que enseña el progreso `trozo 9/14`.
    '/api/inflight': {inflight: [{id: '4242:7', tool: 'local_translate', model: 'gemma4-26b-a4b',
      source: 'path', chars_in: 39110, backend: 'local', elapsed_s: 13.4, chunks: 14, chunk: 9}],
      count: 1, last_event_ts: new Date(now.getTime() - 4000).toISOString(),
      last_event: {ts: new Date(now.getTime() - 4000).toISOString(), tool: 'local_extract',
        model: 'gemma3-4b', backend: 'local', chars_in: 18240, latency_ms: 2140, ok: true},
      now: now.toISOString()},
    '/api/system': {ram: {used_gb: 18.4, total_gb: 31.1, free_gb: 12.7, pct: 59},
      vram: {used_mb: 11890, total_mb: 16311, pct: 72.9, gpu_util_pct: 68},
      processes: [{pid: 4242, name: 'llama-server.exe', ram_mb: 7640, vram_mb: 8420, self: false},
        {pid: 4310, name: 'llama-server.exe', ram_mb: 3180, vram_mb: 3470, self: false},
        {pid: 9001, name: 'pythonw.exe', ram_mb: 44, vram_mb: null, self: true}],
      // Cómputo local en Windows: sin la nota de cómputo remoto ni los textos de otra plataforma.
      platform: 'win32', origin: 'local', host: '127.0.0.1:9292'},
    // La forma la impone la sección de rendimiento: histogramas con p50/p95 y totales. Con otras
    // claves el panel se pinta con guiones o cae al "sin datos", que es lo que enseñaba la
    // captura anterior aunque el mock dijera available:true.
    '/api/backend/stats': {available: true, stats: {
      total_requests: 1284,
      gen_histogram: {p50: 61.4, p95: 48.2},
      prompt_histogram: {p50: 1840.5, p95: 1210.7},
      total_input_tokens: 486320, total_output_tokens: 138940, total_cache_tokens: 214880}},
    // Los eventos de ejemplo siempre traen `tokens_in`/`tokens_out`, así que no hay ninguno
    // estimado: `estimated_events: 0` es la consecuencia, no una simplificación.
    '/api/stats': {total: {calls: stats.calls, backend_calls: stats.backend_calls,
      errors: stats.errors, tokens_in: stats.tokens_in, tokens_out: stats.tokens_out,
      saved: stats.saved, returned: stats.returned, net: stats.saved - stats.returned,
      estimated_events: 0},
      // El KPI «Contexto conservado» es el NETO (`tokens_context_net`) y su pista dice el bruto
      // y el devuelto: sin estas dos claves la captura lo enseñaría a 0.
      tokens_context_saved: stats.saved, tokens_returned: stats.returned,
      // Interruptor «Pruebas» (test-windows-out-of-metrics): el mock casa por pathname, así que
      // responde igual con `include_tests=1`; sin pruebas ni ventanas abiertas en el ejemplo.
      excluded_tests: 0, tests_in_range: 0, open_test_windows: [],
      tokens_context_net: stats.saved - stats.returned, tokens_generated_local: stats.tokens_out,
      tokens_local_input: stats.tokens_in, backend_calls: stats.backend_calls,
      estimated_events: 0, by_tool: [], by_model: [], by_backend: [],
      // La tarjeta «Quién delegó» lee de aquí. Los nombres son los de clientes MCP reales pero
      // los conteos son inventados, igual que el resto del mock: lo que la imagen no puede
      // enseñar es de quién son las delegaciones de quien regenera la captura. La columna de
      // ahorro lee `tokens_net` (sin ella saldría «–»).
      by_client: [
        // Who asked (usage-log-project-and-own-repo-exclusion, REQ-014): the five columns add up
        // to `calls`; every Codex row is in its own column, `codex_calls` (#669).
        {client: 'claude-code', calls: 74, backend_calls: 96,
         main_calls: 41, subagent_calls: 21, mod_calls: 12, codex_calls: 0, unknown_caller_calls: 0,
         tokens_saved: 88240, tokens_net: 81520, tokens_in: 101300, tokens_generated: 6120},
        {client: 'codex-mcp-client', calls: 31, backend_calls: 38,
         main_calls: 0, subagent_calls: 0, mod_calls: 0, codex_calls: 31, unknown_caller_calls: 0,
         tokens_saved: 24880, tokens_net: 22950, tokens_in: 29010, tokens_generated: 2410},
        {client: 'unknown', calls: 15, backend_calls: 18,
         main_calls: 0, subagent_calls: 0, mod_calls: 0, codex_calls: 0, unknown_caller_calls: 15,
         tokens_saved: 7180, tokens_net: 6640, tokens_in: 8640, tokens_generated: 690},
      ],
      // «By project» and the project filter (dashboard-project-filter): invented folder names and
      // hashes, never the ones of whoever regenerates the capture; one hash without a name and
      // the rows without a project, so the two fallback labels show too. They add up to 120.
      project: null,
      by_project: [
        {project: '3f9a1c27b84e0d65', name: 'webshop', path: '/home/ana/work/webshop', calls: 52, tokens_saved: 51200, tokens_net: 47310},
        {project: 'a07e5b19c2d43f88', name: 'api-gateway', path: '/home/ana/work/api-gateway', calls: 31, tokens_saved: 33480, tokens_net: 30920},
        {project: '5c2d8e6f71a90b34', name: null, path: null, calls: 22, tokens_saved: 24440, tokens_net: 22240},
        {project: 'none', name: null, path: null, calls: 15, tokens_saved: 11180, tokens_net: 10640},
      ],
      // Las tres tarjetas de coste-api-y-cuota se esconden si falta su clave: sin ellas la
      // captura saldría como antes. «Imágenes» se deriva de los mismos eventos de ejemplo.
      cost: COST, quota: QUOTA,
      images: {n: stats.img_n, bytes: stats.img_bytes, chars_returned: stats.img_returned},
      density_table: DENSITY, series: SERIES},
    // La tarjeta de hooks lee de aquí, y este mock **no es cosmético**: `/api/hooks` se quedó
    // fuera de la lista y el endpoint llegaba al servidor real, así que la captura publicaba la
    // telemetría de quien la regeneraba —conteos por categoría de su propia sesión— justo lo que
    // la cabecera de este script promete que no pasa. Con `LD_HOOK_TELEMETRY_LOG` sin definir la
    // tarjeta se esconde y el fallo no se veía: dependía del entorno de quien capturaba.
    //
    // `total`, `suggested` y `rate` se derivan de las filas en vez de escribirse a mano: si la
    // cabecera dijera un número y la tabla sumara otro, la imagen enseñaría un panel que el
    // dashboard real nunca puede pintar.
    '/api/hooks': (() => {
      const cats = [
        {category: 'bash', suggested: 148, total: 604},
        {category: 'lint', suggested: 96, total: 96},
        {category: 'sin categoría', suggested: 0, total: 214},
        {category: 'summarize', suggested: 72, total: 80},
        {category: 'read', suggested: 41, total: 130},
        {category: 'extract', suggested: 18, total: 22},
      ];
      const total = cats.reduce((a, c) => a + c.total, 0);
      const suggested = cats.reduce((a, c) => a + c.suggested, 0);
      const reasons = [
        {reason: 'code', total: 52},
        {reason: 'suggested', total: 41},
        {reason: 'bounded', total: 24},
        {reason: 'small', total: 13},
      ];
      return {enabled: true, log: 'D:\\\\datos\\\\local-delegate\\\\hooks.jsonl', exists: true,
        total, suggested, rate: suggested / total,
        excluded_tests: 0, project: null,
        by_category: cats, by_event: [], by_day: [],
        // La puntería del hook de lectura. Su total es el de la categoría 'read' —130— y los
        // avisos son sus 'suggested' —41—, no números sueltos: un panel cuyas dos tablas no
        // cuadran es un panel que el dashboard real nunca puede pintar.
        read_total: reasons.reduce((a, m) => a + m.total, 0),
        by_reason: reasons,
        by_ext: [{ext: '.ts', total: 48}, {ext: '.md', total: 39},
                 {ext: '.py', total: 22}, {ext: 'no_extension', total: 21}]};
    })(),
  };

  return MOCKS;
}"""


async def _answer(route, mocks: dict, unmocked: list[str]) -> None:
    """Answers every `/api/*` request of the page: with the sample data, or not at all.

    `/api/status` is the real one (version, catalogue and tools), with the state of the backend
    replaced by the sample's, because the capture app does not hold the backend key, and without
    `log_dir`, a path of whoever captures. An endpoint with no sample is aborted and reported.
    """
    path = urlsplit(route.request.url).path
    if path in mocks:
        await route.fulfill(json=mocks[path])
    elif path == "/api/status":
        response = await route.fetch()
        status = await response.json()
        backend = mocks["/api/backend"]
        status["backend"] = {
            **(status.get("backend") or {}),
            "available": True,
            "models": backend["models"],
            "models_stale": False,
            "cause": None,
            "label": None,
            "detail": None,
            "origin": backend["origin"],
            "host": backend["host"],
        }
        status["base_url"] = "http://127.0.0.1:9292/v1"
        status["log_dir"] = mocks["/api/events"]["meta"]["log_dir"]
        await route.fulfill(json=status)
    else:
        unmocked.append(path)
        await route.abort()


def _package_tables() -> dict:
    """La tabla de densidad y la fecha de la de precios, leídas del paquete (no son datos de nadie).

    Se leen del fichero en vez de copiarlas al mock para que la captura no se quede con unos
    valores que el vigilante de precios o una medida nueva ya cambiaron.
    """
    data = ROOT / "src" / "local_delegate" / "resources" / "data"
    density = json.loads((data / "density.json").read_text(encoding="utf-8"))
    prices = json.loads((data / "prices.json").read_text(encoding="utf-8"))
    return {
        "DENSITY": {k: v for k, v in density.items() if not k.startswith("_")},
        "PRICES_CHECKED": prices.get("consulted"),
    }


async def run(url: str, out: Path, width: int, timezone: str, theme: str = "dark") -> int:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print(
            "falta playwright: uv pip install playwright && "
            "uv run python -m playwright install chromium",
            file=sys.stderr,
        )
        return 2

    # Antes de abrir el navegador: si el dashboard no dice qué versión sirve, no hay captura que
    # valga. Fallar aquí deja el PNG y el manifiesto anteriores intactos.
    try:
        version = _dashboard_version(url)
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        print(f"no se pudo leer la versión de {url}: {exc}", file=sys.stderr)
        return 3

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            # La zona se fija: si no, el pie de la captura acaba anunciando la zona de quien
            # la generó y la imagen deja de ser reproducible.
            # Y el idioma: desde la 0.36.0 el panel sigue al del navegador, y Chromium sin `locale`
            # dice `en-US`; el README que enseña la captura está en español.
            context = await browser.new_context(
                viewport={"width": width, "height": 1400},
                timezone_id=timezone,
                locale=README_LOCALE,
                # El panel sigue `prefers-color-scheme` cuando no hay elección guardada.
                color_scheme=theme,
                # Sin animaciones: el screenshot espera a que la página quede quieta.
                reduced_motion="reduce",
            )
            # Un contexto nuevo no trae `localStorage`, pero se borra igual la elección guardada:
            # si algún día el contexto se reutiliza, el tema sigue siendo el pedido.
            await context.add_init_script(
                f"try{{localStorage.removeItem('{THEME_STORAGE_KEY}')}}catch(e){{}}"
            )
            page = await context.new_page()
            # The sample data is built in an empty page, before the panel asks for anything.
            mocks = await page.evaluate(BUILD_MOCKS, _package_tables())
            unmocked: list[str] = []
            await page.route("**/api/**", lambda route: _answer(route, mocks, unmocked))
            await page.goto(url, wait_until="networkidle")
            # The sample covers 12 days: with the range on "today" the selector would say one
            # thing and the charts show another.
            await page.select_option("#range", "30")
            await page.wait_for_load_state("networkidle")
            await page.wait_for_timeout(2500)
            info = await page.evaluate(
                """() => ({
                    canvas: [...document.querySelectorAll('canvas')].filter((c) => c.width).length,
                    rows: document.querySelectorAll('tbody tr').length,
                    live: document.getElementById('live-text')?.textContent,
                })"""
            )
            if unmocked:
                print(f"endpoints sin datos de ejemplo: {sorted(set(unmocked))}", file=sys.stderr)
                return 1
            # Cinco gráficos: el del ahorro, el de cada día (dos) y las dos clasificaciones.
            if info["canvas"] < 5 or not info["rows"]:
                print(f"el panel no se pobló como se esperaba: {info}", file=sys.stderr)
                return 1
            out.parent.mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=str(out), full_page=True)
            total = len(mocks["/api/events"]["events"])
            print(f"{out} — {total} eventos, indicador «{info['live']}», {info['canvas']} gráficos")
            lang = await page.evaluate("() => document.documentElement.lang")
            manifest = _write_manifest(out, version, lang, theme)
            print(f"{manifest} — versión {version}, la que sirvió el dashboard capturado")
        finally:
            await browser.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:9393/")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="por defecto docs/assets/dashboard.png (oscuro) o dashboard-light.png (claro)",
    )
    parser.add_argument("--theme", choices=sorted(THEME_FILES), default="dark")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--timezone", default="America/Havana", help="zona del pie de página")
    args = parser.parse_args()
    out = args.out or ROOT / "docs" / "assets" / THEME_FILES[args.theme]
    return asyncio.run(run(args.url, out, args.width, args.timezone, args.theme))


if __name__ == "__main__":
    raise SystemExit(main())
