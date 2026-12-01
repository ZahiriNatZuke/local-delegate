"""El panel **interactuado**, en un navegador de verdad.

Es la última capa que le faltaba al dashboard, y las tres se complementan sin solaparse:

- `test_metrics.py` prueba lo que sirve el backend (`/api/events`, `/api/stats`, …).
- `test_dashboard_js.py` **ejecuta con node** las funciones que deciden qué se pide y cómo se
  agrupa (`computeRange`, `localDayKey`, `byDay`, `agg`, `fmtAgo`).
- aquí se carga la página entera y se **pulsan los controles**, que es lo único que puede ver un
  fallo de cableado: un `onclick` que no se registró, un id renombrado a medias, un botón que no
  se deshabilita en la última página.

**Qué se prueba y qué no, medido y no supuesto.** El pendiente hablaba de «paginación y filtros de
tool/modelo». Los filtros de tool y modelo **no existen** en el panel: los controles reales son el
selector de rango, el pager, el tema, el auto-refresco y recargar. Así que aquí se cubre lo que hay
y se dice que es lo que hay.

Se salta solo —con motivo visible— donde no haya Playwright o navegador, porque este es el único
módulo de la suite que necesita algo más que Python. En el CI **no** se salta: el job `lint` lo
corre con Chromium instalado, y por eso el módulo lleva un test que grita si se saltó en el sitio
donde no debía saltarse.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from panel_server import PanelServer

from local_delegate import config, i18n
from local_delegate.web import metrics

pytest.importorskip("playwright.sync_api", reason="Playwright no está instalado (grupo `ui`)")

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from local_delegate import pricing

FROZEN_PRICES = Path(__file__).parent / "fixtures" / "frozen_prices.json"


@pytest.fixture(autouse=True)
def _frozen_prices(request, monkeypatch):
    """Las cifras de estos tests salen de una copia congelada, no del `prices.json` del paquete.

    Así una actualización de la tabla (que es dato, no código) no rompe tests que fijan importes.
    """
    real = pricing._read_table

    def read(name):
        if name == "prices.json" and request.node.name not in ():
            return json.loads(FROZEN_PRICES.read_text(encoding="utf-8"))
        return real(name)

    monkeypatch.setattr(pricing, "_read_table", read)
    pricing.load_prices.cache_clear()
    yield
    monkeypatch.undo()
    pricing.load_prices.cache_clear()


# Todo el módulo en un mismo worker de `pytest-xdist` (`--dist loadgroup`), para no abrir un
# Chromium por worker. Ya no protege puertos: cada servidor pide uno libre (`panel_server`),
# porque con pytest 9.2 y pytest-xdist 3.8.0 este grupo dejó de respetarse.
pytestmark = pytest.mark.xdist_group("dashboard_ui")


# `PAGE` del JS del panel. Se lee del propio HTML en vez de clavarlo aquí: si alguien cambia el
# tamaño de página, este módulo debe seguir generando dos páginas y no fallar por un número viejo.
def _page_size() -> int:
    # Solo se fija lo que rodea a `PAGE`: la definición de `F` cambia (REQ-030) y no es asunto de
    # este módulo.
    m = re.search(r"const CPT = 4, F = .*?, PAGE = (\d+);", metrics.HTML)
    assert m, "no se encontró la sentencia `const CPT = 4, F = …, PAGE = …;`"
    return int(m.group(1))


def _events(count: int) -> str:
    """Un JSONL de uso con `count` eventos recientes y distinguibles entre sí.

    **Todos tienen que caer en TU día local**, porque el panel agrupa por día local y el rango que
    trae puesto es «hoy». Separarlos un minuto a ciegas hacía que el test dependiera de la hora a la
    que corriera: el CI lo cazó a las 00:06 UTC, con solo 7 de las 13 filas dentro del día, una sola
    página y el pager oculto — un test midiendo el entorno en vez del producto. El paso se acota al
    hueco que de verdad hay desde la medianoche, así que a las 00:00:05 se aprietan en esos cinco
    segundos y siguen siendo `cuantos` filas, que es lo que el test mide.
    """
    now = datetime.now(UTC)
    local_midnight = now.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    step = min(timedelta(minutes=1), (now - local_midnight) / max(count, 1))
    lines = []
    for n in range(count):
        lines.append(
            json.dumps(
                {
                    "ts": (now - step * n).isoformat(timespec="seconds"),
                    # El índice va en el nombre de la tool: así una fila de la página 2 es
                    # distinguible de una de la página 1 **por su texto**, que es lo que se compara.
                    "tool": f"local_tool_{n:03d}",
                    "model": "test-model",
                    "source": "path",
                    "chars_in": 1000 + n,
                    "chars_out": 100 + n,
                    "latency_ms": 10 + n,
                    "ok": True,
                    "tokens_in": 250 + n,
                    "backend": "local",
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(lines) + "\n"


@pytest.fixture(autouse=True)
def backend_down(request, monkeypatch):
    """El backend del panel de prueba es el servidor que corta cada conexión de la suite
    (`RejectingServer`), no el llama-swap de verdad de `127.0.0.1:9292`: sin esto, cada sondeo de
    `/api/backend` y `/api/status` de estos tests le preguntaba al backend real de la máquina (B4)."""
    from conftest import CUT_DAEMON

    port = request.node.stash[CUT_DAEMON].port
    monkeypatch.setattr(config, "BASE_URL", f"http://127.0.0.1:{port}/v1")


@pytest.fixture
def panel(tmp_path, monkeypatch):
    """Dashboard servido con dos páginas justas de actividad."""
    per_page = _page_size()
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    today = datetime.now(UTC)
    (tmp_path / f"usage-{today:%Y%m}.jsonl").write_text(_events(per_page + 3), encoding="utf-8")
    metrics._FILE_CACHE.clear()  # cachea por (mtime, size); el fichero es nuevo en cada test

    with PanelServer() as server:
        yield server.url, per_page


def _browser(pw):
    """Lanza Chromium, o salta el test con motivo si no está instalado.

    El `raise` de después del `skip` es inalcanzable —`pytest.skip` lanza `Skipped`— y está para
    que la función no mezcle un `return` explícito con una caída implícita al final: de un vistazo
    no se ve que el camino de excepción no continúa, y un analizador estático lo marca con razón.
    """
    try:
        return pw.chromium.launch()
    except PlaywrightError as exc:
        pytest.skip(f"no hay navegador de Playwright instalado: {exc}")
        raise AssertionError("inalcanzable: pytest.skip lanza Skipped") from exc


def _visible_rows(page) -> list[str]:
    return page.eval_on_selector_all(
        "#activity tbody tr td:nth-child(2)", "tds => tds.map(td => td.innerText.trim())"
    )


def test_table_pagination_changes_the_rows(panel, new_page):
    """Lo que ninguna otra capa ve: que pulsar «siguiente» reescribe la tabla.

    El control positivo es la primera aserción: se comprueba que **había** más de una página antes
    de pulsar. Sin eso, un panel que no paginara nada pasaría este test enseñando la misma tabla
    dos veces.
    """
    url, per_page = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.goto(url)
        page.wait_for_selector("#activity tbody tr")

        assert page.locator("#pager").is_visible(), (
            "control positivo fallido: con más de una página el pager tiene que verse"
        )
        assert page.locator("#pgInfo").inner_text().strip().endswith("/ 2")
        assert page.locator("#pgPrev").is_disabled(), "en la página 1 no se puede retroceder"

        first = _visible_rows(page)
        assert len(first) == per_page

        page.locator("#pgNext").click()
        page.wait_for_function(
            "n => document.querySelectorAll('#activity tbody tr').length !== n", arg=per_page
        )

        second = _visible_rows(page)
        assert second and not set(second) & set(first), (
            f"la página 2 debe traer filas distintas: {second[:3]} vs {first[:3]}"
        )
        assert page.locator("#pgNext").is_disabled(), "en la última página no se puede avanzar"

        page.locator("#pgPrev").click()
        page.wait_for_function(
            "n => document.querySelectorAll('#activity tbody tr').length === n", arg=per_page
        )
        assert _visible_rows(page) == first, "volver atrás debe devolver la misma página 1"

        browser.close()


def test_changing_the_range_refetches_the_data_and_resets_the_page(panel, new_page):
    """El selector de rango decide qué se le pide al backend, y reinicia el pager.

    Si no reiniciara, cambiar de rango desde la página 2 dejaría al usuario mirando una página que
    en el rango nuevo puede no existir.
    """
    url, _per_page = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)

        requested: list[str] = []
        page.on("request", lambda r: requested.append(r.url) if "/api/events" in r.url else None)

        page.goto(url)
        page.wait_for_selector("#activity tbody tr")
        page.locator("#pgNext").click()
        # `startsWith('2')` y no `includes('2')`: el texto es «1 / 2» en la primera página, así que
        # un `includes` daría por buena la espera sin que el clic hubiera hecho nada.
        page.wait_for_function(
            "() => document.getElementById('pgInfo').innerText.trim().startsWith('2')"
        )

        before = len(requested)
        # El valor es "7", no "7d": se comprueba contra el `<option>` que existe de verdad. Un
        # `select_option` con un valor inventado no cambia nada y Playwright espera hasta agotar
        # el plazo, así que aquí el test fallaba por el test y no por el panel.
        page.select_option("#range", "7")
        for _ in range(100):
            if len(requested) > before:
                break
            time.sleep(0.05)

        assert len(requested) > before, "cambiar el rango tiene que volver a pedir /api/events"
        assert "from=" in requested[-1] and "to=" in requested[-1]
        page.wait_for_function(
            "() => document.getElementById('pgInfo').innerText.trim().startsWith('1')"
        )

        browser.close()


def test_the_custom_range_shows_both_date_fields(panel, new_page):
    """`custom` es el único valor que cambia la forma del panel, y estaba sin ejercer."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.goto(url)
        page.wait_for_selector("#activity tbody tr")

        assert not page.locator("#rangeFrom").is_visible()  # control positivo: parten ocultos

        page.select_option("#range", "custom")
        page.wait_for_selector("#rangeFrom", state="visible")
        assert page.locator("#rangeTo").is_visible()

        browser.close()


# --- Presentación: tipografía por rol, KPI neto y latencia (REQ-004, REQ-030 a REQ-034) --------
#
# Un solo arranque del panel mide todo y cada test mira una cifra: así cada arreglo tiene su
# propio assert (y su propio control positivo) sin lanzar Chromium nueve veces. Los hooks y los
# procesos se simulan con `page.route` porque dependen de la telemetría y de la máquina; la
# actividad, el KPI y «Quién delegó» salen del log de verdad, por el `/api/stats` real.

# Una delegación buena por `path` con salida (bruto 16.597, devuelto 1.793, neto 14.804) y un
# fallo por `path` que, con la regla de T1, no suma nada. Con `chars_out > 0` bruto y neto difieren,
# que es lo que deja a los mutantes «hero con el bruto» y «columna con el bruto» a la vista.
# coste-api-y-cuota: en tokens de Claude, con la fila fundida por el respaldo (Opus 5.5): 40.000
# chars por `path` sin extensión (clase `otro`, respaldo (3), c = 2,41) → 40000 × 100 // 241 =
# 16.597; 4.000 chars devueltos en prosa sin numerar (c = 2,23) → 4000 × 100 // 223 = 1.793.
_CHARS_READ, _CHARS_RETURNED = 40_000, 4_000
_GROSS, _RETURNED, _NET = 16_597, 1_793, 14_804

_HOOKS = {
    "enabled": True,
    "total": 10,
    "suggested": 3,
    "rate": 0.3,
    "by_category": [{"category": "read", "total": 8, "suggested": 2}],
    "by_reason": [{"reason": "small", "total": 5}],
    "read_total": 5,
}

_PROCESS = {"name": "python.exe", "pid": 4321, "ram_mb": 2048, "vram_mb": None, "self": True}

_MEASURE = """() => {
  const fam = el => el ? getComputedStyle(el).fontFamily : null;
  const probe = cls => {
    const e = document.createElement('span'); e.className = cls; e.textContent = 'x';
    document.getElementById('modelsBody').appendChild(e);
    const f = fam(e); e.remove(); return f;
  };
  // La nota de los hooks vive en el diálogo de información (su ⓘ), no en la tarjeta.
  const note = Array.from(document.querySelectorAll('#dlgHooks p'))
    .find(d => d.textContent.includes('decides tú'));
  const hero = document.querySelector('.card.hero');
  const lat = Array.from(document.querySelectorAll('.card'))
    .find(c => (c.querySelector('.k-lbl')||{}).textContent?.includes('Latencia'));
  const fonts = document.querySelector('link[href*="fonts.googleapis.com/css2"]');
  return {
    th: Array.from(document.querySelectorAll('thead th')).map(fam),
    selfchip: fam(document.querySelector('.selfchip')),
    mrole: probe('mrole'),
    empty: probe('empty'),
    note: fam(note),
    hooksFirst: fam(document.querySelector('#hooksBody tbody td:first-child')),
    clientsFirst: fam(document.querySelector('#clientsBody tbody td:first-child')),
    refresh: fam(document.getElementById('reload')),
    closeHelp: fam(document.getElementById('helpClose')),
    body: fam(document.body),
    fonts: fonts ? fonts.href : '',
    kpi: hero.querySelector('.k-num').firstChild.textContent.trim(),
    hint: hero.querySelector('.k-hint').innerText,
    tooltip: hero.querySelector('.info')?.getAttribute('data-tip') || '',
    netColumn: document.querySelector('#clientsBody tbody td:nth-child(4)').innerText.trim(),
    latency: lat.querySelector('.k-val').innerText.trim(),
    latencyRows: Array.from(document.querySelectorAll('#activity tbody td:nth-child(7)'))
      .map(td => td.innerText.trim()),
  };
}"""


