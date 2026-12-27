"""La landing de GitHub Pages: que la versión se inyecte y que nadie la escriba a mano.

El riesgo real de esta pieza no es que se rompa el CSS: es que el número de versión se quede
clavado en la página mientras el paquete avanza, que es exactamente lo que pasó dentro del
prototipo (estaba escrito dos veces y con la primera release ya mentía en una). Por eso los
tests miran el contrato de la inyección, no el diseño.

La web se construye con Astro (`frontend/apps/site`). Lo que se publica es la SALIDA, así que casi
todo se comprueba sobre ella: sin construir, esos tests se saltan y lo dicen. El flujo de Pages pone
`LD_REQUIRE_SITE_BUILD=1`, y ahí que falte la salida es un fallo: un test que se salta en todas
partes es verde sobre cero comprobaciones.
"""

from __future__ import annotations

import hashlib
import html
import importlib.util
import json
import os
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
APP = FRONTEND / "apps" / "site"
PUBLIC = APP / "public"
BRAND = APP / "brand"
SOURCE = APP / "src"
SITE_FAVICON = PUBLIC / "favicon.svg"
PRICES = ROOT / "src" / "local_delegate" / "resources" / "data" / "prices.json"
PACKAGE_FAVICON = ROOT / "src" / "local_delegate" / "resources" / "brand" / "favicon.svg"
OG_IMAGE = PUBLIC / "og-image.png"
BASE = "https://zahirinatzuke.github.io/local-delegate/"

# El sdist no lleva ni `scripts/` ni `frontend/`: son del repositorio, no del paquete.
if not (ROOT / "scripts").is_dir():
    pytest.skip(
        "scripts/ no está en el árbol (sdist): estas pruebas necesitan el repositorio",
        allow_module_level=True,
    )

# Una página por fichero de `src/pages`: portada, servicios y seguridad.
PAGES = tuple(sorted(f"{f.stem}.html" for f in (SOURCE / "pages").glob("*.astro")))


