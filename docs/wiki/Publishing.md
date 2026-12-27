**Español** · [English](Publishing.en.md)

# Publishing / release process

## Versionado

SemVer. Cada release: bump de versión en `pyproject.toml`, `uv.lock` y **las dos** versiones de
`server.json` (`version` y `packages[0].version`), entrada en `CHANGELOG.md`, y tag `vX.Y.Z`.

Que las cuatro coincidan lo comprueba `tests/test_release_metadata.py` en cada PR, y otra vez el
job `check-version` antes de publicar nada: olvidar el bump de `server.json` solo se notaría
cuando PyPI ya tiene la versión, y en PyPI no se puede sobreescribir.

## Un tag publica en los dos sitios

`publish.yml` se dispara con el tag `v*` y encadena tres jobs:

```
check-version  →  pypi  →  mcp-registry
(tag == pyproject == server.json)   (Trusted Publishing OIDC)   (mcp-publisher login github-oidc)
```

Ninguno de los dos publicadores usa secretos: PyPI confía en el OIDC del workflow (Trusted
Publishing) y el registro MCP valida el namespace `io.github.ZahiriNatZuke/*` contra ese mismo
token. `mcp-registry` va **después** de `pypi` y espera a que PyPI sirva la versión, porque el
registro comprueba que el paquete existe y que su README lleva la línea `mcp-name:` antes de
aceptar el descriptor.

Requisito único de PyPI (una vez): configurar un *trusted publisher* para el proyecto
`local-delegate-mcp` con:

| Campo | Valor |
|---|---|
| Owner | `ZahiriNatZuke` |
| Repository | `local-delegate` |
| Workflow | `publish.yml` |
| Environment | `pypi` |

Luego, para publicar una versión nueva:

```bash
# 1. cerrar la sección `## [Unreleased]` del CHANGELOG con la versión y la fecha, y bumpear.
#    `bump_version.py` toca los CUATRO sitios de una vez y regenera el lock: acertar cuatro
#    veces a mano es justo lo que falló en la 0.8.1, donde el lock se quedó atrás.
#    Desde el SDD ci-root-cause también regenera SIEMPRE lo que depende de la versión: une la
#    huella de hoy de cada hook al conjunto «después» de las mediciones de adopción
#    (`scripts/data/hook_hashes_after.json`; solo añade, nunca quita) y rehace las dos capturas
#    del README contra la app de métricas del árbol. Necesita Playwright (`uv sync --group ui` y
#    `uv run playwright install chromium`); `--no-capture` lo salta a sabiendas.
uv run python scripts/bump_version.py X.Y.Z
uv run python scripts/bump_version.py --check     # los cuatro declaran lo mismo
uv run python scripts/check_local.py             # huellas, captura, nombres y catálogo al día

uv run ruff check .
uv run ruff format --check .
uv run pytest -q          # test_release_metadata.py valida el bump completo
uv build

# 2. el bump entra por PR (main está protegida) y espera a que ci.yml quede en verde
gh pr create --title "chore: release vX.Y.Z" --fill
gh pr merge --squash

# 3. solo entonces publica; un comando hace el resto
git checkout main && git pull
uv run python scripts/release.py X.Y.Z --dry-run   # comprueba y enseña el plan
uv run python scripts/release.py X.Y.Z

# 4. verifica las dos publicaciones
uvx --from local-delegate-mcp==X.Y.Z local-delegate --help
curl -s "https://registry.modelcontextprotocol.io/v0/servers?search=io.github.ZahiriNatZuke/local-delegate" | jq '.servers[] | select(._meta."io.modelcontextprotocol.registry/official".isLatest) | .server.version'
```

## SBOM y attestations de cada versión

Desde la 0.58.0, `publish.yml` deja la prueba de qué se publicó y de dónde salió:

- **SBOM CycloneDX 1.5** de las dependencias de ejecución, generado desde `uv.lock` con
  `uv export --format cyclonedx1.5 --frozen --no-dev` (sin dependencias nuevas del proyecto). Va
  adjunto a la GitHub Release como `local-delegate-mcp-X.Y.Z.cdx.json`.
- **SBOM CycloneDX 1.5 del panel web** que viaja en la rueda (desde la 0.59.0), hecho con
  `scripts/panel_sbom.py`: los paquetes de npm con los que se construye, sacados de
  `frontend/pnpm-lock.yaml` sin instalar nada, más Chart.js y la tipografía Jost, que van copiados en
  el repo. Va adjunto como `local-delegate-mcp-panel-X.Y.Z.cdx.json`.
- **Attestations firmadas** con la identidad OIDC del workflow, sobre el wheel y el sdist: la
  procedencia del build y cada SBOM.

Para comprobar un fichero descargado de PyPI o, desde la 0.59.0, de la GitHub Release (en la serie
0.58 el wheel y el sdist de la Release son otra construcción, hecha en local y sin firmar):

```bash
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate
gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate \
  --predicate-type https://cyclonedx.org/bom