def _thousands(n: int) -> str:
    """El formato que pide REQ-030: punto de miles siempre, desde cuatro cifras."""
    return f"{n:,}".replace(",", ".")


def _showcase_log() -> str:
    now = datetime.now(UTC)
    local_midnight = now.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    step = min(timedelta(seconds=30), (now - local_midnight) / 2)
    common = {"model": "test-model", "source": "path", "backend": "local"}
    events = [
        {
            **common,
            "ts": now.isoformat(timespec="seconds"),
            "tool": "local_summarize",
            "chars_in": _CHARS_READ,
            "chars_out": _CHARS_RETURNED,
            "latency_ms": 2000,
            "ok": True,
            "tokens_in": 9000,
            "tokens_out": 900,
            "client": "claude-code",
        },
        {
            **common,
            "ts": (now - step).isoformat(timespec="seconds"),
            "tool": "local_extract",
            "chars_in": 80_000,
            "chars_out": 0,
            "latency_ms": 4000,
            "ok": False,
            "error_class": "connect_error",
            "client": "claude-code",
        },
    ]
    return "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n"


@pytest.fixture(scope="module")
def measurements(tmp_path_factory):
    """Pinta el panel una vez con hooks, clientes, actividad y procesos, y lo mide todo."""
    folder = tmp_path_factory.mktemp("presentacion")
    today = datetime.now(UTC)
    (folder / f"usage-{today:%Y%m}.jsonl").write_text(_showcase_log(), encoding="utf-8")
    system = {"ram": None, "vram": None, "processes": [_PROCESS]}

    def _json(body):
        return lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(body)
        )

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(config, "LOG_DIR", folder)
        mp.setattr(config, "USAGE_LOG", folder / "usage.jsonl")
        mp.setattr(config, "WEB_FONTS", True)
        metrics._FILE_CACHE.clear()
        with PanelServer() as server, sync_playwright() as pw:
            browser = _browser(pw)
            # `locale` explícito (REQ-043): el fixture `new_page` no llega a un fixture de módulo.
            page = browser.new_page(locale="es-ES")
            # Sin red: `getComputedStyle` devuelve la familia declarada aunque no llegue la cara.
            page.route(
                re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort()
            )
            page.route(re.compile(r"/api/hooks(\?|$)"), _json(_HOOKS))
            page.route(re.compile(r"/api/system(\?|$)"), lambda r: _json(system)(r))
            page.goto(server.url)
            for selector in (
                "#activity tbody tr",
                "#hooksBody table",
                "#clientsBody table",
                "#procTable thead",
                ".card.hero",
            ):
                page.wait_for_selector(selector)
            m = page.evaluate(_MEASURE)

            # La fila vacía de procesos es otro estado de la misma tarjeta: se fuerza y se repinta.
            system["processes"] = []
            page.evaluate("() => pollSystem()")
            page.wait_for_function(
                "() => document.getElementById('procTable').innerText.includes('Ningún proceso')"
            )
            m["processesEmpty"] = page.evaluate(
                "() => getComputedStyle(document.querySelector('#procTable td')).fontFamily"
            )
            browser.close()
    metrics._FILE_CACHE.clear()
    return m


def test_all_headers_share_the_family(measurements):
    """REQ-034 (a): `.num` y `th.mono` ya no ponen mono a media fila de cabecera."""
    families = set(measurements["th"])
    assert len(measurements["th"]) >= 10, "control positivo: hooks, clientes, actividad y procesos"
    assert len(families) == 1, families
    assert "Inter" in next(iter(families))


def test_the_daemon_chip_looks_like_its_twins(measurements):
    """REQ-034 (b): «DAEMON MCP» con la familia de `.mrole`, no la mono de su celda."""
    assert measurements["selfchip"] == measurements["mrole"]


def test_the_empty_processes_row_looks_like_the_other_empties(measurements):
    """REQ-034 (c)."""
    assert measurements["processesEmpty"] == measurements["empty"]


def test_the_hooks_note_is_prose_in_Inter(measurements):
    """REQ-034 (d): la nota dejó de reutilizar `.empty`, que es mono. Ahora va en el diálogo."""
    assert measurements["note"] is not None, "control positivo: la nota tiene que estar pintada"
    assert measurements["note"].startswith("Inter")


def test_the_first_column_of_hooks_and_clients_is_mono(measurements):
    """REQ-034 (e): categoría y cliente son identificadores de la telemetría."""
    assert "JetBrains Mono" in measurements["hooksFirst"]
    assert "JetBrains Mono" in measurements["clientsFirst"]


def test_buttons_inherit_the_body_family(measurements):
    """REQ-034 (g). «Refrescar» ya la tenía por `.btn`; el que no la tenía es el cierre de la
    ayuda (`.help-x`), que se quedaba con la del agente de usuario."""
    assert measurements["refresh"] == measurements["body"]
    assert measurements["closeHelp"] == measurements["body"]


def test_the_font_stylesheet_requests_JetBrains_Mono_400(measurements):
    """REQ-034 (f). `getComputedStyle` no ve la cara que falta: se mira la URL."""
    assert "JetBrains+Mono:wght@400" in measurements["fonts"]


def test_the_hero_KPI_shows_the_net_and_the_hint_the_gross_and_returned(measurements):
    """REQ-004 en el navegador, con el formato de REQ-030."""
    assert measurements["kpi"] == _thousands(_NET)
    assert _thousands(_GROSS) in measurements["hint"]
    assert _thousands(_RETURNED) in measurements["hint"]
    assert "relecturas" in measurements["tooltip"]


def test_who_delegated_shows_the_client_net(measurements):
    """REQ-004: la columna de ahorro de «Quién delegó» es `tokens_net`."""
    assert measurements["netColumn"] == _thousands(_NET)


def test_latency_is_in_seconds(measurements):
    """REQ-032: KPI y columna de actividad en segundos, con coma."""
    assert measurements["latency"].endswith(" s"), measurements["latency"]
    assert measurements["latency"] == "3,0 s"
    assert sorted(measurements["latencyRows"]) == ["2,0 s", "4,0 s"]


# --- Tarjeta Sistema y tipografía de todas las tarjetas (guardián) -----------------------------
#
# En la Mac (backend en la PC) la tarjeta Sistema enseñaba dos frases en dos fuentes y el host del
# backend como texto plano. Ya se había arreglado «a mano» antes y volvió: este guardián recorre
# TODOS los nodos de texto visibles de todas las tarjetas en los tres estados de la tarjeta y exige
# que su `font-family` computado sea una de las dos pilas del panel (`--sans`, `--mono`). Compara la
# pila declarada, no anchos: en el CI Linux la fuente web no carga, y medir anchos ahí miente.

_PANEL_URL = "https://pc.example.ts.net:9393/"
_SYSTEM_STATES = {
    # Windows con el backend en la misma máquina: medidores y procesos.
    "local": {
        "ram": {"used_gb": 18.5, "total_gb": 31.8, "free_gb": 13.3, "pct": 58.2},
        "vram": {"used_mb": 8908, "total_mb": 16311, "pct": 54.6, "gpu_util_pct": 68},
        "processes": [{"pid": 4242, "name": "llama-server.exe", "ram_mb": 7640, "vram_mb": 8420}],
        "platform": "win32",
        "origin": "local",
        "host": "127.0.0.1:9292",
        "panel_url": "",
    },
    # Linux contra un backend remoto: la RAM de aquí sí se mide; los procesos del backend, no.
    "remote": {
        "ram": {"used_gb": 6.1, "total_gb": 15.5, "free_gb": 9.4, "pct": 39.4},
        "vram": None,
        "processes": [],
        "platform": "linux",
        "origin": "remote",
        "host": "pc.example.ts.net:9292",
        "panel_url": _PANEL_URL,
    },
    # La Mac contra la PC: ni RAM ni VRAM ni procesos aquí.
    "macos": {
        "ram": None,
        "vram": None,
        "processes": [],
        "platform": "darwin",
        "origin": "remote",
        "host": "pc.example.ts.net:9292",
        "panel_url": _PANEL_URL,
    },
}

_CARD_TYPOGRAPHY = """() => {
  const norm = f => f.replace(/["']/g, '').split(',').map(x => x.trim()).filter(Boolean).join(',');
  const root = getComputedStyle(document.documentElement);
  const allowed = ['--sans', '--mono'].map(v => norm(root.getPropertyValue(v)));
  const outside = [];
  let seen = 0;
  // La barra de controles entra también: el interruptor «Pruebas» vive ahí (test-windows).
  for (const card of document.querySelectorAll('.card, .topbar .controls')) {
    if (!card.checkVisibility()) continue;
    const w = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const text = n.textContent.trim();
      const el = n.parentElement;
      if (!text || !el || !el.checkVisibility()) continue;
      seen++;
      const family = norm(getComputedStyle(el).fontFamily);
      if (!allowed.includes(family)) outside.push(text.slice(0, 50) + ' -> ' + family);
    }
  }
  const system = document.getElementById('metersBody').closest('.card');
  const texts = [];
  const w = document.createTreeWalker(system, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const t = n.textContent.trim();
    if (t && n.parentElement && n.parentElement.checkVisibility()) texts.push(t);
  }
  const a = system.querySelector('a[href]');
  const barTexts = [...document.querySelectorAll('.topbar .controls button')]
    .map(b => b.innerText.trim()).filter(Boolean);
  return {
    allowed, seen, outside, texts, barTexts,
    link: a ? {href: a.getAttribute('href'), target: a.target, rel: a.rel, text: a.innerText.trim()}
              : null,
  };
}"""


#: Los guardianes de tipografía y de «sin prosa» corren con el panel en los dos idiomas (REQ-032).
_BOTH_LOCALES = pytest.mark.parametrize("browser_locale", ["es-ES", "en-US"], ids=["es", "en"])


def _lang_of(locale: str) -> str:
    return "es" if locale.startswith("es") else "en"


@_BOTH_LOCALES
@pytest.mark.parametrize("state", list(_SYSTEM_STATES))
def test_cards_only_use_the_panel_fonts(tmp_path, monkeypatch, state, new_page, browser_locale):
    """Guardián: ningún texto visible de ninguna tarjeta sale en una fuente ajena al panel, y la
    tarjeta Sistema no lleva prosa ni el host como texto plano. En español y en inglés."""
    lang = _lang_of(browser_locale)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setattr(config, "WEB_FONTS", True)
    today = datetime.now(UTC)
    (tmp_path / f"usage-{today:%Y%m}.jsonl").write_text(_showcase_log(), encoding="utf-8")
    metrics._FILE_CACHE.clear()
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, viewport={"width": 1440, "height": 1000})
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.route(re.compile(r"/api/hooks(\?|$)"), _json(_HOOKS))
        page.route(re.compile(r"/api/system(\?|$)"), _json(_SYSTEM_STATES[state]))
        page.goto(server.url)
        page.wait_for_selector("#activity tbody tr")
        page.wait_for_selector("#hooksBody table")
        page.wait_for_function(
            "w => !document.getElementById('metersBody').innerText.includes(w)",
            arg=_t(lang, "system.reading"),
        )
        m = page.evaluate(_CARD_TYPOGRAPHY)
        browser.close()
    metrics._FILE_CACHE.clear()

    # Control positivo de la propia medida: las dos pilas se leyeron y hubo textos que mirar.
    assert all(m["allowed"]) and len(set(m["allowed"])) == 2, m["allowed"]
    assert m["seen"] >= 40, m["seen"]
    assert not m["outside"], "texto en una fuente ajena al panel: " + "; ".join(m["outside"])
    # El botón «Pruebas» entra en lo que mide el guardián (y por tanto en `fuera` si se sale).
    assert _t(lang, "tests.label") in m["barTexts"], m["barTexts"]

    # Sin prosa en la tarjeta Sistema: etiquetas y cifras, nada de frases (van en su ⓘ).
    sentences = [t for t in m["texts"] if len(t.split()) >= 6]
    assert not sentences, sentences

    if _SYSTEM_STATES[state]["origin"] == "remote":
        link = m["link"]
        assert link is not None, "el host del backend tiene que ser un enlace"
        assert link["href"] == _PANEL_URL
        assert link["text"] == "pc.example.ts.net"
        assert link["target"] == "_blank"
        assert "noopener" in link["rel"].split()
        assert _t(lang, "system.processes").upper() not in [t.upper() for t in m["texts"]]
    else:
        assert m["link"] is None
        assert "llama-server.exe" in m["texts"]
    if _SYSTEM_STATES[state]["ram"] is None:
        assert "RAM / VRAM" in m["texts"] and "—" in m["texts"]


# --- Coste equivalente, cuota e imágenes (coste-api-y-cuota, T6) -------------------------------