def _load_build_site():
    """Carga scripts/build_site.py como módulo (el patrón de tests/test_bump_version.py)."""
    path = ROOT / "scripts" / "build_site.py"
    spec = importlib.util.spec_from_file_location("build_site", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def build_site():
    module = _load_build_site()
    if not (module.SOURCE_DIR / "index.html").is_file():
        reason = "la web no está construida: `pnpm install && pnpm build` en frontend/"
        if os.environ.get("LD_REQUIRE_SITE_BUILD") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    return module


@pytest.fixture(scope="module")
def site(build_site, tmp_path_factory) -> Path:
    """La web tal como se publica, con una versión inventada en el sitio del marcador."""
    dest = tmp_path_factory.mktemp("pages") / "_site"
    build_site.build(dest, "9.9.9")
    return dest


@pytest.fixture(scope="module")
def page(site) -> str:
    return (site / "index.html").read_text(encoding="utf-8")


def _source_files() -> list[Path]:
    return [f for f in SOURCE.rglob("*") if f.suffix in {".astro", ".ts", ".css"}]


def _css(site: Path) -> str:
    return "\n".join(f.read_text(encoding="utf-8") for f in site.rglob("*.css"))


def _english(page: str) -> dict[str, str]:
    block = re.search(
        r'<script type="application/json" id="copy-en">(.*?)</script>', page, re.DOTALL
    )
    assert block, "la página no lleva los textos en inglés"
    return json.loads(block.group(1))


def test_there_is_a_landing_and_services_and_security_pages_per_language():
    assert "index.html" in PAGES
    assert {name for name, _ in SECURITY_PAGES.values()} <= set(PAGES)
    assert len(PAGES) == 5


def test_the_source_carries_the_marker_and_no_literal_version():
    """Si alguien escribe la versión a mano en la página, este test lo caza."""
    sources = {f: f.read_text(encoding="utf-8") for f in _source_files()}
    assert any("__LD_VERSION__" in text for text in sources.values())

    # Cualquier versión literal, no solo la de hoy: si alguien pone la 0.15.0, esto la caza igual.
    # Los `lookaround` excluyen los cuartetos punteados — `127.0.0.1` es una IP legítima de la
    # página (el puerto del panel), no un número de versión.
    for file, text in sources.items():
        literals = re.findall(r"(?<![\d.])v?\d+\.\d+\.\d+(?![\d.])", text)
        assert literals == [], f"números de versión escritos a mano en {file.name}: {literals}"


def test_the_build_replaces_the_marker_with_the_pyproject_version(build_site, tmp_path):
    dest = tmp_path / "_site"
    written = build_site.build(dest, "9.9.9")

    assert written, "el build no tocó ningún fichero"
    output = (dest / "index.html").read_text(encoding="utf-8")
    # Portada, salida de `doctor` y datos estructurados, y además los dos primeros en inglés.
    assert output.count("9.9.9") >= 5
    assert "__LD_VERSION__" not in output
    assert build_site.check(dest) == []


def test_the_check_fails_if_a_marker_remains(build_site, tmp_path):
    """Verificado al revés: con un marcador vivo, `comprobar` tiene que denunciarlo."""
    dest = tmp_path / "_site"
    build_site.build(dest, "9.9.9")
    (dest / "sneaked.html").write_text("<p>__LD_VERSION__</p>", encoding="utf-8")

    pending = build_site.check(dest)
    assert [r.name for r in pending] == ["sneaked.html"]


def test_the_declared_version_comes_from_the_pyproject(build_site):
    expected = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    assert build_site.declared_version() == expected


@pytest.mark.parametrize("name", PAGES)
def test_every_page_is_complete_and_does_not_depend_on_other_hosts(site, name):
    """Nada de CDNs — ni fuentes, ni scripts, ni hojas de estilo externas. Es la misma razón por
    la que el dashboard lleva Chart.js vendorizado: una dependencia remota es una pieza que un
    día no responde, y aquí además dejaría la tipografía en un fallback silencioso.
    """
    text = (site / name).read_text(encoding="utf-8")
    assert text.lower().lstrip().startswith("<!doctype html>")
    assert "<html lang=" in text and "<title>" in text
    assert len(re.findall(r"<h1[\s>]", text)) == 1

    external = re.findall(r'(?:src|href)\s*=\s*"((?:https?:)?//[^"]+)"', text)
    # La URL del propio sitio entra por `rel="canonical"`: es un metadato que apunta a este
    # mismo documento, no un recurso que el navegador tenga que ir a buscar.
    allowed = ("https://github.com/", "https://pypi.org/", BASE)
    intruders = [u for u in external if not u.startswith(allowed)]
    assert intruders == [], f"recursos externos en la página: {intruders}"
    # Lo que el navegador carga solo (scripts, hojas, fuentes, imágenes) no sale nunca del sitio.
    loaded = re.findall(r'<(?:script|img|iframe|source)[^>]*\ssrc="([^"]+)"', text)
    loaded += re.findall(r'<link[^>]*rel="(?:stylesheet|preload|icon)"[^>]*href="([^"]+)"', text)
    assert not [u for u in loaded if "//" in u], loaded


@pytest.mark.parametrize("name", PAGES)
def test_every_page_links_to_the_security_page_of_the_site(site, name):
    """The trust pack: the security page is one click away, in the language of each page."""
    text = (site / name).read_text(encoding="utf-8")
    english = '<html lang="en"' in text
    expected = 'href="security.html"' if english else 'href="seguridad.html"'
    assert expected in text


def test_the_english_landing_links_to_the_english_security_page(page):
    english = _english(page)
    assert 'href="security.html"' in english["foot_security"]
    assert 'href="security.html"' in english["nav_security"]


def _security_page(lang: str) -> str:
    """The published name of the security page of a language, read from the page sources."""
    wanted = f'import {{ {lang} }} from "../content/security";'
    pages = (SOURCE / "pages").glob("*.astro")
    return next(f"{f.stem}.html" for f in pages if wanted in f.read_text(encoding="utf-8"))


SECURITY_PAGES = {
    "es": (_security_page("es"), "Security.md"),
    "en": (_security_page("en"), "Security.en.md"),
}


def _wiki_commands(name: str) -> list[str]:
    """The commands of the bash blocks in the wiki page, with their continuation lines joined."""
    text = (ROOT / "docs" / "wiki" / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    commands: list[str] = []
    for block in re.findall(r"^```bash\n(.*?)^```", text, re.DOTALL | re.MULTILINE):
        for line in block.rstrip("\n").split("\n"):
            if commands and commands[-1].endswith("\\"):
                commands[-1] += "\n" + line
            else:
                commands.append(line)
    return commands


@pytest.mark.parametrize("lang", sorted(SECURITY_PAGES))
def test_the_security_page_has_its_three_sections_in_order(site, lang):
    name, wiki = SECURITY_PAGES[lang]
    text = (site / name).read_text(encoding="utf-8")
    assert f'<html lang="{lang}"' in text
    positions = [text.find(f'<section id="{part}"') for part in ("data", "verify", "report")]
    assert -1 not in positions and positions == sorted(positions), positions
    assert "/security/advisories/new" in text
    assert f'/wiki/{wiki.removesuffix(".md")}"' in text


@pytest.mark.parametrize("lang", sorted(SECURITY_PAGES))
def test_the_verification_commands_are_the_ones_in_the_wiki(site, lang):
    name, wiki = SECURITY_PAGES[lang]
    text = (site / name).read_text(encoding="utf-8")
    shown = [html.unescape(c) for c in re.findall(r'data-copy="([^"]*)"', text)]
    assert shown == _wiki_commands(wiki)
    assert len(shown) == 2


@pytest.mark.parametrize("lang", sorted(SECURITY_PAGES))
def test_the_security_page_declares_its_metadata_and_its_twin(site, lang):
    name, _ = SECURITY_PAGES[lang]
    twin_lang, (twin, _) = next((k, v) for k, v in SECURITY_PAGES.items() if k != lang)
    text = (site / name).read_text(encoding="utf-8")
    assert f'<link rel="canonical" href="{BASE}{name}"' in text
    assert f'<link rel="alternate" hreflang="{twin_lang}" href="{BASE}{twin}"' in text
    assert re.search(r'<meta name="description" content="[^"]{50,160}"', text)
    assert f'<a href="{twin}" hreflang="{twin_lang}"' in text


@pytest.mark.parametrize("lang", sorted(SECURITY_PAGES))
def test_the_flow_figure_is_markup_with_a_text_alternative(site, lang):
    name, _ = SECURITY_PAGES[lang]
    text = (site / name).read_text(encoding="utf-8")
    figure = re.search(r"<figure[^>]*>.*?</figure>", text, re.DOTALL)
    assert figure and "<img" not in figure.group(0)
    assert 'aria-describedby="flow-alt"' in figure.group(0)
    assert re.search(r'id="flow-alt"[^>]*>[^<]{100,}<', figure.group(0))
    for claim in ("LOCAL_DELEGATE_BASE_URL", "pypi.org"):
        assert claim in figure.group(0)
    # The panel serves its own typefaces: the page no longer says that it asks another host for them.
    assert "Google Fonts" not in text


def test_the_styles_do_not_load_anything_from_other_hosts(site):
    css = _css(site)
    assert css, "la salida no lleva ninguna hoja de estilos"
    remote = re.findall(r"url\(\s*[\"']?((?:https?:)?//[^)]+)\)", css)
    assert remote == [], f"recursos externos en los estilos: {remote}"
    assert "@import" not in css


def test_the_minifier_does_not_break_the_scroll_animations(site):
    """Lightning CSS mete `animation-timeline` en el atajo `animation`, que Chrome rechaza entero.

    Pasó al construir el rediseño: la animación desaparecía sin aviso y la página seguía viéndose
    bien. Por eso el origen separa las dos cosas en reglas distintas.
    """
    css = _css(site)
    assert css.count("animation-timeline:") >= 3
    folded = re.findall(r"[;{]animation:[^;}]*(?:scroll|view)\([^;}]*", css)
    assert folded == [], f"línea de tiempo dentro del atajo `animation`: {folded}"


def test_the_page_reads_without_scripts_and_both_languages_have_the_same_keys(page):
    """El español va en el HTML; el inglés lo pone el cliente. Un hueco vacío no avisa de nada."""
    slots = re.findall(r'<(\w+)[^>]*\sdata-t="([^"]+)"[^>]*>(.*?)</\1>', page, re.DOTALL)
    assert len(slots) > 40, "la página no declara sus ranuras de traducción"
    empty = [key for _, key, body in slots if not body.strip()]
    assert not empty, f"ranuras sin texto en el HTML servido: {empty}"

    used = {key for _, key, _ in slots} | set(re.findall(r'data-t="([^"]+)"', page))
    english = _english(page)
    missing = {key for key in used if not english.get(key, "").strip()}
    assert not missing, f"claves sin traducir en 'en': {sorted(missing)}"


def test_the_cost_figure_comes_from_the_price_table_of_the_package(page):
    """La cifra decía «≈ 24 USD» sin tarifa ni fuente. Ahora se calcula y dice de dónde sale."""
    table = json.loads(PRICES.read_text(encoding="utf-8"))
    price = table["models"]["claude-opus-5-5"]["input"]
    # Las filas del recibo suman 6,42 millones de tokens.
    assert f"≈ {round(6.42 * price)} USD" in page
    assert f"{price} USD por millón, precio de entrada de Claude Opus 5.5" in page
    assert table["consulted"] in page


# --- Marca: un solo icono para la landing y el dashboard ---------------------


def test_the_landing_favicon_is_the_same_as_the_dashboards():
    """La marca vive en el paquete y la landing sirve una copia: tienen que ser idénticas.

    Un icono que se edita en un sitio y no en el otro es la misma clase de verdad duplicada que
    ya costó caro aquí con el número de versión. Si esto falla, copia el canónico:
        cp src/local_delegate/resources/brand/favicon.svg frontend/apps/site/public/favicon.svg
    """
    assert PACKAGE_FAVICON.is_file(), "falta el favicon canónico del paquete"
    assert SITE_FAVICON.is_file(), "falta public/favicon.svg"
    assert SITE_FAVICON.read_bytes() == PACKAGE_FAVICON.read_bytes()


def test_the_dashboard_serves_that_same_favicon():
    """El dashboard no puede tener su propio SVG escrito a mano: lo lee del recurso."""
    from local_delegate.web import metrics

    assert metrics.FAVICON.strip() == PACKAGE_FAVICON.read_text(encoding="utf-8").strip()


def test_the_dashboard_header_carries_the_canonical_mark():
    """The header's icon **is** the favicon, not a look-alike.

    Up to 0.17.0 there was a hand-drawn SVG there: unifying the brand updated the favicon and left
    the header with the old icon. The build of the panel bakes the same file in; this looks at the
    built page, so a build left behind after a change of brand fails here.
    """
    from local_delegate.web import metrics

    page = metrics.render_index()
    canonical = PACKAGE_FAVICON.read_text(encoding="utf-8").replace("\r\n", "\n").strip()

    assert canonical in page, "the header does not carry the canonical favicon"
    mark = page.split('<span class="mark"', 1)[1].split("</span>", 1)[0]
    assert mark.count("<svg") == 1


def test_the_page_points_to_the_favicon_as_a_file_not_inline(page):
    assert 'href="favicon.svg"' in page
    assert "data:image/svg+xml" not in page, "el icono volvió a estar incrustado en el HTML"


def test_the_headline_does_not_highlight_the_quota_with_the_local_colours(page):
    """El verde y el amarillo de esta paleta significan una cosa sola: tu máquina y lo que devuelve.

    El titular dice «lo mecánico no tiene por qué gastar tu cuota»; pintar «tu cuota» con uno de
    ellos la señalaría como la vía local, cuando es justo lo que se gasta por la otra.
    """
    styles = (SOURCE / "styles" / "site.css").read_text(encoding="utf-8")
    rule = re.search(r"\.hero h1 \.hl\s*\{([^}]*)\}", styles)
    assert rule, "no se encontró la regla del resalte del titular"
    for token in ("--local", "--ground", "--answer"):
        assert token not in rule.group(1), f"el resalte del titular usa {token}"

    spanish = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.DOTALL)
    assert spanish
    for lang, headline, expected in (
        ("es", spanish.group(1), "tu\u00a0cuota"),
        ("en", _english(page)["hero_h1"], "your\u00a0quota"),
    ):
        highlighted = re.search(r'<span class="hl">(.*?)</span>', headline)
        assert highlighted, f"el titular de '{lang}' no resalta nada"
        real = highlighted.group(1)
        assert real == expected, f"el titular de '{lang}' resalta «{real}» y no «{expected}»"


def test_the_active_language_is_not_marked_with_the_local_colours():
    """Elegir idioma no es tomar una ruta, y el color de la vía local significa exactamente eso.

    Es la misma mezcla del titular, en otra superficie: un token semántico usado como color de
    estado de una UI. Se marca invirtiendo (`--ink` de fondo, `--sky` de texto), que además
    se resuelve solo en los dos temas.
    """
    text = (SOURCE / "styles" / "site.css").read_text(encoding="utf-8")

    rule = re.search(r'\.lang button\[aria-pressed="true"\]\s*\{([^}]*)\}', text)
    assert rule, "no se encontró la regla del idioma activo"
    body = rule.group(1)

    for token in ("--local", "--ground", "--answer"):
        assert token not in body, f"el idioma activo usa {token}: {body.strip()}"


# --- Metadatos sociales -------------------------------------------------------


def test_the_page_declares_complete_open_graph_and_twitter(page):
    """Sin estas etiquetas el enlace compartido sale sin imagen y con título de relleno."""
    text = page
    required = [
        'property="og:type"',
        'property="og:site_name"',
        'property="og:locale"',
        'property="og:url"',
        'property="og:title"',
        'property="og:description"',
        'property="og:image"',
        'property="og:image:width"',
        'property="og:image:height"',
        'property="og:image:alt"',
        'name="twitter:card"',
        'name="twitter:title"',
        'name="twitter:description"',
        'name="twitter:image"',
        'name="twitter:image:alt"',
    ]
    missing = [label for label in required if label not in text]
    assert not missing, f"faltan metadatos sociales: {missing}"


def test_the_social_descriptions_fit_what_the_platforms_show(page):
    """Una descripción larga no se muestra entera: se trunca, y casi siempre a media frase.

    El corte ronda los 160 caracteres en la mayoría de plataformas. La que había en `og:description`
    medía 213 y se perdía justo el final, que es donde estaba el argumento.
    """
    text = page
    long_ones = {
        key: len(value)
        for key, value in re.findall(
            r'(?:name|property)="((?:og:|twitter:)?description)"\s+content="([^"]*)"', text
        )
    }
    assert {"description", "og:description", "twitter:description"} <= set(long_ones), long_ones

    for key in ("og:description", "twitter:description"):
        assert 110 <= long_ones[key] <= 160, f"{key} mide {long_ones[key]} caracteres"

    # Las dos sociales dicen lo mismo: que sean el mismo texto es lo que evita que se separen.
    social = set(re.findall(r'(?:og|twitter):description"\s+content="([^"]*)"', text))
    assert len(social) == 1, f"og:description y twitter:description divergieron: {social}"


def test_the_page_declares_the_x_account(page):
    """Sin `twitter:site` la tarjeta no atribuye el contenido a nadie."""
    text = page
    accounts = set(re.findall(r'name="twitter:(?:site|creator)" content="([^"]+)"', text))
    assert accounts == {"@ZahiriNatZuke"}, accounts


def test_the_card_is_large_image(page):
    """Con `summary` a secas el PNG se recorta a un cuadrado diminuto y se pierde el diseño."""
    text = page
    assert 'name="twitter:card" content="summary_large_image"' in text


def test_every_absolute_metadata_url_points_to_the_same_site(page):
    """La URL está escrita en varios metadatos; si una diverge, el crawler la sigue igual."""
    text = page
    urls = re.findall(r'(?:content|href)="(https://zahirinatzuke\.github\.io[^"]*)"', text)
    assert len(urls) >= 4, f"se esperaban las URLs de canonical, og:url y las dos imágenes: {urls}"
    intruders = [u for u in urls if not u.startswith(BASE)]
    assert not intruders, f"URLs que no cuelgan de {BASE}: {intruders}"


def test_the_social_image_exists_and_is_1200x630(page):
    """Las medidas van declaradas en el HTML: si el PNG no coincide, el metadato miente.

    Se leen del propio PNG (cabecera IHDR, stdlib pura) en vez de fiarse del fichero fuente.
    """
    assert OG_IMAGE.is_file(), "falta site/og-image.png"
    header = OG_IMAGE.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n", "site/og-image.png no es un PNG"
    width = int.from_bytes(header[16:20], "big")
    height = int.from_bytes(header[20:24], "big")
    assert (width, height) == (1200, 630)

    text = page
    assert f'property="og:image:width" content="{width}"' in text
    assert f'property="og:image:height" content="{height}"' in text


def test_the_social_image_source_is_versioned():
    """El PNG no se puede revisar en un diff; lo que se revisa es el HTML que lo genera."""
    source = BRAND / "og-image.src.html"
    assert source.is_file(), "falta brand/og-image.src.html, la fuente revisable del PNG"
    assert "1200px" in source.read_text(encoding="utf-8")


def test_the_sources_are_not_published_but_their_artifacts_are(site):
    """Son la fuente de un artefacto, no páginas: no tienen por qué tener URL pública.

    Las fuentes viven en `brand/`, fuera de `public/`: nada llega a una URL pública sin que
    alguien lo haya decidido.
    """
    published = {p.name for p in site.rglob("*") if p.is_file()}
    assert not [p for p in published if p.endswith(".src.html")]
    assert "icons.json" not in published
    assert {
        *PAGES,
        "favicon.svg",
        "og-image.png",
        "favicon-32x32.png",
        "apple-touch-icon.png",
        "site.webmanifest",
    } <= published


# --- Iconos rasterizados, manifest y datos estructurados ----------------------


def _png_header(path: Path) -> tuple[int, int]:
    """Ancho y alto leídos del IHDR. Stdlib pura: el PNG es la verdad, no el fichero fuente."""
    header = path.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} no es un PNG"
    return int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")


