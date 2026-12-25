#!/usr/bin/env python3
"""Regenera los PNG de la marca desde `brand/icon.src.html` y deja constancia de con qué SVG.

`icon.src.html` no dibuja la marca: **carga** `favicon.svg`, el fichero canónico que también
sirven el dashboard y la landing. Así los PNG son una rasterización del icono y no una tercera
copia. Lo que faltaba es lo otro: **nada obligaba a regenerarlos cuando el SVG cambia**. Los tests
comprobaban que existen, que la cabecera es la de un PNG y que están declarados en el HTML —
ninguno miraba si su contenido seguía correspondiéndose con el icono.

Este script cierra ese hueco por procedencia, no rasterizando en el CI: junto a los PNG escribe
`brand/icons.json` con el **sha256 del SVG con el que se generaron**, y `tests/test_site.py`
compara ese hash con el del SVG actual. Si alguien toca el icono y no regenera, el PR falla.

Mismo trato que el manifiesto de la captura del README: **lo escribe quien captura, nunca se toca
a mano**. Un manifiesto actualizado a mano cumpliría el check sin que nadie regenerara nada, que
es justo lo que se quiere evitar.

Requiere playwright, que **no es dependencia del proyecto** (y `uv sync` lo desinstala):

    uv pip install playwright && uv run python -m playwright install chromium

Uso:

    uv run python scripts/dev/capture_icons.py

Códigos de salida:

    0  PNG y manifiesto escritos
    1  falta playwright, o la captura falló
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "frontend" / "apps" / "site"
PUBLIC = SITE / "public"
SVG = PUBLIC / "favicon.svg"
FONT = "brand/icon.src.html"
MANIFEST = SITE / "brand" / "icons.json"

# (fichero, lado en px). Los tamaños los declaran el `<link sizes>` y el manifest de la landing,
# y hay tests que leen la cabecera de cada PNG: cambiarlos aquí sin cambiarlos allí rompe el CI.
ICONS = ((PUBLIC / "apple-touch-icon.png", 180), (PUBLIC / "favicon-32x32.png", 32))


def _serve(directory: Path) -> tuple[socketserver.TCPServer, int]:
    """Sirve el directorio en un puerto libre. Playwright no abre `file://`."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    server = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def svg_sha(path: Path) -> str:
    """sha256 del SVG **normalizado a LF**, no del fichero tal cual está en disco.

    El SVG es texto, y git lo entrega con los finales de línea que tenga configurada cada máquina.
    Hashear los bytes crudos hacía que el mismo commit diera un hash en Linux y otro en el runner
    de Windows — el CI lo cazó a la primera, con `test (windows-latest)` en rojo y los otros dos
    sistemas en verde. Normalizando, el hash describe el **contenido** y no la copia de trabajo.

    Los PNG no necesitan esto: son binarios y git no los toca.
    """
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _write_manifest(sha_svg: str) -> Path:
    """Deja junto a los PNG el manifiesto que dice de qué SVG salieron."""
    MANIFEST.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "_about": [
                    "Manifiesto de los PNG de la marca. Es la FUENTE DE VERDAD de con qué",
                    "favicon.svg se generaron.",
                    "Lo escribe `scripts/dev/capture_icons.py` al capturar, NUNCA a mano: un",
                    "manifiesto actualizado a mano cumpliría el check sin que nadie regenerara",
                    "los PNG, que es justo lo que se quiere evitar.",
                    "Lo comprueba `tests/test_site.py`.",
                ],
                "source": SVG.name,
                "source_sha256": sha_svg,
                "icons": [
                    {
                        "file": png.name,
                        "size": side,
                        "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
                        "bytes": png.stat().st_size,
                    }
                    for png, side in ICONS
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return MANIFEST


async def capture() -> int:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print(
            "falta playwright: uv pip install playwright && "
            "uv run python -m playwright install chromium",
            file=sys.stderr,
        )
        return 1

    if not SVG.is_file():
        print(f"no existe {SVG}", file=sys.stderr)
        return 1

    server, port = _serve(SITE)
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            for png, side in ICONS:
                # `scale="css"` y no `device`: con `device` el PNG sale al doble en una pantalla
                # retina y deja de medir lo que declaran el `sizes` del <link> y el manifest.
                await page.set_viewport_size({"width": side, "height": side})
                await page.goto(f"http://127.0.0.1:{port}/{FONT}")
                await page.screenshot(path=str(png), scale="css")
                print(f"{png.relative_to(ROOT).as_posix()} — {side}x{side}")
            await browser.close()
    finally:
        # Sin esto queda un servidor escuchando: el repo ya pagó ese descuido una vez.
        server.shutdown()
        server.server_close()

    manifest = _write_manifest(svg_sha(SVG))
    print(f"{manifest.relative_to(ROOT).as_posix()} — sha del SVG registrado")
    return 0


def main() -> int:
    return asyncio.run(capture())


if __name__ == "__main__":
    raise SystemExit(main())