def _cost_and_image_log(tmp_path, monkeypatch) -> None:
    """Un resumen por path y una imagen, hoy: hay cifra de coste y una imagen en el rango."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setattr(config, "COST_FALLBACK", "")
    now = datetime.now(UTC)
    local_midnight = now.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    step = min(timedelta(seconds=30), (now - local_midnight) / 2)
    common = {"ok": True, "client": "claude-code", "backend": "local", "model": "test-model"}
    events = [
        {
            **common,
            "ts": now.isoformat(timespec="seconds"),
            "tool": "local_summarize",
            "source": "path",
            "path": "C:/docs/notas.md",
            "chars_in": 1_000_000,
            "chars_out": 0,
            "tokens_in": 9000,
            "tokens_out": 100,
        },
        {
            **common,
            "ts": (now - step).isoformat(timespec="seconds"),
            "tool": "local_describe_image",
            "source": "path",
            "chars_in": 250000,
            "chars_out": 800,
            "tokens_in": 1200,
            "tokens_out": 200,
        },
    ]
    (tmp_path / f"usage-{now:%Y%m}.jsonl").write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8"
    )
    metrics._FILE_CACHE.clear()


# Lo que se mide de las tres tarjetas: ningún párrafo, la misma tipografía que los KPIs de arriba,
# el hueco con la fila de debajo y el diálogo de información con todo el texto que salió de ellas.
_MEASURE_CARDS = """() => {
  const bodies = ['costBody', 'quotaBody', 'imagesBody'].map(i => document.getElementById(i));
  const texts = bodies.flatMap(c => [...c.querySelectorAll('*')]
    .filter(e => !e.children.length).map(e => e.textContent.trim()));
  const style = sel => { const e = document.querySelector(sel);
    if (!e) return null; const s = getComputedStyle(e);
    return [s.fontFamily, s.fontSize, s.fontWeight].join('|'); };
  const vis = id => getComputedStyle(document.getElementById(id)).display !== 'none';
  const cost = document.getElementById('costCard').getBoundingClientRect();
  const row = document.getElementById('quotaImgRow').getBoundingClientRect();
  return {
    cost: document.getElementById('costBody').innerText,
    images: document.getElementById('imagesBody').innerText,
    paragraphs: bodies.reduce((n, c) => n + c.querySelectorAll('p, .nota').length, 0),
    longest: Math.max(...texts.map(t => t.length)),
    breakdown: document.querySelectorAll('#costBody tbody tr').length,
    quotaVisible: vis('quotaCard'), imagesVisible: vis('imagesCard'),
    valCost: style('#costBody .k-val'), valKpi: style('#kpis .card:not(.hero) .k-val'),
    lblCost: style('#costBody .k-lbl'), lblKpi: style('#kpis .k-lbl'),
    gap: Math.round(row.top - cost.bottom),
  };
}"""


@_BOTH_LOCALES
def test_cost_quota_and_image_cards_carry_figures_not_paragraphs(
    tmp_path, monkeypatch, new_page, browser_locale
):
    """El panel pinta lo que trae `/api/stats` como cifras con la forma de los KPIs: el coste con
    su cota baja, su estimación y el desglose; la imagen con sus bytes. La cuota «sin calibrar» (sin
    `cost-aggregates.json` en esta carpeta) **no se pinta**. Ningún párrafo en el cuerpo, en los dos
    idiomas, y las cifras con los separadores de cada uno (REQ-026)."""
    lang = _lang_of(browser_locale)
    _cost_and_image_log(tmp_path, monkeypatch)
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(server.url)
        page.wait_for_selector("#costBody .kstat")
        page.wait_for_selector("#imagesBody .kstat")
        m = page.evaluate(_MEASURE_CARDS)
        browser.close()
    metrics._FILE_CACHE.clear()
    # Sin relleno: Opus 5.5 en subagente con N = 40 → $2,50 y ~$6,50 (escenario de la spec).
    money, estimate = {"es": ("$2,50", "~$6,50"), "en": ("$2.50", "~$6.50")}[lang]
    assert money in m["cost"]
    assert estimate in m["cost"]
    assert _t(lang, "cost.low_bound_hint") in m["cost"]
    assert m["breakdown"] == 1
    assert not m["quotaVisible"]  # sin calibrar no hay tarjeta
    assert m["imagesVisible"]
    assert {"es": "250.000", "en": "250,000"}[lang] in m["images"]
    assert m["paragraphs"] == 0
    assert m["longest"] <= 40, m["longest"]
    assert m["valCost"] == m["valKpi"], (m["valCost"], m["valKpi"])
    assert m["lblCost"] == m["lblKpi"], (m["lblCost"], m["lblKpi"])
    assert m["gap"] == 16, m["gap"]  # el mismo `gap` que entre el resto de tarjetas


def test_the_info_dialog_carries_the_text_and_closes_with_esc(tmp_path, monkeypatch, new_page):
    """El ⓘ de la tarjeta de coste abre un diálogo con los supuestos, la calibración de la cuota y
    la nota de las imágenes; Esc lo cierra y el foco vuelve al botón."""
    _cost_and_image_log(tmp_path, monkeypatch)
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(server.url)
        page.wait_for_selector("#costBody .kstat")
        page.focus("#costInfo")
        page.keyboard.press("Enter")
        opened = page.evaluate("() => document.getElementById('infoDlg').open")
        text = page.inner_text("#infoDlg")
        page.keyboard.press("Escape")
        m = page.evaluate(
            """() => ({open: document.getElementById('infoDlg').open,
                       focus: document.activeElement && document.activeElement.id})"""
        )
        browser.close()
    metrics._FILE_CACHE.clear()
    assert opened
    assert "Equivalente estimado a precio de API: entre $2,50 y ~$6,50" in text
    assert "No es dinero que hayas ahorrado: tu suscripción es de tarifa plana." in text
    assert "1 de 1 con modelo supuesto: Opus 5.5 en subagente" in text
    assert "Precios de la tabla del paquete del" in text
    assert "sin calibrar" in text
    assert "1 imagen" in text
    assert "250.000 bytes" in text
    assert not m["open"]
    assert m["focus"] == "costInfo"


def test_the_calibrated_quota_appears_as_a_meter(tmp_path, monkeypatch, new_page):
    """Con una ventana calibrada la tarjeta aparece con la cifra A – B % y un medidor; la otra,
    sin calibrar, dice «sin calibrar» con «–». `/api/stats` se intercepta para inyectar la cuota:
    calibrarla de verdad pide tres puntos del statusline."""
    _cost_and_image_log(tmp_path, monkeypatch)
    calibrated_quota = {
        "five_hour": {"status": "calibrated", "points": 4, "a_pct": 3.4, "b_pct": 11.9},
        "seven_day": {"status": "uncalibrated", "points": 1, "reason": "faltan 2 puntos"},
        "has_aggregates": True,
        "command": "local-delegate recompute-cost",
    }

    def _inject(path):
        response = path.fetch()
        data = response.json()
        data["quota"] = calibrated_quota
        path.fulfill(response=response, body=json.dumps(data))

    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.route(re.compile(r"/api/stats(\?|$)"), _inject)
        page.goto(server.url)
        page.wait_for_selector("#quotaBody .qrange")
        m = page.evaluate(
            """() => ({
              text: document.getElementById('quotaBody').innerText,
              header: document.getElementById('quotaHead').innerText,
              meters: document.querySelectorAll('#quotaBody .qrange').length,
              width: document.querySelector('#quotaBody .qrange .qb').style.width,
            })"""
        )
        browser.close()
    metrics._FILE_CACHE.clear()
    assert "3,4 – 11,9" in m["text"]
    assert "sin calibrar" in m["text"]
    assert m["header"] == "1 ventana calibrada"
    assert m["meters"] == 1
    assert m["width"] == "8.5%"


def test_native_controls_follow_the_theme(panel, new_page):
    """`color-scheme` sigue al tema: es lo que pinta claro el icono del calendario de los
    `<input type=date>` en oscuro (antes salía negro sobre el panel) y la lista del `<select>`."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, color_scheme="dark")
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(url)
        dark = page.evaluate(
            "() => getComputedStyle(document.getElementById('rangeFrom')).colorScheme"
        )
        page.click("#theme")
        light = page.evaluate(
            "() => getComputedStyle(document.getElementById('rangeFrom')).colorScheme"
        )
        browser.close()
    assert dark == "dark"
    assert light == "light"


_THEME = "() => document.documentElement.getAttribute('data-theme')"