def test_the_png_icons_exist_and_measure_what_the_page_declares(page):
    """Un `sizes` que no coincide con el PNG es un metadato que miente, igual que og:image.

    iOS no usa el SVG para la pantalla de inicio: sin estos PNG hace una captura de la página.
    """
    text = page
    declared = re.findall(r'<link[^>]*sizes="(\d+)x(\d+)"[^>]*href="([^"]+\.png)"', text)
    assert len(declared) == 2, f"se esperaban el favicon PNG y el apple-touch-icon: {declared}"

    for width, height, href in declared:
        file = PUBLIC / href
        assert file.is_file(), f"la página declara {href} y no está en public/"
        measured = _png_header(file)
        expected = (int(width), int(height))
        assert measured == expected, f"{href} mide {measured} y el <link> declara {expected}"


# --- Los PNG atados al icono del que salieron ---------------------------------
#
# Lo de arriba comprueba que los PNG existen, que son PNG y que miden lo declarado. Nada miraba si
# su CONTENIDO sigue correspondiéndose con `favicon.svg`, así que tocar el icono y no regenerarlos
# dejaba la marca desincronizada en silencio — el propio repo lo llamaba «riesgo aceptado».
#
# No se resuelve rasterizando en el CI (dependencia pesada por un riesgo pequeño) sino **por
# procedencia**: `brand/icons.json` registra el sha256 del SVG con el que se generaron, y aquí se
# compara con el del SVG actual. Mismo patrón que el manifiesto de la captura del README.