```

El job que ejecuta el build (`pypi`) solo puede leer el repo: firmar y escribir en la Release es cosa
del job `attest`, que recibe los mismos ficheros que se subieron a PyPI y los adjunta a la
Release, que nace vacía: hasta que `attest` termina no tiene ficheros. pnpm corre aparte, en `panel-sbom`, sin acceso al token de PyPI, y
PyPI espera a que termine. Si `attest` falla, la versión
ya está en PyPI y el job se relanza solo; `tests/test_publish_workflow.py` vigila que esos pasos sigan
en el workflow, con las acciones fijadas por commit.

## El mod del plugin se genera en cada build

`register.js`, el módulo de hooks del mod del plugin de Claude Code, **no se versiona**
(`.gitignore`): `scripts/build_mod.py` lo arma desde `mod/*.js`. Para que ninguna rueda salga sin
él, el hook de hatchling de [`hatch_build.py`](../../hatch_build.py) llama al mismo `build()` en
**todo** build de la rueda: `uv build` (y por tanto `release.py` y `publish.yml`), `uv tool install .`,
`pip install .` y la rueda que se construye desde el sdist. El sdist no lleva `scripts/`, pero sí
`build_mod.py` en su raíz como `_build_mod.py`, que es lo que el hook necesita para regenerarlo.

- **No hay paso que recordar** antes de `uv build`. `publish.yml` comprueba además, antes de subir
  nada a PyPI, que la rueda lleva `register.js` con sus piezas.
- **El árbol de fuentes** (para `claude plugin validate|test` o `--plugin-dir`): el editable de
  `uv sync` también lo escribe, y `[tool.uv] cache-keys` hace que uv reconstruya cuando cambian
  `mod/**`, `hatch_build.py` o `build_mod.py`. Si borraste `register.js` a mano, uv no lo nota:
  `uv run python scripts/build_mod.py` lo rehace (es lo que hace el job `plugin` del CI).
- **Instalar el código sin publicar**: `uv tool install --force --reinstall --no-cache ".[llamaswap]"`
  sigue siendo la forma segura de que uv no reutilice una rueda vieja de la caché.

## `scripts/release.py`

Un solo comando para todo el release: construye, crea la **GitHub Release** en borrador con las notas sacadas
de la sección `## [X.Y.Z]` del `CHANGELOG.md` y crea el tag — que es lo que dispara `publish.yml` →
PyPI → registro MCP. El wheel, el sdist y los dos SBOM los adjunta
`publish.yml`, ya firmados, y **publica la Release como último paso**. Así vale con las *releases inmutables*
de GitHub, donde una publicada ya no se puede tocar, y si algo falla a mitad no se ve una versión a medias:
queda el borrador, y basta con relanzar los trabajos que fallaron. Un reintento sobre una ya publicada solo
comprueba que esté completa.

Existe porque el tag a mano dejaba fuera un paso que había que recordar cada vez: crear la Release,
**que `publish.yml` no crea**.

Aborta antes de tocar nada remoto si: la versión no tiene forma `X.Y.Z`; `pyproject.toml` o
cualquiera de las dos de `server.json` no la declaran; no estás en `main`; `main` local y
`origin/main` difieren; el tag o la release ya existen; o el `CHANGELOG.md` no tiene su sección.
**PyPI es inmutable**: publicar mal no se deshace, solo se tapa con otra versión.

Es un script local y no una acción de GitHub a propósito: crea el tag con tu
credencial y por eso dispara `publish.yml`. Un tag empujado por un workflow con el `GITHUB_TOKEN`
no dispararía nada — GitHub lo bloquea para evitar bucles entre workflows.

**Al verificar, ojo con la caché**: el índice simple y el JSON del paquete se sirven por caminos
distintos y **cualquiera de los dos puede ir por detrás** unos minutos. Comprobar demasiado pronto
enseña la versión vieja y parece que el release falló. Pasó en las dos direcciones: con la 0.12.2 el
índice trajo la 0.12.1 recién publicada, y con la 0.13.0 fue al revés — el índice ya servía la nueva
mientras el JSON seguía anunciando la anterior. Espera un par de minutos y repite con `--refresh`.

**La captura del README se regenera con el bump**, porque la imagen enseña el badge de versión:
`bump_version.py X.Y.Z` la rehace en los dos temas, y `release.py` se niega a publicar si los
manifiestos o las huellas de los hooks no son de esa versión. Los pasos a mano de abajo quedan para
regenerarla sin subir de versión. Y no depende de que te acuerdes: `docs/assets/dashboard.json` declara con qué versión se generó
y `tests/test_capture.py` lo compara con `pyproject.toml`, así que **el PR del bump falla hasta
que la regeneres**. Antes esto se pedía solo con palabras, y de 25 releases solo 5 la
regeneraron — la 0.16.0 se publicó con el badge diciendo `v0.15.0`.

**Captura contra el repo, no contra el daemon**, que sirve la versión que tenga instalada y tras
el bump ya no es la del árbol. Y `local-delegate serve --port 9494` **no vale** —es singleton y
el lock lo tiene el daemon del 9393—, igual que `python -m local_delegate.web.metrics`, que
intenta bindear ese mismo puerto y no acepta otro. Hay que montar solo la app de métricas:

```bash
# en una terminal
uv run python -c "import uvicorn; from local_delegate.web import metrics; \
uvicorn.run(metrics.app, host='127.0.0.1', port=9494)"

# en otra
uv run python scripts/dev/capture_dashboard.py --url http://127.0.0.1:9494/
uv run python scripts/dev/capture_dashboard.py --url http://127.0.0.1:9494/ --theme light
```

Son **dos capturas**: `dashboard.png` en tema oscuro (la de siempre, con el nombre que enlazan
otros sitios) y `dashboard-light.png` en claro, que el README sirve con `<picture>` a quien tiene
el sistema en claro. El script fija `color_scheme` según `--theme` (por defecto `dark`): desde la
0.39.0 el panel sigue el tema del sistema y Chromium headless se presenta como claro, así que entre
la 0.39.0 y la 0.46.0 la captura del README salió clara. Cada manifiesto guarda su `theme` y
`tests/test_capture.py` comprueba las dos.

El script escribe el PNG **y** su manifiesto. Si aun así capturas contra el daemon, no se cuela
nada: el manifiesto registra la versión vieja —la que la imagen enseña de verdad— y el test sigue
fallando.

Usa datos de ejemplo deterministas, así que no publica tu actividad real; el pie del README lo
declara y ese pie es parte del trato.

`publish.yml` usa `uv publish --check-url https://pypi.org/simple/`, así que reejecutar sobre un
tag existente es idempotente (salta lo ya subido).

El descriptor del registro conserva transporte `stdio` porque describe cómo el paquete se
ejecuta en cualquier host; el daemon HTTP local es un modo operativo adicional.

**La wiki nativa ya no se toca a mano.** La sincroniza `.github/workflows/wiki.yml` en cada push a
`main` que cambie `docs/wiki/**`, así que documenta lo que está en `main` y no lo último publicado:
atarla al tag la dejaría desfasada entre release y release.

Dos consecuencias que conviene tener presentes:

- **La wiki es un artefacto generado.** Editarla desde la web de GitHub sirve de poco: el siguiente
  push a `docs/wiki/` sobrescribe la página, y una que se borre del repo desaparece de la wiki.
- **Los enlaces se reescriben al publicar.** `scripts/sync_wiki.py` convierte los que salen de
  `docs/wiki/` —`../recipes/…`, `../../README.md`— en URLs absolutas del repo, porque en la wiki no
  existe el árbol al que suben. Los enlaces entre páginas hermanas se dejan relativos a propósito,
  que es lo que mantiene la navegación dentro de la wiki.

Se puede ver qué haría, sin escribir nada, con `uv run --no-project python scripts/sync_wiki.py
--check`.

## Registro oficial MCP

Lo hace el job `mcp-registry` de `publish.yml`; **no hay que ejecutar nada a mano**. Si alguna
vez hay que publicar el descriptor fuera del workflow (una corrección del `server.json` sin
versión nueva del paquete), con el binario
[`mcp-publisher`](https://github.com/modelcontextprotocol/registry/releases):

```bash
mcp-publisher login github     # device-code auth (autorizas en el navegador)
mcp-publisher publish          # publica server.json (desde la raíz del repo)
```

- El `name` es `io.github.ZahiriNatZuke/local-delegate` (autenticación por GitHub).
- **Verificación PyPI↔registro:** el README publicado en PyPI incluye la línea
  `mcp-name: io.github.ZahiriNatZuke/local-delegate` (comentario HTML al inicio del README).
- La `description` de `server.json` debe ser **≤ 100 caracteres** (lo valida el registro).

## CI

[`ci.yml`](../../.github/workflows/ci.yml) en cada push/PR:

| Job | Qué hace |
|---|---|
| `lint` | `uv lock --check`, `ruff check`, `ruff format --check` y `node --check` del `<script>` del dashboard |
| `test` | `pytest` en **matriz de tres sistemas** (ubuntu, windows, macOS): rutas, locks entre procesos y ctypes se comportan distinto en cada uno |
| `install-smoke` | el **único** que no usa `uv.lock`: construye el wheel, lo instala con resolución libre y le exige un handshake MCP. Es lo que caza un major de dependencia que rompa el import |
| `plugin` | `claude plugin validate --strict` y `plugin test` del plugin en los tres sistemas, con la CLI mínima; construye sdist y rueda (desde el sdist) y exige que la rueda lleve `register.js` con sus piezas sin que el sdist lo traiga |
| `secrets` | gitleaks |

Además, en workflows propios: [`codeql.yml`](../../.github/workflows/codeql.yml) (análisis estático,
también en cron semanal) y [`vendor-audit.yml`](../../.github/workflows/vendor-audit.yml), que vigila
el JavaScript vendorizado —integridad, CVEs en OSV y versión publicada— en cada PR y en cron. El
detalle de los dos está en [Configuración del repositorio](Repo-hardening.md).