def test_without_a_saved_choice_the_theme_follows_the_system(panel, new_page):
    """REQ-002 (backlog-minor-leftovers): sin `ld-theme`, el panel arranca con el tema del sistema
    y lo sigue en vivo; el botón alterna y guarda, y desde entonces el sistema ya no lo pisa."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, color_scheme="light")
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(url)
        start = page.evaluate(_THEME)
        page.emulate_media(color_scheme="dark")
        # The `change` event arrives asynchronously: wait for it, with the default timeout.
        page.wait_for_function(
            "() => document.documentElement.getAttribute('data-theme') === 'dark'"
        )
        live = page.evaluate(_THEME)
        page.click("#theme")
        chosen = page.evaluate(_THEME)
        saved = page.evaluate("() => localStorage.getItem('ld-theme')")
        # Guard: count the `change` events (this listener runs after the panel's) so `kept` is read
        # only once both system changes have reached the page.
        page.evaluate(
            "() => { window._changes = 0; matchMedia('(prefers-color-scheme: dark)')"
            ".addEventListener('change', () => { window._changes += 1; }); }"
        )
        # One wait per change: the browser evaluates media queries once per frame, so two changes
        # in a row could cancel out and fire nothing.
        page.emulate_media(color_scheme="light")
        page.wait_for_function("() => window._changes >= 1")
        page.emulate_media(color_scheme="dark")
        page.wait_for_function("() => window._changes >= 2")
        kept = page.evaluate(_THEME)
        browser.close()
    assert start == "light"
    assert live == "dark"
    assert chosen == saved == "light"
    assert kept == "light", "con elección guardada, el cambio del sistema no la pisa"


@pytest.mark.parametrize(("system", "saved"), [("light", "dark"), ("dark", "light")])
def test_a_saved_choice_beats_the_system(panel, new_page, system, saved):
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, color_scheme=system)
        page.add_init_script(f"try{{localStorage.setItem('ld-theme','{saved}')}}catch(e){{}}")
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(url)
        theme = page.evaluate(_THEME)
        browser.close()
    assert theme == saved


# Tres situaciones de fuente, porque la simetría no puede depender de cuál cargue:
# - `bloqueadas`: Google Fonts no responde (lo del CI y de un equipo sin red), queda la de reserva;
# - `ancha`: además se fuerza una de reserva ANCHA (Verdana / DejaVu Sans, Courier New / DejaVu
#   Sans Mono), la peor que puede tocar en otro sistema;
# - `cargadas`: se deja pedir Inter y JetBrains Mono (solo se cargan si hay red).
FONT_STATES = ("bloqueadas", "ancha", "cargadas")
_WIDE_FONT = (
    ":root,:root[data-theme]{--sans:'Verdana','DejaVu Sans',sans-serif;"
    "--mono:'Courier New','DejaVu Sans Mono',monospace}"
)
# Inter de verdad cargada (no basta `document.fonts.check`: sin la hoja de Google Fonts no hay
# ninguna cara registrada y `check` devuelve true).
_INTER_LOADED = (
    "() => document.fonts.ready.then(() => [...document.fonts].some(f =>"
    " f.family.replace(/[\"']/g, '') === 'Inter' && f.status === 'loaded'))"
)


# Las cifras de los KPIs se ajustan a su tarjeta con un `ResizeObserver` (`fitKpis`). Si la fuente
# cambia después de cargar, el observador lo ve tras el layout de un frame y reajusta en el `rAF`
# del siguiente: tres `rAF` seguidos dejan pasar los dos frames con margen.
_FRAMES = "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))))"


def _before_loading(page, fonts):
    if fonts != "cargadas":
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())


def _after_loading(page, fonts):
    if fonts == "ancha":
        page.add_style_tag(content=_WIDE_FONT)
    page.evaluate("() => document.fonts.ready.then(() => 1)")
    page.evaluate(_FRAMES)


# Cada cifra de los KPIs, con su unidad, dentro de su tarjeta: ni la cifra desborda su caja ni la
# unidad pasa del borde interior de la tarjeta (el hero tiene `overflow:hidden` y la cortaba).
_KPI_OVERFLOWS = """() => [...document.querySelectorAll('#kpis .k-val')].flatMap(v => {
  const card = v.closest('.card'), c = card.getBoundingClientRect();
  const edge = c.right - parseFloat(getComputedStyle(card).paddingRight) + 0.5;
  const outside = [];
  if (v.scrollWidth > v.clientWidth) outside.push(v.textContent + ': la cifra desborda su caja');
  const u = v.querySelector('.unit');
  if (u && u.getBoundingClientRect().right > edge) outside.push(v.textContent + ': unidad cortada');
  return outside;
})"""


@pytest.mark.parametrize("fonts", FONT_STATES)
def test_the_kpi_unit_is_not_cut_off(tmp_path, monkeypatch, fonts, new_page):
    """«3.161.168 tok» en el hero salía como «3.161.168 to» entre 1320 y 1440 px. Con cifras de
    siete dígitos en los KPIs, a 1280, 1366 y 1440 px y en los dos temas, nada se sale."""
    _cost_and_image_log(tmp_path, monkeypatch)

    def _large_figures(path):
        response = path.fetch()
        data = response.json()
        data.update(
            tokens_context_net=3_161_168,
            tokens_context_saved=3_250_647,
            tokens_returned=89_479,
            tokens_generated_local=123_478,
            tokens_local_input=1_898_456,
        )
        path.fulfill(response=response, body=json.dumps(data))

    overflows = {}
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        for width in (1280, 1366, 1440):
            for theme in ("dark", "light"):
                page = new_page(browser, viewport={"width": width, "height": 900})
                page.add_init_script(
                    f"try{{localStorage.setItem('ld-theme','{theme}')}}catch(e){{}}"
                )
                _before_loading(page, fonts)
                page.route(re.compile(r"/api/stats(\?|$)"), _large_figures)
                page.goto(server.url)
                page.wait_for_function(
                    "() => document.querySelector('#kpis .hero .k-val')?.textContent.includes('3.161.168')"
                )
                _after_loading(page, fonts)
                overflows[(width, theme)] = page.evaluate(_KPI_OVERFLOWS)
                page.close()
        browser.close()
    metrics._FILE_CACHE.clear()
    assert all(not v for v in overflows.values()), overflows


# Ancho de cada tarjeta de KPI agrupado por fila, cifras que desbordan su caja, el valor exacto de
# cada cifra (`title`) y si la página entera se sale por la derecha.
_KPI_WIDTHS = """() => {
  const rows = {};
  [...document.querySelectorAll('#kpis > .card')].forEach(c => {
    const r = c.getBoundingClientRect(), top = Math.round(r.top);
    (rows[top] = rows[top] || []).push(Math.round(r.width * 10) / 10);
  });
  const vals = [...document.querySelectorAll('#kpis .k-val')];
  return {
    rows: Object.values(rows),
    overflow: vals.filter(v => v.scrollWidth > v.clientWidth).map(v => v.textContent),
    titles: vals.map(v => v.getAttribute('title')),
    page: document.documentElement.scrollWidth > window.innerWidth,
  };
}"""


@_BOTH_LOCALES
@pytest.mark.parametrize("fonts", ("bloqueadas", "ancha"))
def test_kpi_cards_keep_their_width_with_a_huge_figure(
    tmp_path, monkeypatch, fonts, new_page, browser_locale
):
    """Nota del usuario: «si la card de contexto salvado muestra un valor muy grande, otras de la
    misma fila se contraen». Con `1fr` (= `minmax(auto, 1fr)`) la cifra larga ensanchaba su
    columna. Ahora, a 1440, 1280, 720 y 390 px, cada tarjeta mide lo mismo con cifras normales que
    con un «contexto conservado» de billones; ninguna cifra desborda, la página no se sale por la
    derecha y el valor exacto queda en el `title`."""
    _cost_and_image_log(tmp_path, monkeypatch)
    # Computed at run time: a 13-digit literal here was a GitGuardian false positive.
    net = 10**12 + 234_567_890_123
    huge = {
        "tokens_context_net": net,
        "tokens_context_saved": 1_250_000_000_000,
        "tokens_returned": 15_432_109_877,
        "tokens_local_input": 98_765_432_109,
    }

    def _huge_figures(path):
        response = path.fetch()
        data = response.json()
        data.update(huge)
        path.fulfill(response=response, body=json.dumps(data))

    measured = {}
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        for width in (1440, 1280, 720, 390):
            for figures in ("normales", "enormes"):
                page = new_page(browser, viewport={"width": width, "height": 900})
                _before_loading(page, fonts)
                if figures == "enormes":
                    page.route(re.compile(r"/api/stats(\?|$)"), _huge_figures)
                page.goto(server.url)
                page.wait_for_function(
                    "() => document.querySelectorAll('#kpis > .card').length === 6"
                )
                _after_loading(page, fonts)
                measured[(width, figures)] = page.evaluate(_KPI_WIDTHS)
                page.close()
        browser.close()
    metrics._FILE_CACHE.clear()
    grouped = f"{net:,}"
    exact = (grouped.replace(",", ".") if browser_locale.startswith("es") else grouped) + " tok"
    for width in (1440, 1280, 720, 390):
        normal, big = measured[(width, "normales")], measured[(width, "enormes")]
        assert big["rows"] == normal["rows"], (width, normal["rows"], big["rows"])
        # Fuera de la primera columna, las tarjetas normales bajo un mismo panel miden lo mismo:
        # en la fila de seis, las dos de la izquierda (junto al hero) y las tres de la derecha.
        for row in big["rows"]:
            groups = [row[1:3], row[3:]] if len(row) == 6 else [row[1:]]
            for rest in groups:
                assert max(rest, default=0) - min(rest, default=0) <= 1, (width, big["rows"])
        assert not big["overflow"], (width, big["overflow"])
        assert not big["page"], (width, "la página se sale por la derecha")
        assert big["titles"][0] == exact, (width, big["titles"])


# Los dos juegos de cifras de las capturas del usuario (0.36.0): con ellos las tarjetas cambiaban
# de ancho de una a otra y no casaban con los dos paneles de arriba.
_USER_FIGURES = {
    "large": {
        "tokens_context_net": 2_742_953,
        "tokens_context_saved": 2_992_338,
        "tokens_returned": 249_385,
        "tokens_generated_local": 247_780,
        "tokens_local_input": 2_380_307,
        "backend_calls": 597,
        "total_calls": 454,
    },
    "small": {
        "tokens_context_net": 77_673,
        "tokens_context_saved": 80_886,
        "tokens_returned": 3_213,
        "tokens_generated_local": 6_207,
        "tokens_local_input": 64_325,
        "backend_calls": 16,
        "total_calls": 5,
    },
}


def _user_figures(figures: dict, extra: dict | None = None):
    def _inject(path):
        response = path.fetch()
        data = response.json()
        data.update({k: v for k, v in figures.items() if k != "total_calls"})
        data.setdefault("total", {})["calls"] = figures["total_calls"]
        data.update(extra or {})
        path.fulfill(response=response, body=json.dumps(data))

    return _inject


# Bordes de los dos paneles de arriba y de cada tarjeta KPI, y lo que una tarjeta pisa del hueco
# central entre los paneles.
_KPI_EDGES = """() => {
  const R = e => { const r = e.getBoundingClientRect();
    return {l: r.left, r: r.right, w: r.width, h: r.height}; };
  return {
    panels: [...document.querySelectorAll('.grid.duo > .card')].map(R),
    cards: [...document.querySelectorAll('#kpis > .card')].map(R),
    cut: [...document.querySelectorAll('#kpis .k-lbl-t')]
      .filter(t => t.scrollWidth > t.clientWidth).map(t => t.textContent),
    page: document.documentElement.scrollWidth > window.innerWidth,
  };
}"""


@_BOTH_LOCALES
@pytest.mark.parametrize("fonts", ("bloqueadas", "ancha"))
def test_kpi_edges_line_up_with_the_panels_above(
    tmp_path, monkeypatch, fonts, new_page, browser_locale
):
    """Pedido del usuario: las tarjetas KPI no cambian de tamaño con las cifras y sus bordes casan
    con los dos paneles de arriba (modelos y rendimiento | GPU y procesos): una tarjeta empieza donde
    empieza cada panel y otra acaba donde acaba, y ninguna pisa el hueco central. Con los paneles
    apilados (720 y 390 px) solo cuentan los bordes de fuera. Con los dos juegos de cifras de sus
    capturas, cada tarjeta mide lo mismo de ancho y de alto."""
    _cost_and_image_log(tmp_path, monkeypatch)
    measured = {}
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        for width in (1440, 1280, 1024, 720, 390):
            for name, figures in _USER_FIGURES.items():
                page = new_page(browser, viewport={"width": width, "height": 900})
                _before_loading(page, fonts)
                page.route(re.compile(r"/api/stats(\?|$)"), _user_figures(figures))
                page.goto(server.url)
                page.wait_for_function(
                    "() => document.querySelectorAll('#kpis > .card').length === 6"
                )
                _after_loading(page, fonts)
                measured[(width, name)] = page.evaluate(_KPI_EDGES)
                page.close()
        browser.close()
    metrics._FILE_CACHE.clear()

    def near(a, b):
        return abs(a - b) <= 0.5

    for width in (1440, 1280, 1024, 720, 390):
        big, small = measured[(width, "large")], measured[(width, "small")]
        sizes = [[(round(c["w"], 1), round(c["h"], 1)) for c in m["cards"]] for m in (big, small)]
        assert sizes[0] == sizes[1], (width, "el tamaño depende de las cifras", sizes)
        assert not big["page"], (width, "la página se sale por la derecha")
        if fonts == "bloqueadas":  # con la fuente ancha el «…» es lo previsto
            assert not big["cut"], (width, "títulos cortados con «…»", big["cut"])
        left, right = big["panels"]
        cards = big["cards"]
        side_by_side = right["l"] > left["r"]
        edges = (
            [left["l"], left["r"], right["l"], right["r"]]
            if side_by_side
            else [left["l"], left["r"]]
        )
        for edge in edges:
            assert any(near(c["l"], edge) or near(c["r"], edge) for c in cards), (
                width,
                f"ninguna tarjeta casa con el borde {edge:.2f}",
                [(round(c["l"], 2), round(c["r"], 2)) for c in cards],
            )
        if side_by_side:
            straddling = [
                c for c in cards if c["l"] < left["r"] - 0.5 and c["r"] > right["l"] + 0.5
            ]
            assert not straddling, (
                width,
                "una tarjeta pisa el hueco entre los paneles",
                straddling,
            )
            # Tres bajo cada panel.
            under_left = [c for c in cards if c["r"] <= left["r"] + 0.5]
            assert len(under_left) == 3, (width, len(under_left))
        assert all(
            c["l"] >= left["l"] - 0.5 and c["r"] <= max(p["r"] for p in big["panels"]) + 0.5
            for c in cards
        ), (width, "una tarjeta se sale de los paneles")


# En cada fila de cifras (coste, cuota, imágenes): el espacio libre entre el final de la tinta de
# una cifra y el borde de la columna siguiente, las cifras que desbordan su caja y su `title`.
_KSTAT_GAPS = """() => {
  const out = {gaps: [], over: [], titles: {}};
  ['costBody', 'quotaBody', 'imagesBody'].forEach(id => {
    const ks = [...document.querySelectorAll('#' + id + ' .kstat')];
    ks.forEach((a, i) => {
      const v = a.querySelector('.k-val');
      out.titles[v.textContent.trim()] = v.getAttribute('title');
      if (v.scrollWidth > v.clientWidth) out.over.push(v.textContent);
      const b = ks[i + 1];
      if (!b) return;
      const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
      if (Math.abs(ra.top - rb.top) > 2) return;
      const rg = document.createRange(); rg.selectNodeContents(v);
      out.gaps.push([id, v.textContent.trim(), rb.left - rg.getBoundingClientRect().right]);
    });
  });
  return out;
}"""


@pytest.mark.parametrize("fonts", ("bloqueadas", "ancha"))
def test_large_figures_keep_clear_of_the_next_column(tmp_path, monkeypatch, fonts, new_page):
    """Captura del usuario: en «Imágenes», «17.232.705 B» quedaba pegada a «48.309 car.» de la
    columna de al lado. Con cifras grandes en imágenes, precio de API y cuota, a 1440, 1280 y
    1024 px, ninguna cifra desborda su columna, entre la tinta de una y la columna siguiente
    quedan al menos 12 px y el valor exacto sigue en el `title`."""
    _cost_and_image_log(tmp_path, monkeypatch)
    extra = {
        "images": {"n": 45, "bytes": 17_232_705, "chars_returned": 48_309},
        "quota": {
            "five_hour": {"status": "calibrated", "points": 9, "a_pct": 100.0, "b_pct": 100.0},
            "seven_day": {"status": "calibrated", "points": 9, "a_pct": 88.8, "b_pct": 100.0},
            "has_aggregates": True,
            "command": "local-delegate recompute-cost",
        },
    }

    def _inject(path):
        response = path.fetch()
        data = response.json()
        data.update(extra)
        data["cost"]["T"] = 1_234_567_890
        path.fulfill(response=response, body=json.dumps(data))

    measured = {}
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        for width in (1440, 1280, 1024):
            page = new_page(browser, viewport={"width": width, "height": 900})
            _before_loading(page, fonts)
            page.route(re.compile(r"/api/stats(\?|$)"), _inject)
            page.goto(server.url)
            page.wait_for_selector("#imagesBody .kstat")
            page.wait_for_selector("#quotaBody .kstat")
            _after_loading(page, fonts)
            measured[width] = page.evaluate(_KSTAT_GAPS)
            page.close()
        browser.close()
    metrics._FILE_CACHE.clear()
    for width, m in measured.items():
        assert not m["over"], (width, "cifras que desbordan su columna", m["over"])
        tight = [g for g in m["gaps"] if g[2] < 12]
        assert not tight, (width, "cifras pegadas a la columna de al lado", tight)
        assert "17.232.705 B" in m["titles"].values(), (width, m["titles"])
        assert "1.234.567.890 tok" in m["titles"].values(), (width, m["titles"])


# --- Etiquetas legibles, tipografía, simetría de los KPIs y la tarjeta Sistema -----------------

# Claves internas tal como llegan del log y de la API, y una desconocida para el respaldo.
_RAW_HOOKS = {
    "enabled": True,
    "log": "hooks.jsonl",
    "exists": True,
    "total": 60,
    "suggested": 20,
    "rate": 1 / 3,
    "by_category": [
        {"category": "read", "suggested": 8, "total": 30},
        {"category": "shell", "suggested": 6, "total": 10},
        {"category": "extract", "suggested": 4, "total": 5},
        {"category": "sin categoría", "suggested": 0, "total": 10},
        {"category": "odd_new_key", "suggested": 2, "total": 5},
    ],
    "by_event": [],
    "by_day": [],
    "read_total": 30,
    # Valores nuevos y viejos mezclados (REQ-009): los viejos se pintan con la misma etiqueta.
    "by_reason": [
        {"reason": "suggested", "total": 8},
        {"reason": "acotada", "total": 6},
        {"reason": "code", "total": 5},
        {"reason": "pequeno", "total": 4},
        {"reason": "foreign_mcp", "total": 4},
        {"reason": "reason_that_does_not_exist", "total": 3},
    ],
    "by_ext": [],
}
_SYSTEM = {
    "ram": {"used_gb": 13.4, "total_gb": 31.1, "free_gb": 17.7, "pct": 43},
    "vram": {"used_mb": 8908, "total_mb": 16311, "pct": 54.6, "gpu_util_pct": 68},
    "processes": [{"pid": 4242, "name": "llama-server.exe", "ram_mb": 7640, "vram_mb": 8420}],
    "platform": "win32",
    "origin": "local",
    "host": "127.0.0.1:9292",
}


def _json(body):
    return lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(body)
    )


def _raw_clients(path):
    """`/api/stats` real con un desglose por cliente que trae claves internas."""
    response = path.fetch()
    data = response.json()
    row = {"calls": 1, "backend_calls": 1, "tokens_net": 10, "tokens_saved": 10}
    data["by_client"] = [
        {**row, "client": "claude-code"},
        {**row, "client": "codex-mcp-client"},
        {**row, "client": "unknown"},
        {**row, "client": "new_client"},
    ]
    path.fulfill(response=response, body=json.dumps(data))


def _full_page(pw, url, width=1366, theme="dark", fonts="bloqueadas", locale="es-ES"):
    browser = _browser(pw)
    # `locale` explícito (REQ-043): el panel elige idioma por el navegador, no por la variable.
    page = browser.new_page(viewport={"width": width, "height": 1000}, locale=locale)
    page.add_init_script(f"try{{localStorage.setItem('ld-theme','{theme}')}}catch(e){{}}")
    _before_loading(page, fonts)
    page.route(re.compile(r"/api/hooks(\?|$)"), _json(_RAW_HOOKS))
    page.route(re.compile(r"/api/system(\?|$)"), _json(_SYSTEM))
    page.route(re.compile(r"/api/stats(\?|$)"), _raw_clients)
    page.goto(url)
    page.wait_for_selector("#hooksBody tbody tr")
    page.wait_for_selector("#clientsBody tbody tr")
    page.wait_for_selector("#costBody tbody tr")
    page.wait_for_function("() => document.getElementById('metersBody').innerText.includes('GiB')")
    _after_loading(page, fonts)
    return browser, page


_FIRST_COLUMNS = """() => {
  const ids = ['hooksBody', 'clientsBody', 'costBody'];
  return ids.flatMap(id => [...document.querySelectorAll('#' + id + ' tbody tr td:first-child')]
    .map(td => td.innerText.trim()));
}"""


def test_no_table_shows_internal_keys(tmp_path, monkeypatch):
    """La primera columna de las tablas de hooks, clientes y coste dice etiquetas legibles: ni
    guiones bajos ni minúscula inicial. Una clave desconocida sale humanizada, no cruda. Los nombres
    de modelo (primera columna del coste) ya empiezan en mayúscula; los de proceso y tool no pasan
    por aquí (son nombres propios)."""
    _cost_and_image_log(tmp_path, monkeypatch)
    with PanelServer() as server, sync_playwright() as pw:
        browser, page = _full_page(pw, server.url)
        cells = page.evaluate(_FIRST_COLUMNS)
        effort = page.inner_text("#costBody tbody tr td:nth-child(3)")
        thread = page.inner_text("#costBody tbody tr td:nth-child(2)")
        browser.close()
    metrics._FILE_CACHE.clear()
    assert len(cells) == 5 + 6 + 4 + 1, cells  # guarda: llegaron todas las filas
    bad = [c for c in cells if "_" in c or not c[:1].isupper()]
    assert not bad, bad
    for expected in (
        "Lectura",
        "Shell",
        "Extracción",
        "Sin categoría",
        "Avisó",
        "Lectura acotada",
        "Código",
        "Pequeño",
        "Por otro MCP",
        "Claude Code",
        "Codex",
        "Desconocido",
    ):
        assert expected in cells, (expected, cells)
    # El respaldo: la clave desconocida, sin guiones bajos y con mayúscula.
    assert "Odd new key" in cells
    assert "Reason that does not exist" in cells
    assert "New client" in cells
    assert thread == "Subagente"
    assert effort == "Sin dato"


_TABLE_TYPOGRAPHY = """() => {
  const style = el => { const s = getComputedStyle(el); return s.fontFamily + '|' + s.fontSize; };
  const tables = [...document.querySelectorAll('table')].filter(t => t.querySelector('tbody td'));
  return tables.map(t => ({
    id: t.id || t.closest('.card').querySelector('h2').textContent,
    first: style(t.querySelector('tbody td:first-child')),
    header: t.querySelector('thead th') ? style(t.querySelector('thead th')) : null,
  }));
}"""


def test_all_tables_share_typography_per_column(tmp_path, monkeypatch):
    """Primera columna y cabecera con la misma familia y tamaño en todas las tablas del panel,
    también la de procesos de Sistema (antes en 12 px)."""
    _cost_and_image_log(tmp_path, monkeypatch)
    with PanelServer() as server, sync_playwright() as pw:
        browser, page = _full_page(pw, server.url)
        page.wait_for_selector("#procTable tbody td")
        tables = page.evaluate(_TABLE_TYPOGRAPHY)
        browser.close()
    metrics._FILE_CACHE.clear()
    assert len(tables) >= 6, tables  # procesos, coste, actividad, clientes y las dos de hooks
    assert len({t["first"] for t in tables}) == 1, tables
    assert len({t["header"] for t in tables if t["header"]}) == 1, tables


def test_the_hooks_note_is_in_the_dialog(tmp_path, monkeypatch):
    """El párrafo de «los hooks sugieren» ya no está en la tarjeta: lo abre su ⓘ."""
    _cost_and_image_log(tmp_path, monkeypatch)
    with PanelServer() as server, sync_playwright() as pw:
        browser, page = _full_page(pw, server.url)
        body = page.inner_text("#hooksBody")
        paragraphs = page.evaluate(
            "() => document.querySelectorAll('#hooksBody p, #hooksBody .nota').length"
        )
        page.click("#hooksInfo")
        title = page.inner_text("#infoDlgTitle")
        visible = page.inner_text("#dlgHooks")
        hidden = page.evaluate("() => document.getElementById('dlgCost').hidden")
        browser.close()
    metrics._FILE_CACHE.clear()
    assert "sugieren" not in body
    assert paragraphs == 0
    assert title == "Sugerencias de los hooks"
    assert "Los hooks sugieren; delegar lo decides tú." in visible
    assert hidden  # el diálogo enseña solo las secciones de su grupo


# Por tarjeta de la fila de KPIs: dónde empieza la cifra y cuánto mide el bloque del título,
# relativo a la propia tarjeta (a 400 px van apiladas, una por fila).
_KPI_SYMMETRY = """() => [...document.querySelectorAll('#kpis > .card')].map(card => {
  const c = card.getBoundingClientRect();
  return {
    lbl: card.querySelector('.k-lbl').textContent.trim(),
    figure: Math.round(card.querySelector('.k-val').getBoundingClientRect().top - c.top),
    title: Math.round(card.querySelector('.k-top').getBoundingClientRect().height),
    hint: Math.round(card.querySelector('.k-hint').getBoundingClientRect().height),
    text: card.querySelector('.k-val').innerText + ' ' + card.querySelector('.k-hint').innerText,
  };
})"""

# Un decimal con punto («0.0», «13.4»): un punto seguido de uno o dos dígitos y nada más. El punto
# de miles (1.514) lleva tres dígitos detrás y no cuenta.
_DECIMAL_WITH_DOT = re.compile(r"\d\.\d{1,2}(?!\d)")


@pytest.mark.parametrize("fonts", FONT_STATES)
def test_the_kpi_row_is_symmetric_and_uses_decimal_comma(tmp_path, monkeypatch, fonts):
    """A 1280, 1366, 1440 y 400 px, en los dos temas y con cualquier fuente: misma altura del
    título, la cifra empieza a la misma altura en todas las tarjetas, la pista ocupa lo mismo y
    ningún número usa punto decimal."""
    _cost_and_image_log(tmp_path, monkeypatch)
    results = {}
    with PanelServer() as server, sync_playwright() as pw:
        for width in (1280, 1366, 1440, 400):
            for theme in ("dark", "light"):
                browser, page = _full_page(pw, server.url, width, theme, fonts)
                results[(width, theme)] = page.evaluate(_KPI_SYMMETRY)
                browser.close()
    metrics._FILE_CACHE.clear()
    for key, cards in results.items():
        assert len(cards) == 6, (key, cards)
        figures = [t["figure"] for t in cards]
        assert max(figures) - min(figures) <= 2, (key, cards)
        assert len({t["title"] for t in cards}) == 1, (key, cards)
        hints = [t["hint"] for t in cards]
        assert max(hints) - min(hints) <= 1, (key, cards)
        for t in cards:
            assert not _DECIMAL_WITH_DOT.search(t["text"]), (key, t)
    # La pista de «Delegaciones» es una frase corta; el desglose va al tooltip.
    delegations = next(t for t in results[(1366, "dark")] if "Delegaciones" in t["lbl"])
    assert "trocear" not in delegations["text"]
    assert "llamada" in delegations["text"]


def test_system_shows_the_gpu_load_as_a_bar(tmp_path, monkeypatch):
    """La cabecera de Sistema ya no lleva «GPU 68%»: la carga es una fila con barra, entre la RAM y
    la VRAM, y todas las cifras van con coma decimal y espacio antes de %."""
    _cost_and_image_log(tmp_path, monkeypatch)
    with PanelServer() as server, sync_playwright() as pw:
        browser, page = _full_page(pw, server.url)
        header = page.evaluate(
            "() => [...document.querySelectorAll('.panel-h')]"
            ".find(h => h.querySelector('h2').textContent === 'Sistema').innerText"
        )
        rows = page.evaluate(
            "() => [...document.querySelectorAll('#metersBody .meter-lbl')].map(e => e.innerText)"
        )
        bars = page.evaluate("() => document.querySelectorAll('#metersBody .meter').length")
        browser.close()
    metrics._FILE_CACHE.clear()
    assert "GPU" not in header and "%" not in header, header
    assert len(rows) == 3 and bars == 3, rows
    assert rows[1].upper().startswith("CARGA DE LA GPU"), rows
    assert "68 %" in rows[1]
    assert "13,4 / 31,1 GiB · 43 %" in rows[0]
    assert "55 %" in rows[2]  # 54,6 redondeado, sin punto decimal
    for f in rows:
        assert not _DECIMAL_WITH_DOT.search(f), f


def test_the_range_selector_arrow_does_not_move_on_hover(panel, new_page):
    """`.btn:hover` cambiaba el atajo `background` y borraba la flecha (un `background-image`)."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(url)
        image = "() => getComputedStyle(document.getElementById('range')).backgroundImage"
        idle = page.evaluate(image)
        page.hover("#range")
        on_top = page.evaluate(image)
        page.focus("#range")
        focus = page.evaluate(image)
        browser.close()
    assert "gradient" in idle
    assert on_top == idle
    assert focus == idle