ICONS_JSON = BRAND / "icons.json"


def _icon_manifest() -> dict:
    return json.loads(ICONS_JSON.read_text(encoding="utf-8"))


def test_the_pngs_were_generated_from_the_current_favicon_svg():
    """Si el icono cambia y nadie regenera los PNG, esto falla — que es todo el objetivo.

    El manifiesto lo escribe `scripts/dev/capture_icons.py` al capturar y **nunca se toca a
    mano**: uno actualizado a mano cumpliría el check sin que nadie regenerara nada.
    """
    svg = SITE_FAVICON
    # Normalizado a LF, igual que lo escribe el script. Con los bytes crudos, el mismo commit daba
    # un hash en Linux y otro en el runner de Windows: git entrega el texto con los finales de
    # línea de cada máquina. Lo cazó el CI a la primera, y es lo que justifica la matriz de tres
    # sistemas. Los PNG no lo necesitan: son binarios y git no los toca.
    current = hashlib.sha256(svg.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    recorded = _icon_manifest()["source_sha256"]

    assert current == recorded, (
        "public/favicon.svg cambió y los PNG de la marca siguen siendo los de antes. "
        "Regenéralos con: uv run python scripts/dev/capture_icons.py"
    )


def test_the_icon_manifest_describes_the_pngs_on_disk():
    """Un manifiesto que no corresponde con los ficheros no ata nada.

    Cubre el caso de regenerar los PNG a mano —siguiendo el procedimiento de `icon.src.html`— sin
    pasar por el script: el sha del SVG cuadraría y los PNG serían otros.
    """
    for icon in _icon_manifest()["icons"]:
        png = PUBLIC / icon["file"]
        assert png.is_file(), f"el manifiesto declara {icon['file']} y no está en public/"

        blob = png.read_bytes()
        assert hashlib.sha256(blob).hexdigest() == icon["sha256"], (
            f"{icon['file']} no es el que registra brand/icons.json. "
            "Regenéralo con: uv run python scripts/dev/capture_icons.py"
        )
        assert len(blob) == icon["bytes"]
        assert _png_header(png) == (icon["size"], icon["size"])


def test_the_icon_manifest_covers_every_brand_png():
    """Por conjuntos iguales: añadir un icono y olvidarlo aquí lo dejaría sin atar."""
    declared = {i["file"] for i in _icon_manifest()["icons"]}
    on_disk = {p.name for p in PUBLIC.glob("*.png")} - {"og-image.png"}
    assert declared == on_disk, (
        f"el manifiesto de iconos y los PNG de public/ no coinciden: {declared} vs {on_disk}"
    )


@pytest.mark.parametrize("name", PAGES)
def test_no_page_path_leaves_the_project(site, name):
    """Esto es un GitHub Pages *de proyecto*, y ahí una ruta absoluta se sale del repo.

    `/favicon.ico` apunta a la raíz de zahirinatzuke.github.io, que pertenece a otro sitio (da
    404). Es el error que traen los snippets de todos los analizadores de metadatos, así que este
    test existe para que no entre por copiar uno. Las rutas que escribe Astro sí son absolutas,
    pero llevan delante la carpeta del proyecto y el fichero tiene que existir.
    """
    text = (site / name).read_text(encoding="utf-8")
    absolute_ones = re.findall(r'(?:href|src)="(/[^/"][^"]*)"', text)
    outside = [u for u in absolute_ones if not u.startswith("/local-delegate/")]
    assert outside == [], f"rutas que se salen del proyecto: {outside}"
    missing = [
        u for u in absolute_ones if not (site / u.removeprefix("/local-delegate/")).is_file()
    ]
    assert missing == [], f"rutas a ficheros que no se publican: {missing}"

    # Los enlaces relativos (iconos y las otras páginas) también tienen que llegar a algo.
    relative = re.findall(r'(?:href|src)="(?![a-z]+:|/|#)([^"#?]+)', text)
    broken = [u for u in relative if not (site / u).is_file()]
    assert relative
    assert broken == [], f"enlaces a páginas o iconos que no existen: {broken}"


def test_the_manifest_is_valid_json_and_its_icons_exist(page):
    """Un manifest que apunta a un icono que no está es peor que no tenerlo."""
    manifest = PUBLIC / "site.webmanifest"
    assert manifest.is_file(), "falta public/site.webmanifest"
    assert 'rel="manifest" href="site.webmanifest"' in page

    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["icons"], "el manifest no declara ningún icono"
    for icon in data["icons"]:
        assert (PUBLIC / icon["src"]).is_file(), f"el manifest apunta a {icon['src']}"

    # La landing no es una PWA y el manifest no puede fingir que lo es: sin service worker,
    # `standalone` solo consigue que Android ofrezca instalar algo que no funciona sin red.
    assert data["display"] == "browser"
    # El manifest solo admite un color: el del tema claro, que es el primero de los dos del HTML.
    colours = re.findall(r'<meta name="theme-color"[^>]*content="([^"]+)"', page)
    assert len(colours) == 2, colours
    assert data["theme_color"] == colours[0], "el manifest y el theme-color del HTML se separaron"


def test_the_structured_data_describes_the_program_and_parses(page):
    """JSON-LD roto es JSON-LD que el buscador descarta entero, y sin avisar de nada."""
    text = page
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.DOTALL)
    assert block, "la página no declara datos estructurados"

    data = json.loads(block.group(1))
    assert data["@context"] == "https://schema.org"
    # `SoftwareApplication` y no la `WebPage` genérica: esto es un programa, y ese es el
    # vocabulario que un buscador puede aprovechar para algo.
    assert data["@type"] == "SoftwareApplication"
    assert data["url"] == BASE
    assert data["softwareVersion"] == "9.9.9", "la versión se escribió a mano"