_SPARK_AND_HINT = """() => {
  const hero = document.querySelector('#kpis .hero');
  const canvas = hero.querySelector('.spark canvas').getBoundingClientRect();
  const range = document.createRange();
  range.selectNodeContents(hero.querySelector('.k-hint'));
  const text = range.getBoundingClientRect();
  const lines = [...document.querySelectorAll('#kpis .k-lbl')].map(l => {
    const t = l.querySelector('.k-lbl-t'), card = l.closest('.card').getBoundingClientRect();
    const info = l.querySelector('.info');
    return {lbl: t.textContent.trim(), title: l.getAttribute('title'),
      height: Math.round(l.getBoundingClientRect().height),
      clipped: t.scrollWidth > t.clientWidth,
      infoInside: !info || info.getBoundingClientRect().right <= card.right};
  });
  return {canvasTop: canvas.top, canvasHeight: canvas.height, textBottom: text.bottom, lines};
}"""


@pytest.mark.parametrize("fonts", FONT_STATES)
def test_the_hero_line_does_not_overlap_its_hint(tmp_path, monkeypatch, fonts):
    """La línea del hero cruzaba «bruto … − devuelto …». La caja del gráfico empieza por debajo
    del texto de la pista, en los cuatro anchos y los dos temas. El título de cada KPI va en UNA
    línea con cualquier fuente (si no cabe se recorta con «…», el ⓘ sigue dentro de la tarjeta y
    el título entero queda en `title`); que quepa SIN recortar solo se exige a 1366 px y más con
    Inter cargada de verdad, porque con otra fuente lo que se mide es el entorno (lo cazó el CI:
    en ubuntu la de reserva es más ancha)."""
    _cost_and_image_log(tmp_path, monkeypatch)
    measurements = {}
    with PanelServer() as server, sync_playwright() as pw:
        for width in (1280, 1366, 1440, 400):
            for theme in ("dark", "light"):
                browser, page = _full_page(pw, server.url, width, theme, fonts)
                measurements[(width, theme)] = page.evaluate(_SPARK_AND_HINT)
                measurements[(width, theme)]["inter"] = page.evaluate(_INTER_LOADED)
                browser.close()
    metrics._FILE_CACHE.clear()
    for key, m in measurements.items():
        assert m["canvasHeight"] > 0, (key, m)  # guarda: el gráfico se pintó
        assert m["canvasTop"] >= m["textBottom"], (key, m)
        for line in m["lines"]:
            assert line["height"] <= 24, (key, line)  # una línea (~19 px); dos son ~35
            assert line["title"] == line["lbl"], (key, line)
            assert line["infoInside"], (key, line)
        if fonts == "bloqueadas" or fonts == "ancha":
            assert not m["inter"], (key, "la fuente tenía que estar bloqueada")
        if m["inter"] and key[0] >= 1366:
            assert not any(x["clipped"] for x in m["lines"]), (key, m["lines"])


def test_backend_and_in_flight_speak_spanish(tmp_path, monkeypatch, new_page):
    """Estados de modelo con mayúscula inicial, «Trozo 9/14», «· 39.110 car.» y «peticiones» /
    «caché» en el rendimiento del backend: nada en minúscula de máquina ni en inglés."""
    _cost_and_image_log(tmp_path, monkeypatch)
    backend = {
        "available": True,
        "running": [{"model": "model-b", "state": "ready"}],
        "running_ok": True,
        "models_stale": False,
        "cause": None,
        "label": None,
        "detail": None,
        "origin": "local",
        "host": "127.0.0.1:9292",
        "models": [
            {"id": "model-a", "status": "unloaded"},
            {"id": "model-b", "status": "loaded"},
        ],
    }
    in_flight = {
        "inflight": [
            {
                "id": "1:1",
                "tool": "local_translate",
                "model": "model-a",
                "source": "path",
                "chars_in": 39110,
                "backend": "local",
                "elapsed_s": 13.4,
                "chunks": 14,
                "chunk": 9,
            }
        ],
        "count": 1,
        "last_event_ts": datetime.now(UTC).isoformat(),
        "now": datetime.now(UTC).isoformat(),
    }
    performance = {
        "available": True,
        "stats": {
            "total_requests": 1284,
            "gen_histogram": {"p50": 61.4, "p95": 48.2},
            "prompt_histogram": {"p50": 1840.5, "p95": 1210.7},
            "total_input_tokens": 486320,
            "total_output_tokens": 138940,
            "total_cache_tokens": 214880,
        },
    }
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.route(re.compile(r"/api/backend(\?|$)"), _json(backend))
        page.route(re.compile(r"/api/inflight(\?|$)"), _json(in_flight))
        page.route(re.compile(r"/api/backend/stats(\?|$)"), _json(performance))
        page.goto(server.url)
        page.wait_for_selector("#inflightBody .chunkchip")
        page.wait_for_function("() => document.getElementById('bstatsHead').textContent")
        m = page.evaluate(
            """() => ({
              states: [...document.querySelectorAll('#modelsBody .mstate')].map(e => e.textContent),
              inFlight: document.getElementById('inflightBody').textContent,
              header: document.getElementById('bstatsHead').textContent,
              performance: document.getElementById('backendStats').textContent,
            })"""
        )
        browser.close()
    metrics._FILE_CACHE.clear()
    assert m["states"], m  # guarda: hay filas de modelos
    assert all(e[:1].isupper() for e in m["states"]), m["states"]
    assert "Trozo 9/14" in m["inFlight"], m["inFlight"]
    assert "· 39.110 car." in m["inFlight"], m["inFlight"]
    assert "chars" not in m["inFlight"]
    assert "1.284 peticiones" in m["header"], m["header"]
    assert "caché" in m["performance"] and "cache " not in m["performance"], m["performance"]


def _inflight_row(chunk, chunks, chars, state, **extra):
    return {
        "id": f"1:{chars}",
        "tool": "local_summarize",
        "model": "gemma4-26b-a4b",
        "source": "path",
        "chars_in": chars,
        "backend": "remote",
        "elapsed_s": 115.4,
        "chunks": chunks,
        "chunk": chunk,
        "state": state,
        **extra,
    }


# The capture of issue #547: two at the backend and three waiting for a place between chunks.
IN_FLIGHT_547 = [
    _inflight_row(2, 3, 94745, "running"),
    _inflight_row(2, 4, 118284, "running"),
    _inflight_row(2, 3, 94825, "queued", local_wait="slot", wait_s=41.2),
    _inflight_row(2, 3, 83193, "queued", local_wait="slot", wait_s=8.6),
    _inflight_row(
        1,
        4,
        95006,
        "queued",
        local_wait="turn",
        wait_s=113.0,
        queue_position=2,
        turn_in_use=["qwen36-35b-a3b"],
    ),
]

_INFLIGHT_LINES = """() => [...document.querySelectorAll('#inflightBody .ifrow')].map(row => {
  const meta = row.querySelector('.ifmeta').getBoundingClientRect();
  const chips = row.querySelector('.ifchips').getBoundingClientRect();
  const status = row.querySelector('.ifchips > .chunkchip');
  return {text: row.innerText, height: Math.round(row.getBoundingClientRect().height),
          metaHeight: meta.height, metaRight: Math.round(meta.right),
          metaMiddle: meta.top + meta.height / 2, boxMiddle: chips.top + chips.height / 2,
          boxBottom: chips.bottom, metaTop: meta.top,
          body: document.getElementById('inflightBody').clientWidth,
          model: Math.round(row.querySelector('.badge.model').getBoundingClientRect().width),
          modelCut: (m => m.scrollWidth > m.clientWidth + 1)(row.querySelector('.badge.model')),
          clipped: [...row.querySelectorAll('.ifchips > *')].some(e => e.getBoundingClientRect().right > chips.right + 1),
          statusCut: status ? status.scrollWidth > status.clientWidth + 1 : null};
})"""


# WCAG contrast of each chip's text and of the time column against what is really behind them (the
# chip's own tint over the card), with the row's opacity applied: the text the eye reads.
_INFLIGHT_RATIOS = """() => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', {willReadFrequently: true});
  const rgba = c => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = c;
    cx.fillRect(0, 0, 1, 1); const d = cx.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (top, bot) => top.slice(0, 3).map((v, i) => v * top[3] + bot[i] * (1 - top[3]));
  const lum = c => { const f = v => { v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  let card = document.getElementById('inflightBody');
  while (card && rgba(getComputedStyle(card).backgroundColor)[3] === 0) card = card.parentElement;
  const panel = rgba(getComputedStyle(card).backgroundColor).slice(0, 3);
  return [...document.querySelectorAll('#inflightBody .ifrow')].flatMap(row => {
    const op = parseFloat(getComputedStyle(row).opacity);
    const eff = c => c.map((v, i) => v * op + panel[i] * (1 - op));
    return [...row.querySelectorAll('.ifchips > *, .ifmeta')].map(el => {
      const st = getComputedStyle(el);
      const bg = over(rgba(st.backgroundColor), panel);
      return [el.textContent.trim(), Math.round(ratio(eff(over(rgba(st.color), bg)), eff(bg)) * 100) / 100];
    });
  });
}"""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_inflight_text_is_legible_in_light_and_dark(tmp_path, monkeypatch, new_page, theme):
    """Issue #551: the text of every «En curso» chip and of the time column reaches 4.5:1 (WCAG
    AA, small text) in both themes, queued rows included: they are told apart by their dot and
    outlined chips, not by fading the text.

    Positive control: with main's `.ifrow.queued{opacity:.72}` back, or the chips coloured with
    the bare accents (`--violet`) in the light theme, the ratio assert fails.
    """
    _cost_and_image_log(tmp_path, monkeypatch)
    in_flight = {
        "inflight": IN_FLIGHT_547,
        "count": len(IN_FLIGHT_547),
        "last_event_ts": datetime.now(UTC).isoformat(),
        "now": datetime.now(UTC).isoformat(),
    }
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, viewport={"width": 1366, "height": 1000}, color_scheme=theme)
        page.add_init_script(f"try{{localStorage.setItem('ld-theme','{theme}')}}catch(e){{}}")
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.route(re.compile(r"/api/inflight(\?|$)"), _json(in_flight))
        page.goto(server.url)
        page.wait_for_function(
            "() => document.querySelectorAll('#inflightBody .ifrow').length === 5"
        )
        shown_theme = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
        ratios = page.evaluate(_INFLIGHT_RATIOS)
        browser.close()
    metrics._FILE_CACHE.clear()
    assert shown_theme == theme  # guard: the theme under test is the one drawn
    assert len(ratios) == 5 * 5, ratios  # guard: four chips and the time column, five rows
    low = [(text, r) for text, r in ratios if r < 4.5]
    assert not low, low


_ACTIVITY_RATIOS = (
    _INFLIGHT_RATIOS.replace(
        "document.querySelectorAll('#inflightBody .ifrow')",
        "document.querySelectorAll('#activity tbody tr')",
    )
    .replace(
        "row.querySelectorAll('.ifchips > *, .ifmeta')",
        "row.querySelectorAll('.badge, .src, .org')",
    )
    .replace("document.getElementById('inflightBody')", "document.getElementById('activity')")
)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_activity_badge_text_is_legible_in_light_and_dark(tmp_path, monkeypatch, new_page, theme):
    """Issue #551: the same chips in «Actividad reciente» (tool, model, input, compute), the muted
    ones included (`inline` input, unknown compute), reach 4.5:1 in both themes.

    Positive control: with `.src.inline` back on the bare `--mut`, the light theme fails.
    """
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    lines = [json.loads(line) for line in _events(4).splitlines()]
    lines[1].update(source="inline")
    lines[2].update(source="inline", backend=None)
    lines[3].update(backend="remote")
    (tmp_path / f"usage-{datetime.now(UTC):%Y%m}.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in lines), encoding="utf-8"
    )
    metrics._FILE_CACHE.clear()
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, viewport={"width": 1366, "height": 1000}, color_scheme=theme)
        page.add_init_script(f"try{{localStorage.setItem('ld-theme','{theme}')}}catch(e){{}}")
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(server.url)
        page.wait_for_function("() => document.querySelectorAll('#activity tbody tr').length === 4")
        ratios = page.evaluate(_ACTIVITY_RATIOS)
        browser.close()
    metrics._FILE_CACHE.clear()
    texts = {text.lower() for text, _ in ratios}
    assert {"inline", "path"} <= texts, texts  # guard: both inputs drawn
    assert len(ratios) == 4 * 4, ratios  # guard: four chips in each of the four rows
    low = [(text, r) for text, r in ratios if r < 4.5]
    assert not low, low


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_inflight_rows_keep_time_and_chars_on_one_line(tmp_path, monkeypatch, new_page, theme):
    """Issue #547: every «En curso» row, queued ones included (the turn one, the longest, too),
    is ONE line of the same height when the card has room (1366 px among them), with time and
    characters beside the chips and the same right edge, however wide the numbers; in a narrower
    card every row is the same two lines, chips above and time below. The queued status chip
    («Espera 1/4 · 1 min 53 s») is never cut, and no «#2» or «esperando turno…» shows as
    text.

    Positive control: with `.ifchips{flex-wrap:wrap}` the queued rows take two lines and the height
    assert fails; with the old `.ifrow{flex-wrap:wrap}`, the time and characters drop below the
    chips and the `metaMiddle` assert fails.
    """
    _cost_and_image_log(tmp_path, monkeypatch)
    in_flight = {
        "inflight": IN_FLIGHT_547,
        "count": len(IN_FLIGHT_547),
        "last_event_ts": datetime.now(UTC).isoformat(),
        "now": datetime.now(UTC).isoformat(),
    }
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, viewport={"width": 1366, "height": 1000}, color_scheme=theme)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.route(re.compile(r"/api/inflight(\?|$)"), _json(in_flight))
        page.goto(server.url)
        page.wait_for_function(
            "() => document.querySelectorAll('#inflightBody .ifrow').length === 5"
        )
        # Desktop widths, the 1280 of the issue's capture among them: the card's width moves the
        # point where the chips run out of room.
        by_width = {}
        for width in range(1000, 1601, 4):
            page.set_viewport_size({"width": width, "height": 1000})
            by_width[width] = page.evaluate(_INFLIGHT_LINES)
        browser.close()
    metrics._FILE_CACHE.clear()
    for width, rows in by_width.items():
        assert len(rows) == 5, (width, rows)  # guard: the five rows were drawn
        for row in rows:
            assert row["metaHeight"] <= 22, (width, row)  # one line (~17 px); two are ~34
            if row["body"] >= 610:  # room for one line: the time beside the chips
                assert abs(row["metaMiddle"] - row["boxMiddle"]) <= 3, (width, row)
            else:  # a narrow card: the time under the chips, in every row alike
                assert row["metaTop"] >= row["boxBottom"] - 1, (width, row)
            assert row["statusCut"] is False, (width, row)  # the status chip reads whole
            assert row["clipped"] is False, (width, row)  # no chip hidden past the box
        # The model chip has one width in every row: it is cut (if at all) the same everywhere.
        assert len({row["model"] for row in rows}) == 1, (width, rows)
        assert len({row["metaRight"] for row in rows}) == 1, (width, rows)
        # One line each: the same height for all, processing and queued alike.
        assert len({row["height"] for row in rows}) == 1, (width, rows)
    assert by_width[1368][0]["body"] >= 610, by_width[1368][0]  # 1366 px is the one-line case
    # The catalogue's longest name («gemma4-26b-a4b») whole in every row, at 1366 px and above.
    for width, rows in by_width.items():
        assert not any(row["modelCut"] for row in rows), (width, rows)
    assert all("gemma4-26b-a4b" in row["text"] for row in by_width[1368]), by_width[1368]
    queued = [row["text"] for row in by_width[1368][2:]]
    assert [t.splitlines()[2] for t in queued] == [
        "Espera 2/3 · 41 s",
        "Espera 2/3 · 9 s",
        "Espera 1/4 · 1 min 53 s",
    ], queued
    assert not any("#2" in t or "esperando turno" in t for t in queued), queued