# --- Cadena de suministro del frontend ----------------------------------------


def test_the_frontend_pins_exact_versions_and_keeps_pnpm_hardened():
    """Un rango deja entrar una versión que la auditoría de Socket nunca vio."""
    policy = (FRONTEND / "pnpm-workspace.yaml").read_text(encoding="utf-8")
    for line in ("ignoreScripts: true", "allowBuilds: {}", "verifyStoreIntegrity: true"):
        assert line in policy, f"falta «{line}» en pnpm-workspace.yaml"
    assert (FRONTEND / "pnpm-lock.yaml").is_file()

    manifests = [f for f in FRONTEND.rglob("package.json") if "node_modules" not in f.parts]
    # La raíz, el paquete común, la web y el panel.
    assert len(manifests) == 4, manifests
    for file in manifests:
        data = json.loads(file.read_text(encoding="utf-8"))
        for group in ("dependencies", "devDependencies"):
            for name, version in data.get(group, {}).items():
                exact = version == "workspace:*" or re.fullmatch(r"\d+\.\d+\.\d+", version)
                assert exact, f"{file.parent.name}: {name} no va con versión exacta: {version}"


def test_the_frontend_does_not_install_what_the_site_does_not_use():
    """Astro trae svgo para una optimización que la web no enciende, y con él tres paquetes con avisos
    de seguridad cuyas versiones corregidas svgo aún no acepta. Fuera del árbol, no hay nada que
    corregir. Si alguien enciende la optimización, este test le dice por qué no construye."""
    policy = (FRONTEND / "pnpm-workspace.yaml").read_text(encoding="utf-8")
    assert re.search(r"^overrides:\n(?:  .*\n)*?  svgo: \"-\"$", policy, re.MULTILINE), policy
    lock = (FRONTEND / "pnpm-lock.yaml").read_text(encoding="utf-8")
    for name in ("svgo", "css-select", "css-what", "domutils"):
        assert not re.search(rf"^  {re.escape(name)}@\d", lock, re.MULTILINE), name
    # Control: the same search does find a package that is there.
    assert re.search(r"^  astro@\d", lock, re.MULTILINE)
    for config in FRONTEND.glob("apps/*/astro.config.*"):
        assert "svgo" not in config.read_text(encoding="utf-8"), config