def _long_name_row(tool, model, chars, state, **extra):
    return _inflight_row(3, 7, chars, state, tool=tool, model=model, **extra)


IN_FLIGHT_LONG_NAMES = [
    _long_name_row("local_summarize", "qwen36-35b-a3b-vision", 94745, "running"),
    _long_name_row("local_extract", "gemma4-26b-a4b-long-custom", 118284, "running", host="mac-1"),
    _long_name_row(
        "local_translate", "gemma4-26b-a4b-long-custom", 83193, "running", part=2, parts=3
    ),
    _long_name_row(
        "local_summarize",
        "gemma4-26b-a4b-long-custom",
        94825,
        "queued",
        local_wait="slot",
        wait_s=41,
    ),
    _long_name_row(
        "local_lint_summary",
        "qwen36-35b-a3b-vision",
        95006,
        "queued",
        local_wait="turn",
        wait_s=113,
    ),
]

_INFLIGHT_OVERLAP = """() => [...document.querySelectorAll('#inflightBody .ifrow')].map(row => {
  const box = row.getBoundingClientRect();
  const meta = row.querySelector('.ifmeta').getBoundingClientRect();
  const chips = [...row.querySelectorAll('.ifchips > *')];
  const cut = chips.some(e => e.scrollWidth > e.clientWidth + 1);
  const outside = chips.some(e => e.getBoundingClientRect().right > box.right + 1);
  // A chip on the first line (the meta's band) must end before the time starts.
  const overlap = chips.some(e => { const r = e.getBoundingClientRect();
    return r.top < meta.bottom && r.bottom > meta.top && r.right > meta.left + 1 && r.left < meta.right; });
  return {text: row.innerText, cut, outside, overlap, metaRight: Math.round(meta.right),
          metaWide: meta.width, body: document.getElementById('inflightBody').clientWidth,
          pageOverflow: document.documentElement.scrollWidth > window.innerWidth};
})"""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_inflight_rows_with_long_names_are_not_cut_or_overlapping(
    tmp_path, monkeypatch, new_page, theme
):
    """REQ-103 (T94): long model names (`gemma4-26b-a4b-long-custom`), several tools at once, chunked
    calls («Trozo 3/7 · dividido en 3 · parte 2») and queued ones never cut a chip nor run under the
    time; the time stays on the right with one right edge; at a wide monitor the card is clearly
    wider than the old 1280 px page cap and every row is one line.

    Positive control: with the old fixed model width (`width:calc(14ch + 14px)`) or the old
    `.ifchips{overflow:hidden;flex-wrap:nowrap}` the `cut` assert fails; with `.wrap{max-width:1280px}`
    the wide-card assert fails.
    """
    _cost_and_image_log(tmp_path, monkeypatch)
    in_flight = {
        "inflight": IN_FLIGHT_LONG_NAMES,
        "count": len(IN_FLIGHT_LONG_NAMES),
        "last_event_ts": datetime.now(UTC).isoformat(),
        "now": datetime.now(UTC).isoformat(),
    }
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, viewport={"width": 1366, "height": 1000}, color_scheme=theme)
        page.add_init_script(f"try{{localStorage.setItem('ld-theme','{theme}')}}catch(e){{}}")
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.route(re.compile(r"/api/inflight(\?|$)"), _json(in_flight))
        page.goto(server.url)
        page.wait_for_function(
            "() => document.querySelectorAll('#inflightBody .ifrow').length === 5"
        )
        by_width = {}
        for width in (390, 800, 1366, 2560):
            page.set_viewport_size({"width": width, "height": 1000})
            by_width[width] = page.evaluate(_INFLIGHT_OVERLAP)
        browser.close()
    metrics._FILE_CACHE.clear()
    for width, rows in by_width.items():
        assert len(rows) == 5, (width, rows)  # guard: the five rows were drawn
        for row in rows:
            assert row["cut"] is False, (width, row)
            assert row["outside"] is False, (width, row)
            assert row["overlap"] is False, (width, row)
            assert row["pageOverflow"] is False, (width, row)
        assert len({row["metaRight"] for row in rows}) == 1, (width, rows)
        for row in rows:
            assert (
                "gemma4-26b-a4b-long-custom" in row["text"]
                or "qwen36-35b-a3b-vision" in row["text"]
            )
    assert by_width[2560][0]["body"] >= 800, by_width[2560][0]  # was 615 at the old cap


def test_the_input_origin_legend_is_in_spanish(panel, new_page):
    """«path»/«inline» pasan a «Por ruta (path)» y «Texto en línea (inline)»; el centro dice «por
    ruta». Se lee del gráfico de Chart.js: la leyenda se pinta en el canvas."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(url)
        page.wait_for_function("() => state.charts && state.charts.srcDonut")
        m = page.evaluate(
            """() => ({labels: state.charts.srcDonut.data.labels,
                       center: state.charts.srcDonut.options.plugins.centerText.sub})"""
        )
        browser.close()
    assert m["labels"] == ["Por ruta (path)"], m  # el log de `panel` es todo por path
    assert m["center"] == "por ruta"


def test_there_is_no_longer_a_card_for_where_the_compute_ran(panel, new_page):
    """Se quitó: el backend es fijo por instalación y el donut siempre daba 100 % de un lado. La
    columna de origen de la actividad sigue, con etiqueta legible."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(url)
        page.wait_for_selector("#activity tbody tr .org")
        m = page.evaluate(
            """() => ({
              donut: !!document.getElementById('originDonut'),
              titles: [...document.querySelectorAll('h2')].map(h => h.textContent),
              origin: document.querySelector('#activity tbody tr .org').textContent,
              row: getComputedStyle(document.getElementById('modelBar').closest('.grid'))
                .gridTemplateColumns.split(' ').length,
            })"""
        )
        browser.close()
    assert not m["donut"]
    assert "Dónde corrió el cómputo" not in m["titles"]
    assert m["origin"] == "Local"
    assert m["row"] == 2  # la fila de donuts queda en dos columnas, sin hueco


@pytest.mark.skipif(
    os.environ.get("CI") != "true", reason="solo aplica al CI, que sí instala el navegador"
)
def test_in_CI_this_module_can_NOT_be_skipped():
    """La guarda de «esto llegó a comprobar algo».

    Un módulo que se salta solo es cómodo en local y peligroso en el CI: si el paso que instala
    Chromium se rompe o se borra, los tests de arriba pasarían a saltarse y **nadie lo notaría** —
    verde para siempre sobre cero comprobaciones. Este test falla en ese caso.
    """
    with sync_playwright() as pw:
        browser = pw.chromium.launch()  # sin `_browser`: aquí un fallo debe ser rojo, no skip
        browser.close()


# --- Interruptor «Pruebas» (test-windows-out-of-metrics, REQ-016 y REQ-026) ----------------------


def test_the_tests_switch_requests_all_three_with_the_parameter(tmp_path, monkeypatch, new_page):
    """Empieza apagado; con una ventana abierta enseña el punto; su ⓘ dice cuántas filas quedan
    fuera; al pulsarlo, las tres peticiones llevan `include_tests=1` y el estado se recuerda."""
    from local_delegate import test_windows

    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", None)
    now = datetime.now(UTC)
    test_window = {
        "ts": now.isoformat(timespec="seconds"),
        "tool": "local_extract",
        "model": "test-model",
        "source": "inline",
        "chars_in": 10,
        "chars_out": 5,
        "ok": True,
        "client": "mcp",
        "backend": "local",
    }
    (tmp_path / f"usage-{now:%Y%m}.jsonl").write_text(
        _events(4) + json.dumps(test_window) + "\n", encoding="utf-8"
    )
    # Abierta DESPUÉS de las filas: si no, taparía la última fila real del mismo segundo.
    opened = test_windows.start(tmp_path, "en vivo", now=now + timedelta(seconds=5))
    metrics._FILE_CACHE.clear()
    requested: list[str] = []
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser, viewport={"width": 1440, "height": 1000})
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.on("request", lambda r: requested.append(r.url) if "/api/" in r.url else None)
        page.goto(server.url)
        page.wait_for_selector("#activity tbody tr")
        initial = page.evaluate(
            """() => ({on: document.getElementById('tests').classList.contains('on'),
                       pressed: document.getElementById('tests').getAttribute('aria-pressed'),
                       dot: document.getElementById('testsDot').checkVisibility()})"""
        )
        page.click("#testsInfo")
        text_off = page.inner_text("#dlgTests")
        code = page.evaluate(
            """() => {
              const mono = getComputedStyle(document.documentElement).getPropertyValue('--mono');
              const norm = f => f.replace(/["']/g, '').split(',').map(x => x.trim()).join(',');
              return [...document.querySelectorAll('#dlgTests code')].map(c => ({
                text: c.innerText.trim(),
                mono: norm(getComputedStyle(c).fontFamily) === norm(mono)}));
            }"""
        )
        page.keyboard.press("Escape")
        before = [u for u in requested if re.search(r"/api/(events|stats|hooks)\?", u)]
        requested.clear()
        with page.expect_response(lambda r: "/api/stats" in r.url and "include_tests=1" in r.url):
            page.click("#tests")
        page.wait_for_function(
            "() => document.getElementById('dlgTestsBody').innerText.includes('incluidas')"
        )
        after = [u for u in requested if re.search(r"/api/(events|stats|hooks)\?", u)]
        remembered = page.evaluate("() => localStorage.getItem('ld-tests')")
        enabled = page.evaluate("() => document.getElementById('tests').classList.contains('on')")
        browser.close()
    metrics._FILE_CACHE.clear()

    assert initial == {"on": False, "pressed": "false", "dot": True}
    assert "Fuera de las cifras: 1 fila de prueba" in text_off
    assert f"local-delegate test-window stop {opened.id}" in text_off
    # Los comandos y el id van como código, en la mono del panel; la fecha, legible.
    code_texts = [c["text"] for c in code]
    assert f"local-delegate test-window stop {opened.id}" in code_texts, code
    assert opened.id in code_texts
    assert code and all(c["mono"] for c in code), code
    assert "T" not in text_off.split(" desde ", 1)[1].split(".", 1)[0], text_off
    assert len(before) >= 3 and not any("include_tests" in u for u in before), before
    assert sorted(u.split("?")[0].rsplit("/", 1)[1] for u in after) == [
        "events",
        "hooks",
        "stats",
    ]
    assert all("include_tests=1" in u for u in after), after
    assert (remembered, enabled) == ("1", True)


# --- Idioma del panel (B4: REQ-020, REQ-025, REQ-026, REQ-032, REQ-034, REQ-043) ----------------
#
# El panel elige idioma por el NAVEGADOR (o por lo que el visitante eligió en el selector), nunca
# por el daemon: la suite corre con el proceso en español y aquí se abre en `en-US` para ver que
# todo, también lo que redacta el servidor, sale en inglés.

_CATALOG_DIR = Path(metrics.__file__).parents[1] / "resources" / "i18n"
_PLACEHOLDER = re.compile(r"\{[^{}]*\}")
_LETTERS = re.compile(r"[A-Za-zÀ-ÿ]")


def _catalog_from_disk(lang: str) -> dict[str, str]:
    """El catálogo leído de los ficheros, no de `i18n.catalog` (que un test puede mutar)."""
    merged: dict[str, str] = {}
    for path in sorted((_CATALOG_DIR / lang).glob("*.json")):
        merged.update(json.loads(path.read_text(encoding="utf-8")))
    return merged


def _fragments(text: str) -> set[str]:
    """Los trozos fijos de un texto del catálogo: sin marcadores, sin etiquetas y sin puntuación."""
    plain = re.sub(r"<[^>]*>", "\n", _PLACEHOLDER.sub("\n", text)).replace("&nbsp;", " ")
    parts = {p.strip(" ·.,;:()«»—–-") for p in plain.split("\n")}
    return {p for p in parts if len(_LETTERS.findall(p)) >= 3}


def _spanish_fragments() -> set[str]:
    """Lo que delataría el español en el panel: los trozos de cada texto del panel (y de las causas,
    que el servidor redacta para él) cuyo texto inglés es distinto, menos los que también usa algún
    texto inglés (`Backend`, `tok/s`)."""
    es, en = _catalog_from_disk("es"), _catalog_from_disk("en")
    prefixes = ("panel.", "mcp.failure.label.", "mcp.failure.detail.")
    english = set().union(*(_fragments(v) for k, v in en.items() if k.startswith(prefixes)))
    found: set[str] = set()
    for key, text in es.items():
        if key.startswith(prefixes) and en.get(key) != text:
            found |= _fragments(text) - english
    return found


def _spanish_leftovers(texts: list[str]) -> list[str]:
    """REQ-025: las cadenas del catálogo en español (distintas de su versión inglesa) que aparecen
    en el texto visible. Por palabra entera: «Modelo» no salta dentro de «Models»."""
    blob = "\n".join(texts)
    return sorted(
        frag
        for frag in _spanish_fragments()
        if re.search(r"(?<![\wÀ-ÿ])" + re.escape(frag) + r"(?![\wÀ-ÿ])", blob)
    )


# Todo lo que una persona puede leer: el texto del DOM (también el de los diálogos cerrados), los
# atributos visibles, el título de la pestaña, la descripción y lo que Chart.js pinta en el canvas.
_VISIBLE_TEXT = """() => {
  const out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const p = n.parentElement;
    if (!p || p.closest('script, style')) continue;
    const t = n.textContent.trim();
    if (t) out.push(t);
  }
  for (const el of document.querySelectorAll('[title], [aria-label], [data-tip]')) {
    for (const a of ['title', 'aria-label', 'data-tip']) {
      const v = el.getAttribute(a); if (v) out.push(v);
    }
  }
  out.push(document.title, document.querySelector('meta[name="description"]').content);
  for (const c of Object.values(state.charts || {})) {
    if (!c || !c.data) continue;
    (c.data.labels || []).forEach(l => out.push(String(l)));
    (c.data.datasets || []).forEach(d => { if (d.label) out.push(String(d.label)); });
    const center = c.options && c.options.plugins && c.options.plugins.centerText;
    if (center && center.sub) out.push(center.sub);
  }
  return out;
}"""

_LANG_STATE = """() => ({
  lang: document.documentElement.lang,
  title: document.title,
  description: document.querySelector('meta[name="description"]').content,
  selector: document.getElementById('lang').value,
  today: document.querySelector('#range option[value="today"]').textContent,
  range: document.getElementById('range').value,
  tests: document.getElementById('tests').getAttribute('aria-pressed'),
  kpi: [...document.querySelectorAll('#kpis .k-lbl-t')].map(e => e.textContent),
  pill: document.getElementById('backendPill').textContent,
  roles: [...document.querySelectorAll('#modelsBody .mrole:not(.fb)')].map(e => e.textContent),
  cause: state.view && state.view.last ? state.view.last.cause : null,
})"""

#: Causas en las que alguien contesta: el badge dice solo su etiqueta (`CAUSES_ANSWERING` del JS).
_ANSWERING = {"credential", "http_error", "invalid_response", "no_response"}


def _t(lang: str, key: str) -> str:
    return _catalog_from_disk(lang)["panel." + key]


def _down_badge(lang: str, cause: str) -> str:
    """El badge del backend caído, del catálogo: la etiqueta la redacta el servidor (D6)."""
    label = _catalog_from_disk(lang)["mcp.failure.label." + cause]
    return label if cause in _ANSWERING else _t(lang, "badge.down").replace("{label}", label)


def _lang_page(new_page, browser, url: str, **kwargs):
    page = new_page(browser, viewport={"width": 1440, "height": 1000}, **kwargs)
    page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
    return page


def _open_full(page, url: str, lang: str) -> dict:
    """Abre el panel con todas las tarjetas pintadas y espera al badge «caído» (segundo sondeo)."""
    page.route(re.compile(r"/api/hooks(\?|$)"), _json(_HOOKS))
    page.route(re.compile(r"/api/system(\?|$)"), _json(_SYSTEM))
    page.goto(url)
    page.wait_for_selector("#activity tbody tr")
    page.wait_for_selector("#costBody .kstat")
    page.wait_for_selector("#hooksBody table")
    # El badge pasa a «caído» en el segundo sondeo fallido (`backend_down`), ~2 s después.
    page.wait_for_function(
        "() => state.view && state.view.status === 'down' && state.view.last", timeout=15000
    )
    m = page.evaluate(_LANG_STATE)
    assert m["pill"] == _down_badge(lang, m["cause"]), m
    return m


@pytest.mark.parametrize(
    ("browser_locale", "expected"),
    [("es-ES", "es"), ("es-419", "es"), ("en-US", "en"), ("fr-FR", "en")],
)
def test_the_first_paint_follows_the_browser_language(panel, new_page, expected):
    """REQ-020: sin elección guardada, español si el navegador empieza por `es`; si no, inglés."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = _lang_page(new_page, browser, url)
        page.goto(url)
        page.wait_for_selector("#activity tbody tr")
        m = page.evaluate(_LANG_STATE)
        browser.close()
    assert m["lang"] == m["selector"] == expected
    assert m["title"] == _t(expected, "page.title")
    assert m["description"] == _t(expected, "page.description")
    assert m["today"] == _t(expected, "range.today")
    assert m["kpi"][0] == _t(expected, "kpi.saved.label")


@pytest.mark.parametrize("browser_locale", ["en-US"])
def test_the_selector_switches_without_reload_and_is_remembered(panel, new_page):
    """REQ-020: el selector cambia el panel sin recargar, no pierde el rango ni el interruptor, pide
    el refresco ya con `?lang=` (lo que redacta el servidor llega en el idioma nuevo) y se recuerda
    al volver (`ld-lang`)."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = _lang_page(new_page, browser, url)
        requests: list[str] = []
        page.on("request", lambda r: requests.append(r.url))
        before = _open_full(page, url, "en")
        page.select_option("#range", "7")
        page.click("#tests")
        page.wait_for_function(
            "() => document.getElementById('tests').getAttribute('aria-pressed') === 'true'"
        )
        requests.clear()
        page.select_option("#lang", "es")
        page.wait_for_function("() => document.documentElement.lang === 'es'")
        instant = page.evaluate(_LANG_STATE)
        # Lo que manda el servidor ya redactado (la causa del backend) llega con el refresco.
        page.wait_for_function(
            "w => document.getElementById('backendPill').textContent === w",
            arg=_down_badge("es", before["cause"]),
            timeout=15000,
        )
        stored = page.evaluate("() => localStorage.getItem('ld-lang')")
        page.reload()
        page.wait_for_selector("#activity tbody tr")
        after = page.evaluate(_LANG_STATE)
        browser.close()
    assert before["lang"] == "en" and before["pill"] == _down_badge("en", before["cause"])
    assert _down_badge("en", before["cause"]) != _down_badge("es", before["cause"])  # guarda
    assert instant["kpi"][0] == _t("es", "kpi.saved.label")
    assert instant["title"] == _t("es", "page.title")
    assert (instant["range"], instant["tests"]) == ("7", "true")  # ni el rango ni el filtro
    stats = [u for u in requests if "/api/stats?" in u]
    assert stats and all("lang=es" in u and "include_tests=1" in u for u in stats), requests
    assert any("/api/backend?lang=es" in u for u in requests), requests
    assert stored == "es"
    assert after["lang"] == after["selector"] == "es"


def test_two_visitors_in_two_languages_against_one_daemon(tmp_path, monkeypatch, new_page):
    """Escenario de la spec: el mismo daemon (en español) sirve a la vez a un navegador `en-US`, que
    lo ve entero en inglés —también las causas y los roles que redacta el servidor—, y a uno
    `es-ES`, que lo ve en español."""
    _cost_and_image_log(tmp_path, monkeypatch)
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        english = _lang_page(new_page, browser, server.url, locale="en-US")
        spanish = _lang_page(new_page, browser, server.url, locale="es-ES")
        m_en = _open_full(english, server.url, "en")
        m_es = _open_full(spanish, server.url, "es")
        texts_en = english.evaluate(_VISIBLE_TEXT)
        texts_es = spanish.evaluate(_VISIBLE_TEXT)
        browser.close()
    metrics._FILE_CACHE.clear()
    assert (m_en["lang"], m_es["lang"]) == ("en", "es")
    assert m_en["roles"][:4] == ["mechanical", "long", "code", "vision"], m_en["roles"]
    assert m_es["roles"][:4] == ["mecánico", "largo", "código", "visión"], m_es["roles"]
    assert len(texts_en) >= 150, len(texts_en)  # guarda: se leyó el panel entero
    assert _spanish_leftovers(texts_en) == []
    # Control de la propia comprobación: sobre el panel en español sí encuentra español.
    assert len(_spanish_leftovers(texts_es)) >= 40


def test_one_word_left_in_spanish_is_caught_in_the_english_DOM(tmp_path, monkeypatch, new_page):
    """Control positivo de REQ-025: «Latencia» sin traducir (el inglés con el texto español) salta."""
    _cost_and_image_log(tmp_path, monkeypatch)
    monkeypatch.setitem(i18n.catalog("en"), "panel.kpi.latency.label", "Latencia")
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = _lang_page(new_page, browser, server.url, locale="en-US")
        _open_full(page, server.url, "en")
        texts = page.evaluate(_VISIBLE_TEXT)
        browser.close()
    metrics._FILE_CACHE.clear()
    assert _spanish_leftovers(texts) == ["Latencia"]


@pytest.mark.parametrize("browser_locale", ["en-US"])
def test_without_the_spanish_locale_the_spanish_asserts_fail(panel, new_page):
    """REQ-043, control registrado: los asserts en español del módulo valen porque el fixture fija
    `es-ES`. Con el navegador en `en-US` (lo que da Chromium en el CI) no se cumplirían."""
    url, _ = panel
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = _lang_page(new_page, browser, url)
        page.goto(url)
        page.wait_for_selector("#activity tbody tr")
        m = page.evaluate(_LANG_STATE)
        bar = page.inner_text(".topbar .controls")
        browser.close()
    assert "Contexto conservado" not in m["kpi"]
    assert "Pruebas" not in bar
    assert m["kpi"][0] == "Context kept"


_BLOCKED_STORAGE = """
Object.defineProperty(window, 'localStorage', {
  configurable: true,
  get() { throw new DOMException('blocked', 'SecurityError'); },
});
"""


def test_with_local_storage_blocked_the_selector_still_works(panel, new_page, monkeypatch):
    """Sin `localStorage` (bloqueado por el navegador), el idioma sale del navegador, el selector
    cambia el panel durante la visita y no hay errores en la consola."""
    url, _ = panel
    monkeypatch.setattr(config, "WEB_FONTS", False)  # sin peticiones abortadas en la consola
    with sync_playwright() as pw:
        browser = _browser(pw)
        page = _lang_page(new_page, browser, url)
        page.add_init_script(_BLOCKED_STORAGE)
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(url)
        page.wait_for_selector("#activity tbody tr")
        blocked = page.evaluate(
            "() => { try { localStorage; return false; } catch (e) { return true; } }"
        )
        first = page.evaluate(_LANG_STATE)
        page.select_option("#lang", "en")
        page.wait_for_function("() => document.documentElement.lang === 'en'")
        second = page.evaluate(_LANG_STATE)
        browser.close()
    assert blocked  # guarda: el almacenamiento estaba bloqueado de verdad
    assert first["lang"] == "es" and second["kpi"][0] == _t("en", "kpi.saved.label")
    assert errors == []


# --- Detalle de una delegación (T16 de backend-extra-params, REQ-019) ----------------------------


def test_event_row_opens_dialog_with_enter(tmp_path, monkeypatch, new_page):
    """Una fila con marcas se enfoca con el teclado y Enter abre `eventDlg` con su tabla clave →
    valor; Escape lo cierra. Es el cableado que node no ve: el `keydown` de la tabla y `showModal`."""
    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
    now = datetime.now(UTC)
    event = {
        "ts": now.isoformat(timespec="seconds"),
        "tool": "local_explain_code",
        "model": "qwen36-35b-a3b",
        "source": "path",
        "chars_in": 4000,
        "chars_out": 300,
        "latency_ms": 2100,
        "ok": True,
        "backend": "local",
        "backend_params": {"role": "code", "values": {"reasoning_budget": 1024}, "source": {}},
        "reasoning_chars": 812,
    }
    (tmp_path / f"usage-{now:%Y%m}.jsonl").write_text(json.dumps(event) + "\n", encoding="utf-8")
    metrics._FILE_CACHE.clear()
    with PanelServer() as server, sync_playwright() as pw:
        browser = _browser(pw)
        page = new_page(browser)
        page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
        page.goto(server.url)
        page.wait_for_selector("#activity tbody tr[data-i] .reasonchip")
        marks = page.eval_on_selector_all(
            "#activity tbody tr[data-i] .chunkchip", "els => els.map(e => e.className)"
        )
        page.focus("#activity tbody tr[data-i]")
        page.keyboard.press("Enter")
        opened = page.evaluate("() => document.getElementById('eventDlg').open")
        title = page.inner_text("#eventDlgTitle")
        rows = page.eval_on_selector_all(
            "#eventDlgBody tr",
            "trs => trs.map(tr => [tr.querySelector('th').innerText.trim(),"
            " tr.querySelector('td').innerText.trim()])",
        )
        page.keyboard.press("Escape")
        closed = page.evaluate("() => !document.getElementById('eventDlg').open")
        browser.close()
    metrics._FILE_CACHE.clear()
    assert "chunkchip reasonchip" in marks and "chunkchip paramschip" in marks
    assert opened, "Enter sobre la fila enfocada abre el diálogo"
    assert title == "local_explain_code"
    labels = [k.lower() for k, _ in rows]
    assert labels == ["modelo", "rol", "parámetros", "razonamiento (caracteres)"]
    assert all(v for _, v in rows), "sin filas vacías"
    assert closed
