# Hoja 1: mensajes de commit, a ciegas

Hoja: 0621653988daf9f88632a65c26068c412be484b4cd7927bdb86dc33dcc4396e4

En cada par hay dos mensajes de commit para el mismo cambio. Tiempo estimado: entre 60 y 90 minutos.
Puedes hacerlo en varias sentadas. Escribe la respuesta detrás de los dos puntos de cada línea.

- **Inventa (si/no)**: ¿El mensaje dice algo que el diff no hace? Lo que el mensaje se deja fuera no se marca aquí, sino en «lo principal».
- **Lo principal (si/parcial/no)**: ¿Nombra el cambio más importante del diff?
- **Específico (si/no)**: ¿Se entiende sin abrir el diff?
- **Preferencia**: A, B o empate, después de marcar los dos mensajes.

## Par 01

Diff: 4 ficheros, +119 −15

```diff
diff --git a/.github/workflows/vigilante-precios.yml b/.github/workflows/vigilante-precios.yml
index 3a1c2974..ff88dc1e 100644
--- a/.github/workflows/vigilante-precios.yml
+++ b/.github/workflows/vigilante-precios.yml
@@ -14,8 +14,8 @@ name: Vigilante de precios
 #   - `actions: write`: un PR abierto con GITHUB_TOKEN no dispara los workflows de `pull_request`,
 #     así que el script lanza por `workflow_dispatch` `ci.yml` y `codeql.yml` sobre la rama.
 #
-# Entrada `ensayo`: fuerza un diff inocuo (`consultado` = hoy) en la rama `vigilante/ensayo`, con
-# «[ensayo]» en el título. Sirve para probar el circuito entero en GitHub (T11); ese PR se cierra
+# Entrada `ensayo`: fuerza un diff inocuo (una marca `_ensayo` con el id del run, que no depende
+# de la fecha) en la rama `vigilante/ensayo`, con «[ensayo]» en el título. Sirve para probar el circuito entero en GitHub (T11); ese PR se cierra
 # sin mezclar.
 on:
   schedule:
diff --git a/.sdd/changes/coste-api-y-cuota/verification.md b/.sdd/changes/coste-api-y-cuota/verification.md
index d1e247be..f419a8b5 100644
--- a/.sdd/changes/coste-api-y-cuota/verification.md
+++ b/.sdd/changes/coste-api-y-cuota/verification.md
@@ -1074,6 +1074,55 @@ Verificación: `ruff check` y `ruff format --check` limpios; `gitleaks dir` solo
 `.venv` (ninguno del repo) y `gitleaks git` sobre `main..HEAD`, sin fugas; suite completa con el
 cerrojo `pesado.sh`: **1746 passed, 2 skipped**.
 
+## T11 — Ensayo real del vigilante en GitHub (tras mezclar #232)
+
+Fecha: 2026-10-06, ~20:11 UTC. `main` en `8c2ff9b`. Prerrequisito cumplido: el usuario activó
+«Allow GitHub Actions to create and approve pull requests»; permisos por defecto de los workflows
+en `read`. 0 llamadas `local_*`: el MCP `local-delegate` estaba desconectado.
+
+### Primer intento: el ensayo no puede correr el mismo día en que se tocó la tabla
+
+- Lanzado con `gh workflow run vigilante-precios.yml -f ensayo=true` →
+  run [37524585928](https://github.com/ZahiriNatZuke/local-delegate/actions/runs/37524585928)
+  (primera ejecución del workflow en el repo).
+- **Job `limites`: verde**, `Límites: sin cambios.` Descargó y extrajo el artículo desde el runner
+  de GitHub sin error: el `User-Agent` también funciona desde fuera de esta PC. No abrió PR ni issue
+  (con cambios abriría un PR, `cuerpo_pr_limites`; no hay rama de aviso por issue).
+- **Job `precios`: rojo** en 1 s, con `FALLO: el ensayo no produce diff: \`consultado\` ya es hoy`
+  (`scripts/vigilante_precios.py:742`). La descarga y la extracción de la tabla pasaron (el fallo
+  es posterior a `comparar`, y no hubo ningún `AVISO` de modelos desaparecidos).
+- **Causa:** el diff forzado del ensayo es `consultado = hoy` (UTC), y `precios.json` del paquete
+  ya tiene `"consultado": "2026-10-06"`, la fecha de hoy, porque la tabla se midió y se mezcló hoy.
+  El guardia que evita un PR vacío funciona como se diseñó; lo que falla es la elección del diff
+  inocuo: **el ensayo no sirve el día en que se actualizó la tabla**. Defecto menor de diseño de
+  T3 (ningún test lo cubría: los tests del ensayo usan un `hoy` distinto de `consultado`).
+- **Sin restos:** no se creó la rama `vigilante/ensayo` (`gh api .../branches/vigilante%2Fensayo`
+  → 404) ni ningún PR.
+
+### Lo que queda sin comprobar
+
+Nada de REQ-025 llegó a ejercitarse: ni el PR «[ensayo]», ni la firma de los commits del bot, ni
+el lanzamiento de `ci.yml`/`codeql.yml` por `workflow_dispatch`, ni los seis checks del ruleset, ni
+la regla `code_scanning`, ni el comentario de PR bloqueado. **La incógnita [I] sigue abierta.**
+
+### Cómo seguir (sin tocar `main`, el ruleset ni los permisos)
+
+- **Opción A (sin código):** relanzar el mismo comando a partir de las 00:00 UTC del 2026-10-07
+  (20:00 en Cuba). Entonces `consultado` ≠ hoy y el diff existe.
+- **Opción B (arreglo pequeño, por PR):** que el ensayo fuerce un diff que no dependa de la fecha
+  (por ejemplo, otro valor de marca si `consultado` ya es hoy), con un test donde `hoy ==
+  consultado`. Evita que el ensayo vuelva a quedar inútil tras cada actualización de la tabla.
+
+Estado de T11: **no concluyente, bloqueada por el defecto del ensayo**; se repite con la opción A
+o tras la B. La ejecución programada (lunes 07:17 UTC) no se ve afectada: sin `ensayo`, solo abre
+PR si la página cambia.
+
+**Opción B aplicada** (rama `fix/vigilante-ensayo`): el ensayo ya no toca `consultado`; añade una
+marca `_ensayo` con el id del run (`GITHUB_RUN_ID`), que cambia en cada ejecución. Test
+`test_el_ensayo_tiene_diff_aunque_consultado_ya_sea_hoy` con la tabla real del paquete y
+`hoy == consultado`: falla con el código de `main` (`assert 1 == 0`) y con los mutantes «vuelve a
+forzar `consultado`» y «la marca sin id del run». T11 se repite tras mezclar ese PR.
+
 ## Evidence
 
 | Requirement | Check performed | Result | Evidence |
diff --git a/scripts/vigilante_precios.py b/scripts/vigilante_precios.py
index 6d01a444..d9906c1b 100644
--- a/scripts/vigilante_precios.py
+++ b/scripts/vigilante_precios.py
@@ -56,6 +56,8 @@ RAMA_BASE = "main"
 RAMA_PRECIOS = "vigilante/precios"
 RAMA_LIMITES = "vigilante/limites"
 RAMA_ENSAYO = "vigilante/ensayo"
+# Clave que añade el ensayo a `precios.json`; con `_` delante, como `_nota`, no es un dato.
+CLAVE_ENSAYO = "_ensayo"
 
 # Los dos workflows que contienen los checks que exige el ruleset `protect-main` (REQ-025).
 WORKFLOWS_DE_CHECKS = ("ci.yml", "codeql.yml")
@@ -384,7 +386,8 @@ def cuerpo_pr_precios(cambios: Cambios, *, ensayo: bool = False) -> str:
         lineas += [
             (
                 "> **[ensayo]** PR de prueba del vigilante (T11 de `coste-api-y-cuota`): solo "
-                "cambia `consultado`. **No mezclar**: se cierra sin mezclar y se borra la rama."
+                "añade la marca `_ensayo` a la tabla. **No mezclar**: se cierra sin mezclar y se "
+                "borra la rama."
             ),
             "",
         ]
@@ -717,8 +720,19 @@ def proponer(
 # --- Trabajos ---------------------------------------------------------------------------------
 
 
+def marca_de_ensayo(id_run: str) -> str:
+    """El valor de `_ensayo`: distinto en cada run, para que el ensayo siempre tenga diff."""
+    return f"PR de prueba del vigilante (run {id_run or 'local'}): no mezclar"
+
+
 def trabajo_precios(
-    ctx: Contexto, html: str, raiz: Path, hoy: dt.date, *, ensayo: bool = False
+    ctx: Contexto,
+    html: str,
+    raiz: Path,
+    hoy: dt.date,
+    *,
+    ensayo: bool = False,
+    id_run: str = "",
 ) -> int | None:
     nueva = extraer_tabla_precios(html)
     original = (raiz / RUTA_PRECIOS).read_text(encoding="utf-8")
@@ -727,9 +741,11 @@ def trabajo_precios(
     for mid in cambios.desaparecidos:
         print(f"AVISO: {mid} ya no sale en la página; se queda en la tabla.")
     if ensayo:
-        # Un diff inocuo y forzado para probar el circuito entero en GitHub (T11).
-        tabla = copy.deepcopy(paquete)
-        tabla["consultado"] = hoy.isoformat()
+        # Un diff inocuo y forzado para probar el circuito entero en GitHub (T11). No toca
+        # `consultado` (REQ-010: fecha del último cambio real), que el día en que se mezcló la
+        # tabla ya vale hoy y no daría diff: añade una marca `_ensayo` con el id del run, que
+        # cambia en cada ejecución y que la carga de la tabla ignora como ignora `_nota`.
+        tabla = {CLAVE_ENSAYO: marca_de_ensayo(id_run), **copy.deepcopy(paquete)}
         rama, titulo = RAMA_ENSAYO, "[ensayo] Vigilante de precios: prueba del circuito"
     elif not cambios.hay_cambios:
         print("Precios: sin cambios.")
@@ -739,7 +755,7 @@ def trabajo_precios(
         rama, titulo = RAMA_PRECIOS, "Vigilante de precios: la página oficial ha cambiado"
     contenido = serializar_precios(tabla, original)
     if contenido == original:
-        raise ErrorDelVigilante("el ensayo no produce diff: `consultado` ya es hoy")
+        raise ErrorDelVigilante("la tabla propuesta es idéntica a la del paquete: no hay diff")
     return proponer(
         ctx,
         rama,
@@ -795,7 +811,14 @@ def main(
             api = cliente_github(token)
         ctx = Contexto(api=api, repo=repo, dormir=dormir, reloj=reloj)
         if args.trabajo == "precios":
-            trabajo_precios(ctx, bajar(URL_PRECIOS), raiz, hoy, ensayo=ensayo)
+            trabajo_precios(
+                ctx,
+                bajar(URL_PRECIOS),
+                raiz,
+                hoy,
+                ensayo=ensayo,
+                id_run=entorno.get("GITHUB_RUN_ID", "").strip(),
+            )
         else:
             trabajo_limites(ctx, bajar(URL_LIMITES), raiz)
     except ErrorDelVigilante as exc:
diff --git a/tests/test_vigilante.py b/tests/test_vigilante.py
index c00b1599..51033997 100644
--- a/tests/test_vigilante.py
+++ b/tests/test_vigilante.py
@@ -502,7 +502,7 @@ def test_una_pagina_rota_termina_en_error_y_no_en_sin_cambios(raiz):
     assert falso.llamadas == []
 
 
-def test_el_ensayo_fuerza_un_diff_inocuo_en_su_rama(raiz):
+def _correr_ensayo(raiz, hoy, entorno_extra=None):
     v = _v()
     t = [1_790_000_000.0]
     falso = FalsoGitHub(lambda: t[0])
@@ -511,18 +511,50 @@ def test_el_ensayo_fuerza_un_diff_inocuo_en_su_rama(raiz):
         ["precios"],
         api=falso,
         bajar=lambda _url: _pagina_precios(),
-        hoy=HOY,
+        hoy=hoy,
         dormir=lambda s: t.__setitem__(0, t[0] + s),
         reloj=lambda: t[0],
         raiz=raiz,
-        entorno={"GITHUB_REPOSITORY": REPO, "VIGILANTE_ENSAYO": "true"},
+        entorno={"GITHUB_REPOSITORY": REPO, "VIGILANTE_ENSAYO": "true", **(entorno_extra or {})},
     )
+    return codigo, falso
+
+
+def _tabla_escrita(falso):
+    cuerpo = falso.cuerpos[falso.llamadas.index(("PUT", RUTA_CONTENIDOS_PRECIOS))]
+    return json.loads(base64.b64decode(cuerpo["content"]))
+
+
+def test_el_ensayo_tiene_diff_aunque_consultado_ya_sea_hoy(raiz):
+    """T11: el día en que se mezcla la tabla, `consultado` ya es hoy y el ensayo abortaba.
+
+    Mutante «el ensayo vuelve a forzar `consultado` = hoy» → `codigo == 1` (sin diff).
+    Mutante «la marca no lleva el id del run» → falla el assert de la marca.
+    """
+    v = _v()
+    # La tabla real del paquete, con su formato: la de `raiz` (indent=2) siempre daría diff al
+    # reserializarla y el test no vería el fallo del run 37524585928.
+    real = (RAIZ / v.RUTA_PRECIOS).read_text(encoding="utf-8")
+    tabla = json.loads(real)
+    assert v.serializar_precios(tabla, real) == real, "guarda: sin cambios no hay diff"
+    (raiz / v.RUTA_PRECIOS).write_text(real, encoding="utf-8")
+    hoy = dt.date.fromisoformat(tabla["consultado"])
+    codigo, falso = _correr_ensayo(raiz, hoy, {"GITHUB_RUN_ID": "37524585928"})
+    assert codigo == 0
+    escrita = _tabla_escrita(falso)
+    marca = escrita.pop("_ensayo")
+    assert "37524585928" in marca
+    assert escrita == tabla  # la tabla no cambia: ni `consultado` ni ningún precio
+
+
+def test_el_ensayo_fuerza_un_diff_inocuo_en_su_rama(raiz):
+    v = _v()
+    codigo, falso = _correr_ensayo(raiz, HOY)
     assert codigo == 0
     pr = falso.cuerpos[falso.llamadas.index(("POST", f"/repos/{REPO}/pulls"))]
     assert pr["head"] == "vigilante/ensayo" and pr["title"].startswith("[ensayo]")
-    cuerpo = falso.cuerpos[falso.llamadas.index(("PUT", RUTA_CONTENIDOS_PRECIOS))]
-    escrita = json.loads(base64.b64decode(cuerpo["content"]))
-    assert escrita == {**PAQUETE, "consultado": HOY.isoformat()}
+    assert "No mezclar" in pr["body"]
+    assert _tabla_escrita(falso) == {"_ensayo": v.marca_de_ensayo(""), **PAQUETE}
 
 
 def test_limites_cambiados_abren_su_pr(raiz):
```

### Mensaje A

```
fix(vigilante): mejorar el ensayo para que siempre produzca un diff

- Cambia el método de ensayo para usar una clave `_ensayo` con el ID del run en lugar de modificar la fecha `consultado`.
- Evita que el ensayo falle cuando se ejecuta el mismo día que la última actualización de la tabla.
- Actualiza la documentación de verificación para reflejar el nuevo comportamiento del T11.
- Añade tests para asegurar que el ensayo genera un diff único y no altera los datos reales.

(leído server-side: 11696 chars ≈ 5268 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
fix(vigilante): el ensayo usa marca `_ensayo` en vez de tocar `consultado`

- `trabajo_precios` ya no fuerza `consultado = hoy` (que hoy ya es el valor real y no daba diff): añade `_ensayo` con el id del run (`GITHUB_RUN_ID`), que cambia con cada ejecución y que la carga de la tabla ignora como `_nota`.
- El cuerpo del PR de ensayo y el mensaje de error se actualizan para describir la marca `_ensayo` y la nueva causa del fallo.
- Nuevo test con la tabla real del paquete y `hoy == consultado`, verificando diff, marca con id del run y tabla intacta; el test existente del ensayo se ajusta al nuevo formato.
- Comentario del workflow y verificación T11 actualizados: el ensayo ya no depende de la fecha y se repite tras mezclar el PR.

(leído server-side: 11696 chars ≈ 5268 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 02

Diff: 2 ficheros, +30 −1

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 93d02c8a..b6c01356 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -23,9 +23,15 @@ concurrency:
 jobs:
   # ruff y el parser de JS dan el mismo veredicto en cualquier sistema: se corren una sola vez.
   # Lo que sí depende del SO son los tests, y por eso el job `test` va en matriz.
+  #
+  # El límite del job cubre los dos pasos del navegador con margen. Con 5 minutos, el 2026-10-27
+  # un `playwright install --with-deps` lento (3 min de apt en vez de ~25 s) dejó sin tiempo a
+  # los tests del panel (~2 min) y `lint` salió `cancelled` en main sin ningún fallo de código.
+  # Cada paso del navegador lleva su propio límite, y el job suma esos límites más un margen
+  # para el resto; `tests/test_ci_gate.py` lo ata.
   lint:
     runs-on: ubuntu-latest
-    timeout-minutes: 5
+    timeout-minutes: 12
     steps:
       - uses: actions/checkout@v7
 
@@ -69,11 +75,13 @@ jobs:
       # falla si se salta con CI=true: un test que se salta en todas partes es verde sobre cero
       # comprobaciones, que es un fallo que este repo ya cometió.
       - name: Install browser for the dashboard UI tests
+        timeout-minutes: 5
         run: |
           uv sync --group dev --group ui
           uv run playwright install --with-deps chromium
 
       - name: Dashboard UI (Playwright)
+        timeout-minutes: 5
         run: uv run pytest tests/test_dashboard_ui.py -q
 
   # El paquete es multiplataforma de verdad: rutas, locks entre procesos y las llamadas a la
diff --git a/tests/test_ci_gate.py b/tests/test_ci_gate.py
index 18158945..b98213b2 100644
--- a/tests/test_ci_gate.py
+++ b/tests/test_ci_gate.py
@@ -380,6 +380,27 @@ def test_the_tests_step_has_its_own_limit_lower_than_the_jobs():
     )
 
 
+def test_the_lint_job_limit_leaves_room_for_the_browser_steps():
+    """El job `lint` no puede quedarse sin tiempo antes que sus propios pasos del navegador.
+
+    El 2026-10-27 el job tenía 5 minutos: una instalación lenta del navegador (3 min) se comió el
+    tiempo de los tests del panel y `lint` salió `cancelled` en main sin ningún fallo de código.
+    Cada paso del navegador declara su límite, y el job debe superar su suma con margen para el
+    resto de pasos (checkout, uv, ruff, Node), que en verde tardan ~20 s.
+    """
+    job = yaml.safe_load(CI_YML.read_text(encoding="utf-8"))["jobs"]["lint"]
+    names = ("Install browser for the dashboard UI tests", "Dashboard UI (Playwright)")
+    limits = {p["name"]: p.get("timeout-minutes") for p in job["steps"] if p.get("name") in names}
+    assert set(limits) == set(names), f"faltan pasos del navegador en `lint`: {limits}"
+    assert all(v is not None for v in limits.values()), f"paso sin `timeout-minutes`: {limits}"
+
+    margin = 2
+    assert job["timeout-minutes"] >= sum(limits.values()) + margin, (
+        f"el límite de `lint` ({job['timeout-minutes']}) debe ser al menos la suma de sus pasos "
+        f"del navegador ({sum(limits.values())}) más {margin} de margen"
+    )
+
+
 def test_the_classifiers_are_the_blocking_cells_of_the_matrix():
     """`pyproject.toml` declara justo las versiones de la matriz del CLI, que bloquean todas (D8)."""
     import tomllib
```

### Mensaje A

```
ci(lint): da margen a los pasos del navegador

- Sube el límite del job `lint` de 5 a 12 minutos.
- Añade `timeout-minutes: 5` al paso de instalación del navegador y a los tests del panel Playwright.
- Documenta en el workflow por qué el job debe quedar por encima de la suma de sus pasos de navegador.
- Agrega un test en `tests/test_ci_gate.py` que exige ambos límites y que el job supere su suma con margen.
- Previene cancelaciones como las del 2026-10-27 por instalación lenta sin fallo de código.

(leído server-side: 3271 chars ≈ 1473 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
ci(workflow): aumentar límites de tiempo en el job de lint

- Incrementar el timeout del job `lint` de 5 a 12 minutos para evitar cancelaciones por lentitud en la instalación de navegadores.
- Añadir límites específicos de 5 minutos a los pasos de instalación y ejecución de Playwright para mayor control.
- Agregar una prueba en `test_ci_gate.py` para asegurar que el tiempo del job siempre cubra la suma de los pasos del navegador más un margen.
- Prevenir fallos de CI causados por fluctuaciones en la velocidad de descarga de dependencias del sistema.

(leído server-side: 3271 chars ≈ 1473 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 03

Diff: 4 ficheros, +6 −3

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index fa75a597..18e74de2 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,8 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+## [0.3.0] - 2026-07-09
+
 ### Added
 - Nueva tool `local_describe_image(path, question=None, max_words=200)` (F6): describe una
   imagen o responde una pregunta sobre ella con un modelo local de visión. La imagen se lee
diff --git a/docs/plans/plan-v0.2-mejoras.md b/docs/plans/plan-v0.2-mejoras.md
index 6c2a4717..f7d6e406 100644
--- a/docs/plans/plan-v0.2-mejoras.md
+++ b/docs/plans/plan-v0.2-mejoras.md
@@ -232,7 +232,8 @@ Ya cubierta por F2.1/F4.4 (`local_status` con VRAM vía nvidia-smi + `/api/backe
 - [x] F3 Awareness (docstrings, feedback, CLAUDE.md, skill, permisos, hooks, agentes) — hooks: recipe+scripts listos, instalación en settings.json pendiente (ver Discrepancias)
 - [x] F4 Log por rango + rotación + inflight
 - [x] F5 Seguridad + lock + release 0.2.0
-- [ ] (aparte) F6 Visión
+- [x] (aparte) F6 Visión — Qwen3-VL-8B Q4_K_M + mmproj Q8_0, tool `local_describe_image`,
+  0.3.0. Ver detalle en `plan-f6-vision.md`.
 - [ ] (aparte) F7 Groups llama-swap en el paquete (check/init + guardrails VRAM)
 
 ## Discrepancias encontradas durante la ejecución
diff --git a/pyproject.toml b/pyproject.toml
index 23cc12b5..27bb9656 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -1,6 +1,6 @@
 [project]
 name = "local-delegate-mcp"
-version = "0.2.1"
+version = "0.3.0"
 description = "Delegate mechanical text tasks to a local OpenAI-compatible LLM endpoint to conserve Claude subscription quota."
 readme = "README.md"
 requires-python = ">=3.11"
diff --git a/uv.lock b/uv.lock
index 25a07089..255c9a2b 100644
--- a/uv.lock
+++ b/uv.lock
@@ -377,7 +377,7 @@ wheels = [
 
 [[package]]
 name = "local-delegate-mcp"
-version = "0.2.1"
+version = "0.3.0"
 source = { editable = "." }
 dependencies = [
     { name = "fastapi" },
```

### Mensaje A

```
feat(visión): añade local_describe_image y publica 0.3.0

- Actualiza la versión del paquete y del lock a 0.3.0.
- Registra el cambio en CHANGELOG.md bajo la nueva sección [0.3.0].
- Marca F6 Visión como completado en el plan y referencia su detalle.
- Documenta la tool `local_describe_image` con modelo local de visión.

(leído server-side: 1964 chars ≈ 884 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
feat(core): implementar funcionalidad de visión local

- Actualizar la versión del proyecto a 0.3.0 en pyproject.toml y uv.lock
- Añadir la herramienta `local_describe_image` para descripción de imágenes
- Registrar el nuevo cambio en el CHANGELOG.md bajo la versión 0.3.0
- Marcar la funcionalidad F6 Visión como completada en el plan de mejoras

(leído server-side: 1964 chars ≈ 884 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): s
Inventa B (s/n): s
Lo principal A (s/p/n): s
Lo principal B (s/p/n): p
Específico A (s/n): s
Específico B (s/n): n
Mejor (A/B/=): A

## Par 04

Diff: 2 ficheros, +88 −20

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index ad09b584..52234910 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,15 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+### Changed
+- **El panel «En curso» del dashboard ya no se queda en blanco cuando no hay nada corriendo:**
+  enseña la **última delegación terminada** con cuánto hace, su tool, su modelo, su duración y el
+  tamaño de la entrada, y el contador sube en vivo. Antes solo mostraba lo que se estaba
+  ejecutando **en ese instante**, y como una tarea mecánica dura 2-4 segundos, el panel estaba
+  vacío casi siempre: se delegaba, terminaba, y quien miraba el dashboard un momento después no
+  veía **nada** — parecía que no había pasado. Se comprobó grabando el DOM durante una delegación
+  real de 3,4 s. (El refresco al volver a la pestaña ya existía; el problema no era ese.)
+
 ### Fixed
 - **`local_extract` con `path` devolvía siempre un error en vez de los datos.** La línea de ahorro
   («leído server-side: N chars…») se anexaba al texto del resultado, y como esta tool **parsea** su
diff --git a/src/local_delegate/web/metrics.py b/src/local_delegate/web/metrics.py
index 8949d402..0c433143 100644
--- a/src/local_delegate/web/metrics.py
+++ b/src/local_delegate/web/metrics.py
@@ -168,13 +168,17 @@ def _load(range_from: datetime, range_to: datetime) -> tuple[list[dict], list[st
     return rows, files_read
 
 
-def _last_event_ts() -> str | None:
-    """ts del evento más reciente de TODO el histórico (no del rango elegido).
+def _last_event() -> dict | None:
+    """El evento más reciente de TODO el histórico (no del rango elegido).
 
     El indicador EN CURSO/EN VIVO/EN REPOSO del dashboard tiene que ser independiente del
     selector de rango: mirar solo el rango hacía que "Hoy" (o un mes pasado) apagara el
     indicador aunque el MCP acabara de trabajar. Solo abre el archivo más nuevo y se apoya
     en el cache por (mtime, size), así que sondearlo es barato.
+
+    Devuelve la fila entera —y no solo su `ts`— porque el panel "En curso" enseña la última
+    delegación **terminada** cuando no hay ninguna viva: las tareas mecánicas duran 2-4 s y un
+    panel que solo muestra lo que corre ahora mismo está vacío casi siempre.
     """
     files = _log_files()
     if not files:
@@ -186,10 +190,16 @@ def _last_event_ts() -> str | None:
         for row in reversed(rows):
             ts = row.get("ts")
             if isinstance(ts, str) and ts:
-                return ts
+                return row
     return None
 
 
+def _last_event_ts() -> str | None:
+    """`ts` del evento más reciente, o `None` si el log está vacío."""
+    evento = _last_event()
+    return evento.get("ts") if evento else None
+
+
 def _aggregate(rows: list[dict]) -> dict:
     by_tool: dict[str, dict] = defaultdict(
         lambda: {
@@ -325,11 +335,20 @@ def inflight():
     rango seleccionado ni de la hora (posiblemente desajustada) del navegador.
     """
     snapshot = server.inflight_snapshot()
+    ultimo = _last_event()
     return JSONResponse(
         {
             "inflight": snapshot,
             "count": len(snapshot),
-            "last_event_ts": _last_event_ts(),
+            "last_event_ts": (ultimo or {}).get("ts"),
+            # Resumen de la última delegación TERMINADA, para que el panel diga algo cuando no
+            # hay nada corriendo. Solo los campos que se pintan: el log entero no hace falta.
+            "last_event": {
+                k: ultimo.get(k)
+                for k in ("ts", "tool", "model", "backend", "chars_in", "latency_ms", "ok")
+            }
+            if ultimo
+            else None,
             "now": datetime.now(UTC).isoformat(),
         }
     )
@@ -941,7 +960,7 @@ footer{color:var(--faint);font-size:11.5px;margin-top:26px;padding-top:18px;bord
 const CPT = 4, F = new Intl.NumberFormat('es'), PAGE = 10;
 const state = {events:[], range:'today', auto:true, charts:{},
   page:0, status:null, running:{}, backendUp:undefined, inflight:[],
-  activity:null, backendOrigin:null, backendHost:null};
+  activity:null, lastEvent:null, backendOrigin:null, backendHost:null};
 const cssv = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
 const tok = c => Math.round(c/CPT);
 const MONO = "'JetBrains Mono',ui-monospace,monospace";
@@ -1175,21 +1194,60 @@ async function pollInflight(){
       // "hace N minutos" seguiría siendo correcto
       skewMs: isFinite(serverNow) ? (Date.now() - serverNow) : 0,
     };
-    renderBackend(); renderTools(); updateLive();
-    document.getElementById('inflightBody').innerHTML = state.inflight.length
-      ? state.inflight.map(it=>{
-          const chunk = it.chunks ? `<span class="chunkchip">trozo ${it.chunk||1}/${it.chunks}</span>` : '';
-          const org = it.backend ? `<span class="org ${it.backend}">${it.backend==='remote'?'remoto':'local'}</span>` : '';
-          return `<div class="ifrow"><span class="spin"></span><span class="badge">${it.tool}</span>
-            <span class="badge model">${it.model}</span>${chunk}${org}
-            <span class="num" style="color:var(--mut)">${it.elapsed_s}s · ${F.format(it.chars_in||0)} chars</span></div>`;
-        }).join('')
-      : '<div class="ifrow" style="color:var(--faint)">Sin delegaciones en curso</div>';
-    document.getElementById('inflightHead').innerHTML =
-      'En curso' + (state.inflight.length ? ' <span class="num" style="color:var(--amber)">('+state.inflight.length+')</span>' : '');
+    state.lastEvent = ij.last_event || null;
+    renderBackend(); renderTools(); updateLive(); renderInflight();
   }catch(e){ /* el panel de inflight es opcional: si falla, la web sigue funcionando */ }
 }
 
+// Pinta el panel "En curso". Se llama desde pollInflight (datos frescos, 2s) y desde updateLive
+// (1s), para que el "hace Ns" de la última terminada suba suave sin pedir nada al servidor.
+function renderInflight(){
+  const body = document.getElementById('inflightBody');
+  const head = document.getElementById('inflightHead');
+  if(!body || !head) return;
+
+  if(state.inflight.length){
+    body.innerHTML = state.inflight.map(it=>{
+      const chunk = it.chunks ? `<span class="chunkchip">trozo ${it.chunk||1}/${it.chunks}</span>` : '';
+      const org = it.backend ? `<span class="org ${it.backend}">${it.backend==='remote'?'remoto':'local'}</span>` : '';
+      return `<div class="ifrow"><span class="spin"></span><span class="badge">${it.tool}</span>
+        <span class="badge model">${it.model}</span>${chunk}${org}
+        <span class="num" style="color:var(--mut)">${it.elapsed_s}s · ${F.format(it.chars_in||0)} chars</span></div>`;
+    }).join('');
+    head.innerHTML = 'En curso <span class="num" style="color:var(--amber)">('+state.inflight.length+')</span>';
+    return;
+  }
+
+  // Nada corriendo. Una delegación mecánica dura 2-4 s, así que este es el estado normal del
+  // panel aunque el MCP acabe de trabajar: enseñar la última terminada evita que parezca que
+  // no pasó nada. El desfase de reloj ya está medido en state.activity.skewMs.
+  const ev = state.lastEvent;
+  if(ev && ev.ts){
+    const skew = (state.activity && state.activity.skewMs) || 0;
+    const hace = Math.max(0, Math.round((Date.now() - skew - Date.parse(ev.ts))/1000));
+    const org = ev.backend ? `<span class="org ${ev.backend}">${ev.backend==='remote'?'remoto':'local'}</span>` : '';
+    const dur = ev.latency_ms!=null ? (ev.latency_ms/1000).toFixed(1)+'s · ' : '';
+    const marca = ev.ok===false
+      ? '<span class="num" style="color:var(--red)">✕</span>'
+      : '<span class="num" style="color:var(--ok)">✓</span>';
+    body.innerHTML = `<div class="ifrow" style="opacity:.75">${marca}
+      <span class="num" style="color:var(--faint)">hace ${fmtHace(hace)}</span>
+      <span class="badge">${ev.tool||'?'}</span>
+      <span class="badge model">${ev.model||'?'}</span>${org}
+      <span class="num" style="color:var(--mut)">${dur}${F.format(ev.chars_in||0)} chars</span></div>`;
+  } else {
+    body.innerHTML = '<div class="ifrow" style="color:var(--faint)">Sin delegaciones todavía</div>';
+  }
+  head.innerHTML = 'En curso';
+}
+
+function fmtHace(s){
+  if(s < 60) return s+'s';
+  if(s < 3600) return Math.floor(s/60)+' min';
+  if(s < 86400) return Math.floor(s/3600)+' h';
+  return Math.floor(s/86400)+' d';
+}
+
 // --- Sistema: /api/system (RAM/VRAM + procesos, 5s) ---
 function fmtMB(mb){ return mb>=1024 ? (mb/1024).toFixed(1)+' GiB' : F.format(Math.round(mb))+' MiB'; }
 function meterHTML(lbl,valTxt,pct){
@@ -1471,9 +1529,10 @@ setInterval(()=>{ if(state.auto) fetchData(); },15000);
 setInterval(pollInflight,2000);
 setInterval(pollSystem,5000);
 setInterval(fetchStatus,60000);
-// El indicador de actividad se repinta cada segundo aunque el auto-refresco esté apagado:
-// "EN VIVO -> EN REPOSO" es una transición por PASO DEL TIEMPO, no por llegada de datos.
-setInterval(updateLive,1000);
+// El indicador de actividad y el "hace Ns" del panel se repintan cada segundo aunque el
+// auto-refresco esté apagado: "EN VIVO -> EN REPOSO" y "hace 8s -> hace 9s" son transiciones
+// por PASO DEL TIEMPO, no por llegada de datos.
+setInterval(()=>{ updateLive(); renderInflight(); },1000);
 // Los sondeos se pausan con la pestaña oculta; al volver, refresca ya en vez de esperar al
 // siguiente tick (antes se veía el estado congelado de hace horas).
 document.addEventListener('visibilitychange',()=>{
```

### Mensaje A

```
fix(doctor): comprueba que cada rol tenga su modelo servido (#656)

- Añade el chequeo service.role_models al doctor.
- Compara el modelo de cada rol con los ids de BASE_URL/models.
- Si falta un rol de texto, avisa con su id y con su variable LOCAL_DELEGATE_MODEL_*.
- Si solo falta visión, el chequeo sigue en ok con una nota.
- Un id sin etiqueta coincide con el <id>:latest de Ollama.
```

### Mensaje B

```
feat(web): panel «En curso» muestra la última delegación terminada

- Expone en `/api/inflight` un resumen de la última fila del log (`ts`, `tool`, `model`, `backend`, `chars_in`, `latency_ms`, `ok`), reutilizable además para `last_event_ts`.
- Pinta el panel con la última delegación terminada (hace X, tool, modelo, duración y chars) cuando no hay nada corriendo, evitando que se vea vacío entre tareas de 2-4 s.
- Repinta el contador cada segundo para que «hace Ns» suba suave sin pedir datos al servidor.
- Mantiene el comportamiento anterior cuando hay delegaciones activas y añade formato compacto de tiempo transcurrido.

(leído server-side: 9531 chars ≈ 4293 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): s
Inventa B (s/n): n
Lo principal A (s/p/n): n
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 05

Diff: 2 ficheros, +2 −0

```diff
diff --git a/src/local_delegate/cooldown.py b/src/local_delegate/cooldown.py
index 367a3b0a..7d58497f 100644
--- a/src/local_delegate/cooldown.py
+++ b/src/local_delegate/cooldown.py
@@ -344,6 +344,7 @@ class CooldownState:
                     try:
                         set_aside(self._path)
                     except OSError:
+                        # Sin copia apartada se sigue igual: el fichero dañado se reescribe abajo.
                         pass
                 data = state.data
                 if apply(data) is False:
diff --git a/src/local_delegate/recompute.py b/src/local_delegate/recompute.py
index 19b57eef..1c2ad124 100644
--- a/src/local_delegate/recompute.py
+++ b/src/local_delegate/recompute.py
@@ -143,6 +143,7 @@ def _log_files(log_dir: Path) -> list[tuple[Path, str | None]]:
         if same_dir and legacy.is_file() and legacy.resolve() not in known:
             out.append((legacy, None))
     except OSError:
+        # Sin poder resolver las rutas no se suma el log legado: solo los ficheros mensuales.
         pass
     return out
 
```

### Mensaje A

```
docs(cooldown, recompute): añadir comentarios explicativos en excepciones

- Añadir comentario en cooldown.py para explicar la gestión de errores al intentar realizar una copia de seguridad.
- Añadir comentario en recompute.py para aclarar el comportamiento ante errores de resolución de rutas.
- Mejorar la documentación del código para facilitar el mantenimiento de los bloques try-except.

(leído server-side: 1077 chars ≈ 485 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
docs(local_delegate): documentar fallback ante errores OSError

- Añade un comentario en cooldown.py indicando que si falla set_aside, el flujo continúa y el estado dañado se reescribe luego.
- Añade un comentario en recompute.py indicando que sin poder resolver rutas no se incorpora el log legado; solo se usan los ficheros mensuales.
- Clarifica el comportamiento existente para evitar confundir el silencio de excepción con una mejora funcional.

(leído server-side: 1077 chars ≈ 485 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 06

Diff: 1 ficheros, +2 −2

```diff
diff --git a/.github/vigilante/limites-de-uso.txt b/.github/vigilante/limites-de-uso.txt
index cd4c4d6e..fc2e9b53 100644
--- a/.github/vigilante/limites-de-uso.txt
+++ b/.github/vigilante/limites-de-uso.txt
@@ -2,7 +2,7 @@ How do usage and length limits work?
 
 When working with Claude, you may encounter two different types of limits that work in distinct ways: usage limits and length limits. Understanding the difference between these can help you use Claude more effectively.
 What are usage limits?
-Usage limits control how much you can interact with Claude over a specific time period. Think of this as your "conversation budget" that determines how many messages you can send to Claude, or how long you can work with Claude Code, before needing to wait for your limit to reset.
+Usage limits control how much you can interact with Claude over a specific time period. Think of this as your "conversation budget" that determines how many messages you can send to Claude, or how long you can work with Claude Code, before needing to wait for your limit to reset. Paid plans have two types of usage limits: a session limit that resets every five hours, and weekly limits that reset once every week.
 Your usage is affected by several factors, including the length and complexity of your conversations, the features you use, which Claude model you're chatting with, and the effort level you've selected. Different subscription plans (Pro, Max, Team, etc.) have different usage allowances, with paid plans offering higher limits.
 Note that your usage of all different Claude product surfaces (claude.ai, Claude Code, Claude Desktop) counts towards the same usage limit.
 Learn more about changing the model, effort, and thinking settings.
@@ -32,4 +32,4 @@ Turn off tools you don't need: Turn off apps you've connected when a conversatio
 Note: Tools and connectors are token-intensive, so managing them helps both maximize your available context window and optimize your usage limits.
 Key differences
 The main distinction is that usage limits control how much you can use Claude across all your conversations, while length limits control how long any single conversation can become. Usage limits are about quantity over time, while length limits are about the depth and complexity of individual conversations.
-If you hit your usage limit, you'll need to wait for it to reset, upgrade your plan, or purchase usage credits. If you hit a length limit, you can start a new conversation or use features like projects to work with larger amounts of information more efficiently.
+If you hit your session limit or weekly limit, you can wait for it to reset or upgrade your plan. With usage credits enabled, your work continues on usage credits instead of stopping. If you hit a length limit, you can start a new conversation or use features like projects to work with larger amounts of information more efficiently.
```

### Mensaje A

```
docs(vigilante): detallar tipos de límites de uso

- Añadir información sobre los límites de sesión y semanales para planes de pago.
- Explicar el funcionamiento de los créditos de uso cuando se alcanzan los límites.
- Clarificar las opciones disponibles para los usuarios al agotar su cuota.

(leído server-side: 2918 chars ≈ 1314 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
docs(límites-de-uso): aclarar límites de sesión y semanales

- - Añade que los planes de pago incluyen un límite de sesión que se reinicia cada cinco horas y límites semanales que se reinician una vez por semana.
- - Actualiza la sección de diferencias para distinguir límites de sesión/semanales, créditos de uso y límite de longitud.
- - Explica que con créditos de uso activados el trabajo continúa con créditos en lugar de detenerse.
- - Ayuda a los usuarios a entender cuándo esperar, cambiar de plan o usar una conversación nueva.

(leído server-side: 2918 chars ≈ 1314 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 07

Diff: 2 ficheros, +15 −2

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index 1f03f108..ad9d5414 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -30,6 +30,15 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
   en vivo, así que un índice degradado bloqueará PRs sin que nada esté roto.
 
 ### Fixed
+- **Dos líneas de la landing competían con la retícula del fondo.** El papel de la página es una
+  retícula de 1px de `--hair` cada **64px**, y tanto el borde superior del pie como el separador de
+  cada fila de la tabla de tools eran **exactamente eso mismo** —1px sólido de `--hair`— cayendo
+  donde la retícula no pasa: se leían como líneas del papel mal alineadas. El pie **pierde el borde**
+  y deja que la retícula lo cruce entera; el separador de la tabla pasa a **punteado**, que es el
+  recurso que ya usaba `.line .dots` del recibo para un contenido de dos columnas idéntico. La
+  textura distinta es lo que desambigua: dice «esto es una tabla», no «esto es el papel».
+  Comprobado en el navegador en los dos temas.
+
 - **El botón de idioma activo de la landing dejaba de usar el amarillo de la vía local.** En esa
   paleta el amarillo tiene un solo significado y está escrito en el propio CSS —«la vía que se
   toma»—, y elegir idioma no es tomar una ruta: la misma mezcla que se corrigió en el titular, en
diff --git a/site/index.html b/site/index.html
index 92ee8980..935fec9e 100644
--- a/site/index.html
+++ b/site/index.html
@@ -337,7 +337,11 @@ a:focus-visible, button:focus-visible {
   text-align: left; font-family: var(--cond); font-size: 0.72rem; letter-spacing: 0.18em;
   text-transform: uppercase; color: var(--muted); padding-bottom: 12px;
 }
-.tools td { padding: 7px 12px 7px 0; border-bottom: 1px solid var(--hair); vertical-align: baseline; }
+/* Separador punteado y no continuo: la retícula del fondo son líneas de 1px de `--hair` cada 64px,
+   así que un `border-bottom` sólido del mismo color y grosor se lee como una línea de esa retícula
+   que no cuadra con ninguna. El punteado dice «esto es una tabla», no «esto es el papel», y es el
+   mismo recurso que ya usa `.line .dots` del recibo para un contenido de dos columnas idéntico. */
+.tools td { padding: 7px 12px 7px 0; border-bottom: 1px dotted var(--hair); vertical-align: baseline; }
 .tools tr td:first-child { color: var(--ink); white-space: nowrap; }
 .tools tr td:last-child { color: var(--muted); }
 .tbl-scroll { overflow-x: auto; }
@@ -388,7 +392,7 @@ a:focus-visible, button:focus-visible {
 .btn.ghost { background: transparent; color: var(--ink); }
 
 footer {
-  border-top: 1px solid var(--hair); margin-top: 90px; padding: 30px 0 60px;
+  margin-top: 90px; padding: 30px 0 60px;
   font-family: var(--mono); font-size: 0.76rem; color: var(--muted);
   display: flex; flex-wrap: wrap; gap: 10px 26px; justify-content: space-between;
 }
```

### Mensaje A

```
fix(landing): separa líneas de contenido de la retícula del fondo

- Quita el borde superior del pie para que la retícula de 1px de `--hair` cada 64px la cruce entera.
- Cambia el separador de filas de la tabla de tools a punteado, evitando que se lea como una línea del papel.
- Mantiene el punteado como el mismo recurso que usa `.line .dots` del recibo para contenido de dos columnas.
- Verifica el resultado visual en el navegador en los dos temas.

(leído server-side: 2848 chars ≈ 1282 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
fix(ui): corregir alineación visual con la retícula de fondo

- Cambiar el borde de la tabla a punteado para evitar conflictos con la retícula de 1px.
- Eliminar el borde superior del pie de página para que la retícula lo cruce sin interrupciones.
- Actualizar el CHANGELOG.md con la explicación técnica de la corrección visual.

(leído server-side: 2848 chars ≈ 1282 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 08

Diff: 3 ficheros, +80 −78

```diff
diff --git a/tests/panel_server.py b/tests/panel_server.py
new file mode 100644
index 00000000..3eea3722
--- /dev/null
+++ b/tests/panel_server.py
@@ -0,0 +1,52 @@
+"""The real dashboard served in a thread, on a port the system assigns.
+
+The browser tests (`test_dashboard_ui.py`, `test_panel_xss_ui.py`) used to listen on fixed ports
+(9495 shared by a dozen tests, 9486–9499, 9511) and relied on `xdist_group` + `--dist loadgroup`
+to run them all in one worker. That grouping is not a guarantee: pytest 9.2 stopped honouring the
+node-id suffix that pytest-xdist 3.8.0 uses for `loadgroup` (pytest-dev/pytest-xdist#1386), the
+module was spread over four workers and 18 tests failed with `address already in use`.
+
+Here uvicorn binds port 0 itself and the port is read back from the listening socket, so there is
+no window between choosing a port and taking it, and two servers can never ask for the same one.
+"""
+
+from __future__ import annotations
+
+import threading
+import time
+from typing import Self
+
+import uvicorn
+
+from local_delegate.web import metrics
+
+
+class PanelServer:
+    """`with PanelServer() as server:` serves `metrics.app`; `server.url` is its root URL."""
+
+    def __init__(self, what: str = "el dashboard") -> None:
+        self._what = what
+        self._server = uvicorn.Server(
+            uvicorn.Config(metrics.app, host="127.0.0.1", port=0, log_level="error")
+        )
+        self._thread = threading.Thread(target=self._server.run, daemon=True)
+        self.port = 0
+        self.url = ""
+
+    def __enter__(self) -> Self:
+        self._thread.start()
+        for _ in range(200):
+            if self._server.started:
+                self.port = self._server.servers[0].sockets[0].getsockname()[1]
+                self.url = f"http://127.0.0.1:{self.port}/"
+                return self
+            if not self._thread.is_alive():
+                break
+            time.sleep(0.05)
+        self._server.should_exit = True
+        self._thread.join(timeout=10)
+        raise RuntimeError(f"{self._what} no llegó a levantar")
+
+    def __exit__(self, *_exc) -> None:
+        self._server.should_exit = True
+        self._thread.join(timeout=10)
diff --git a/tests/test_dashboard_ui.py b/tests/test_dashboard_ui.py
index b30c5c8a..b4c677c9 100644
--- a/tests/test_dashboard_ui.py
+++ b/tests/test_dashboard_ui.py
@@ -25,14 +25,12 @@ from __future__ import annotations
 import json
 import os
 import re
-import threading
 import time
 from datetime import UTC, datetime, timedelta
 from pathlib import Path
-from typing import Self
 
 import pytest
-import uvicorn
+from panel_server import PanelServer
 
 from local_delegate import config, i18n
 from local_delegate.web import metrics
@@ -42,9 +40,9 @@ pytest.importorskip("playwright.sync_api", reason="Playwright no está instalado
 from playwright.sync_api import Error as PlaywrightError
 from playwright.sync_api import sync_playwright
 
-# Todo el módulo en un mismo worker de `pytest-xdist` (`--dist loadgroup`): sus servidores
-# escuchan en puertos fijos (9495 lo comparten una docena de tests), así que dos workers
-# chocarían al levantarlos. En serie dentro del grupo, el resto de la suite sigue en paralelo.
+# Todo el módulo en un mismo worker de `pytest-xdist` (`--dist loadgroup`), para no abrir un
+# Chromium por worker. Ya no protege puertos: cada servidor pide uno libre (`panel_server`),
+# porque con pytest 9.2 y pytest-xdist 3.8.0 este grupo dejó de respetarse.
 pytestmark = pytest.mark.xdist_group("dashboard_ui")
 
 
@@ -95,29 +93,6 @@ def _events(count: int) -> str:
     return "\n".join(lines) + "\n"
 
 
-class _Server:
-    """Sirve el dashboard real en un hilo, contra un log de uso controlado."""
-
-    def __init__(self, port: int) -> None:
-        self._server = uvicorn.Server(
-            uvicorn.Config(metrics.app, host="127.0.0.1", port=port, log_level="error")
-        )
-        self._thread = threading.Thread(target=self._server.run, daemon=True)
-        self.url = f"http://127.0.0.1:{port}/"
-
-    def __enter__(self) -> Self:
-        self._thread.start()
-        for _ in range(200):
-            if self._server.started:
-                return self
-            time.sleep(0.05)
-        raise RuntimeError("el dashboard no llegó a levantar")
-
-    def __exit__(self, *_exc) -> None:
-        self._server.should_exit = True
-        self._thread.join(timeout=10)
-
-
 @pytest.fixture(autouse=True)
 def backend_down(request, monkeypatch):
     """El backend del panel de prueba es el servidor que corta cada conexión de la suite
@@ -139,7 +114,7 @@ def panel(tmp_path, monkeypatch):
     (tmp_path / f"usage-{today:%Y%m}.jsonl").write_text(_events(per_page + 3), encoding="utf-8")
     metrics._FILE_CACHE.clear()  # cachea por (mtime, size); el fichero es nuevo en cada test
 
-    with _Server(9498) as server:
+    with PanelServer() as server:
         yield server.url, per_page
 
 
@@ -387,7 +362,7 @@ def measurements(tmp_path_factory):
         mp.setattr(config, "USAGE_LOG", folder / "usage.jsonl")
         mp.setattr(config, "WEB_FONTS", True)
         metrics._FILE_CACHE.clear()
-        with _Server(9497) as server, sync_playwright() as pw:
+        with PanelServer() as server, sync_playwright() as pw:
             browser = _browser(pw)
             # `locale` explícito (REQ-043): el fixture `new_page` no llega a un fixture de módulo.
             page = browser.new_page(locale="es-ES")
@@ -583,7 +558,7 @@ def test_cards_only_use_the_panel_fonts(tmp_path, monkeypatch, state, new_page,
     today = datetime.now(UTC)
     (tmp_path / f"usage-{today:%Y%m}.jsonl").write_text(_showcase_log(), encoding="utf-8")
     metrics._FILE_CACHE.clear()
-    with _Server(9496) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = new_page(browser, viewport={"width": 1440, "height": 1000})
         page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
@@ -703,7 +678,7 @@ def test_cost_quota_and_image_cards_carry_figures_not_paragraphs(
     idiomas, y las cifras con los separadores de cada uno (REQ-026)."""
     lang = _lang_of(browser_locale)
     _cost_and_image_log(tmp_path, monkeypatch)
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = new_page(browser)
         page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
@@ -733,7 +708,7 @@ def test_the_info_dialog_carries_the_text_and_closes_with_esc(tmp_path, monkeypa
     """El ⓘ de la tarjeta de coste abre un diálogo con los supuestos, la calibración de la cuota y
     la nota de las imágenes; Esc lo cierra y el foco vuelve al botón."""
     _cost_and_image_log(tmp_path, monkeypatch)
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = new_page(browser)
         page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
@@ -780,7 +755,7 @@ def test_the_calibrated_quota_appears_as_a_meter(tmp_path, monkeypatch, new_page
         data["quota"] = calibrated_quota
         path.fulfill(response=response, body=json.dumps(data))
 
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = new_page(browser)
         page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
@@ -949,7 +924,7 @@ def test_the_kpi_unit_is_not_cut_off(tmp_path, monkeypatch, fonts, new_page):
         path.fulfill(response=response, body=json.dumps(data))
 
     overflows = {}
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         for width in (1280, 1366, 1440):
             for theme in ("dark", "light"):
@@ -1016,7 +991,7 @@ def test_kpi_cards_keep_their_width_with_a_huge_figure(
         path.fulfill(response=response, body=json.dumps(data))
 
     measured = {}
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         for width in (1440, 1280, 720, 390):
             for figures in ("normales", "enormes"):
@@ -1112,7 +1087,7 @@ def test_kpi_edges_line_up_with_the_panels_above(
     capturas, cada tarjeta mide lo mismo de ancho y de alto."""
     _cost_and_image_log(tmp_path, monkeypatch)
     measured = {}
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         for width in (1440, 1280, 1024, 720, 390):
             for name, figures in _USER_FIGURES.items():
@@ -1218,7 +1193,7 @@ def test_large_figures_keep_clear_of_the_next_column(tmp_path, monkeypatch, font
         path.fulfill(response=response, body=json.dumps(data))
 
     measured = {}
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         for width in (1440, 1280, 1024):
             page = new_page(browser, viewport={"width": width, "height": 900})
@@ -1332,7 +1307,7 @@ def test_no_table_shows_internal_keys(tmp_path, monkeypatch):
     de modelo (primera columna del coste) ya empiezan en mayúscula; los de proceso y tool no pasan
     por aquí (son nombres propios)."""
     _cost_and_image_log(tmp_path, monkeypatch)
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser, page = _full_page(pw, server.url)
         cells = page.evaluate(_FIRST_COLUMNS)
         effort = page.inner_text("#costBody tbody tr td:nth-child(3)")
@@ -1380,7 +1355,7 @@ def test_all_tables_share_typography_per_column(tmp_path, monkeypatch):
     """Primera columna y cabecera con la misma familia y tamaño en todas las tablas del panel,
     también la de procesos de Sistema (antes en 12 px)."""
     _cost_and_image_log(tmp_path, monkeypatch)
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser, page = _full_page(pw, server.url)
         page.wait_for_selector("#procTable tbody td")
         tables = page.evaluate(_TABLE_TYPOGRAPHY)
@@ -1394,7 +1369,7 @@ def test_all_tables_share_typography_per_column(tmp_path, monkeypatch):
 def test_the_hooks_note_is_in_the_dialog(tmp_path, monkeypatch):
     """El párrafo de «los hooks sugieren» ya no está en la tarjeta: lo abre su ⓘ."""
     _cost_and_image_log(tmp_path, monkeypatch)
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser, page = _full_page(pw, server.url)
         body = page.inner_text("#hooksBody")
         paragraphs = page.evaluate(
@@ -1438,7 +1413,7 @@ def test_the_kpi_row_is_symmetric_and_uses_decimal_comma(tmp_path, monkeypatch,
     ningún número usa punto decimal."""
     _cost_and_image_log(tmp_path, monkeypatch)
     results = {}
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         for width in (1280, 1366, 1440, 400):
             for theme in ("dark", "light"):
                 browser, page = _full_page(pw, server.url, width, theme, fonts)
@@ -1464,7 +1439,7 @@ def test_system_shows_the_gpu_load_as_a_bar(tmp_path, monkeypatch):
     """La cabecera de Sistema ya no lleva «GPU 68%»: la carga es una fila con barra, entre la RAM y
     la VRAM, y todas las cifras van con coma decimal y espacio antes de %."""
     _cost_and_image_log(tmp_path, monkeypatch)
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser, page = _full_page(pw, server.url)
         header = page.evaluate(
             "() => [...document.querySelectorAll('.panel-h')]"
@@ -1534,7 +1509,7 @@ def test_the_hero_line_does_not_overlap_its_hint(tmp_path, monkeypatch, fonts):
     en ubuntu la de reserva es más ancha)."""
     _cost_and_image_log(tmp_path, monkeypatch)
     measurements = {}
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         for width in (1280, 1366, 1440, 400):
             for theme in ("dark", "light"):
                 browser, page = _full_page(pw, server.url, width, theme, fonts)
@@ -1603,7 +1578,7 @@ def test_backend_and_in_flight_speak_spanish(tmp_path, monkeypatch, new_page):
             "total_cache_tokens": 214880,
         },
     }
-    with _Server(9495) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = new_page(browser)
         page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
@@ -1722,7 +1697,7 @@ def test_the_tests_switch_requests_all_three_with_the_parameter(tmp_path, monkey
     opened = test_windows.start(tmp_path, "en vivo", now=now + timedelta(seconds=5))
     metrics._FILE_CACHE.clear()
     requested: list[str] = []
-    with _Server(9487) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = new_page(browser, viewport={"width": 1440, "height": 1000})
         page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
@@ -1977,7 +1952,7 @@ def test_two_visitors_in_two_languages_against_one_daemon(tmp_path, monkeypatch,
     lo ve entero en inglés —también las causas y los roles que redacta el servidor—, y a uno
     `es-ES`, que lo ve en español."""
     _cost_and_image_log(tmp_path, monkeypatch)
-    with _Server(9499) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         english = _lang_page(new_page, browser, server.url, locale="en-US")
         spanish = _lang_page(new_page, browser, server.url, locale="es-ES")
@@ -2000,7 +1975,7 @@ def test_one_word_left_in_spanish_is_caught_in_the_english_DOM(tmp_path, monkeyp
     """Control positivo de REQ-025: «Latencia» sin traducir (el inglés con el texto español) salta."""
     _cost_and_image_log(tmp_path, monkeypatch)
     monkeypatch.setitem(i18n.catalog("en"), "panel.kpi.latency.label", "Latencia")
-    with _Server(9499) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = _lang_page(new_page, browser, server.url, locale="en-US")
         _open_full(page, server.url, "en")
@@ -2087,7 +2062,7 @@ def test_event_row_opens_dialog_with_enter(tmp_path, monkeypatch, new_page):
     }
     (tmp_path / f"usage-{now:%Y%m}.jsonl").write_text(json.dumps(event) + "\n", encoding="utf-8")
     metrics._FILE_CACHE.clear()
-    with _Server(9486) as server, sync_playwright() as pw:
+    with PanelServer() as server, sync_playwright() as pw:
         browser = _browser(pw)
         page = new_page(browser)
         page.route(re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/"), lambda r: r.abort())
diff --git a/tests/test_panel_xss_ui.py b/tests/test_panel_xss_ui.py
index b8ba856c..3ad58fe5 100644
--- a/tests/test_panel_xss_ui.py
+++ b/tests/test_panel_xss_ui.py
@@ -16,13 +16,10 @@ Los dos, en tema claro y oscuro. La guarda estática que cuenta las plantillas e
 from __future__ import annotations
 
 import json
-import threading
-import time
 from datetime import UTC, datetime
-from typing import Self
 
 import pytest
-import uvicorn
+from panel_server import PanelServer
 
 from local_delegate import config
 from local_delegate.web import metrics
@@ -32,9 +29,8 @@ pytest.importorskip("playwright.sync_api", reason="Playwright no está instalado
 from playwright.sync_api import Error as PlaywrightError
 from playwright.sync_api import sync_playwright
 
-# Puerto fijo propio, y en el mismo grupo de xdist que los demás tests de navegador.
+# En el mismo grupo de xdist que los demás tests de navegador; el puerto lo asigna el sistema.
 pytestmark = pytest.mark.xdist_group("dashboard_ui")
-PORT = 9511
 
 
 def _payload(field: str) -> str:
@@ -45,27 +41,6 @@ def _payload(field: str) -> str:
 HOSTILE_FIELDS = ("tool", "model", "source", "model_requested", "backend", "chunks")
 
 
-class _Server:
-    def __init__(self, port: int) -> None:
-        self._server = uvicorn.Server(
-            uvicorn.Config(metrics.app, host="127.0.0.1", port=port, log_level="error")
-        )
-        self._thread = threading.Thread(target=self._server.run, daemon=True)
-        self.url = f"http://127.0.0.1:{port}/"
-
-    def __enter__(self) -> Self:
-        self._thread.start()
-        for _ in range(200):
-            if self._server.started:
-                return self
-            time.sleep(0.05)
-        raise RuntimeError("el panel no llegó a levantar")
-
-    def __exit__(self, *_exc) -> None:
-        self._server.should_exit = True
-        self._thread.join(timeout=10)
-
-
 @pytest.fixture(autouse=True)
 def backend_down(request, monkeypatch):
     """El backend es el servidor que corta cada conexión de la suite, no el llama-swap real."""
@@ -93,7 +68,7 @@ def hostile_panel(tmp_path, monkeypatch):
     log = tmp_path / f"usage-{now:%Y%m}.jsonl"
     log.write_text(json.dumps(event, ensure_ascii=False) + "\n", encoding="utf-8")
     metrics._FILE_CACHE.clear()
-    with _Server(PORT) as server:
+    with PanelServer("el panel") as server:
         yield server.url
 
 
```

### Mensaje A

```
test(tests): usar puertos dinámicos para evitar conflictos en tests

- Crea `PanelServer` para gestionar servidores Uvicorn en hilos con puerto 0.
- Elimina la clase interna `_Server` de los archivos de test.
- Sustituye puertos fijos por asignación dinámica del sistema para evitar errores de `address already in use`.
- Mejora la compatibilidad con `pytest-xdist` al no depender de puertos estáticos.

(leído server-side: 17922 chars ≈ 8072 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
test(panel): usar puerto libre para el servidor de pruebas

- - Añade `tests/panel_server.py` con `PanelServer`, que levanta el dashboard en uvicorn con puerto 0 y lee el puerto real del socket, eliminando la ventana entre elegir y tomar el puerto.
- - Sustituye los `_Server` locales y los puertos fijos (9495-9499, 9486, 9497, 9511) por `PanelServer` en `test_dashboard_ui.py` y `test_panel_xss_ui.py`.
- - Deja el `xdist_group` solo para no abrir un Chromium por worker, ya que con pytest 9.2 y pytest-xdist 3.8.0 el grupo deja de respetarse.

(leído server-side: 17922 chars ≈ 8072 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 09

Diff: 4 ficheros, +209 −15

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index 5070d146..5909b9fc 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -37,6 +37,7 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
   tiene el turno o la plaza, ni cambio de quién lo tiene), la llamada falla en el acto con «cola
   saturada…», qué hay por delante y qué hacer, en vez de bloquear al cliente hasta su plazo. Una
   cola lenta que avanza no corta a nadie, y una llamada sola, sin cola, no cambia.
+- En Windows, «En curso» y la banda del mod ya no arrastran durante 30 min las delegaciones de un daemon o proceso `stdio` que murió (issue #483): `_pid_alive` comprobaba solo que el proceso se pudiera abrir, y eso funciona mientras alguien conserve un handle suyo. Ahora pide el código de salida y solo `STILL_ACTIVE` cuenta como vivo; el handle se cierra siempre. Un PID que existe pero no se puede consultar (otro usuario: acceso denegado en Windows, `EPERM` en Linux y macOS) cuenta como vivo, en vez de purgarse.
 
 ## [0.44.2] - 2026-10-28
 
diff --git a/docs/wiki/Savings-and-metrics.md b/docs/wiki/Savings-and-metrics.md
index 51fed6ac..b461c629 100644
--- a/docs/wiki/Savings-and-metrics.md
+++ b/docs/wiki/Savings-and-metrics.md
@@ -848,6 +848,13 @@ El estado en curso vive en `LOG_DIR/inflight.json` con lock y limpieza de PID: e
 llamadas de todas las sesiones que comparten el mismo usuario, incluso durante una migración en la
 que todavía convivan clientes HTTP y procesos `stdio`.
 
+La limpieza descarta la entrada de un proceso muerto en la siguiente lectura de `/api/inflight`.
+En Windows, desde la 0.45.0 (issue #483), un PID cuenta como vivo solo si su código de salida es
+`STILL_ACTIVE`: antes bastaba con poder abrir el proceso, y eso funciona mientras alguien conserve
+un handle suyo, así que las entradas de un daemon o un proceso `stdio` muerto esperaban los 30 min
+de caducidad. Un PID que existe pero es de otro usuario (acceso denegado) cuenta como vivo; la
+caducidad de 30 min sigue de red de seguridad.
+
 ## APIs
 
 | Endpoint | Devuelve |
diff --git a/src/local_delegate/server.py b/src/local_delegate/server.py
index e11c871c..e5e7633b 100644
--- a/src/local_delegate/server.py
+++ b/src/local_delegate/server.py
@@ -276,29 +276,87 @@ def _inflight_file() -> Path:
     return config.LOG_DIR / "inflight.json"
 
 
+_STILL_ACTIVE = 259  # GetExitCodeProcess: the process has not exited yet
+_ERROR_ACCESS_DENIED = 5
+_win_kernel32 = None
+
+
+def _kernel32():
+    """kernel32 of our own, with explicit signatures and `use_last_error` (issue #483).
+
+    A private `WinDLL` rather than `ctypes.windll.kernel32`: the latter is shared by the whole
+    process, so setting `argtypes` there would change it for any other caller, and only a library
+    loaded with `use_last_error=True` makes `ctypes.get_last_error()` reliable.
+    """
+    global _win_kernel32
+    if _win_kernel32 is None:
+        import ctypes
+        import ctypes.wintypes
+
+        k32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
+        # restype/argtypes explícitos: sin ellos ctypes asume c_int y TRUNCA el HANDLE de
+        # 64 bits, con lo que CloseHandle recibe un handle inválido y el daemon acaba
+        # filtrando un handle por cada sondeo (el dashboard llama a esto cada 2 s).
+        k32.OpenProcess.restype = ctypes.wintypes.HANDLE
+        k32.OpenProcess.argtypes = [
+            ctypes.wintypes.DWORD,
+            ctypes.wintypes.BOOL,
+            ctypes.wintypes.DWORD,
+        ]
+        k32.GetExitCodeProcess.restype = ctypes.wintypes.BOOL
+        k32.GetExitCodeProcess.argtypes = [
+            ctypes.wintypes.HANDLE,
+            ctypes.POINTER(ctypes.wintypes.DWORD),
+        ]
+        k32.CloseHandle.restype = ctypes.wintypes.BOOL
+        k32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
+        _win_kernel32 = k32
+    return _win_kernel32
+
+
+def _pid_alive_windows(pid: int) -> bool:
+    """Issue #483: `OpenProcess` alone is not enough on Windows.
+
+    The process object outlives the process while anyone still holds a handle to it (a parent
+    that launched it, an antivirus, a debugger), so `OpenProcess` keeps succeeding on a dead PID
+    and its `inflight.json` entries waited the whole `_INFLIGHT_STALE_S`. Only an exit code of
+    `STILL_ACTIVE` counts as alive.
+
+    `ERROR_ACCESS_DENIED` on open means the PID exists and belongs to someone we may not query
+    (another user, a protected process): a PID that does not exist fails with
+    `ERROR_INVALID_PARAMETER` instead. That counts as alive: pruning a live delegation from the
+    panel is worse than keeping a dead one until the TTL, which stays as the safety net.
+    """
+    import ctypes
+    import ctypes.wintypes
+
+    k32 = _kernel32()
+    handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
+    if not handle:
+        return ctypes.get_last_error() == _ERROR_ACCESS_DENIED
+    try:
+        code = ctypes.wintypes.DWORD()
+        if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
+            # Opened but unreadable: it existed a moment ago; the TTL decides, as before #483.
+            return True
+        # A process that exited with code 259 reads as alive: the TTL covers that rare case.
+        return code.value == _STILL_ACTIVE
+    finally:
+        k32.CloseHandle(handle)
+
+
 def _pid_alive(pid: int) -> bool:
     """Best-effort: True si el proceso con ese PID sigue vivo. Nunca lanza."""
     if pid == os.getpid():
         return True
     try:
         if sys.platform == "win32":
-            import ctypes
-            from ctypes import wintypes
-
-            # restype/argtypes explícitos: sin ellos ctypes asume c_int y TRUNCA el HANDLE de
-            # 64 bits, con lo que CloseHandle recibe un handle inválido y el daemon acaba
-            # filtrando un handle por cada sondeo (el dashboard llama a esto cada 2 s).
-            kernel32 = ctypes.windll.kernel32
-            kernel32.OpenProcess.restype = wintypes.HANDLE
-            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
-            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
-            handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
-            if not handle:
-                return False
-            kernel32.CloseHandle(handle)
-            return True
+            return _pid_alive_windows(pid)
         os.kill(pid, 0)
         return True
+    except PermissionError:
+        # EPERM: the PID exists but belongs to another user; alive, as on Windows (#483).
+        return True
     except Exception:
         return False
 
diff --git a/tests/test_pid_alive.py b/tests/test_pid_alive.py
new file mode 100644
index 00000000..e4579a52
--- /dev/null
+++ b/tests/test_pid_alive.py
@@ -0,0 +1,128 @@
+"""Issue #483: on Windows `_pid_alive` called a finished process alive.
+
+`OpenProcess` keeps working on a dead PID while anyone holds a handle to its process object, so
+the `inflight.json` entries of a dead daemon or stdio process waited the whole 1800 s TTL. Now
+only an exit code of `STILL_ACTIVE` counts as alive, and access denied (the PID exists, it is just
+not ours) counts as alive too.
+"""
+
+from __future__ import annotations
+
+import ctypes
+import json
+import subprocess
+import sys
+import time
+
+import pytest
+
+from local_delegate import config, server
+
+windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows process handles")
+
+
+def _finished_process() -> subprocess.Popen:
+    """A child that has exited, while the `Popen` still holds the handle to its process object."""
+    proc = subprocess.Popen([sys.executable, "-c", "pass"])
+    deadline = time.monotonic() + 30
+    while proc.poll() is None:
+        assert time.monotonic() < deadline, "the child never exited"
+        time.sleep(0.05)
+    return proc
+
+
+def _running_process() -> subprocess.Popen:
+    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
+
+
+@windows_only
+def test_a_finished_process_with_a_held_handle_is_dead():
+    proc = _finished_process()
+    # The guard: the handle is still open, which is exactly what fooled `OpenProcess`.
+    assert proc._handle  # type: ignore[attr-defined]
+    assert server._pid_alive(proc.pid) is False
+
+
+def test_a_running_process_is_alive():
+    proc = _running_process()
+    try:
+        assert server._pid_alive(proc.pid) is True
+    finally:
+        proc.kill()
+        proc.wait(timeout=30)
+
+
+def test_the_own_process_is_alive():
+    import os
+
+    assert server._pid_alive(os.getpid()) is True
+
+
+@pytest.fixture
+def log_dir(tmp_path, monkeypatch):
+    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
+    return tmp_path
+
+
+def test_the_snapshot_prunes_the_entry_of_a_dead_pid(log_dir):
+    dead = _finished_process()
+    live = _running_process()
+    try:
+        now = time.time()
+        entries = {
+            f"{dead.pid}:1": {"pid": dead.pid, "started_at": now, "tool": "local_summarize"},
+            f"{live.pid}:1": {"pid": live.pid, "started_at": now, "tool": "local_extract"},
+        }
+        (log_dir / "inflight.json").write_text(json.dumps(entries), encoding="utf-8")
+
+        snapshot = server.inflight_snapshot()
+
+        # Well inside the TTL: only the dead PID can have removed the first entry.
+        assert [e["tool"] for e in snapshot] == ["local_extract"]
+        kept = json.loads((log_dir / "inflight.json").read_text(encoding="utf-8"))
+        assert set(kept) == {f"{live.pid}:1"}
+    finally:
+        live.kill()
+        live.wait(timeout=30)
+
+
+class _FakeKernel32:
+    """Stands in for kernel32 to reach the branches a real process cannot choose."""
+
+    def __init__(self, *, open_error: int = 0, exit_code: int | None = None):
+        self.open_error = open_error
+        self.exit_code = exit_code
+        self.closed: list[int] = []
+
+    def OpenProcess(self, access, inherit, pid):
+        if self.open_error:
+            ctypes.set_last_error(self.open_error)
+            return 0
+        return 1234
+
+    def GetExitCodeProcess(self, handle, code_ref):
+        if self.exit_code is None:
+            return 0
+        code_ref._obj.value = self.exit_code
+        return 1
+
+    def CloseHandle(self, handle):
+        self.closed.append(handle)
+        return 1
+
+
+@windows_only
+@pytest.mark.parametrize(
+    ("fake", "alive", "closed"),
+    [
+        (_FakeKernel32(open_error=5), True, []),  # access denied: it exists, it is not ours
+        (_FakeKernel32(open_error=87), False, []),  # invalid parameter: no such PID
+        (_FakeKernel32(exit_code=259), True, [1234]),  # STILL_ACTIVE
+        (_FakeKernel32(exit_code=0), False, [1234]),  # exited
+        (_FakeKernel32(exit_code=None), True, [1234]),  # unreadable: the TTL decides
+    ],
+)
+def test_the_windows_branches(monkeypatch, fake, alive, closed):
+    monkeypatch.setattr(server, "_kernel32", lambda: fake)
+    assert server._pid_alive_windows(4242) is alive
+    assert fake.closed == closed
```

### Mensaje A

```
fix(server): detecta procesos muertos en Windows

- Usa el código de salida para considerar vivo solo a `STILL_ACTIVE`, ya que `OpenProcess` sigue funcionando con handle retenido.
- Cierra siempre el handle y trata acceso denegado como PID vivo sin poder consultarlo.
- En Linux/macOS, `PermissionError` también cuenta como vivo en vez de purgarlo.
- Añade pruebas para las ramas de Windows y para la poda de `inflight.json`.

(leído server-side: 11174 chars ≈ 5033 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
fix(server): corregir detección de procesos vivos en Windows

- Mejora la comprobación de PIDs en Windows usando `GetExitCodeProcess` para evitar que procesos muertos aparezcan como activos si aún conservan un handle.
- Implementa una carga segura de `kernel32` con tipos de argumentos explícitos para evitar la truncación de handles de 64 bits.
- Ajusta la lógica para que los errores de acceso denegado (`EPERM`/`ERROR_ACCESS_DENIED`) se interpreten como procesos vivos.
- Añade pruebas unitarias para validar el comportamiento de los estados de proceso y la gestión de handles.

(leído server-side: 11174 chars ≈ 5033 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 10

Diff: 5 ficheros, +77 −11

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index b791f952..d37a02af 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -44,6 +44,14 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
   supuesto, sin inventar un número; `doctor` y `local_status` ya lo avisan cuando el rol tiene
   razonamiento con presupuesto configurado.
 
+- **Los tests del proyecto de la sesión ya no fallan al azar en el CI de Windows.** La búsqueda del
+  transcript de una sesión (`hook_common.project_of_session`) tiene un tope de 50 ms, y un runner
+  de Windows cargado lo gasta recorriendo un solo directorio: la línea del mod salía sin
+  `project`/`project_kind` y fallaba `test_the_salt_and_the_list_come_from_the_process_log_dir` en
+  un PR que no tocaba nada de esto. El tope por defecto se lee ahora al llamar (antes quedaba fijado
+  al definir la función), los tests lo ensanchan y solo el test del tope usa el valor de producción,
+  que no cambia. El test del tope cuenta las entradas recorridas en vez de cronometrar.
+
 ## [0.51.0] - 2026-11-10
 
 Mediciones más honestas y menos respuestas equivocadas en silencio. Cada fila del log de uso guarda
diff --git a/src/local_delegate/resources/hooks/hook_common.py b/src/local_delegate/resources/hooks/hook_common.py
index 4a6e3e46..7c65240a 100644
--- a/src/local_delegate/resources/hooks/hook_common.py
+++ b/src/local_delegate/resources/hooks/hook_common.py
@@ -1069,18 +1069,21 @@ def project_of_session(
     *,
     root: Path | None = None,
     clock=time.monotonic,
-    budget_s: float = PROJECT_SEARCH_BUDGET_S,
+    budget_s: float | None = None,
 ) -> Path | None:
     """The only `<root>/*/<session_id>.jsonl`, or `None` (REQ-016, D13, D14).
 
     `session_id` must have the shape of a UUID: any other shape, separators or `..` included,
     never forms a path. `None` too if it is in no directory, in more than one, or if the search
-    takes more than `budget_s`. The root is the process's (`projects_root()`). A found or
-    ambiguous result is cached per root and session; "not found" and a spent budget are not, so a
-    session that shows up later is found the next time.
+    takes more than `budget_s` (by default `PROJECT_SEARCH_BUDGET_S`, read at call time so a test
+    can widen it: a 50 ms budget is spent by a loaded CI runner). The root is the process's
+    (`projects_root()`). A found or ambiguous result is cached per root and session; "not found"
+    and a spent budget are not, so a session that shows up later is found the next time.
     """
     if not isinstance(session_id, str) or not _SESSION_UUID.fullmatch(session_id):
         return None
+    if budget_s is None:
+        budget_s = PROJECT_SEARCH_BUDGET_S
     base = Path(root) if root is not None else projects_root()
     key = (str(base), session_id)
     if key in _SESSION_TRANSCRIPTS:
diff --git a/tests/test_hook_project.py b/tests/test_hook_project.py
index 2b9f4045..a50e85e4 100644
--- a/tests/test_hook_project.py
+++ b/tests/test_hook_project.py
@@ -38,6 +38,12 @@ TOKEN = "hook-project-token"
 LOOPBACK = ("127.0.0.1", 50000)
 TIMEOUT_S = 60
 CACHES = ("_SALTS", "_SELF_ENTRIES", "_SESSION_TRANSCRIPTS")
+#: The production budget of the transcript search, read before any fixture widens it.
+SEARCH_BUDGET_S = package_common.PROJECT_SEARCH_BUDGET_S
+#: The budget every test runs with: a loaded Windows CI runner spends 50 ms on a one-directory walk
+#: (PR #654), and a line without project would fail a test that is not about the budget. The test
+#: of the budget puts the production value back.
+WIDE_SEARCH_BUDGET_S = 30.0
 
 
 @pytest.fixture
@@ -54,6 +60,7 @@ def world(tmp_path, monkeypatch):
     for module in (loose, package_common):
         for name in CACHES:
             monkeypatch.setattr(module, name, {})
+        monkeypatch.setattr(module, "PROJECT_SEARCH_BUDGET_S", WIDE_SEARCH_BUDGET_S)
     telemetry = tmp_path / "telemetry.jsonl"
     monkeypatch.setattr(config, "HOOK_TELEMETRY_LOG", telemetry)
     return SimpleNamespace(
@@ -298,9 +305,10 @@ def test_the_projects_root_is_the_process_one_not_the_requests(world):
 class _SlowEntries:
     """`os.scandir` of a root whose entries take `delay_s` each, the session's directory last."""
 
-    def __init__(self, real, last: str, delay_s: float) -> None:
+    def __init__(self, real, last: str, delay_s: float, walked: list) -> None:
         self._entries = sorted(real, key=lambda e: e.name == last)
         self._delay_s = delay_s
+        self._walked = walked
 
     def __enter__(self):
         return self
@@ -311,6 +319,7 @@ class _SlowEntries:
     def __iter__(self):
         for entry in self._entries:
             time.sleep(self._delay_s)
+            self._walked.append(entry.name)
             yield entry
 
 
@@ -318,20 +327,41 @@ def test_a_slow_search_stops_at_its_budget_and_the_line_has_no_project(world, mo
     for letter in "abcdefg":
         (world.root / f"D--work-{letter}").mkdir()
     _session(world.root, REPO_DIR)
+    monkeypatch.setattr(world.loose, "PROJECT_SEARCH_BUDGET_S", SEARCH_BUDGET_S)
     real_scandir = os.scandir
+    walked: list[str] = []
 
     def slow(path):
         with real_scandir(path) as entries:
-            return _SlowEntries(list(entries), REPO_DIR, 0.040)
+            return _SlowEntries(list(entries), REPO_DIR, 0.040, walked)
 
     hook_entry._load_hook_module("suggest_delegate_read")  # its import is not the search's time
     monkeypatch.setattr(world.loose.os, "scandir", slow)
-    start = time.monotonic()
     line = _record(world, _entry(world))
-    elapsed = time.monotonic() - start
     assert "project" not in line and "project_kind" not in line
-    # Walking all eight entries takes 320 ms; the budget cuts it at the second one (~80 ms).
-    assert elapsed < 0.250, f"the search did not stop at its budget ({elapsed:.3f} s)"
+    # Each entry takes 40 ms and the session's directory is the eighth: the 50 ms budget cuts the
+    # walk before it. Counted, not timed, so a slow runner cannot turn it red or green.
+    assert walked, "the search walked nothing, so the test checks nothing"
+    assert REPO_DIR not in walked, f"the search did not stop at its budget ({len(walked)} entries)"
+
+
+def test_a_stalled_runner_still_gives_the_line_its_project(world, monkeypatch):
+    """The flake of PR #654: a loaded Windows runner stalls the walk of a one-directory root past
+    the 50 ms of production, and the line of a test that is not about the budget lost its project.
+    The tests run with a wide budget; this stall (60 ms) would spend the production one."""
+    transcript = _session(world.root, OTHER_DIR)
+    real_scandir = os.scandir
+    walked: list[str] = []
+
+    def stalled(path):
+        with real_scandir(path) as entries:
+            return _SlowEntries(list(entries), OTHER_DIR, 0.060, walked)
+
+    monkeypatch.setattr(world.loose.os, "scandir", stalled)
+    line = _record(world, _entry(world))
+    assert walked == [OTHER_DIR], "the stall did not reach the search, so the test checks nothing"
+    assert line["project_kind"] == "other"
+    assert line["project"] == _row_project(transcript)["caller_project"]
 
 
 def test_a_found_session_is_not_walked_again(world, monkeypatch):
diff --git a/tests/test_project_identity.py b/tests/test_project_identity.py
index ea6387d8..eac69ab6 100644
--- a/tests/test_project_identity.py
+++ b/tests/test_project_identity.py
@@ -19,10 +19,14 @@ from pathlib import Path
 import pytest
 
 import local_delegate
+from local_delegate.resources.hooks.hook_common import PROJECT_SEARCH_BUDGET_S
 
 HOOK_COMMON = Path(local_delegate.__file__).parent / "resources" / "hooks" / "hook_common.py"
 REPO_DIR = "D--Projects-local-delegate"
 SESSION = "0b9c3f9e-1d2a-4c5b-8e7f-123456789abc"
+#: The budget of the transcript search in every test: a loaded Windows CI runner spends the 50 ms of
+#: production on a one-directory walk (PR #654). The test of the budget passes its own.
+WIDE_SEARCH_BUDGET_S = 30.0
 
 
 @pytest.fixture
@@ -33,6 +37,7 @@ def hc(monkeypatch, tmp_path):
     module = importlib.util.module_from_spec(spec)
     sys.modules[name] = module
     spec.loader.exec_module(module)
+    monkeypatch.setattr(module, "PROJECT_SEARCH_BUDGET_S", WIDE_SEARCH_BUDGET_S)
     monkeypatch.setenv("LOCAL_DELEGATE_LOG_DIR", str(tmp_path / "logs"))
     yield module
     sys.modules.pop(name, None)
@@ -433,10 +438,27 @@ def test_the_search_stops_at_its_budget_and_is_not_cached(hc, tmp_path):
     for name in ("D--work-a", "D--work-b", "D--work-c"):
         (root / name).mkdir()
     ticks = iter(i * 0.030 for i in range(100))
-    assert hc.project_of_session(SESSION, root=root, clock=lambda: next(ticks)) is None
+    spent = hc.project_of_session(
+        SESSION, root=root, clock=lambda: next(ticks), budget_s=PROJECT_SEARCH_BUDGET_S
+    )
+    assert spent is None
     assert hc.project_of_session(SESSION, root=root) == _transcript(root, "D--work-zz")
 
 
+def test_the_default_budget_is_the_constant_at_call_time(hc, tmp_path, monkeypatch):
+    """The widened budget of the tests (and of anyone who sets the constant) reaches the search:
+    a default bound when the function is defined would keep 50 ms whatever the constant says."""
+    root = _session_world(tmp_path, "D--work-zz")
+    (root / "D--work-a").mkdir()
+    monkeypatch.setattr(hc, "PROJECT_SEARCH_BUDGET_S", 0.010)
+    ticks = iter(i * 0.030 for i in range(100))
+    assert hc.project_of_session(SESSION, root=root, clock=lambda: next(ticks)) is None
+    monkeypatch.setattr(hc, "PROJECT_SEARCH_BUDGET_S", WIDE_SEARCH_BUDGET_S)
+    ticks = iter(i * 0.030 for i in range(100))
+    found = hc.project_of_session(SESSION, root=root, clock=lambda: next(ticks))
+    assert found == _transcript(root, "D--work-zz")
+
+
 def test_a_found_or_ambiguous_result_is_cached_and_not_found_is_not(hc, tmp_path, monkeypatch):
     root = _session_world(tmp_path, "D--work-shop")
     assert hc.project_of_session(SESSION, root=root) is not None
diff --git a/tests/test_project_privacy.py b/tests/test_project_privacy.py
index 6ac34eca..fe5e21a5 100644
--- a/tests/test_project_privacy.py
+++ b/tests/test_project_privacy.py
@@ -56,6 +56,7 @@ S_SELF = "5a5a5a5a-1b1b-4c2c-8d3d-0e4e5f6a7b8c"
 S_OTHER = "6b6b6b6b-2c2c-4d3d-9e4e-1f5a6b7c8d9e"
 HOOKS = Path(config.__file__).parent / "resources" / "hooks"
 CACHES = ("_SALTS", "_SELF_ENTRIES", "_SESSION_TRANSCRIPTS")
+WIDE_SEARCH_BUDGET_S = 30.0
 HEX16 = re.compile(r"^[0-9a-f]{16}$")
 OLD_MONTH = "202610"
 NOW_OF_BACKFILL = BASE + timedelta(days=1)
@@ -93,6 +94,8 @@ def world(tmp_path, monkeypatch):
     for module in (loose, package_common):
         for name in CACHES:
             monkeypatch.setattr(module, name, {})
+        # A loaded Windows CI runner spends the 50 ms of production on the walk (PR #654).
+        monkeypatch.setattr(module, "PROJECT_SEARCH_BUDGET_S", WIDE_SEARCH_BUDGET_S)
     notes = tmp_path / "notes"
     monkeypatch.setattr(package_common, "call_notes_dir", lambda: notes)
     monkeypatch.setattr(attribution, "_projects_root", lambda: root)
```

### Mensaje A

```
fix(hooks): lee el presupuesto de búsqueda al llamar

- `project_of_session` toma `budget_s` como `None` y lo resuelve al llamar a `PROJECT_SEARCH_BUDGET_S`, en vez de fijar el valor al definir la función.
- Los tests ensanchan el presupuesto para evitar fallos al azar en runners de Windows cargados, y solo el test del tope usa el valor de producción.
- El test del tope cuenta las entradas recorridas en lugar de cronometrar el recorrido; alta una cobertura nueva para el comportamiento del presupuesto al llamar.
- Se registra el cambio en CHANGELOG.md.

(leído server-side: 11119 chars ≈ 5008 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
fix(hooks): evitar fallos aleatorios en CI de Windows

- Permite que el presupuesto de búsqueda se evalúe en tiempo de ejecución para evitar valores fijados en la definición de la función.
- Amplía el presupuesto de búsqueda en los tests para prevenir fallos por lentitud en runners de Windows.
- Cambia la validación del límite de presupuesto en los tests de tiempo a conteo de entradas para evitar inconsistencias por carga del sistema.
- Actualiza el registro de cambios para documentar la corrección de la inestabilidad en el CI.

(leído server-side: 11119 chars ≈ 5008 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 11

Diff: 4 ficheros, +12 −5

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index 1e0e6766..ebe12d38 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,8 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+## [0.12.3] - 2026-07-29
+
 ### Changed
 - **`platformdirs` y `filelock` quedan acotadas por debajo del major siguiente** (`<5` y `<4`). Para
   quien instala, el efecto es solo futuro: cuando salga `platformdirs` 5 o `filelock` 4, una
@@ -521,7 +523,12 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 - Empaquetado para PyPI (`local-delegate-mcp`) ejecutable con `uvx`; `server.json` para el
   registro oficial de MCP.
 
-[Unreleased]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.10.0...HEAD
+[Unreleased]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.3...HEAD
+[0.12.3]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.2...v0.12.3
+[0.12.2]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.1...v0.12.2
+[0.12.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.12.0...v0.12.1
+[0.12.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.11.0...v0.12.0
+[0.11.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.10.0...v0.11.0
 [0.10.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.9.0...v0.10.0
 [0.9.0]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.8.1...v0.9.0
 [0.8.1]: https://github.com/ZahiriNatZuke/local-delegate/compare/v0.8.0...v0.8.1
diff --git a/pyproject.toml b/pyproject.toml
index d608c5d0..7fdebf8c 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -1,6 +1,6 @@
 [project]
 name = "local-delegate-mcp"
-version = "0.12.2"
+version = "0.12.3"
 description = "Delegate mechanical text tasks to a local OpenAI-compatible LLM endpoint to conserve Claude subscription quota."
 readme = "README.md"
 requires-python = ">=3.11"
diff --git a/server.json b/server.json
index 8007299e..40037168 100644
--- a/server.json
+++ b/server.json
@@ -6,12 +6,12 @@
     "url": "https://github.com/ZahiriNatZuke/local-delegate",
     "source": "github"
   },
-  "version": "0.12.2",
+  "version": "0.12.3",
   "packages": [
     {
       "registryType": "pypi",
       "identifier": "local-delegate-mcp",
-      "version": "0.12.2",
+      "version": "0.12.3",
       "transport": { "type": "stdio" },
       "environmentVariables": [
         {
diff --git a/uv.lock b/uv.lock
index 2c2926bb..c09a5cbd 100644
--- a/uv.lock
+++ b/uv.lock
@@ -377,7 +377,7 @@ wheels = [
 
 [[package]]
 name = "local-delegate-mcp"
-version = "0.12.2"
+version = "0.12.3"
 source = { editable = "." }
 dependencies = [
     { name = "fastapi" },
```

### Mensaje A

```
chore(release): preparar v0.12.3

- Aumenta la versión a 0.12.3 en pyproject.toml, server.json y uv.lock.
- Publica la entrada [0.12.3] en CHANGELOG.md y actualiza el enlace [Unreleased].
- Añade enlaces de comparación para v0.12.3, v0.12.2, v0.12.1, v0.12.0 y v0.11.0.

(leído server-side: 2694 chars ≈ 1213 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
chore(release): subir versión a 0.12.3

- Actualizar la versión en pyproject.toml para reflejar el nuevo release
- Actualizar server.json para mantener la consistencia del paquete
- Actualizar uv.lock para sincronizar la versión del proyecto
- Registrar los cambios en CHANGELOG.md para documentar la nueva versión

(leído server-side: 2694 chars ≈ 1213 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 12

Diff: 1 ficheros, +7 −0

```diff
diff --git a/src/local_delegate/config.py b/src/local_delegate/config.py
index e50b9bbe..685eed91 100644
--- a/src/local_delegate/config.py
+++ b/src/local_delegate/config.py
@@ -87,6 +87,9 @@ MODEL_MECHANICAL = _env(
 MODEL_LONG = _env("LOCAL_DELEGATE_MODEL_LONG", "llama31-8b")  # documentos largos (ctx amplio)
 MODEL_CODE = _env("LOCAL_DELEGATE_MODEL_CODE", "qwen25-coder-14b")  # código / boilerplate
 MODEL_FAST = _env("LOCAL_DELEGATE_MODEL_FAST", "qwen35-2b")  # ultrarrápido / trivial
+# Rol de visión (imagen->texto). Fuera de ALLOWED_MODELS a propósito: ese set es para el
+# escape genérico local_delegate (texto->texto puro), que no arma payload multimodal.
+MODEL_VISION = _env("LOCAL_DELEGATE_MODEL_VISION", "qwen3-vl-8b")
 ALLOWED_MODELS: set[str] = {MODEL_MECHANICAL, MODEL_LONG, MODEL_CODE, MODEL_FAST}
 
 # Umbral para elegir el modelo "largo" vs "mecánico" en tools que enrutan por tamaño.
@@ -114,6 +117,10 @@ _json_schema_raw = _env("LOCAL_DELEGATE_JSON_SCHEMA", "auto").strip().lower()
 JSON_SCHEMA_MODE = _json_schema_raw if _json_schema_raw in {"auto", "on", "off"} else "auto"
 
 
+# --- Tope de tamaño de imagen para local_describe_image (F6) -----------------
+MAX_IMAGE_MB = _env_int("LOCAL_DELEGATE_MAX_IMAGE_MB", 8)
+
+
 # --- Web de métricas embebida -----------------------------------------------
 WEB_ENABLED = _env_flag("LOCAL_DELEGATE_WEB", True)
 WEB_HOST = _env("LOCAL_DELEGATE_WEB_HOST", "127.0.0.1")
```

### Mensaje A

```
feat(local_delegate): añade modelo visión y tope de imagen

- Añade MODEL_VISION con LOCAL_DELEGATE_MODEL_VISION (por defecto qwen3-vl-8b) para el rol imagen->texto.
- Mantiene MODEL_VISION fuera de ALLOWED_MODELS para no mezclarlo con el escape genérico de texto->texto.
- Añade MAX_IMAGE_MB con LOCAL_DELEGATE_MAX_IMAGE_MB (por defecto 8) como tope de tamaño para local_describe_image.

(leído server-side: 1440 chars ≈ 648 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
feat(config): añadir soporte para modelos de visión y límite de imagen

- Añadir MODEL_VISION para permitir el procesamiento de imágenes.
- Excluir el modelo de visión de ALLOWED_MODELS para evitar errores en flujos de texto puro.
- Implementar MAX_IMAGE_MB para controlar el tamaño máximo de archivos permitidos.
- Permitir la configuración de estos nuevos parámetros mediante variables de entorno.

(leído server-side: 1440 chars ≈ 648 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 13

Diff: 4 ficheros, +6 −4

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index 0c3be643..f2608f38 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,8 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+## [0.12.1] - 2026-07-27
+
 ### Fixed
 - **Los estados vacíos del dashboard usaban otra tipografía.** `.empty` no declaraba
   `font-family`, así que heredaba la sans del `body` mientras todo su entorno —nombres de
diff --git a/pyproject.toml b/pyproject.toml
index fc9c8f90..16be2708 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -1,6 +1,6 @@
 [project]
 name = "local-delegate-mcp"
-version = "0.12.0"
+version = "0.12.1"
 description = "Delegate mechanical text tasks to a local OpenAI-compatible LLM endpoint to conserve Claude subscription quota."
 readme = "README.md"
 requires-python = ">=3.11"
diff --git a/server.json b/server.json
index 4730da1d..9a0181c0 100644
--- a/server.json
+++ b/server.json
@@ -6,12 +6,12 @@
     "url": "https://github.com/ZahiriNatZuke/local-delegate",
     "source": "github"
   },
-  "version": "0.12.0",
+  "version": "0.12.1",
   "packages": [
     {
       "registryType": "pypi",
       "identifier": "local-delegate-mcp",
-      "version": "0.12.0",
+      "version": "0.12.1",
       "transport": { "type": "stdio" },
       "environmentVariables": [
         {
diff --git a/uv.lock b/uv.lock
index 897987d6..d14c262b 100644
--- a/uv.lock
+++ b/uv.lock
@@ -377,7 +377,7 @@ wheels = [
 
 [[package]]
 name = "local-delegate-mcp"
-version = "0.12.0"
+version = "0.12.1"
 source = { editable = "." }
 dependencies = [
     { name = "fastapi" },
```

### Mensaje A

```
fix(release): actualizar versión a 0.12.1

- Incrementar la versión del proyecto de 0.12.0 a 0.12.1 en pyproject.toml.
- Actualizar la versión en server.json para mantener la consistencia.
- Registrar la nueva versión en el archivo uv.lock.
- Añadir la entrada de la versión 0.12.1 en el CHANGELOG.md.

(leído server-side: 1614 chars ≈ 727 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
chore(release): 0.12.1

- Actualiza la versión a 0.12.1 en `pyproject.toml`, `server.json` y `uv.lock`.
- Agrega la entrada `[0.12.1] - 2026-07-27` al CHANGELOG.
- Registra el fix de la tipografía de los estados vacíos del dashboard, que ahora declaran `font-family` consistente con el entorno.

(leído server-side: 1614 chars ≈ 727 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): s
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 14

Diff: 4 ficheros, +32 −16

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 95c87258..15f163ac 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -108,13 +108,21 @@ jobs:
   # De ahí que la conclusión sea `cancelled` y no `timed_out`: un job que expira y cuyo runner no
   # responde lo cierra GitHub como cancelado.
   #
-  # Consecuencia práctica: un `cancelled` en `main` que haya durado 13:00 **no es una avería del
+  # Consecuencia práctica: un `cancelled` en `main` que haya durado 20:00 (13:00 hasta el 2026-10-13,
+  # ver la revisión de abajo) **no es una avería del
   # repo** — es este cuelgue de GitHub y el límite haciendo su trabajo. No bloquea nada, porque en
   # un push a `main` no hay merge esperando; en un PR sí lo bloquea, y ahí `ci-gate` da el
   # veredicto por los pasos.
   #
   # 8 y no más: son ~5,5x el peor caso observado (1 m 23 s en Windows), y el reloj corre sobre la
   # ejecución del job, no sobre la espera en cola.
+  #
+  # REVISIÓN del 2026-10-13: la suite creció (~2 500 tests) y el pytest de Windows ya tarda entre
+  # 4 m 13 s y 4 m 58 s; ese día el límite de 5 del paso cortó tres corridas con CERO tests
+  # fallidos (una en `main`, run 38407879259). Se sube a 10 el paso (~2x el peor caso nuevo) y a
+  # 15 el job (paso + checkout, sync y el instalador e2e). Un cuelgue fantasma pasa a durar
+  # 15 + 5 de gracia = 20:00 en vez de 13:00. Los tres `cancelled` de arriba son de cuando el
+  # límite era 8.
   test:
     strategy:
       # Sin fail-fast: si un sistema falla interesa ver también qué hicieron los otros dos,
@@ -123,7 +131,7 @@ jobs:
       matrix:
         os: [ubuntu-latest, windows-latest, macos-latest]
     runs-on: ${{ matrix.os }}
-    timeout-minutes: 8
+    timeout-minutes: 15
     steps:
       - uses: actions/checkout@v7
 
@@ -137,13 +145,13 @@ jobs:
 
       # Límite propio del paso, además del que gobierna el job entero. Cubre el caso en que quien
       # se cuelga es **pytest** y no el runner: en dos de los tres `cancelled` medidos el paso
-      # seguía `in_progress` al morir el job. Con esto, ese cuelgue se corta a los 5 minutos y deja
-      # un fallo con log, en vez de trece minutos que además acaban sin log (`BlobNotFound`).
+      # seguía `in_progress` al morir el job. Con esto, ese cuelgue se corta a los 10 minutos y deja
+      # un fallo con log, en vez de veinte minutos que además acaban sin log (`BlobNotFound`).
       #
-      # 5 son ~2,6x el peor caso real en CI (1,9 min). Si el que se cuelga es el runner, esto no
+      # 10 son ~2x el peor caso real en CI (4 m 58 s en Windows, 2026-10-13; antes 5 = 2,6x de 1,9 min). Si el que se cuelga es el runner, esto no
       # rescata —no hay proceso que matar— y manda el límite del job.
       - name: Tests (pytest)
-        timeout-minutes: 5
+        timeout-minutes: 10
         run: uv run pytest -q
 
       # El instalador ejercido de verdad, y no solo sus funciones. Va en los tres sistemas porque
diff --git a/docs/wiki/Repo-hardening.md b/docs/wiki/Repo-hardening.md
index 6d508017..285df671 100644
--- a/docs/wiki/Repo-hardening.md
+++ b/docs/wiki/Repo-hardening.md
@@ -44,7 +44,11 @@ Qué hacer: `gh run cancel <run-id>` y luego `gh run rerun <run-id>`. Ojo, **el
 retraso en las dos direcciones**: la cancelación puede tardar en verse, y `gh run rerun --job`
 responde «cannot be rerun» mientras el job siga `in_progress`.
 
-### `timeout-minutes` sí actúa, y su firma son 13 minutos
+### `timeout-minutes` sí actúa, y su firma son 20 minutos (13 hasta el 2026-10-13)
+
+> **Revisado el 2026-10-13.** La suite ya tardaba ~5 min en Windows y el límite de 5 del paso
+> cortó tres corridas sin ningún test fallido. El paso sube a 10 y el job a 15, así que la firma
+> pasa a **15 + 5 = 20:00**. La medición de abajo es de cuando el límite del job era 8.
 
 > **Corregido el 2026-07-31.** Aquí ponía que `timeout-minutes` «no dispara», deducido de ver el
 > job más de 10 minutos vivo con el límite en 8 (PR #88). Era un diagnóstico falso: lo que se
@@ -65,13 +69,13 @@ matarlo a la fuerza. De ahí que la conclusión sea `cancelled` y no `timed_out`
 
 | Lo que ves | Qué es |
 |---|---|
-| `cancelled` en `main`, job de ~13:00, resto en `success` | El cuelgue conocido de GitHub. **No hay avería.** No bloquea nada: en un push a `main` no hay merge esperando |
+| `cancelled` en `main`, job de ~20:00, resto en `success` | El cuelgue conocido de GitHub. **No hay avería.** No bloquea nada: en un push a `main` no hay merge esperando |
 | `cancelled` en un PR | Lo mismo, pero ahí sí bloquearía. Lo resuelve `ci-gate`, que da el veredicto por los pasos en segundos |
-| `failure` en el paso `Tests (pytest)` a los ~5 min | Eso **sí** es nuestro: el límite propio del paso, que corta un pytest colgado y deja log |
+| `failure` en el paso `Tests (pytest)` a los ~10 min | Eso **sí** es nuestro: el límite propio del paso, que corta un pytest colgado y deja log |
 
 El límite del paso se añadió por lo segundo que enseñó la medición: en dos de los tres casos quien
 seguía corriendo era **pytest**, no el runner. Ahí un límite de paso corta pronto y con log, en vez
-de arrastrar trece minutos que además acaban sin log (`BlobNotFound`).
+de arrastrar veinte minutos que además acaban sin log (`BlobNotFound`).
 
 Los números están atados en `tests/test_ci_gate.py`: si alguien cambia el límite, el test exige que
 el texto que explica la firma se actualice. Un comentario no falla nunca por su cuenta, y este ya
diff --git a/scripts/ci_gate.py b/scripts/ci_gate.py
index efdcc461..2c7c5441 100644
--- a/scripts/ci_gate.py
+++ b/scripts/ci_gate.py
@@ -19,10 +19,11 @@ que el job *termine*, que es exactamente lo que aquí no pasa. El gate corre **e
 demás y pregunta por la API.
 
 **Por qué `timeout-minutes` no sustituye a este gate**, aunque `ci.yml` lo declare: sí actúa —eso
-se midió y se corrigió el 2026-07-31, ver el comentario de `ci.yml`—, pero tarda **13 minutos** en
-cerrar el job (8 del límite más los 5 de gracia que GitHub da al runner) y lo cierra como
+se midió y se corrigió el 2026-07-31, ver el comentario de `ci.yml`—, pero tarda **20 minutos** en
+cerrar el job (15 del límite más los 5 de gracia que GitHub da al runner; 13 = 8 + 5 hasta el
+2026-10-13) y lo cierra como
 `cancelled`, que para este gate es un **fallo**. O sea, sin el gate el merge quedaría bloqueado
-igual, solo que trece minutos más tarde y sin log. El gate da el veredicto en segundos mirando los
+igual, solo que veinte minutos más tarde y sin log. El gate da el veredicto en segundos mirando los
 pasos.
 
 Regla de decisión por job, y el orden importa:
diff --git a/tests/test_ci_gate.py b/tests/test_ci_gate.py
index f99e241d..137f9fe1 100644
--- a/tests/test_ci_gate.py
+++ b/tests/test_ci_gate.py
@@ -299,8 +299,11 @@ def test_el_gate_esta_declarado_en_ci_yml():
 # 2026-07-31 se midió que sí dispara y que la firma del cuelgue son 13 minutos (8 del límite + 5
 # de gracia de GitHub). Si alguien cambia el límite, el texto que explica el 13 se queda viejo, y
 # eso es lo que se impide aquí.
+#
+# El 2026-10-13 el límite subió a 15 (la suite tardaba ~5 min en Windows y el paso de 5 cortaba
+# corridas sin ningún test fallido): la firma pasa a 20:00.
 
-TIMEOUT_JOB_TEST = 8
+TIMEOUT_JOB_TEST = 15
 GRACIA_GITHUB = 5
 
 
@@ -308,8 +311,8 @@ def _job_test() -> dict:
     return yaml.safe_load(CI_YML.read_text(encoding="utf-8"))["jobs"]["test"]
 
 
-def test_el_limite_del_job_de_tests_es_el_que_explica_la_firma_de_13_minutos():
-    """El `13:00` que se lee en un `cancelled` no es magia: es este número más la gracia.
+def test_el_limite_del_job_de_tests_es_el_que_explica_la_firma_del_cuelgue():
+    """El `20:00` que se lee en un `cancelled` no es magia: es este número más la gracia.
 
     Se ata porque la conclusión operativa depende de él — «un cancelled de 13:00 en main es el
     cuelgue conocido y no una avería»— y esa frase deja de ser cierta si el límite cambia.
```

### Mensaje A

```
ci(workflow): aumentar límites de timeout en CI

- Incrementa el timeout del job de tests de 8 a 15 minutos para evitar cortes prematuros en Windows.
- Aumenta el timeout del paso de pytest de 5 a 10 minutos para permitir ejecuciones completas de la suite.
- Actualiza la documentación y los comentarios técnicos para reflejar la nueva firma de 20 minutos ante cuelgues.
- Ajusta los tests de validación de la configuración para coincidir con los nuevos valores de timeout.

(leído server-side: 7969 chars ≈ 3589 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
ci(ci): sube los timeouts de la job de tests

- Sube `timeout-minutes` del job `test` de 8 a 15 y el del paso pytest de 5 a 10, por la suite crecida (~2 500 tests; Windows tarda ~4 m 13 s–4 m 58 s).
- Evita cortes de pytest sin tests fallidos y mantiene fallos con log en vez de cuelgues de 20 minutos sin log.
- Actualiza comentarios y documentación de `Repo-hardening.md` para la nueva firma de 20:00 (15 + 5 de gracia), frente a 13:00.
- Marca en `tests/test_ci_gate.py` la nueva constante y el texto esperado para que el límite y la firma explicada no se desincronicen.

(leído server-side: 7969 chars ≈ 3589 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 15

Diff: 2 ficheros, +95 −0

```diff
diff --git a/src/local_delegate/cli.py b/src/local_delegate/cli.py
index 67d7ebac..44a485b9 100644
--- a/src/local_delegate/cli.py
+++ b/src/local_delegate/cli.py
@@ -78,6 +78,33 @@ def _estimate_all(
     return estimates
 
 
+def _ungrouped_models(groups: dict, models: dict) -> list[str]:
+    """Modelos invocables que el presupuesto de groups dejaría fuera."""
+    grouped: set[str] = set()
+    for group in groups.values():
+        if isinstance(group, dict):
+            grouped.update(m for m in group.get("members", []) if isinstance(m, str))
+    return sorted(set(models) - grouped)
+
+
+def _reject_ungrouped(groups: dict, models: dict, allow: bool) -> bool:
+    ungrouped = _ungrouped_models(groups, models)
+    if not ungrouped:
+        return False
+    level = "aviso" if allow else "error"
+    print(
+        f"{level}: modelo(s) fuera de todos los groups: {', '.join(ungrouped)}",
+        file=sys.stderr,
+    )
+    if not allow:
+        print(
+            "el presupuesto quedaría incompleto; agrúpalos o usa --allow-ungrouped "
+            "si es deliberado",
+            file=sys.stderr,
+        )
+    return not allow
+
+
 def _check_budget(
     label: str,
     groups: dict,
@@ -123,6 +150,8 @@ def cmd_check_llamaswap(args: argparse.Namespace) -> int:
         return 2
 
     models = data.get("models", {})
+    if _reject_ungrouped(groups, models, args.allow_ungrouped):
+        return 2
     vram_ok, vram_errors = _check_budget(
         "VRAM", groups, models, {}, lc.estimate_model_vram, args.vram_gb, args.margin_gb
     )
@@ -216,6 +245,9 @@ def cmd_init_llamaswap(args: argparse.Namespace) -> int:
         }
     if swap:
         groups["swap"] = {"swap": True, "exclusive": False, "members": swap}
+    if _reject_ungrouped(groups, models, args.allow_ungrouped):
+        print("(nada se escribió)", file=sys.stderr)
+        return 2
     data["groups"] = groups
 
     # #898: persistir las métricas de actividad de llama-swap en SQLite (si no, son in-memory y
@@ -301,6 +333,11 @@ def build_parser() -> argparse.ArgumentParser:
         default=2.0,
         help="margen de RAM reservado al SO/otras apps (default 2.0, solo aplica con --ram-gb)",
     )
+    check.add_argument(
+        "--allow-ungrouped",
+        action="store_true",
+        help="permite modelos fuera de groups (se excluyen deliberadamente del presupuesto)",
+    )
     check.set_defaults(func=cmd_check_llamaswap)
 
     init = sub.add_parser(
@@ -366,6 +403,11 @@ def build_parser() -> argparse.ArgumentParser:
     init.add_argument(
         "--dry-run", action="store_true", help="imprime el YAML resultante, no escribe nada"
     )
+    init.add_argument(
+        "--allow-ungrouped",
+        action="store_true",
+        help="permite conservar modelos fuera de los groups generados",
+    )
     init.set_defaults(func=cmd_init_llamaswap)
 
     doc = sub.add_parser(
diff --git a/tests/test_llamaswap_config.py b/tests/test_llamaswap_config.py
index de3d1dc0..8bcc324b 100644
--- a/tests/test_llamaswap_config.py
+++ b/tests/test_llamaswap_config.py
@@ -359,6 +359,37 @@ def test_check_llamaswap_no_groups_errors(tmp_path):
     assert rc == 2
 
 
+def test_check_llamaswap_rejects_models_outside_groups(monkeypatch, tmp_path, capsys):
+    groups = {"swap": {"swap": True, "members": ["a"]}}
+    config_path = _write_config_with_models(monkeypatch, tmp_path, {"a": 2, "vision": 3}, groups)
+
+    rc = cli.run(["check-llamaswap", "--config", str(config_path), "--vram-gb", "16"])
+
+    err = capsys.readouterr().err
+    assert rc == 2
+    assert "vision" in err
+    assert "presupuesto quedaría incompleto" in err
+
+
+def test_check_llamaswap_can_explicitly_allow_ungrouped(monkeypatch, tmp_path, capsys):
+    groups = {"swap": {"swap": True, "members": ["a"]}}
+    config_path = _write_config_with_models(monkeypatch, tmp_path, {"a": 2, "vision": 3}, groups)
+
+    rc = cli.run(
+        [
+            "check-llamaswap",
+            "--config",
+            str(config_path),
+            "--vram-gb",
+            "16",
+            "--allow-ungrouped",
+        ]
+    )
+
+    assert rc == 0
+    assert "aviso" in capsys.readouterr().err
+
+
 def test_check_llamaswap_missing_model_file_errors(tmp_path):
     groups = {"swap": {"swap": True, "members": ["ghost"]}}
     config_path = tmp_path / "config.yaml"
@@ -390,6 +421,28 @@ def _base_config(monkeypatch, tmp_path) -> tuple[Path, dict]:
     return config_path, models
 
 
+def test_init_llamaswap_rejects_existing_model_left_ungrouped(monkeypatch, tmp_path, capsys):
+    config_path, _models = _base_config(monkeypatch, tmp_path)
+
+    rc = cli.run(
+        [
+            "init-llamaswap",
+            "--config",
+            str(config_path),
+            "--resident",
+            "gemma3-4b",
+            "--vram-gb",
+            "16",
+            "--force",
+        ]
+    )
+
+    err = capsys.readouterr().err
+    assert rc == 2
+    assert "llama31-8b" in err
+    assert "nada se escribió" in err
+
+
 def test_init_llamaswap_writes_groups_and_ttl(monkeypatch, tmp_path):
     config_path, _ = _base_config(monkeypatch, tmp_path)
     rc = cli.run(
```

### Mensaje A

```
feat(llamaswap): rechaza modelos fuera de los groups

- detecta modelos invocables no asignados a ningún group en check-llamaswap e init-llamaswap
- aborta con código 2 y aviso en stderr cuando quedan modelos sin agrupar; en init no escribe nada
- añade --allow-ungrouped para permitir la exclusión deliberada, degradando el error a aviso
- cubre los nuevos casos con tests para check e init

(leído server-side: 5193 chars ≈ 2339 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
chore: realiza tareas de mantenimiento

- Actualiza varios archivos
- Mejora algunos detalles
- Ajusta el contenido existente
- Pone al día partes del proyecto
- Revisa y corrige cosas menores
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): n
Específico A (s/n): s
Específico B (s/n): n
Mejor (A/B/=): A

## Par 16

Diff: 1 ficheros, +1 −1

```diff
diff --git a/server.json b/server.json
index e6ebabba..e777e78a 100644
--- a/server.json
+++ b/server.json
@@ -1,7 +1,7 @@
 {
   "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
   "name": "io.github.ZahiriNatZuke/local-delegate",
-  "description": "Delegate mechanical text tasks to a local OpenAI-compatible LLM endpoint to conserve Claude subscription quota.",
+  "description": "Delegate mechanical text tasks to a local OpenAI-compatible LLM to save Claude quota.",
   "repository": {
     "url": "https://github.com/ZahiriNatZuke/local-delegate",
     "source": "github"
```

### Mensaje A

```
docs(server): actualiza la descripción del servidor

- Resume la descripción en server.json para reflejar mejor el propósito del servidor.
- Sustituye la redacción larga por una frase más breve sobre delegar tareas mecánicas a un LLM local compatible con OpenAI.
- Conserva el ámbito funcional: no se cambian configuración, rutas ni comportamiento del servidor.

(leído server-side: 619 chars ≈ 278 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
docs(server): simplificar descripción del servidor

- Acortar el texto de la descripción en server.json
- Reducir la longitud de la cadena para mayor concisión
- Mantener el propósito de ahorrar cuota de Claude intacto

(leído server-side: 619 chars ≈ 278 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): =

## Par 17

Diff: 6 ficheros, +47 −0

````diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index dcd6368d..97ee2f2a 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -16,6 +16,8 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 - `check-llamaswap` e `init-llamaswap` rechazan por defecto modelos fuera de todos los `groups`,
   porque quedarían fuera del presupuesto de VRAM/RAM. `--allow-ungrouped` permite la exclusión
   deliberada con un aviso explícito.
+- El autoarranque acepta `LLAMASWAP_WATCH_CONFIG=1` para añadir `-watch-config` cuando existe
+  `LLAMASWAP_CONFIG`, evitando reinicios manuales en cambios futuros del catálogo o los grupos.
 
 ## [0.8.1] - 2026-07-11
 
diff --git a/README.md b/README.md
index de016809..22261fd9 100644
--- a/README.md
+++ b/README.md
@@ -119,6 +119,7 @@ cámbialos por los de tu backend.
 | `LOCAL_DELEGATE_WEB_HOST` / `_PORT` | `127.0.0.1` / `9393` | Host/puerto de la web o del daemon |
 | `LOCAL_DELEGATE_AUTOSTART` | `0` | Auto-arranque de llama-swap (opt-in) |
 | `LLAMASWAP_EXE` / `LLAMASWAP_CONFIG` / `LLAMASWAP_LISTEN` | — | Solo si `AUTOSTART=1` |
+| `LLAMASWAP_WATCH_CONFIG` | `0` | `1` añade `-watch-config` al backend autoarrancado |
 
 ## La métrica de ahorro
 
diff --git a/docs/wiki/Configuration.md b/docs/wiki/Configuration.md
index bdbdbfb3..47d509fb 100644
--- a/docs/wiki/Configuration.md
+++ b/docs/wiki/Configuration.md
@@ -75,3 +75,4 @@ Solo se usa si `LOCAL_DELEGATE_AUTOSTART=1`. Específico de llama-swap.
 | `LLAMASWAP_EXE` | *(busca `llama-swap` en PATH)* | Ruta al ejecutable |
 | `LLAMASWAP_CONFIG` | *(vacío)* | Ruta al `config.yaml` de llama-swap |
 | `LLAMASWAP_LISTEN` | `127.0.0.1:9292` | host:puerto de llama-swap |
+| `LLAMASWAP_WATCH_CONFIG` | `0` | `1` añade `-watch-config` cuando hay `LLAMASWAP_CONFIG` |
diff --git a/docs/wiki/Daemon.md b/docs/wiki/Daemon.md
index f319f9a6..b83f6105 100644
--- a/docs/wiki/Daemon.md
+++ b/docs/wiki/Daemon.md
@@ -39,6 +39,7 @@ cliente. Por ejemplo, para autoarrancar llama-swap:
 $env:LOCAL_DELEGATE_AUTOSTART='1'
 $env:LLAMASWAP_EXE='D:\ruta\llama-swap.exe'
 $env:LLAMASWAP_CONFIG='D:\ruta\config.yaml'
+$env:LLAMASWAP_WATCH_CONFIG='1'
 uvx local-delegate-mcp serve
 ```
 
diff --git a/src/local_delegate/autostart.py b/src/local_delegate/autostart.py
index 896bc96c..38451dfe 100644
--- a/src/local_delegate/autostart.py
+++ b/src/local_delegate/autostart.py
@@ -9,6 +9,7 @@ Config por entorno:
   LLAMASWAP_EXE     ruta al ejecutable (si no, se busca ``llama-swap`` en el PATH)
   LLAMASWAP_CONFIG  ruta al config.yaml de llama-swap (opcional)
   LLAMASWAP_LISTEN  host:puerto en que escucha llama-swap (default 127.0.0.1:9292)
+  LLAMASWAP_WATCH_CONFIG  1 añade -watch-config si hay config (default 0)
 """
 
 from __future__ import annotations
@@ -56,6 +57,9 @@ def ensure_backend(wait: float = 0.0) -> bool:
         args = [exe]
         if cfg:
             args += ["--config", cfg]
+            watch = os.environ.get("LLAMASWAP_WATCH_CONFIG", "0").strip().lower()
+            if watch not in {"0", "false", "no", "off", ""}:
+                args += ["-watch-config"]
         args += ["--listen", listen]
         flags = 0
         if sys.platform == "win32":
diff --git a/tests/test_autostart.py b/tests/test_autostart.py
new file mode 100644
index 00000000..b287cbe4
--- /dev/null
+++ b/tests/test_autostart.py
@@ -0,0 +1,38 @@
+"""Tests del autoarranque opcional de llama-swap."""
+
+from __future__ import annotations
+
+from local_delegate import autostart
+
+
+def _capture_spawn(monkeypatch, watch: str | None) -> list[str]:
+    calls = []
+    monkeypatch.setattr(autostart, "_backend_up", lambda: False)
+    monkeypatch.setattr(autostart, "_find_exe", lambda: "llama-swap")
+    monkeypatch.setenv("LLAMASWAP_CONFIG", "C:\\models\\config.yaml")
+    if watch is None:
+        monkeypatch.delenv("LLAMASWAP_WATCH_CONFIG", raising=False)
+    else:
+        monkeypatch.setenv("LLAMASWAP_WATCH_CONFIG", watch)
+    monkeypatch.setattr(
+        autostart.subprocess,
+        "Popen",
+        lambda args, **_kwargs: calls.append(args),
+    )
+
+    assert autostart.ensure_backend(wait=0) is False
+    return calls[0]
+
+
+def test_autostart_watch_config_is_opt_in(monkeypatch):
+    args = _capture_spawn(monkeypatch, None)
+
+    assert "--config" in args
+    assert "-watch-config" not in args
+
+
+def test_autostart_can_watch_config(monkeypatch):
+    args = _capture_spawn(monkeypatch, "1")
+
+    assert args[args.index("--config") + 1] == "C:\\models\\config.yaml"
+    assert "-watch-config" in args
````

### Mensaje A

```
feat(autostart): añadir soporte para monitorización de configuración

- Implementar la variable `LLAMASWAP_WATCH_CONFIG` para el autoarranque.
- Añadir el flag `-watch-config` al backend para evitar reinicios manuales.
- Actualizar la documentación técnica y el changelog del proyecto.
- Incluir pruebas unitarias para verificar el comportamiento del flag.

(leído server-side: 4530 chars ≈ 2040 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
feat(autostart): añade watch-config opt-in

- Agrega LLAMASWAP_WATCH_CONFIG para incluir `-watch-config` solo cuando existe `LLAMASWAP_CONFIG`.
- Documenta la variable en README, wiki y CHANGELOG, con default `0`.
- Añade tests que verifican el comportamiento opt-in y la posición de `--config`.

(leído server-side: 4530 chars ≈ 2040 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 18

Diff: 4 ficheros, +6 −4

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index ff8e7b25..66b3a1a2 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,8 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+## [0.12.0] - 2026-07-27
+
 ### Added
 - **`local_summarize` y `local_lint_summary` ya no truncan la entrada: hacen map-reduce.** Un
   documento que no cabe en el modelo se resume por partes y luego se resumen los resúmenes,
diff --git a/pyproject.toml b/pyproject.toml
index 07558c65..fc9c8f90 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -1,6 +1,6 @@
 [project]
 name = "local-delegate-mcp"
-version = "0.11.0"
+version = "0.12.0"
 description = "Delegate mechanical text tasks to a local OpenAI-compatible LLM endpoint to conserve Claude subscription quota."
 readme = "README.md"
 requires-python = ">=3.11"
diff --git a/server.json b/server.json
index eb4b71f9..4730da1d 100644
--- a/server.json
+++ b/server.json
@@ -6,12 +6,12 @@
     "url": "https://github.com/ZahiriNatZuke/local-delegate",
     "source": "github"
   },
-  "version": "0.11.0",
+  "version": "0.12.0",
   "packages": [
     {
       "registryType": "pypi",
       "identifier": "local-delegate-mcp",
-      "version": "0.11.0",
+      "version": "0.12.0",
       "transport": { "type": "stdio" },
       "environmentVariables": [
         {
diff --git a/uv.lock b/uv.lock
index 9758a268..897987d6 100644
--- a/uv.lock
+++ b/uv.lock
@@ -377,7 +377,7 @@ wheels = [
 
 [[package]]
 name = "local-delegate-mcp"
-version = "0.11.0"
+version = "0.12.0"
 source = { editable = "." }
 dependencies = [
     { name = "fastapi" },
```

### Mensaje A

```
chore(release): actualizar versión a 0.12.0

- Actualizar la versión en pyproject.toml para reflejar el nuevo release.
- Registrar la nueva versión en server.json para la gestión de paquetes.
- Actualizar uv.lock para mantener la consistencia de las dependencias.
- Añadir la entrada correspondiente en CHANGELOG.md para documentar los cambios.

(leído server-side: 1625 chars ≈ 731 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
chore(release): liberar versión 0.12.0

- Actualiza la versión en pyproject.toml, server.json y uv.lock para publicar 0.12.0.
- Anade la entrada de CHANGELOG para 2026-07-27 con el cambio de map-reduce de local_summarize y local_lint_summary.
- Deja el manifiesto y el lock coherentes para distribuir la release sin mezclar cambios no versionados.

(leído server-side: 1625 chars ≈ 731 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 19

Diff: 2 ficheros, +27 −1

```diff
diff --git a/scripts/build_corpus.py b/scripts/build_corpus.py
index ac000c2b..d38c9c45 100755
--- a/scripts/build_corpus.py
+++ b/scripts/build_corpus.py
@@ -103,8 +103,22 @@ def _git(root: Path, *args: str) -> bytes:
     return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout
 
 
+# Hashes of the `index` line, asked in full and cut to 7: git lengthens an abbreviation that is
+# ambiguous in the local repo, so the same commit gave different bytes on different machines.
+_FULL_INDEX = re.compile(rb"^(index )([0-9a-f]{40,64})\.\.([0-9a-f]{40,64})", re.MULTILINE)
+_INDEX_HASH_LENGTH = 7
+
+
+def _short_index(diff: bytes) -> bytes:
+    return _FULL_INDEX.sub(
+        lambda m: m[1] + m[2][:_INDEX_HASH_LENGTH] + b".." + m[3][:_INDEX_HASH_LENGTH], diff
+    )
+
+
 def commit_diff(commit: str) -> Source:
-    return lambda root: _git(root, "show", "--format=", "--no-color", "--no-ext-diff", commit)
+    return lambda root: _short_index(
+        _git(root, "show", "--format=", "--no-color", "--no-ext-diff", "--full-index", commit)
+    )
 
 
 def blob(commit: str, rel: str) -> Source:
diff --git a/tests/test_corpus.py b/tests/test_corpus.py
index 42af94fd..dd2310f0 100644
--- a/tests/test_corpus.py
+++ b/tests/test_corpus.py
@@ -1047,6 +1047,18 @@ def test_affinity_check_is_ok_with_any_environment_language(monkeypatch, environ
     }
 
 
+def test_commit_diff_index_hashes_do_not_depend_on_the_local_repo():
+    """git alarga un hash abreviado ambiguo en el repo local: se piden completos y se cortan a 7."""
+    full_a, full_b = "fb944835" + "0" * 32, "23a28d5" + "1" * 33
+    diff = f"diff --git a/x b/x\nindex {full_a}..{full_b} 100644\n--- a/x\n".encode()
+    assert (
+        build._short_index(diff) == b"diff --git a/x b/x\nindex fb94483..23a28d5 100644\n--- a/x\n"
+    )
+    # Una linea que solo se parece (dentro del contenido del diff) no se toca.
+    content = f"+index {full_a}..{full_b}\n".encode()
+    assert build._short_index(content) == content
+
+
 # --- Lectura dual de lo congelado del corpus (ola A10b-4) -------------------------------------------
 
 AFFINITY = ROOT / "benchmarks" / "afinidad-2026-10"
```

### Mensaje A

```
fix(corpus): fija hashes de index en commit_diff

- Usa `--full-index` y corta ambos hashes a 7 caracteres para que el diff no dependa de la ambigüedad del repo local.
- Añade `_short_index` con regex multilínea que solo reescribe la línea `index` al inicio de cada hunk.
- Agrega test que verifica truncamiento determinista y que deja intactas líneas similares dentro del contenido del diff.

(leído server-side: 2185 chars ≈ 984 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
feat(scripts): normalizar longitud de hashes en los diffs

- Añadir la opción `--full-index` al comando git para obtener hashes completos.
- Implementar `_short_index` para truncar los hashes a 7 caracteres.
- Evitar inconsistencias en el corpus causadas por abreviaciones de git.
- Agregar pruebas unitarias para verificar el truncado correcto de los hashes.

(leído server-side: 2185 chars ≈ 984 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): s
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 20

Diff: 21 ficheros, +298 −100

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index d0cb1ade..2647aee8 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,26 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+### Removed
+- **El rol `fast` se retira (breaking).** No tenía carga real: sobre 164 registros del log de uso
+  —que cubre también las llamadas de otras máquinas que delegan en este backend— solo **5** eran de
+  su modelo, y **3 de esos 5 venían de un test de concurrencia**; los otros 2 fueron `local_delegate`
+  con `model` explícito, ambos de hace casi dos meses. Ninguna tool lo enrutaba: solo aparecía en la
+  lista de `local_status`, en la fila del panel y en una cadena de respaldo inalcanzable. Se va de
+  `ALLOWED_MODELS`, del catálogo de roles, de los topes por rol, de las cadenas y del panel.
+
+  **Qué notas si lo usabas.** Una llamada con `model="qwen35-2b"` (o el que tuvieras en
+  `LOCAL_DELEGATE_MODEL_FAST`) ahora responde `[local-delegate error] modelo inválido …` con la
+  lista de válidos, **sin gastar backend**; si tu cliente admite `elicitation`, se te pregunta antes
+  cuál usar. Los roles vigentes son `mechanical`, `long`, `code` y `vision`.
+
+### Added
+- **`doctor` avisa de las variables del rol retirado.** `LOCAL_DELEGATE_MODEL_FAST`,
+  `LOCAL_DELEGATE_MAX_CHARS_FAST` y `LOCAL_DELEGATE_FALLBACK_FAST` dejan de tener efecto, y una
+  variable que deja de hacer algo en silencio es justo el fallo mudo que este proyecto persigue: el
+  check `config.rol_retirado` las nombra una por una y dice qué quitar. No se rompe el arranque a
+  propósito — eso castigaría a quien actualiza con la variable puesta, que no hizo nada malo.
+
 ## [0.29.0] - 2026-09-15
 
 ### Fixed
diff --git a/README.md b/README.md
index bc80ae1e..d9d9102d 100644
--- a/README.md
+++ b/README.md
@@ -166,7 +166,6 @@ cámbialos por los de tu backend.
 | `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | Modelo para clasificar/extraer/resumen corto |
 | `LOCAL_DELEGATE_MODEL_LONG` | `gemma4-26b-a4b` | Modelo para documentos largos |
 | `LOCAL_DELEGATE_MODEL_CODE` | `qwen36-35b-a3b` | Modelo para código |
-| `LOCAL_DELEGATE_MODEL_FAST` | `qwen35-2b` | Modelo ultrarrápido / trivial |
 | `LOCAL_DELEGATE_MODEL_VISION` | `gemma4-12b` | Modelo de visión para `local_describe_image` |
 | `LOCAL_DELEGATE_MAX_IMAGE_MB` | `8` | Tope de tamaño de imagen para `local_describe_image` |
 | `LOCAL_DELEGATE_LONG_INPUT_CHARS` | `6000` | Umbral mecánico↔largo |
diff --git a/benchmarks/catalogo-2026-09/cases.json b/benchmarks/catalogo-2026-09/cases.json
index 5a166e57..285a46b5 100644
--- a/benchmarks/catalogo-2026-09/cases.json
+++ b/benchmarks/catalogo-2026-09/cases.json
@@ -7,14 +7,12 @@
       "mechanical": "gemma3-4b",
       "long": "gemma4-26b-a4b",
       "code": "qwen36-35b-a3b",
-      "fast": "qwen35-2b",
       "vision": "gemma4-12b"
     },
     "max_chars": {
       "mechanical": 20000,
       "long": 48000,
       "code": 20000,
-      "fast": 12000,
       "vision": 20000
     }
   },
diff --git a/docs/recipes/llama-swap-blackwell.md b/docs/recipes/llama-swap-blackwell.md
index 60bfdd0f..40c3fd00 100644
--- a/docs/recipes/llama-swap-blackwell.md
+++ b/docs/recipes/llama-swap-blackwell.md
@@ -23,7 +23,6 @@ VRAM real medida (ctx 8k, incluye ~1,5 GB de Windows): `gemma3-4b` ~4,8 GB · `l
 | `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | Gemma 3 4B Q4_K_M |
 | `LOCAL_DELEGATE_MODEL_LONG` | `gemma4-26b-a4b` | Gemma 4 26B-A4B (MoE, con `-ncmoe`) |
 | `LOCAL_DELEGATE_MODEL_CODE` | `qwen36-35b-a3b` | Qwen3.6 35B-A3B (MoE, con `-ncmoe`) |
-| `LOCAL_DELEGATE_MODEL_FAST` | `qwen35-2b` | Qwen ~2B Q4_K_M |
 | `LOCAL_DELEGATE_MODEL_VISION` | `gemma4-12b` | Gemma 4 12B |
 
 Son los defaults del paquete desde la 0.28.0: con estos ids no necesitas configurar nada.
diff --git a/docs/recipes/ollama.md b/docs/recipes/ollama.md
index 3a22ed0b..2f8f7b98 100644
--- a/docs/recipes/ollama.md
+++ b/docs/recipes/ollama.md
@@ -25,8 +25,7 @@ Apunta el endpoint a Ollama y mapea los roles a los nombres de modelo de Ollama:
         "LOCAL_DELEGATE_BASE_URL": "http://127.0.0.1:11434/v1",
         "LOCAL_DELEGATE_MODEL_MECHANICAL": "gemma3:4b",
         "LOCAL_DELEGATE_MODEL_LONG": "llama3.1",
-        "LOCAL_DELEGATE_MODEL_CODE": "qwen2.5-coder:14b",
-        "LOCAL_DELEGATE_MODEL_FAST": "gemma3:4b"
+        "LOCAL_DELEGATE_MODEL_CODE": "qwen2.5-coder:14b"
       }
     }
   }
diff --git a/docs/wiki/Configuration.md b/docs/wiki/Configuration.md
index ce79e10f..c88bd5f1 100644
--- a/docs/wiki/Configuration.md
+++ b/docs/wiki/Configuration.md
@@ -33,7 +33,6 @@ RAM van más rápidos, pero Windows desaloja al residente de la VRAM para hacerl
 | `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | clasificar, extraer, resumen corto |
 | `LOCAL_DELEGATE_MODEL_LONG` | `gemma4-26b-a4b` | documentos largos |
 | `LOCAL_DELEGATE_MODEL_CODE` | `qwen36-35b-a3b` | código |
-| `LOCAL_DELEGATE_MODEL_FAST` | `qwen35-2b` | ultrarrápido / trivial |
 | `LOCAL_DELEGATE_MODEL_VISION` | `gemma4-12b` | visión (imagen→texto, `local_describe_image`) |
 | `LOCAL_DELEGATE_LONG_INPUT_CHARS` | `6000` | umbral mecánico↔largo |
 | `LOCAL_DELEGATE_MAX_CHARS_MECHANICAL` / `_LONG` / `_CODE` / `_FAST` | `20000` / `48000` / `20000` / `12000` | tope de chars de entrada **por rol** |
@@ -67,9 +66,8 @@ una variable nombra algo que no existe.
 | `LOCAL_DELEGATE_FALLBACK_CODE` | `residente,long` | cadena del rol de código |
 | `LOCAL_DELEGATE_FALLBACK_LONG` | `residente,code` | cadena del rol largo |
 | `LOCAL_DELEGATE_FALLBACK_MECHANICAL` | `long` | cadena del rol mecánico |
-| `LOCAL_DELEGATE_FALLBACK_FAST` | `residente,long` | cadena del rol rápido (hoy ninguna tool enruta a él) |
 
-> **Cómo se escribe una cadena:** roles (`mechanical`, `long`, `code`, `fast`, `residente`) o ids del
+> **Cómo se escribe una cadena:** roles (`mechanical`, `long`, `code`, `residente`) o ids del
 > catálogo, separados por comas y en orden. Lo repetido y el propio modelo del rol se quitan solos;
 > lo que no sea ni rol ni modelo del catálogo se ignora. **`none` desactiva** el respaldo de ese rol:
 > una variable vacía también, pero en Windows fijarla a vacío la borra y el rol volvería a su cadena
diff --git a/docs/wiki/Integration-install.md b/docs/wiki/Integration-install.md
index d80408d2..5791f278 100644
--- a/docs/wiki/Integration-install.md
+++ b/docs/wiki/Integration-install.md
@@ -173,7 +173,7 @@ legítimos (el CLI fuera del PATH si se instaló con `uvx`, o un cliente que no
 
 Reinicia el cliente. Verifica con:
 
-- `local-delegate doctor` → comprueba de una vez las diecinueve piezas (ver abajo), incluidos el
+- `local-delegate doctor` → comprueba de una vez las veinte piezas (ver abajo), incluidos el
   daemon y el backend, que el reporte de `install` no mira a propósito.
 - `local_status` → backend, catálogo y si el cómputo es local o remoto.
 - Un prompt tipo "resume este archivo en cinco viñetas" → debe aparecer la sugerencia del hook.
@@ -198,6 +198,7 @@ local-delegate doctor --home /tmp/x  # diagnostica contra un HOME simulado (solo
 | Entorno | versión publicada | la instalada vs la última en PyPI, para que una instalación vieja no pase el diagnóstico en silencio |
 | Entorno | clientes | si existen `~/.claude`, `~/.codex` y `~/.config/opencode` |
 | Entorno | clientes MCP observados | con qué clientes se ha **hablado** de verdad: versión, revisión de protocolo negociada y si declaran `elicitation` (o sea, si las tools pueden preguntarles en vez de fallar). Sale de `clients.jsonl`, en `LOG_DIR`, y es **informativo**: nunca sube el exit code |
+| Entorno | rol rápido retirado | si `LOCAL_DELEGATE_MODEL_FAST`, `LOCAL_DELEGATE_MAX_CHARS_FAST` o `LOCAL_DELEGATE_FALLBACK_FAST` siguen en el entorno. El rol `fast` se retiró en la 0.30.0 —no lo enrutaba ninguna tool— y esas variables ya no tienen efecto: sin este aviso, quien las tuviera puestas seguiría creyendo que configuran algo |
 | Entorno | cadenas de respaldo | que cada `LOCAL_DELEGATE_FALLBACK_<ROL>` nombre solo roles o modelos del catálogo de texto —lo que no, se ignora al delegar y un rol se queda sin el respaldo que creías— y de qué modelo sale el residente: del grupo `persistent` de llama-swap o, si no se puede leer, del rol mecánico |
 | Andamiaje | hooks copiados | los scripts en `~/.claude/hooks/local-delegate/` |
 | Andamiaje | hooks huérfanos | scripts nuestros sueltos en `~/.claude/hooks/` que dejó una instalación anterior; `install` los retira |
diff --git a/scripts/construir_corpus.py b/scripts/construir_corpus.py
index e5be7cb4..6b07840b 100755
--- a/scripts/construir_corpus.py
+++ b/scripts/construir_corpus.py
@@ -705,7 +705,6 @@ def roles_de_produccion() -> dict[str, str]:
         config.MODEL_MECHANICAL: "mechanical",
         config.MODEL_LONG: "long",
         config.MODEL_CODE: "code",
-        config.MODEL_FAST: "fast",
         config.MODEL_VISION: "vision",
     }
 
diff --git a/src/local_delegate/benchmark.py b/src/local_delegate/benchmark.py
index f1e8586c..9349e200 100644
--- a/src/local_delegate/benchmark.py
+++ b/src/local_delegate/benchmark.py
@@ -49,7 +49,7 @@ _TRACKED_METRICS = {
 # --- Corpus v2: tareas reales con fuentes congeladas (protocolo-f2.md §4.6) ----------------------
 
 _CORPUS_KINDS = {"calidad", "techo"}
-_CORPUS_ROLES = {"fast", "mechanical", "long", "code", "vision"}
+_CORPUS_ROLES = {"mechanical", "long", "code", "vision"}
 _CORPUS_PROCEDENCIAS = {"congelado", "generado", "reconstruido", "inventado"}
 _CORPUS_MEDIA = {"texto", "imagen"}
 
@@ -987,7 +987,7 @@ _IMAGE_MIME = {
     ".webp": "image/webp",
     ".gif": "image/gif",
 }
-_ROLES = ("fast", "mechanical", "long", "code", "vision")
+_ROLES = ("mechanical", "long", "code", "vision")
 
 
 def reasoning_kwargs(effort: str | None) -> dict[str, Any] | None:
diff --git a/src/local_delegate/cadenas.py b/src/local_delegate/cadenas.py
index b7733e5d..c92c68f8 100644
--- a/src/local_delegate/cadenas.py
+++ b/src/local_delegate/cadenas.py
@@ -9,10 +9,12 @@ en memoria y no obliga a cargar nada:
 
 - código   -> residente -> largo
 - largo    -> residente -> código
-- rápido   -> residente -> largo   (inalcanzable hoy: ninguna tool enruta a `fast`)
 - mecánico -> largo
 - visión   -> ninguna
 
+El rol `rápido` tenía su fila —`rápido -> residente -> largo`— y era **inalcanzable**, porque
+ninguna tool enrutaba a él. Se retiró entero en la 0.30.0; ver `config.VARIABLES_ROL_RETIRADO`.
+
 Al resolver se quitan los repetidos y el propio modelo principal, y lo que no sea un rol ni un modelo
 del catálogo de texto se ignora (y `doctor` lo avisa). Este módulo solo resuelve: qué candidato es
 válido para una petición concreta (tamaño, enfriamiento) y el salto en sí son de la tarea 28.
@@ -25,7 +27,7 @@ from pathlib import Path
 
 from . import config
 
-ROLES_DE_TEXTO = ("mechanical", "long", "code", "fast")
+ROLES_DE_TEXTO = ("mechanical", "long", "code")
 RESIDENTE = "residente"
 _NOMBRES_DEL_RESIDENTE = {"residente", "resident"}
 #: Valores de una variable que desactivan el respaldo del rol. `none` existe porque en Windows fijar
@@ -35,7 +37,6 @@ _SIN_RESPALDO = {"", "none"}
 CADENAS_POR_DEFECTO: dict[str, tuple[str, ...]] = {
     "code": (RESIDENTE, "long"),
     "long": (RESIDENTE, "code"),
-    "fast": (RESIDENTE, "long"),
     "mechanical": ("long",),
 }
 
diff --git a/src/local_delegate/checks.py b/src/local_delegate/checks.py
index 8687b3f9..9e1bb500 100644
--- a/src/local_delegate/checks.py
+++ b/src/local_delegate/checks.py
@@ -2,7 +2,7 @@
 
 Antes de este módulo cada subcomando sabía un pedazo del sistema: ``doctor`` solo miraba el
 backend, ``install`` escribía sin verificar y nadie miraba el daemon. Aquí vive **una sola
-definición de «estar a punto»**: los diecinueve elementos del andamiaje, cada uno con un ``probe``
+definición de «estar a punto»**: los veinte elementos del andamiaje, cada uno con un ``probe``
 que responde en qué estado está.
 
 Tres reglas ordenan el módulo:
@@ -12,7 +12,7 @@ Tres reglas ordenan el módulo:
 2. **Lo que no se pudo comprobar es ``unknown``, nunca ``missing``.** Un cliente que no está
    instalado o un fichero ilegible por permisos no significan «falta»: si se reportaran así,
    un ``fix`` posterior sobrescribiría configuración ajena.
-3. **Es una lista, no un framework.** Diecinueve checks son una tupla de objetos con una función;
+3. **Es una lista, no un framework.** Veinte checks son una tupla de objetos con una función;
    no hay registro dinámico, ni entry points, ni herencia. Si hiciera falta algo de eso, el
    diseño se revisa antes de seguir.
 
@@ -1148,7 +1148,7 @@ def _probe_fallback(ctx: Context) -> Result:
         return Result(
             WARN,
             "; ".join(avisos) + ": no son roles ni modelos del catálogo, y se ignoran",
-            "usa roles (mechanical, long, code, fast, residente) o ids del catálogo de texto",
+            "usa roles (mechanical, long, code, residente) o ids del catálogo de texto",
         )
     if not configuracion.FALLBACK:
         return Result(OK, "respaldo apagado (LOCAL_DELEGATE_FALLBACK)")
@@ -1156,8 +1156,31 @@ def _probe_fallback(ctx: Context) -> Result:
     return Result(OK, f"cadenas válidas; residente {modelo} ({origen})")
 
 
+def _probe_rol_retirado(ctx: Context) -> Result:
+    """Variables del rol `fast`, retirado en la 0.30.0, que siguen puestas y ya no hacen nada.
+
+    Retirar algo tiene dos mitades y la segunda se olvida siempre: quitar el código es fácil, y
+    quien tenía `LOCAL_DELEGATE_MODEL_FAST` en su entorno se queda creyendo que configura un modelo
+    que ya no existe. Pedir ese modelo por `model=` da un error claro solo — sale de
+    `ALLOWED_MODELS`—; la variable, en cambio, no fallaría nunca. De ahí este aviso.
+
+    Mira el entorno y nada más, así que vive en `entorno`: no sale a la red ni toca ficheros.
+    """
+    from . import config as configuracion
+
+    puestas = [n for n, valor in configuracion.VARIABLES_ROL_RETIRADO.items() if valor is not None]
+    if not puestas:
+        return Result(OK, "sin variables del rol rápido, retirado en la 0.30.0")
+    return Result(
+        WARN,
+        f"{', '.join(puestas)}: el rol rápido se retiró en la 0.30.0 y estas variables ya no "
+        "tienen efecto",
+        "quítalas del entorno; los roles vigentes son mechanical, long, code y vision",
+    )
+
+
 # --- El registro --------------------------------------------------------------
-# Diecinueve elementos, en orden de grupo. Una tupla: si esto necesitara alguna vez cargarse solo,
+# Veinte elementos, en orden de grupo. Una tupla: si esto necesitara alguna vez cargarse solo,
 # el problema no sería el registro sino el diseño.
 #
 # El número se dice en cinco sitios de este módulo y llegó a decir «once» con doce checks ya
@@ -1170,6 +1193,7 @@ CHECKS: tuple[Check, ...] = (
     Check("client.presence", "entorno", "clientes", _probe_clients),
     Check("client.observed", "entorno", "clientes MCP observados", _probe_clients_observed),
     Check("config.fallback", "entorno", "cadenas de respaldo", _probe_fallback),
+    Check("config.rol_retirado", "entorno", "rol rápido retirado", _probe_rol_retirado),
     Check("scaffold.hook_files", "andamiaje", "hooks copiados", _probe_hook_files),
     Check("scaffold.hook_orphans", "andamiaje", "hooks huérfanos", _probe_hook_orphans),
     Check("scaffold.hook_settings", "andamiaje", "hooks registrados", _probe_hook_settings),
@@ -1195,7 +1219,7 @@ CHECKS: tuple[Check, ...] = (
 
 
 def run_all(ctx: Context, *, groups: tuple[str, ...] | None = None) -> list[tuple[Check, Result]]:
-    """Corre los diecinueve probes. Un probe que falle es ``unknown``, nunca tumba el diagnóstico.
+    """Corre los veinte probes. Un probe que falle es ``unknown``, nunca tumba el diagnóstico.
 
     Con ``groups`` se corren solo los de esos grupos, en el mismo orden del registro. Lo pide
     ``install``: su reporte final habla del andamiaje que acaba de escribir, y correr también
@@ -1209,7 +1233,7 @@ def run_all(ctx: Context, *, groups: tuple[str, ...] | None = None) -> list[tupl
             continue
         try:
             result = check.probe(ctx)
-        except Exception as exc:  # un check roto no debe impedir ver los otros dieciocho
+        except Exception as exc:  # un check roto no debe impedir ver los otros diecinueve
             result = Result(UNKNOWN, f"la comprobación falló: {exc}")
         results.append((check, result))
     return results
diff --git a/src/local_delegate/config.py b/src/local_delegate/config.py
index 7c288fd9..1a8ebd66 100644
--- a/src/local_delegate/config.py
+++ b/src/local_delegate/config.py
@@ -200,11 +200,26 @@ MODEL_MECHANICAL = _env(
 # Defectos de largo, código y visión: los ganadores de la medición de F2 (P-16, 2026-09-15).
 MODEL_LONG = _env("LOCAL_DELEGATE_MODEL_LONG", "gemma4-26b-a4b")  # documentos largos (ctx amplio)
 MODEL_CODE = _env("LOCAL_DELEGATE_MODEL_CODE", "qwen36-35b-a3b")  # código / boilerplate
-MODEL_FAST = _env("LOCAL_DELEGATE_MODEL_FAST", "qwen35-2b")  # ultrarrápido / trivial
 # Rol de visión (imagen->texto). Fuera de ALLOWED_MODELS a propósito: ese set es para el
 # escape genérico local_delegate (texto->texto puro), que no arma payload multimodal.
 MODEL_VISION = _env("LOCAL_DELEGATE_MODEL_VISION", "gemma4-12b")
-ALLOWED_MODELS: set[str] = {MODEL_MECHANICAL, MODEL_LONG, MODEL_CODE, MODEL_FAST}
+ALLOWED_MODELS: set[str] = {MODEL_MECHANICAL, MODEL_LONG, MODEL_CODE}
+
+# --- El rol `fast`, RETIRADO en la 0.30.0 ------------------------------------
+# No tenía carga: 5 registros en 164 del log de uso, 3 de ellos de un test de concurrencia, y
+# ninguna tool lo enrutaba. Sus tres variables se siguen **leyendo** —por la puerta registrada, así
+# que constan en el inventario y la suite las sigue aislando— pero ya no tienen efecto. Se leen para
+# poder AVISAR: borrarlas sin más las habría vuelto mudas, que es justo el fallo que este repo
+# persigue. El aviso lo da `doctor` (`config.rol_retirado`) y no una excepción al arrancar: romper
+# el arranque castigaría a quien actualiza con la variable puesta, que no hizo nada malo.
+VARIABLES_ROL_RETIRADO: dict[str, str | None] = {
+    nombre: _leer(nombre)
+    for nombre in (
+        "LOCAL_DELEGATE_MODEL_FAST",
+        "LOCAL_DELEGATE_MAX_CHARS_FAST",
+        "LOCAL_DELEGATE_FALLBACK_FAST",
+    )
+}
 
 # Umbral para elegir el modelo "largo" vs "mecánico" en tools que enrutan por tamaño.
 LONG_INPUT_CHARS = _env_int("LOCAL_DELEGATE_LONG_INPUT_CHARS", 6000)
@@ -217,7 +232,6 @@ MAX_CHARS_POR_ROL: dict[str, int] = {
     "mechanical": _env_int("LOCAL_DELEGATE_MAX_CHARS_MECHANICAL", 20000),
     "long": _env_int("LOCAL_DELEGATE_MAX_CHARS_LONG", 48000),
     "code": _env_int("LOCAL_DELEGATE_MAX_CHARS_CODE", 20000),
-    "fast": _env_int("LOCAL_DELEGATE_MAX_CHARS_FAST", 12000),
 }
 
 
@@ -227,7 +241,6 @@ def modelos_por_rol() -> dict[str, str]:
         "mechanical": MODEL_MECHANICAL,
         "long": MODEL_LONG,
         "code": MODEL_CODE,
-        "fast": MODEL_FAST,
     }
 
 
@@ -262,10 +275,9 @@ COOLDOWN_MAX_S = max(COOLDOWN_S, _env_float("LOCAL_DELEGATE_COOLDOWN_MAX_S", 900
 FALLBACK = _env_flag("LOCAL_DELEGATE_FALLBACK", True)
 FALLBACK_MAX_HOPS = max(0, _env_int("LOCAL_DELEGATE_FALLBACK_MAX_HOPS", 2))
 #: Cadena sobrescrita por rol: `None` es la de la spec; `""` o `none` desactivan el respaldo de ese
-#: rol; si no, roles (`mechanical`, `long`, `code`, `fast`, `residente`) o ids separados por comas.
+#: rol; si no, roles (`mechanical`, `long`, `code`, `residente`) o ids separados por comas.
 FALLBACK_CHAINS: dict[str, str | None] = {
-    rol: _leer(f"LOCAL_DELEGATE_FALLBACK_{rol.upper()}")
-    for rol in ("mechanical", "long", "code", "fast")
+    rol: _leer(f"LOCAL_DELEGATE_FALLBACK_{rol.upper()}") for rol in ("mechanical", "long", "code")
 }
 
 
diff --git a/src/local_delegate/server.py b/src/local_delegate/server.py
index 3c3cea6b..84b370e5 100644
--- a/src/local_delegate/server.py
+++ b/src/local_delegate/server.py
@@ -2773,7 +2773,6 @@ def local_status() -> str:
         ("mechanical", config.MODEL_MECHANICAL),
         ("long", config.MODEL_LONG),
         ("code", config.MODEL_CODE),
-        ("fast", config.MODEL_FAST),
     ):
         lines.append(f"  {role}: {model} (max_chars={config.max_chars_for_role(role)})")
     lines.append(f"  vision: {config.MODEL_VISION} (max_image_mb={config.MAX_IMAGE_MB})")
diff --git a/src/local_delegate/web/metrics.py b/src/local_delegate/web/metrics.py
index e792dda9..bdf9cb85 100644
--- a/src/local_delegate/web/metrics.py
+++ b/src/local_delegate/web/metrics.py
@@ -648,7 +648,6 @@ def status():
         {"role": "mechanical", "label": "mecánico", "model": config.MODEL_MECHANICAL},
         {"role": "long", "label": "largo", "model": config.MODEL_LONG},
         {"role": "code", "label": "código", "model": config.MODEL_CODE},
-        {"role": "fast", "label": "rápido", "model": config.MODEL_FAST},
         {"role": "vision", "label": "visión", "model": config.MODEL_VISION},
     ]
     tools: list[dict] = []
diff --git a/tests/test_cadenas.py b/tests/test_cadenas.py
index 761bb199..4b151c45 100644
--- a/tests/test_cadenas.py
+++ b/tests/test_cadenas.py
@@ -9,7 +9,6 @@ es la configuración de esa máquina o la spec, no este código.
 Defectos (REQ-004), con «residente» = el modelo del grupo `persistent` de llama-swap, o el mecánico:
 - código  -> residente -> largo
 - largo   -> residente -> código
-- rápido  -> residente -> largo   (inalcanzable: ninguna tool enruta a `fast`; ver el último bloque)
 - mecánico -> largo
 - visión  -> ninguna
 """
@@ -19,13 +18,15 @@ from __future__ import annotations
 import re
 from pathlib import Path
 
-from local_delegate import cadenas, checks, config, server
+from local_delegate import cadenas, checks, config
 from local_delegate import llamaswap_config as lc
 
 MECANICO = "gemma3-4b"
 LARGO = "gemma4-26b-a4b"
 CODIGO = "qwen36-35b-a3b"
-RAPIDO = "qwen35-2b"
+#: El modelo del rol `fast`, retirado en la 0.30.0. Se conserva como caso de «esto ya NO está en el
+#: catálogo», que es exactamente lo que pasó a ser.
+RETIRADO = "qwen35-2b"
 
 
 def _config_llamaswap(tmp_path: Path, grupos: dict) -> Path:
@@ -41,7 +42,6 @@ def test_las_cadenas_por_defecto_son_las_de_la_spec(recargar_config):
     recargar_config()
     assert cadenas.resolver("code").modelos == (MECANICO, LARGO)
     assert cadenas.resolver("long").modelos == (MECANICO, CODIGO)
-    assert cadenas.resolver("fast").modelos == (MECANICO, LARGO)
     assert cadenas.resolver("mechanical").modelos == (LARGO,)
 
 
@@ -67,30 +67,34 @@ def test_el_residente_sale_del_grupo_persistent(recargar_config, monkeypatch, tm
     ruta = _config_llamaswap(
         tmp_path,
         {
-            "swap": {"swap": True, "members": [LARGO, CODIGO]},
-            "residente": {"persistent": True, "members": [RAPIDO]},
+            "swap": {"swap": True, "members": [MECANICO, CODIGO]},
+            "residente": {"persistent": True, "members": [LARGO]},
         },
     )
     monkeypatch.setenv("LLAMASWAP_CONFIG", str(ruta))
     modelo, origen = cadenas.residente()
-    assert modelo == RAPIDO
+    assert modelo == LARGO
     assert "persistent" in origen and "residente" in origen
-    assert cadenas.resolver("code").modelos == (RAPIDO, LARGO), "el primer salto va al residente"
+    # Discrimina de verdad: por defecto la cadena de `code` es (MECANICO, LARGO). Con el residente
+    # en LARGO, el primer salto va a él y el segundo paso («long») repite, así que se queda en uno.
+    assert cadenas.resolver("code").modelos == (LARGO,), "el primer salto va al residente"
 
 
 def test_con_varios_miembros_gana_el_primero_del_catalogo(recargar_config, monkeypatch, tmp_path):
     recargar_config()
     ruta = _config_llamaswap(
-        tmp_path, {"resident": {"persistent": True, "members": ["no-esta", RAPIDO, MECANICO]}}
+        tmp_path, {"resident": {"persistent": True, "members": ["no-esta", RETIRADO, MECANICO]}}
     )
     monkeypatch.setenv("LLAMASWAP_CONFIG", str(ruta))
-    assert cadenas.residente()[0] == RAPIDO
+    # Dos miembros que no están en el catálogo —uno inventado y el del rol retirado en la 0.30.0—
+    # y gana el primero que sí está: el residente nunca puede ser un modelo que no se puede pedir.
+    assert cadenas.residente()[0] == MECANICO
 
 
 def test_sin_pyyaml_cae_al_mecanico_y_lo_dice(recargar_config, monkeypatch, tmp_path):
     """En esta máquina residente y mecánico son el mismo modelo: sin el origen no se distingue."""
     recargar_config()
-    ruta = _config_llamaswap(tmp_path, {"resident": {"persistent": True, "members": [RAPIDO]}})
+    ruta = _config_llamaswap(tmp_path, {"resident": {"persistent": True, "members": [LARGO]}})
     monkeypatch.setenv("LLAMASWAP_CONFIG", str(ruta))
     monkeypatch.setattr(lc, "yaml", None)
     modelo, origen = cadenas.residente()
@@ -143,8 +147,12 @@ def test_los_repetidos_y_el_propio_modelo_se_quitan(recargar_config):
     recargar_config(LOCAL_DELEGATE_MODEL_CODE=LARGO)
     assert cadenas.resolver("long").modelos == (MECANICO,)
     assert cadenas.resolver("code").modelos == (MECANICO,)
-    recargar_config(LOCAL_DELEGATE_MODEL_CODE=LARGO, LOCAL_DELEGATE_FALLBACK_FAST="long,code,long")
-    assert cadenas.resolver("fast").modelos == (LARGO,)
+    # Y los repetidos dentro de una misma cadena se quitan: «long,code,long» con los dos roles
+    # consolidados en un modelo es tres veces el mismo candidato.
+    recargar_config(
+        LOCAL_DELEGATE_MODEL_CODE=LARGO, LOCAL_DELEGATE_FALLBACK_MECHANICAL="long,code,long"
+    )
+    assert cadenas.resolver("mechanical").modelos == (LARGO,)
 
 
 # --- Variables (REQ-014) ----------------------------------------------------------------------
@@ -208,35 +216,6 @@ def test_doctor_no_avisa_con_las_cadenas_por_defecto(recargar_config, tmp_path):
     assert resultado.status == checks.OK
 
 
-# --- `fast` es inalcanzable desde las tools ---------------------------------------------------
-
-
-def test_ninguna_tool_enruta_al_rol_rapido_sin_model_explicito(
-    recargar_config, monkeypatch, tmp_path
-):
-    """Por eso la fila «rápido -> residente -> largo» de REQ-004 nunca se ejecuta (tarea 21).
-
-    Se recorren las tools de texto de verdad, cortas y largas, y se anota a qué modelo llaman.
-    """
-    recargar_config()
-    usados: list[str] = []
-
-    def run_chat(model, _system, _user, _max_tokens, _temperature, **_kwargs):
-        usados.append(model)
-        return server.ChatResult(text='{"a": 1}', ok=True, finish_reason="stop"), 0, None, []
-
-    monkeypatch.setattr(server, "_run_chat", run_chat)
-    corto, largo = "texto corto", "x " * (config.LONG_INPUT_CHARS + 100)
-    for texto in (corto, largo):
-        server.local_summarize(text=texto)
-        server.local_extract(fields=["a"], text=texto)
-        server.local_lint_summary(text=texto)
-        server.local_translate(target_lang="inglés", text=texto)
-    server.local_classify(text=corto, labels=["a", "b"])
-    server.local_delegate(task="t", input=corto, output_format="texto")
-    server.local_commit_msg(diff="diff --git a/x b/x\n+1\n")
-    server.local_explain_code(code="x = 1")
-    server.local_boilerplate(spec="una funcion", language="python", target=str(tmp_path / "x.py"))
-
-    assert {MECANICO, LARGO, CODIGO} <= set(usados), "el espía no vio las tools: no prueba nada"
-    assert RAPIDO not in usados
+# El bloque «`fast` es inalcanzable desde las tools» se retiró con el rol (0.30.0): comprobaba que
+# ninguna tool enrutaba a él, que era el argumento para quitarlo. Lo que queda por proteger —que su
+# modelo ya no se pueda pedir a mano— vive en `test_rol_fast_retirado.py`.
diff --git a/tests/test_checks.py b/tests/test_checks.py
index e1d7b940..3937c055 100644
--- a/tests/test_checks.py
+++ b/tests/test_checks.py
@@ -965,6 +965,7 @@ _NUMERO = {
     17: "diecisiete",
     18: "dieciocho",
     19: "diecinueve",
+    20: "veinte",
 }
 
 
diff --git a/tests/test_dashboard_ui.py b/tests/test_dashboard_ui.py
index 28d00d9c..693fdd01 100644
--- a/tests/test_dashboard_ui.py
+++ b/tests/test_dashboard_ui.py
@@ -50,14 +50,24 @@ def _tam_pagina() -> int:
 
 
 def _eventos(cuantos: int) -> str:
-    """Un JSONL de uso con `cuantos` eventos recientes y distinguibles entre sí."""
+    """Un JSONL de uso con `cuantos` eventos recientes y distinguibles entre sí.
+
+    **Todos tienen que caer en TU día local**, porque el panel agrupa por día local y el rango que
+    trae puesto es «hoy». Separarlos un minuto a ciegas hacía que el test dependiera de la hora a la
+    que corriera: el CI lo cazó a las 00:06 UTC, con solo 7 de las 13 filas dentro del día, una sola
+    página y el pager oculto — un test midiendo el entorno en vez del producto. El paso se acota al
+    hueco que de verdad hay desde la medianoche, así que a las 00:00:05 se aprietan en esos cinco
+    segundos y siguen siendo `cuantos` filas, que es lo que el test mide.
+    """
     ahora = datetime.now(UTC)
+    medianoche_local = ahora.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
+    paso = min(timedelta(minutes=1), (ahora - medianoche_local) / max(cuantos, 1))
     lineas = []
     for n in range(cuantos):
         lineas.append(
             json.dumps(
                 {
-                    "ts": (ahora - timedelta(minutes=n)).isoformat(timespec="seconds"),
+                    "ts": (ahora - paso * n).isoformat(timespec="seconds"),
                     # El índice va en el nombre de la tool: así una fila de la página 2 es
                     # distinguible de una de la página 1 **por su texto**, que es lo que se compara.
                     "tool": f"local_tool_{n:03d}",
diff --git a/tests/test_metrics.py b/tests/test_metrics.py
index 8f571495..14a36259 100644
--- a/tests/test_metrics.py
+++ b/tests/test_metrics.py
@@ -219,7 +219,7 @@ def test_api_status_reports_version_models_catalog_tools(monkeypatch):
         {"id": "m-b", "status": "unloaded"},
     ]
     roles = {c["role"] for c in data["catalog"]}
-    assert roles == {"mechanical", "long", "code", "fast", "vision"}
+    assert roles == {"mechanical", "long", "code", "vision"}
     tool_names = {t["name"] for t in data["tools"]}
     assert "local_summarize" in tool_names and "local_status" in tool_names
 
diff --git a/tests/test_respaldo.py b/tests/test_respaldo.py
index 313f11e8..9a299035 100644
--- a/tests/test_respaldo.py
+++ b/tests/test_respaldo.py
@@ -474,11 +474,13 @@ def test_con_el_estado_corrupto_se_sigue_sin_enfriamiento(recargar_config, tmp_p
 
 
 @backend_mock.mock
-def test_como_mucho_dos_saltos(recargar_config, tmp_path):
-    recargar_config(LOCAL_DELEGATE_FALLBACK_CODE="residente,long,fast")
-    pedidos = _backend(
-        {CODIGO: _fallo(500), MECANICO: _fallo(500), LARGO: _fallo(500), "qwen35-2b": _ok()}
-    )
+def test_recorre_los_dos_saltos_de_la_cadena(recargar_config, tmp_path):
+    """Con el rol `fast` retirado (0.30.0) quedan tres modelos de texto, así que una cadena no
+    puede tener más de dos candidatos distintos del principal: este test pasa a comprobar que los
+    **recorre los dos** y que ahí se acaba. Que el tope CORTA lo prueba el de abajo, bajándolo a 1.
+    """
+    recargar_config(LOCAL_DELEGATE_FALLBACK_CODE="residente,long")
+    pedidos = _backend({CODIGO: _fallo(500), MECANICO: _fallo(500), LARGO: _fallo(500)})
 
     server.local_explain_code(code="x = 1")
 
diff --git a/tests/test_rol_fast_retirado.py b/tests/test_rol_fast_retirado.py
new file mode 100644
index 00000000..a873c1dc
--- /dev/null
+++ b/tests/test_rol_fast_retirado.py
@@ -0,0 +1,170 @@
+"""El rol `fast` se retira en la 0.30.0, y no en silencio.
+
+Por qué se retira: **no tenía carga real**. Medido el 2026-09-15 sobre el log de uso —que cubre
+también las llamadas de la Mac, porque delega en el backend de esta PC—: 5 registros de `qwen35-2b`
+sobre 164, y 3 de esos 5 eran del test de concurrencia. Los otros 2 fueron `local_delegate` con
+`model` explícito, ambos del 23 de julio. Ninguna tool lo enrutaba: `MODEL_FAST` solo aparecía en la
+lista que imprime `local_status`, en la fila del panel y en una cadena de respaldo inalcanzable.
+
+Retirar un rol tiene **dos superficies visibles**, y las dos se prueban aquí:
+
+1. **Pedir su modelo da un error claro**, con la lista de válidos, y sin gastar backend. Sale gratis
+   —el modelo deja de estar en `ALLOWED_MODELS`— pero justo por eso hay que fijarlo con un test: si
+   alguien lo devolviera al catálogo «por compatibilidad», el error se volvería silencio.
+2. **Las tres variables huérfanas no se ignoran calladas.** `LOCAL_DELEGATE_MODEL_FAST`,
+   `LOCAL_DELEGATE_MAX_CHARS_FAST` y `LOCAL_DELEGATE_FALLBACK_FAST` dejan de tener efecto, y quien
+   las tenga puestas merece enterarse. Se avisa desde `doctor` y no rompiendo el arranque: romperlo
+   dejaría sin servicio a quien actualice con la variable puesta, que es justo el que no hizo nada
+   malo.
+"""
+
+from __future__ import annotations
+
+import json
+
+import backend_mock
+import httpx2
+from fastapi.testclient import TestClient
+
+from local_delegate import cadenas, checks, config, server
+from local_delegate.web import metrics
+
+MODELO_RETIRADO = "qwen35-2b"
+VARIABLES_RETIRADAS = (
+    "LOCAL_DELEGATE_MODEL_FAST",
+    "LOCAL_DELEGATE_MAX_CHARS_FAST",
+    "LOCAL_DELEGATE_FALLBACK_FAST",
+)
+
+
+# --- El rol ya no existe en ningún catálogo -----------------------------------
+def test_el_rol_rapido_no_esta_en_el_catalogo_de_roles(recargar_config):
+    recargar_config()
+    assert "fast" not in config.modelos_por_rol()
+    assert set(config.modelos_por_rol()) == {"mechanical", "long", "code"}
+
+
+def test_el_rol_rapido_no_tiene_tope_propio(recargar_config):
+    """Si se quedara el tope sin el rol, `max_chars_for_role('fast')` mentiría con 12 000."""
+    recargar_config()
+    assert "fast" not in config.MAX_CHARS_POR_ROL
+    # Un rol que no existe cae en el default, como cualquier otro nombre desconocido.
+    assert config.max_chars_for_role("fast") == config.max_chars_for_role("no-existe-este-rol")
+
+
+def test_el_modelo_del_rol_retirado_sale_del_catalogo(recargar_config):
+    recargar_config()
+    assert MODELO_RETIRADO not in config.ALLOWED_MODELS
+    assert config.ALLOWED_MODELS == {config.MODEL_MECHANICAL, config.MODEL_LONG, config.MODEL_CODE}
+
+
+@backend_mock.mock
+def test_el_panel_no_ensena_la_fila_del_rol_rapido(monkeypatch):
+    """El dashboard es la otra superficie que lista roles, y se desincroniza sola."""
+    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")
+    backend_mock.get("http://test-backend/v1/models").mock(
+        return_value=httpx2.Response(200, json={"data": [], "object": "list"})
+    )
+    data = TestClient(metrics.app).get("/api/status").json()
+
+    roles = {c["role"] for c in data["catalog"]}
+    assert roles == {"mechanical", "long", "code", "vision"}
+
+
+def test_las_cadenas_de_respaldo_no_declaran_el_rol_rapido(recargar_config):
+    """La fila «rápido -> residente -> largo» de REQ-004 era inalcanzable: se va con el rol."""
+    recargar_config()
+    assert "fast" not in cadenas.ROLES_DE_TEXTO
+    assert "fast" not in cadenas.CADENAS_POR_DEFECTO
+
+
+def test_una_cadena_que_nombre_el_rol_retirado_se_ignora_y_doctor_lo_dice(
+    recargar_config, tmp_path
+):
+    """Nombrar `fast` en una cadena pasa a ser un error de tecleo como cualquier otro."""
+    recargar_config(LOCAL_DELEGATE_FALLBACK_CODE="fast")
+    assert cadenas.resolver("code").ignorados == ("fast",)
+    assert checks._probe_fallback(checks.Context(home=tmp_path)).status == checks.WARN
+
+
+# --- Pedir su modelo: error claro, y sin gastar backend -----------------------
+def _responde(valor):
+    def _fn(mensaje, modelo):
+        campo = next(iter(modelo.model_fields))
+        return modelo(**{campo: valor})
+
+    return _fn
+
+
+def _no_responde(mensaje, modelo):
+    return None
+
+
+@backend_mock.mock
+def _delegar(monkeypatch, tmp_path, **kw):
+    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
+    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
+    monkeypatch.setattr(config, "BASE_URL", "http://test-backend/v1")
+    vistos: list[dict] = []
+
+    def _handler(request: httpx2.Request) -> httpx2.Response:
+        vistos.append(json.loads(request.content))
+        return httpx2.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
+
+    backend_mock.post("http://test-backend/v1/chat/completions").mock(side_effect=_handler)
+    args = {"task": "t", "input": "i", "output_format": "bullets"}
+    args.update(kw)
+    return server.local_delegate(**args), vistos
+
+
+def test_pedir_el_modelo_retirado_da_error_claro_y_no_toca_el_backend(monkeypatch, tmp_path):
+    """Lo que ve quien tenía una llamada con `model="qwen35-2b"` escrita a mano."""
+    monkeypatch.setattr(server.preguntas, "preguntar", _no_responde)
+    resultado, vistos = _delegar(monkeypatch, tmp_path, model=MODELO_RETIRADO)
+
+    assert f"modelo inválido '{MODELO_RETIRADO}'" in resultado
+    # El error nombra la alternativa: un error claro dice qué hacer, no solo que no.
+    assert config.MODEL_MECHANICAL in resultado
+    assert vistos == [], "se llamó al backend con el modelo de un rol retirado"
+
+
+def test_el_modelo_retirado_tampoco_vale_como_respuesta_a_la_pregunta(monkeypatch, tmp_path):
+    """El escape de `elicitation` no puede colar por la ventana lo que se retiró por la puerta."""
+    monkeypatch.setattr(server.preguntas, "preguntar", _responde(MODELO_RETIRADO))
+    resultado, vistos = _delegar(monkeypatch, tmp_path, model="no-existe")
+
+    assert "modelo inválido" in resultado
+    assert vistos == []
+
+
+# --- Las variables huérfanas: `doctor` avisa ----------------------------------
+def test_sin_variables_del_rol_retirado_el_check_esta_en_ok(recargar_config, tmp_path):
+    """Control: el caso normal —nadie las tiene puestas— no puede dar aviso."""
+    recargar_config()
+    resultado = checks._probe_rol_retirado(checks.Context(home=tmp_path))
+    assert resultado.status == checks.OK
+
+
+def test_cada_variable_del_rol_retirado_se_avisa_por_su_nombre(recargar_config, tmp_path):
+    """Una por una, y no «alguna»: el aviso tiene que decir cuál quitar."""
+    for variable in VARIABLES_RETIRADAS:
+        recargar_config(**{variable: "lo-que-sea"})
+        resultado = checks._probe_rol_retirado(checks.Context(home=tmp_path))
+        assert resultado.status == checks.WARN, f"{variable} puesta no dio aviso"
+        assert variable in resultado.detail
+        assert "0.30.0" in resultado.detail or "0.30.0" in resultado.fix_hint
+
+
+def test_el_aviso_las_nombra_todas_cuando_estan_las_tres(recargar_config, tmp_path):
+    recargar_config(**dict.fromkeys(VARIABLES_RETIRADAS, "lo-que-sea"))
+    detalle = checks._probe_rol_retirado(checks.Context(home=tmp_path)).detail
+    assert all(v in detalle for v in VARIABLES_RETIRADAS)
+
+
+def test_el_check_esta_en_el_registro(recargar_config):
+    """Un probe fuera del registro no lo ejecuta nadie: `doctor` no lo llamaría jamás."""
+    ids = [c.id for c in checks.CHECKS]
+    assert "config.rol_retirado" in ids
+    # Y en un grupo que no sale a la red: solo mira variables de entorno.
+    check = next(c for c in checks.CHECKS if c.id == "config.rol_retirado")
+    assert check.group == "entorno"
diff --git a/tests/test_topes_por_rol.py b/tests/test_topes_por_rol.py
index cc5009df..212420b6 100644
--- a/tests/test_topes_por_rol.py
+++ b/tests/test_topes_por_rol.py
@@ -42,7 +42,6 @@ def test_con_la_config_por_defecto_los_topes_son_los_de_siempre(recargar_config)
     assert config.max_chars_for_role("mechanical") == 20000
     assert config.max_chars_for_role("long") == 48000
     assert config.max_chars_for_role("code") == 20000
-    assert config.max_chars_for_role("fast") == 12000
     assert config.max_chars_for(config.MODEL_LONG) == 48000
     assert config.max_chars_for(config.MODEL_MECHANICAL) == 20000
 
@@ -94,21 +93,10 @@ def test_largo_igual_a_codigo_valida_candidatos_contra_el_minimo(recargar_config
     assert config.max_chars_for(MODELO_LARGO) == 20000
 
 
-# --- Largo = rápido ---------------------------------------------------------------------------
-
-
-@backend_mock.mock
-def test_largo_igual_a_rapido_no_trocea_un_resumen_que_cabe(recargar_config):
-    """Con rápido encima, el literal del dict dejaba el rol largo en 12 000."""
-    recargar_config(LOCAL_DELEGATE_MODEL_FAST=MODELO_LARGO)
-    ruta = backend_mock.post(URL_CHAT).mock(return_value=_respuesta("resumen"))
-    server.local_summarize(text=_texto(30000))
-    assert ruta.call_count == 1
-
-
-def test_largo_igual_a_rapido_valida_candidatos_contra_el_minimo(recargar_config):
-    recargar_config(LOCAL_DELEGATE_MODEL_FAST=MODELO_LARGO)
-    assert config.max_chars_for(MODELO_LARGO) == 12000
+# El bloque «Largo = rápido» se retiró con el rol `fast` (0.30.0). Cubría lo mismo que el de
+# «Largo = código» de arriba —dos roles sobre un modelo, y el tope menor mandando en
+# `max_chars_for`— con el agravante de que su tope era el más bajo del dict. La colisión sigue
+# probada; lo que desapareció es el tercer rol con el que provocarla.
 
 
 # --- Control positivo: lo que no cabe se sigue troceando --------------------------------------
```

### Mensaje A

```
chore(configuración): retirar el rol rápido y su modelo asociado

- Elimina el rol `fast` y el modelo `qwen35-2b` de todo el sistema para limpiar la configuración.
- Implementa `_probe_rol_retirado` en los checks para detectar y avisar sobre variables obsoletas del rol retirado.
- Actualiza la documentación, benchmarks y scripts para reflejar la nueva estructura de roles sin el componente rápido.
- Añade una suite de pruebas exhaustiva para validar que el rol retirado ya no afecta al catálogo, al panel ni a las cadenas de respaldo.

[local-delegate warning: el mensaje se redactó por partes: ninguna parte vio el diff entero, así que el sentido de un cambio puede salir invertido; revísalo contra estas condiciones cambiadas, copiadas del diff (- antes, + después):
  src/local_delegate/checks.py:
    + puestas = [n for n, valor in configuracion.VARIABLES_ROL_RETIRADO.items() if valor is not None]
    + if not puestas:
  tests/test_cadenas.py:
    - assert modelo == RAPIDO
    + assert modelo == LARGO
    - assert cadenas.resolver("code").modelos == (RAPIDO, LARGO), "el primer salto va al residente"
    + assert cadenas.resolver("code").modelos == (LARGO,), "el primer salto va al residente"
    - assert cadenas.residente()[0] == RAPIDO
    + assert cadenas.residente()[0] == MECANICO
    - assert cadenas.resolver("fast").modelos == (LARGO,)
    + assert cadenas.resolver("mechanical").modelos == (LARGO,)
  tests/test_metrics.py:
    - assert roles == {"mechanical", "long", "code", "fast", "vision"}
    + assert roles == {"mechanical", "long", "code", "vision"}
  (y 4 cambios de condición más, omitidos por espacio)]

(leído server-side: 41419 chars ≈ 18657 tokens de Claude que no entraron a tu contexto)

(resumido de 4 partes en 5 pasadas por local-delegate)

(alcance: 21 archivos, 41419 chars leídos enteros)
```

### Mensaje B

```
chore(roles): retira el rol fast

- Elimina el rol fast (`qwen35-2b`) del catálogo: `ALLOWED_MODELS`, `modelos_por_rol()`, topes por rol (`max_chars_for_role`), cadenas de respaldo y panel de métricas/status.
- Añade el check `config.rol_retirado` en `doctor` (grupo entorno): avisa por cada variable huérfana (`LOCAL_DELEGATE_MODEL_FAST`, `LOCAL_DELEGATE_MAX_CHARS_FAST`, `LOCAL_DELEGATE_FALLBACK_FAST`) sin romper el arranque.
- Las llamadas con el modelo retirado responden `modelo inválido` sin gastar backend, con `elicitation` si el cliente lo admite.
- Actualiza documentación, benchmarks y corpus de producción, y sustituye los tests por `tests/test_rol_fast_retirado.py`.

[local-delegate warning: el mensaje se redactó por partes: ninguna parte vio el diff entero, así que el sentido de un cambio puede salir invertido; revísalo contra estas condiciones cambiadas, copiadas del diff (- antes, + después):
  src/local_delegate/checks.py:
    + puestas = [n for n, valor in configuracion.VARIABLES_ROL_RETIRADO.items() if valor is not None]
    + if not puestas:
  tests/test_cadenas.py:
    - assert modelo == RAPIDO
    + assert modelo == LARGO
    - assert cadenas.resolver("code").modelos == (RAPIDO, LARGO), "el primer salto va al residente"
    + assert cadenas.resolver("code").modelos == (LARGO,), "el primer salto va al residente"
    - assert cadenas.residente()[0] == RAPIDO
    + assert cadenas.residente()[0] == MECANICO
    - assert cadenas.resolver("fast").modelos == (LARGO,)
    + assert cadenas.resolver("mechanical").modelos == (LARGO,)
  tests/test_metrics.py:
    - assert roles == {"mechanical", "long", "code", "fast", "vision"}
    + assert roles == {"mechanical", "long", "code", "vision"}
  (y 4 cambios de condición más, omitidos por espacio)]

(leído server-side: 41419 chars ≈ 18657 tokens de Claude que no entraron a tu contexto)

(resumido de 4 partes en 5 pasadas por local-delegate)

(alcance: 21 archivos, 41419 chars leídos enteros)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 21

Diff: 8 ficheros, +64 −10

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index 97ee2f2a..34c11977 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -18,6 +18,8 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
   deliberada con un aviso explícito.
 - El autoarranque acepta `LLAMASWAP_WATCH_CONFIG=1` para añadir `-watch-config` cuando existe
   `LLAMASWAP_CONFIG`, evitando reinicios manuales en cambios futuros del catálogo o los grupos.
+- Backpressure configurable con `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` (default `2`). En el
+  daemon singleton el límite se comparte entre todos los clientes HTTP.
 
 ## [0.8.1] - 2026-07-11
 
diff --git a/README.md b/README.md
index 22261fd9..23709aea 100644
--- a/README.md
+++ b/README.md
@@ -103,6 +103,7 @@ cámbialos por los de tu backend.
 | `LOCAL_DELEGATE_BASE_URL` | `http://127.0.0.1:9292/v1` | Endpoint OpenAI-compatible |
 | `LOCAL_DELEGATE_API_KEY` | *(vacío)* | Bearer token, si tu endpoint lo exige |
 | `LOCAL_DELEGATE_TIMEOUT` | `180` | Timeout HTTP (segundos) |
+| `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` | `2` | Backpressure máximo por proceso; compartido por todos los clientes del daemon |
 | `LOCAL_DELEGATE_LOG_DIR` | *(dir de datos de usuario)* | Directorio de los `usage-YYYYMM.jsonl` rotados por mes |
 | `LOCAL_DELEGATE_LOG` | *(vacío = rotación activa)* | Si se fija, ruta de un `usage.jsonl` explícito sin rotar (compatibilidad) |
 | `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | Modelo para clasificar/extraer/resumen corto |
diff --git a/docs/wiki/Configuration.md b/docs/wiki/Configuration.md
index 47d509fb..1b86dc51 100644
--- a/docs/wiki/Configuration.md
+++ b/docs/wiki/Configuration.md
@@ -10,6 +10,7 @@ Nada está hardcodeado.
 | `LOCAL_DELEGATE_BASE_URL` | `http://127.0.0.1:9292/v1` | Endpoint OpenAI-compatible |
 | `LOCAL_DELEGATE_API_KEY` | *(vacío)* | Bearer token, si el endpoint lo exige |
 | `LOCAL_DELEGATE_TIMEOUT` | `180` | Timeout HTTP (segundos) |
+| `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` | `2` | Máximo de llamadas al backend simultáneas por proceso; en el daemon se comparte entre clientes |
 
 ## Catálogo de modelos (roles)
 
diff --git a/docs/wiki/Daemon.md b/docs/wiki/Daemon.md
index b83f6105..3d03864c 100644
--- a/docs/wiki/Daemon.md
+++ b/docs/wiki/Daemon.md
@@ -62,6 +62,10 @@ Configura todos los clientes contra la misma URL. El daemon y `llama-swap` queda
 únicos procesos persistentes relevantes: el primero posee MCP/dashboard/telemetría; el segundo
 posee el ciclo de vida y routing de modelos.
 
+El daemon aplica además backpressure global con `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` (default
+`2`). Este límite evita que una ráfaga de clientes cree solicitudes ilimitadas; `llama-swap`
+continúa siendo la única fuente de verdad para decidir qué modelos pueden convivir en VRAM.
+
 ## Inicio de sesión y rollback
 
 En Windows puede registrarse `local-delegate serve` como tarea *AtLogOn*. En Linux/macOS usa el
diff --git a/src/local_delegate/config.py b/src/local_delegate/config.py
index 685eed91..5f7ce1c7 100644
--- a/src/local_delegate/config.py
+++ b/src/local_delegate/config.py
@@ -49,6 +49,9 @@ def _env_float(name: str, default: float) -> float:
 BASE_URL = _env("LOCAL_DELEGATE_BASE_URL", "http://127.0.0.1:9292/v1").rstrip("/")
 API_KEY = _env("LOCAL_DELEGATE_API_KEY", "")  # opcional; algunos endpoints lo exigen
 HTTP_TIMEOUT = _env_float("LOCAL_DELEGATE_TIMEOUT", 180.0)
+# Backpressure del proceso MCP. En el daemon singleton este límite se comparte entre
+# todos los clientes HTTP; llama-swap sigue siendo la autoridad del routing/VRAM.
+MAX_CONCURRENT_REQUESTS = max(1, _env_int("LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS", 2))
 
 
 # --- Log de uso/ahorro (JSONL) ----------------------------------------------
diff --git a/src/local_delegate/server.py b/src/local_delegate/server.py
index c41d05ea..9cb1f56e 100644
--- a/src/local_delegate/server.py
+++ b/src/local_delegate/server.py
@@ -53,6 +53,7 @@ def _get_version() -> str:
 # --- Cliente httpx module-level (keep-alive entre delegaciones) -------------
 _client: httpx.Client | None = None
 _client_lock = threading.Lock()
+_chat_slots = threading.BoundedSemaphore(config.MAX_CONCURRENT_REQUESTS)
 
 
 def _get_client() -> httpx.Client:
@@ -450,16 +451,17 @@ def _chat(
     entry_id = _inflight_start(tool=tool, model=model, source=source, chars_in=chars_in)
     try:
         t0 = time.monotonic()
-        result = _post_chat(model, payload)
-        json_schema_status = "used" if response_format is not None else None
-        if response_format is not None and not result.ok and result.error == "http_400":
-            if json_schema_fallback:
-                # El backend no soporta response_format con schema: reintenta en modo libre.
-                payload.pop("response_format", None)
-                result = _post_chat(model, payload)
-                json_schema_status = "fallback"
-            else:
-                json_schema_status = "error"
+        with _chat_slots:
+            result = _post_chat(model, payload)
+            json_schema_status = "used" if response_format is not None else None
+            if response_format is not None and not result.ok and result.error == "http_400":
+                if json_schema_fallback:
+                    # El backend no soporta response_format con schema: reintenta en modo libre.
+                    payload.pop("response_format", None)
+                    result = _post_chat(model, payload)
+                    json_schema_status = "fallback"
+                else:
+                    json_schema_status = "error"
         latency_ms = int((time.monotonic() - t0) * 1000)
     finally:
         _inflight_end(entry_id)
@@ -1178,6 +1180,7 @@ def local_status() -> str:
     ):
         lines.append(f"  {role}: {model} (max_chars={config.max_chars_for(model)})")
     lines.append(f"  vision: {config.MODEL_VISION} (max_image_mb={config.MAX_IMAGE_MB})")
+    lines.append(f"  concurrencia máxima del proceso: {config.MAX_CONCURRENT_REQUESTS}")
 
     current_log = _current_log_path()
     n_events = 0
diff --git a/tests/test_core.py b/tests/test_core.py
index a1b90cff..454be724 100644
--- a/tests/test_core.py
+++ b/tests/test_core.py
@@ -483,6 +483,45 @@ def test_inflight_snapshot_during_and_after_chat(tmp_path, monkeypatch):
     assert server.inflight_snapshot() == []
 
 
+def test_chat_applies_process_wide_concurrency_limit(tmp_path, monkeypatch):
+    active = 0
+    peak = 0
+    state_lock = threading.Lock()
+    two_active = threading.Event()
+    release = threading.Event()
+
+    def slow_post_chat(_model, _payload):
+        nonlocal active, peak
+        with state_lock:
+            active += 1
+            peak = max(peak, active)
+            if active == 2:
+                two_active.set()
+        release.wait(timeout=5)
+        with state_lock:
+            active -= 1
+        return server.ChatResult(text="ok", ok=True, finish_reason="stop")
+
+    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
+    monkeypatch.setattr(config, "USAGE_LOG", tmp_path / "usage.jsonl")
+    monkeypatch.setattr(server, "_post_chat", slow_post_chat)
+    monkeypatch.setattr(server, "_chat_slots", threading.BoundedSemaphore(2))
+
+    threads = [threading.Thread(target=server._chat, args=("m", "s", "u", 8)) for _ in range(5)]
+    for thread in threads:
+        thread.start()
+
+    assert two_active.wait(timeout=5)
+    with state_lock:
+        assert active == 2
+        assert peak == 2
+    release.set()
+    for thread in threads:
+        thread.join(timeout=5)
+        assert not thread.is_alive()
+    assert peak == 2
+
+
 # --- F5: LOCAL_DELEGATE_ALLOWED_DIRS ----------------------------------------------------
 def test_allowed_dirs_empty_means_unrestricted(monkeypatch, tmp_path):
     monkeypatch.setattr(config, "ALLOWED_DIRS", [])
diff --git a/tests/test_smoke.py b/tests/test_smoke.py
index 45be49b2..c92aac64 100644
--- a/tests/test_smoke.py
+++ b/tests/test_smoke.py
@@ -32,6 +32,7 @@ def test_config_defaults():
     assert config.BASE_URL == "http://127.0.0.1:9292/v1"
     assert config.AUTOSTART is False  # opt-in por defecto
     assert config.WEB_ENABLED is True
+    assert config.MAX_CONCURRENT_REQUESTS == 2
     # el log vive en el dir de datos de usuario, no en una ruta de máquina concreta
     assert config.USAGE_LOG.name == "usage.jsonl"
 
```

### Mensaje A

```
feat(config): implementar backpressure mediante límite de concurrencia

- Añade la variable `LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS` para controlar las peticiones simultáneas.
- Implementa un semáforo en el servidor para limitar las llamadas al backend y evitar saturación.
- Actualiza la documentación técnica y el changelog con la nueva funcionalidad.
- Incluye pruebas unitarias para verificar el cumplimiento del límite de concurrencia.

(leído server-side: 8383 chars ≈ 3776 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
docs(wiki): documenta el límite de peticiones compartido del daemon

- Añade LOCAL_DELEGATE_MAX_CONCURRENT_REQUESTS a las tablas de configuración del README y de la wiki.
- Indica que el valor por defecto es 2.
- Explica que en el daemon el límite se comparte entre todos los clientes.
- Aclara que llama-swap sigue decidiendo qué modelos conviven en VRAM.
- Actualiza las páginas Configuration y Daemon de la wiki.
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): p
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 22

Diff: 1 ficheros, +3 −1

```diff
diff --git a/scripts/setup_repo_security.sh b/scripts/setup_repo_security.sh
index f3526149..bc9084a1 100755
--- a/scripts/setup_repo_security.sh
+++ b/scripts/setup_repo_security.sh
@@ -83,7 +83,9 @@ run api -X PATCH "repos/$OWNER/$REPO" \
   -F allow_rebase_merge=false \
   -F delete_branch_on_merge=true \
   -F allow_auto_merge=true \
-  -F has_wiki=false \
+  `# La wiki nativa SÍ se usa: Publishing.md documenta sincronizarla desde docs/wiki/ después` \
+  `# de cada tag. Apagarla dejaría esas páginas inalcanzables aunque el contenido siga en el repo.` \
+  -F has_wiki=true \
   -F web_commit_signoff_required=false
 
 # --- 2. Seguridad: alertas, secret scanning y push protection ---------------------------
```

### Mensaje A

```
chore(seguridad): mantener wiki habilitada en setup del repo

- Cambia has_wiki=false a has_wiki=true para que Publishing.md pueda sincronizar docs/wiki a la wiki nativa.
- Evita dejar páginas de la wiki inalcanzables aunque el contenido permanezca en el repo.
- Agrega comentarios en la línea de configuración para documentar el motivo de mantener la wiki activa.

(leído server-side: 720 chars ≈ 324 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
feat(scripts): habilitar la wiki nativa del repositorio

- Cambiar has_wiki de false a true para permitir el uso de la wiki.
- Evitar que las páginas de documentación de Publishing.md sean inaccesibles.
- Mantener la sincronización de contenido desde docs/wiki/ tras cada tag.

(leído server-side: 720 chars ≈ 324 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 23

Diff: 1 ficheros, +1 −1

```diff
diff --git a/.github/vigilante/limites-de-uso.txt b/.github/vigilante/limites-de-uso.txt
index e717e7cc..e7312052 100644
--- a/.github/vigilante/limites-de-uso.txt
+++ b/.github/vigilante/limites-de-uso.txt
@@ -40,7 +40,7 @@ While you can't increase the fixed context window size for your plan, you can us
 Utilize projects effectively: Projects use retrieval-augmented generation (RAG), which allows Claude to work with larger amounts of information more efficiently by only loading relevant content into the context window.
 Shorten project instructions: Keep your project instructions concise and focused on essential information. Claude performs best when you use project instructions for general context around your project, key guidelines, and Claude's role. Reserve task-specific instructions for the chat itself.
 Remove unused project files: Regularly clean up files you're no longer actively using in your projects.
-Toggle extended thinking off: Turn off this feature when you don't need Claude's enhanced reasoning for a particular task.
+Turn thinking off: On models that offer a thinking toggle, turn it off when you don’t need Claude’s enhanced reasoning. On models where thinking is always on, such as Claude Opus 5.5 and Sonnet 5.5, choose a lower effort level instead.
 Lower the effort level: Choose a lower effort level for routine tasks that don't need Claude's most thorough responses. Higher effort uses more tokens.
 Turn off tools you don't need: Turn off apps you've connected when a conversation doesn't need them, and ask Claude not to search the web when you don't need current information.
 Note: Tools and connectors are token-intensive, so managing them helps both maximize your available context window and optimize your usage limits.
```

### Mensaje A

```
docs(vigilante): ajustar guía de pensamiento y esfuerzos

- Reemplaza la recomendación de desactivar el extended thinking por una guía para modelos con toggle de thinking.
- Indica que cuando el thinking está siempre activado, como Claude Opus 5.5 y Sonnet 5.5, se debe elegir un esfuerzo menor.
- Mejora la claridad de la ayuda de límites de uso para tareas rutinarias y ahorro de contexto/tokens.

(leído server-side: 1768 chars ≈ 796 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
docs(vigilante): actualizar instrucciones sobre el uso de thinking

- Refinar la explicación sobre cómo desactivar la función de pensamiento.
- Añadir aclaración sobre modelos con pensamiento siempre activo.
- Mejorar la precisión técnica de las recomendaciones de uso.

(leído server-side: 1768 chars ≈ 796 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): n
Mejor (A/B/=): A

## Par 24

Diff: 4 ficheros, +40 −3

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 15f163ac..d1a0434c 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -150,9 +150,15 @@ jobs:
       #
       # 10 son ~2x el peor caso real en CI (4 m 58 s en Windows, 2026-10-13; antes 5 = 2,6x de 1,9 min). Si el que se cuelga es el runner, esto no
       # rescata —no hay proceso que matar— y manda el límite del job.
+      #
+      # En paralelo con `pytest-xdist`: casi todo el tiempo de la suite es espera (daemons como
+      # subproceso, relojes reales, Playwright), no CPU. Medido en Windows local con 12 núcleos:
+      # 4 min 23 s en serie, ~55 s con `-n auto` y 73 s con `-n 4`; 2565 tests en los tres casos.
+      # `--dist loadgroup` respeta los `xdist_group` de los módulos que no aguantan el reparto
+      # (los del panel con puertos fijos). Va aquí y no en `addopts` para no imponerlo en local.
       - name: Tests (pytest)
         timeout-minutes: 10
-        run: uv run pytest -q
+        run: uv run pytest -q -n auto --dist loadgroup
 
       # El instalador ejercido de verdad, y no solo sus funciones. Va en los tres sistemas porque
       # el punto del paso es justo ese: `install` escribe rutas, monta comandos de shell y decide
diff --git a/pyproject.toml b/pyproject.toml
index 62329090..8f9a12ff 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -100,6 +100,8 @@ exclude = [
 [dependency-groups]
 dev = [
     "pytest>=8",
+    # Paraleliza la suite en el CI (`-n auto --dist loadgroup`); version exacta, revisada con Socket.
+    "pytest-xdist==3.8.0",
     "ruff>=0.6",
     "pre-commit>=3.7",
     # `respx` sale de la suite: declara `httpx>=0.25.0` y no soporta `httpx2`, así que dejarlo
diff --git a/tests/test_dashboard_ui.py b/tests/test_dashboard_ui.py
index 79a781fa..69676ef9 100644
--- a/tests/test_dashboard_ui.py
+++ b/tests/test_dashboard_ui.py
@@ -41,6 +41,11 @@ pytest.importorskip("playwright.sync_api", reason="Playwright no está instalado
 from playwright.sync_api import Error as PlaywrightError
 from playwright.sync_api import sync_playwright
 
+# Todo el módulo en un mismo worker de `pytest-xdist` (`--dist loadgroup`): sus servidores
+# escuchan en puertos fijos (9495 lo comparten una docena de tests), así que dos workers
+# chocarían al levantarlos. En serie dentro del grupo, el resto de la suite sigue en paralelo.
+pytestmark = pytest.mark.xdist_group("dashboard_ui")
+
 
 # `PAGE` del JS del panel. Se lee del propio HTML en vez de clavarlo aquí: si alguien cambia el
 # tamaño de página, este módulo debe seguir generando dos páginas y no fallar por un número viejo.
diff --git a/uv.lock b/uv.lock
index 392e9a61..ab22299d 100644
--- a/uv.lock
+++ b/uv.lock
@@ -242,6 +242,15 @@ wheels = [
     { url = "https://files.pythonhosted.org/packages/02/08/9c41fb51ab5b43eb21674aff13df270e8ba6c4b29c8624e328dc7a9482af/distlib-0.4.3-py2.py3-none-any.whl", hash = "sha256:4b0ce306c966eb73bc3a7b6abad017c556dadd92c44701562cd528ac7fde4d5b", size = 470628, upload-time = "2026-06-12T08:04:50.506Z" },
 ]
 
+[[package]]
+name = "execnet"
+version = "2.1.2"
+source = { registry = "https://pypi.org/simple" }
+sdist = { url = "https://files.pythonhosted.org/packages/bf/89/780e11f9588d9e7128a3f87788354c7946a9cbb1401ad38a48c4db9a4f07/execnet-2.1.2.tar.gz", hash = "sha256:63d83bfdd9a23e35b9c6a3261412324f964c2ec8dcd8d3c6916ee9373e0befcd", size = 166622, upload-time = "2025-11-12T09:56:37.75Z" }
+wheels = [
+    { url = "https://files.pythonhosted.org/packages/ab/84/02fc1827e8cdded4aa65baef11296a9bbe595c474f0d6d758af082d849fd/execnet-2.1.2-py3-none-any.whl", hash = "sha256:67fba928dd5a544b783f6056f449e5e3931a5c378b128bc18501f7ea79e296ec", size = 40708, upload-time = "2025-11-12T09:56:36.333Z" },
+]
+
 [[package]]
 name = "fastapi"
 version = "0.143.0"
@@ -359,8 +368,8 @@ name = "httpcore2"
 version = "2.13.1"
 source = { registry = "https://pypi.org/simple" }
 dependencies = [
-    { name = "h11" },
-    { name = "truststore" },
+    { name = "h11", marker = "python_full_version < '3.12' or python_full_version >= '3.14' or sys_platform != 'emscripten'" },
+    { name = "truststore", marker = "python_full_version < '3.12' or python_full_version >= '3.14' or sys_platform != 'emscripten'" },
 ]
 sdist = { url = "https://files.pythonhosted.org/packages/cb/f3/1db7aa2bc2524062192bb0e0323969492d1883152a232fe36eea65f4e35c/httpcore2-2.13.1.tar.gz", hash = "sha256:e0aa977abe17e69a3b820a24542a6fa88702676d83880b8d194dcd18408e5103", size = 68071, upload-time = "2026-09-23T07:47:22.372Z" }
 wheels = [
@@ -470,6 +479,7 @@ llamaswap = [
 dev = [
     { name = "pre-commit" },
     { name = "pytest" },
+    { name = "pytest-xdist" },
     { name = "pyyaml" },
     { name = "ruff" },
 ]
@@ -494,6 +504,7 @@ provides-extras = ["llamaswap"]
 dev = [
     { name = "pre-commit", specifier = ">=3.7" },
     { name = "pytest", specifier = ">=8" },
+    { name = "pytest-xdist", specifier = "==3.8.0" },
     { name = "pyyaml", specifier = ">=6" },
     { name = "ruff", specifier = ">=0.6" },
 ]
@@ -797,6 +808,19 @@ wheels = [
     { url = "https://files.pythonhosted.org/packages/24/25/1de2678b631f5a49215c6c96fff41ba892b0a34df68d6d80292b1b48aa7f/pytest-9.1.1-py3-none-any.whl", hash = "sha256:37a86b45efb9a47a61a36449063e8e18d0cab3161329fc099eb21783169c4f0c", size = 386536, upload-time = "2026-06-19T10:58:31.347Z" },
 ]
 
+[[package]]
+name = "pytest-xdist"
+version = "3.8.0"
+source = { registry = "https://pypi.org/simple" }
+dependencies = [
+    { name = "execnet" },
+    { name = "pytest" },
+]
+sdist = { url = "https://files.pythonhosted.org/packages/78/b4/439b179d1ff526791eb921115fca8e44e596a13efeda518b9d845a619450/pytest_xdist-3.8.0.tar.gz", hash = "sha256:7e578125ec9bc6050861aa93f2d59f1d8d085595d6551c2c90b6f4fad8d3a9f1", size = 88069, upload-time = "2025-07-01T13:30:59.346Z" }
+wheels = [
+    { url = "https://files.pythonhosted.org/packages/ca/31/d4e37e9e550c2b92a9cbc2e4d0b7420a27224968580b5a447f420847c975/pytest_xdist-3.8.0-py3-none-any.whl", hash = "sha256:202ca578cfeb7370784a8c33d6d05bc6e13b4f25b5053c30a152269fd10f0b88", size = 46396, upload-time = "2025-07-01T13:30:56.632Z" },
+]
+
 [[package]]
 name = "python-discovery"
 version = "1.6.1"
```

### Mensaje A

```
ci(tests): ejecuta la suite con pytest-xdist en paralelo

- Añade `pytest-xdist==3.8.0` como dependencia dev y actualiza `uv.lock` con `execnet` y `pytest-xdist`.
- Ejecuta `pytest -q -n auto --dist loadgroup` en CI para repartir la suite y reducir el tiempo de espera combinado.
- No impone la paralelización en `addopts`, así local sigue ejecutando seriamente.
- Marca `tests/test_dashboard_ui.py` con `xdist_group("dashboard_ui")` para evitar choques por puertos fijos, manteniendo el resto de la suite en paralelo.

(leído server-side: 6229 chars ≈ 2805 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
test(ci): paralelizar la ejecución de pruebas con pytest-xdist

- Añadir pytest-xdist para reducir el tiempo de ejecución en el CI.
- Configurar el uso de `-n auto` y `--dist loadgroup` en el workflow.
- Agrupar los tests de dashboard_ui para evitar conflictos de puertos.
- Actualizar pyproject.toml y uv.lock con la nueva dependencia.

(leído server-side: 6229 chars ≈ 2805 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 25

Diff: 4 ficheros, +73 −43

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index 2b0d99d7..e7431f98 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,20 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+### Security
+- **Suelo `anyio>=4.14.2,<5`.** `anyio` es transitiva (llega a través de `mcp`, `httpx2` y `starlette`), y
+  por debajo de 4.14.2 arrastra tres avisos: GHSA-82r6-8w77-94w6 (**crítico**: la codificación IDNA
+  2003 del nombre de host en `TLSStream` permite suplantar un certificado TLS), GHSA-3w57-8xmc-8v26
+  (alto: `run_process` ignora `extra_groups`) y GHSA-5p39-cfhj-2xmp (medio: los procesos del pool se
+  bloquean si nadie vacía su stderr). Ninguno está en código nuestro, pero bajaban la nota del
+  paquete. Subir el lock no bastaba, porque el wheel publica rangos y no el lock: el suelo tiene que
+  viajar en `pyproject.toml`.
+
+### Changed
+- Dependencias al día en `uv.lock` (se absorben los PRs #206–#210 de Dependabot): `anyio` 4.14.2,
+  `httpx2` y `httpcore2` 2.13.0, `uvicorn` 0.53.0, `platformdirs` 4.11.10, y en desarrollo `ruff`
+  0.16.8 y `playwright` 1.63.0.
+
 ## [0.31.0] - 2026-09-16
 
 ### Added
diff --git a/docs/wiki/Repo-hardening.md b/docs/wiki/Repo-hardening.md
index ca553828..cbcbaff1 100644
--- a/docs/wiki/Repo-hardening.md
+++ b/docs/wiki/Repo-hardening.md
@@ -235,6 +235,13 @@ durante semanas. Ningún techo de este `pyproject.toml` lo habría evitado. Lo m
 `sse_starlette`, `pydantic`, `anyio` o `httpcore`, que entran por `mcp` y `fastapi` — y de las que
 `sse_starlette` está **en el camino de arranque**.
 
+**La excepción es de seguridad, no de compatibilidad.** Una transitiva se declara cuando hace falta
+un **suelo** que el wheel lleve consigo: desde la 0.32.0, `anyio>=4.14.2,<5`, porque por debajo
+arrastra GHSA-82r6-8w77-94w6 (crítica: suplantación de certificado TLS por la codificación IDNA 2003
+del nombre de host), GHSA-3w57-8xmc-8v26 y GHSA-5p39-cfhj-2xmp. Subir `uv.lock` arregla el CI, pero no
+a quien instala desde PyPI. El techo acompaña por el criterio de arriba: `anyio` está en el camino de
+arranque (la importa el SDK) y su versionado tiene major real.
+
 Lo que cubre el resto: `install-smoke` por detección, los PRs semanales de Dependabot con el CI
 detrás, y `uv.lock` para desarrollo y CI (que **no** protege a quien instala desde PyPI).
 
diff --git a/pyproject.toml b/pyproject.toml
index cf9551e3..d9b9cad2 100644
--- a/pyproject.toml
+++ b/pyproject.toml
@@ -51,6 +51,13 @@ dependencies = [
     "fastapi>=0.115",
     "uvicorn>=0.30",
     "filelock>=3,<4",
+    # `anyio` es transitiva (la traen `mcp`, `httpx2` y `starlette`) y se declara **solo por el
+    # suelo**: por debajo de 4.14.2 arrastra GHSA-82r6-8w77-94w6 (crítica, suplantación de
+    # certificado TLS por codificación IDNA 2003), GHSA-3w57-8xmc-8v26 y GHSA-5p39-cfhj-2xmp. El
+    # lock no protege a quien instala el wheel —este publica rangos—, así que el suelo tiene que
+    # ir aquí. Techo de major por el mismo criterio que `platformdirs`: está en el camino de
+    # arranque (el SDK la importa) y su versionado tiene major real.
+    "anyio>=4.14.2,<5",
 ]
 
 [project.optional-dependencies]
diff --git a/uv.lock b/uv.lock
index 32725565..1d2df6a8 100644
--- a/uv.lock
+++ b/uv.lock
@@ -29,15 +29,15 @@ wheels = [
 
 [[package]]
 name = "anyio"
-version = "4.14.1"
+version = "4.14.2"
 source = { registry = "https://pypi.org/simple" }
 dependencies = [
     { name = "idna" },
     { name = "typing-extensions", marker = "python_full_version < '3.13'" },
 ]
-sdist = { url = "https://files.pythonhosted.org/packages/3b/72/5562aabb8dd7181e8e860622a38bea08d17842b99ecd4c91f84ac95251b0/anyio-4.14.1.tar.gz", hash = "sha256:8d648a3544c1a700e3ff78615cd679e4c5c3f149904287e73687b2596963629e", size = 254831, upload-time = "2026-06-24T20:56:06.017Z" }
+sdist = { url = "https://files.pythonhosted.org/packages/61/cc/a381afa6efea9f496eff839d4a6a1aed3bfafc7b3ab4b0d1b243a12573dd/anyio-4.14.2.tar.gz", hash = "sha256:cfa139f3ed1a23ee8f88a145ddb5ac7605b8bbfd8592baacd7ce3d8bb4313c7f", size = 260176, upload-time = "2026-07-12T20:29:07.082Z" }
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/b0/7b/90df4a0a816d98d6ea26f559d87836d494a2cf1fcf063be67df50a7bcc30/anyio-4.14.1-py3-none-any.whl", hash = "sha256:4e5533c5b8ff0a24f5d7a176cbe6877129cd183893f66b537f8f227d10527d72", size = 124875, upload-time = "2026-06-24T20:56:04.413Z" },
+    { url = "https://files.pythonhosted.org/packages/da/35/f2287558c17e29fafc8ef3daf819bb9834061cfa43bff8014f7df7f63bdc/anyio-4.14.2-py3-none-any.whl", hash = "sha256:9f505dda5ac9f0c8309b5e8bd445a8c2bf7246f3ce950121e45ea15bc41d1494", size = 125813, upload-time = "2026-07-12T20:29:05.763Z" },
 ]
 
 [[package]]
@@ -355,20 +355,20 @@ wheels = [
 
 [[package]]
 name = "httpcore2"
-version = "2.12.0"
+version = "2.13.0"
 source = { registry = "https://pypi.org/simple" }
 dependencies = [
     { name = "h11", marker = "python_full_version < '3.12' or python_full_version >= '3.14' or sys_platform != 'emscripten'" },
     { name = "truststore", marker = "python_full_version < '3.12' or python_full_version >= '3.14' or sys_platform != 'emscripten'" },
 ]
-sdist = { url = "https://files.pythonhosted.org/packages/be/ad/f4f0e57345f1870f3e8cb624e058d7eca6e5a27d33bcc3311d9b618734cd/httpcore2-2.12.0.tar.gz", hash = "sha256:9293522bba0aa7c4c8e9e3f040c16575bd8868e155a77fa30c7a9085a5eae648", size = 67548, upload-time = "2026-08-18T13:22:08.211Z" }
+sdist = { url = "https://files.pythonhosted.org/packages/15/8c/e925b1c92018abb3a1863ce1549d76d2381e334d21d65d4ac8f65dabd78a/httpcore2-2.13.0.tar.gz", hash = "sha256:2adc8be4fb285fbcd6d894298db3b52c177e74b6674eda3a76bd36be3292a3db", size = 67740, upload-time = "2026-09-14T14:18:04.717Z" }
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/d2/74/d370e55600d9bcfa0d9794b0166126d49291a3d2b20c268fc98c453a4948/httpcore2-2.12.0-py3-none-any.whl", hash = "sha256:7e04258ce01013d7d615e5b910a3b27fac937d7a95038227e79652b4ba3b4ceb", size = 83074, upload-time = "2026-08-18T13:22:05.854Z" },
+    { url = "https://files.pythonhosted.org/packages/7e/0d/117a771a2bb91df334b66bf4da14cd02f21aefbcfe53180f336ce55e8f90/httpcore2-2.13.0-py3-none-any.whl", hash = "sha256:35ae5be347aa40467b4a5dc032ac67ebb6d27189fc97e8cebcf99616f6a1bb9e", size = 83162, upload-time = "2026-09-14T14:18:02.529Z" },
 ]
 
 [[package]]
 name = "httpx2"
-version = "2.12.0"
+version = "2.13.0"
 source = { registry = "https://pypi.org/simple" }
 dependencies = [
     { name = "anyio", marker = "sys_platform != 'emscripten'" },
@@ -378,9 +378,9 @@ dependencies = [
     { name = "truststore", marker = "sys_platform != 'emscripten'" },
     { name = "typing-extensions", marker = "python_full_version < '3.13'" },
 ]
-sdist = { url = "https://files.pythonhosted.org/packages/7f/f8/579a8b51e42e38ee32647df9f08aa25643ae788e275cc625b199829c4671/httpx2-2.12.0.tar.gz", hash = "sha256:7631fe9887a8a2275f4a2540e053aa670fcc50742864a9ae7c66e609fdcf12cf", size = 100040, upload-time = "2026-08-18T13:22:09.086Z" }
+sdist = { url = "https://files.pythonhosted.org/packages/b9/a0/e9deef4654132857b5a5dbe4eddd0ac59c2814500e11f2f5044cd81103ee/httpx2-2.13.0.tar.gz", hash = "sha256:81bd07dc67a3701729ef1f777a3c00c915d4539604fdb5afd327f8682f6b7b44", size = 100290, upload-time = "2026-09-14T14:18:05.486Z" }
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/c8/95/411ba65569158e862368917aaf56597f3e5fa3b91b0502919638465a08f3/httpx2-2.12.0-py3-none-any.whl", hash = "sha256:cc8b6eecb8661c146b8f89a60e97456ee086e91a784ed31ac450c3a9e613dd36", size = 95427, upload-time = "2026-08-18T13:22:06.834Z" },
+    { url = "https://files.pythonhosted.org/packages/fe/d1/a0c72b0e006df654709fbc366cc5bcb53e5aee13e1e3395152c6dd293376/httpx2-2.13.0-py3-none-any.whl", hash = "sha256:fc12720cedf72faa26cca6b4ca394e05c894e7d7933fc45cafe767960804e49a", size = 95565, upload-time = "2026-09-14T14:18:03.553Z" },
 ]
 
 [[package]]
@@ -451,6 +451,7 @@ name = "local-delegate-mcp"
 version = "0.31.0"
 source = { editable = "." }
 dependencies = [
+    { name = "anyio" },
     { name = "fastapi" },
     { name = "filelock" },
     { name = "httpx2" },
@@ -477,6 +478,7 @@ ui = [
 
 [package.metadata]
 requires-dist = [
+    { name = "anyio", specifier = ">=4.14.2,<5" },
     { name = "fastapi", specifier = ">=0.115" },
     { name = "filelock", specifier = ">=3,<4" },
     { name = "httpx2", specifier = ">=2.5,<3" },
@@ -566,30 +568,30 @@ wheels = [
 
 [[package]]
 name = "platformdirs"
-version = "4.11.8"
+version = "4.11.10"
 source = { registry = "https://pypi.org/simple" }
-sdist = { url = "https://files.pythonhosted.org/packages/53/18/f3bb8ef0d3b930692343da8aa4d3cbcd6749477c053959395ac81965a6e9/platformdirs-4.11.8.tar.gz", hash = "sha256:f23abafea7dd4276d1f29104b83598d7dcc567cafd07c9c951e66665645437fc", size = 37182, upload-time = "2026-09-08T22:20:42.866Z" }
+sdist = { url = "https://files.pythonhosted.org/packages/89/24/92d90bebedf197eb15b144367ce6fd4ad2de571927cd09dde190a36db8fc/platformdirs-4.11.10.tar.gz", hash = "sha256:9cd351c078ccf7dda1fdc5f8ccb9d8f5258984c63990e6df3627dde0b70b51d0", size = 39389, upload-time = "2026-09-18T01:45:15.107Z" }
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/f4/e1/5b7b8bbb55084d1425bcb9bc823ff519e1b2be05f6ebb0089e2eacc38413/platformdirs-4.11.8-py3-none-any.whl", hash = "sha256:52f2f181bbfde907966932cc8312d967d02976422d66d537ea16092b8e291081", size = 24027, upload-time = "2026-09-08T22:20:41.537Z" },
+    { url = "https://files.pythonhosted.org/packages/67/45/cae23ec98a49825d58de75c38cdb714605adeb6e6ab72a7ad2b28322892c/platformdirs-4.11.10-py3-none-any.whl", hash = "sha256:973c4c082b964958c71588448488d2b14fb253893dfbdb82325a14c84e540e8f", size = 24763, upload-time = "2026-09-18T01:45:13.878Z" },
 ]
 
 [[package]]
 name = "playwright"
-version = "1.62.0"
+version = "1.63.0"
 source = { registry = "https://pypi.org/simple" }
 dependencies = [
     { name = "greenlet" },
     { name = "pyee" },
 ]
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/6c/5b/ca2abcf3aa69f9fb510215e3064f30b57fe57657c8d04ede45bb966d5606/playwright-1.62.0-py3-none-macosx_10_13_x86_64.whl", hash = "sha256:d8da938f3748841a8754f2e1f0216902c1c8f8ae3720de8b32ccf8e6913a7c4f", size = 43732091, upload-time = "2026-07-31T17:00:44.178Z" },
-    { url = "https://files.pythonhosted.org/packages/af/1a/0bfbe9904350961f4dbb713f04342e40d548c5fc26c8157bd13617c81492/playwright-1.62.0-py3-none-macosx_11_0_arm64.whl", hash = "sha256:db755ab27db21a04186f1fe8169888e42356086e439b1059b923ef417f0b6034", size = 42510842, upload-time = "2026-07-31T17:00:48.596Z" },
-    { url = "https://files.pythonhosted.org/packages/66/dc/c0486b407ad0699a250f6bbe3066fca95344009a99ca66e88ca175c69dc1/playwright-1.62.0-py3-none-macosx_11_0_universal2.whl", hash = "sha256:5108bd5b3e87169ddf269feee097da5893af7f8aea4634dfc840518d64c1f1da", size = 43732093, upload-time = "2026-07-31T17:00:52.218Z" },
-    { url = "https://files.pythonhosted.org/packages/43/6b/b24aebc2b04bffcb342bccf96e287c78b363e1615bed5cea97500cc0393a/playwright-1.62.0-py3-none-manylinux1_x86_64.whl", hash = "sha256:ba33bae6a13b3d9d354c751cb618af357d20fe1d57767cbcce52079bbef17ad3", size = 47748926, upload-time = "2026-07-31T17:00:56.438Z" },
-    { url = "https://files.pythonhosted.org/packages/36/43/b4b18bdc87e1949568fffdcde3ff9a0456266b2d0c6d4432cc34d89ea6eb/playwright-1.62.0-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl", hash = "sha256:db2d76613a57ad844362ce42f7d0c2fa26b19a4f7a46d4f76b891c631e6e5aff", size = 47441423, upload-time = "2026-07-31T17:01:00.404Z" },
-    { url = "https://files.pythonhosted.org/packages/81/22/af5d926fc2c32a339eec00a443644bc40ab9db1dd2dd9017873c59773c0c/playwright-1.62.0-py3-none-win32.whl", hash = "sha256:e5614fa89355d7081457680324bb219f79f69c423c5cb6fa250e30b0d8aebf1c", size = 38164450, upload-time = "2026-07-31T17:01:04.187Z" },
-    { url = "https://files.pythonhosted.org/packages/2b/a9/4160c1033c07af98bf841ad079457dd78408a5ee0dd56cbfe50b8b6a1c22/playwright-1.62.0-py3-none-win_amd64.whl", hash = "sha256:92c0d98ed04eb35af557b709875edba415b1f548bdb22ddb5bb3e1e6c835c2f1", size = 38164458, upload-time = "2026-07-31T17:01:08.459Z" },
-    { url = "https://files.pythonhosted.org/packages/6c/ec/06b55d619a7082a766aa04f2c6bb31435c87f02930087d8a0517119408fa/playwright-1.62.0-py3-none-win_arm64.whl", hash = "sha256:ea8d3055aa9d5a9f1832ac82517bd8b42c78fac7ebcbebb0107116735c8cb6a1", size = 34208868, upload-time = "2026-07-31T17:01:11.818Z" },
+    { url = "https://files.pythonhosted.org/packages/19/dd/fbb3d34228ad753bc14464d5f2252585b73367539775a88d0a3949cf5a45/playwright-1.63.0-py3-none-macosx_10_13_x86_64.whl", hash = "sha256:84c540759e8e7f01e690e197e04060f48899d37cea322299f255843273d3385d", size = 44278407, upload-time = "2026-09-15T16:49:06.045Z" },
+    { url = "https://files.pythonhosted.org/packages/f5/9a/948b930b1a8c4ee869e5a139a2b7747caa06aab56a3f09a2f0abdcbda221/playwright-1.63.0-py3-none-macosx_11_0_arm64.whl", hash = "sha256:fd1aa00631d44d55e56e0975bf3f3f285fac4a9fd2813183f0c12a488f1a1b24", size = 42944679, upload-time = "2026-09-15T16:49:10.039Z" },
+    { url = "https://files.pythonhosted.org/packages/94/11/dc5c13fa1602371603acd461be47529c1b3513815d3a0dc98f642c291a10/playwright-1.63.0-py3-none-macosx_11_0_universal2.whl", hash = "sha256:c89fc4736502a1f0fac2c8ca5d10c0cbc1c669f1f4774a2d8507a43140e4d53f", size = 44278410, upload-time = "2026-09-15T16:49:13.861Z" },
+    { url = "https://files.pythonhosted.org/packages/27/9c/103a5037789062bdab27c7dca53f3ca6b075b572ab2cd96eec825b3aec4e/playwright-1.63.0-py3-none-manylinux1_x86_64.whl", hash = "sha256:ad21bc07516b187965a7521c5cf0df0bd657b17482eaad74335272d35a2b07de", size = 48217159, upload-time = "2026-09-15T16:49:17.404Z" },
+    { url = "https://files.pythonhosted.org/packages/f3/82/3d85505284c5a210f2da6c07b8f757524e79d1fba9cfdafe1eafb766ae59/playwright-1.63.0-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl", hash = "sha256:354e15b29503565fc598b89f16fbe070459343bef9d7498a93e304864000c6a7", size = 47902708, upload-time = "2026-09-15T16:49:21.055Z" },
+    { url = "https://files.pythonhosted.org/packages/69/8d/f74ff6b52751859f4b69caf66aa7d4a3c8d6c1f0c7dc9920da103612ee39/playwright-1.63.0-py3-none-win32.whl", hash = "sha256:660c00c62639e31b16700ba5456b351ddba55bb766b7ce8261223aa34928e482", size = 38606075, upload-time = "2026-09-15T16:49:29.546Z" },
+    { url = "https://files.pythonhosted.org/packages/76/eb/d6b8d92658038e260dbc7dd69fb3fdbe245aac283953de8b50b02bfe5f61/playwright-1.63.0-py3-none-win_amd64.whl", hash = "sha256:2f9a707a6c6c91157ed77bff2b8caeb04b3c8d46e70d585fc134298cbe4b5cc6", size = 38606082, upload-time = "2026-09-15T16:49:32.838Z" },
+    { url = "https://files.pythonhosted.org/packages/be/75/2432b3e3c7c62103b72d4c4cc8b16a56383ada372bbb0d1278591e988f71/playwright-1.63.0-py3-none-win_arm64.whl", hash = "sha256:1e4a3a838ce22fb68ad17193fcd142a19610d9d70fb9966d2239f5dddc0cc05b", size = 34523554, upload-time = "2026-09-15T16:49:36.455Z" },
 ]
 
 [[package]]
@@ -1032,27 +1034,27 @@ wheels = [
 
 [[package]]
 name = "ruff"
-version = "0.16.7"
+version = "0.16.8"
 source = { registry = "https://pypi.org/simple" }
-sdist = { url = "https://files.pythonhosted.org/packages/82/bb/5a449b9162e49b139d72f61672bd3ac1d790221f796d3304e2241fff4c58/ruff-0.16.7.tar.gz", hash = "sha256:5f71d004ac1263b22fa39462ac5ae618a4b77d58981af2cc79bf79a29c12b1a6", size = 4924184, upload-time = "2026-09-10T18:04:06.336Z" }
+sdist = { url = "https://files.pythonhosted.org/packages/ba/78/449cb84790bd5cc3823b2652ee405a4558856e5c4195aee3a16bf7b3eb5d/ruff-0.16.8.tar.gz", hash = "sha256:9247bf92b5f04d825c8639a4fe423ec2e4222acd9222e58412b0dab7e442798b", size = 4938814, upload-time = "2026-09-16T15:54:46.688Z" }
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/e3/b2/c80aeeb7f9e469c0d63a85d2f1ab6e1ebfbe10ea7a8d2438b7e09e3ff09e/ruff-0.16.7-py3-none-linux_armv6l.whl", hash = "sha256:727307773e7c7f9181d3ed3a2484186e56c1fa1874255911c74585eb2c7c19f9", size = 10048917, upload-time = "2026-09-10T18:03:30.28Z" },
-    { url = "https://files.pythonhosted.org/packages/7b/96/20bb7bcae008004df52afcb7ac83432d4a467f2c17b672fe46d26be231c5/ruff-0.16.7-py3-none-macosx_10_12_x86_64.whl", hash = "sha256:9d61c258deabf58f34c67bd4bb4d939c7f2e6b5f0e59c1cdd1cf771b11cde929", size = 10242929, upload-time = "2026-09-10T18:03:32.706Z" },
-    { url = "https://files.pythonhosted.org/packages/90/b2/f184b0d5abec02db69cfd7e49b688ae0237554528ca777136c613bf36bee/ruff-0.16.7-py3-none-macosx_11_0_arm64.whl", hash = "sha256:7ab81118df8945e0193d0240712aa4496573595b75185c3636ed825592a0f728", size = 9847245, upload-time = "2026-09-10T18:03:34.509Z" },
-    { url = "https://files.pythonhosted.org/packages/eb/2d/db1633a641866ed801e34cc6b60ef236c5e16f9b2124ab1d49cc24a5fe4f/ruff-0.16.7-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl", hash = "sha256:4c196c968874fc8019da8e7163de7a1a370f111e2309b4b7dfea0fce950198d0", size = 9961780, upload-time = "2026-09-10T18:03:36.618Z" },
-    { url = "https://files.pythonhosted.org/packages/4d/98/edea21e1a3e38dbbc3bf6bb068b863b3b06184cf8533a4c7dbbe208a89d5/ruff-0.16.7-py3-none-manylinux_2_17_armv7l.manylinux2014_armv7l.whl", hash = "sha256:ac8c3bd0a7e10ad31e6ce51e7a99f3cb772e69aecdd6b9ea7e99b362f62a62c0", size = 9866337, upload-time = "2026-09-10T18:03:38.805Z" },
-    { url = "https://files.pythonhosted.org/packages/0b/11/a15e60d4c87b214646f116ca9d204475bf993ee1047459bc9a360fd4d6d1/ruff-0.16.7-py3-none-manylinux_2_17_i686.manylinux2014_i686.whl", hash = "sha256:398d3988edde000b5c75dc1b3f584708da9bc990de069c18909142580fec1af9", size = 10562512, upload-time = "2026-09-10T18:03:40.71Z" },
-    { url = "https://files.pythonhosted.org/packages/29/42/eaff4c9b6d0c7cdf56df313a17e89ae854f5bbc0b0c8f9cce19be0ab7a8f/ruff-0.16.7-py3-none-manylinux_2_17_ppc64le.manylinux2014_ppc64le.whl", hash = "sha256:ce05b62b770a8217c4646a9c4139fca00efe8fe5d71f87df2b243ff20d4584d1", size = 11302938, upload-time = "2026-09-10T18:03:42.607Z" },
-    { url = "https://files.pythonhosted.org/packages/5d/43/c75aa59a4ec181fe2ec06cab30e198c1c6d107229a9f008ae3a7c16cabd8/ruff-0.16.7-py3-none-manylinux_2_17_s390x.manylinux2014_s390x.whl", hash = "sha256:af1b576fddb9d9ef2ececfb5fadcd6a624b25070ed85e3cfcfe449fc3ff6a7b9", size = 10840857, upload-time = "2026-09-10T18:03:44.604Z" },
-    { url = "https://files.pythonhosted.org/packages/21/33/81f3da371942ea031105ba679d8d6e28ec1660ccd690a45f42d381161356/ruff-0.16.7-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl", hash = "sha256:9ce7f8f22df67c93ed96c717f9128eadb797144ac2bad475cf536f31d6100c55", size = 10370001, upload-time = "2026-09-10T18:03:46.706Z" },
-    { url = "https://files.pythonhosted.org/packages/fa/0b/6345fb4dbf6dd0ed1cfe5d18391dc9c3f59cc81622a7b0a65b84b3e730ba/ruff-0.16.7-py3-none-manylinux_2_31_riscv64.whl", hash = "sha256:06d0e93d04f392996435ebd600c153f65b47d73fbec2415aa99c5ee5756b3a5f", size = 10548735, upload-time = "2026-09-10T18:03:48.658Z" },
-    { url = "https://files.pythonhosted.org/packages/3f/4d/c5576adf511f92a328e5569dda190ecdd430da51f1a649f3a4a2fd73e21e/ruff-0.16.7-py3-none-musllinux_1_2_aarch64.whl", hash = "sha256:142151a5e7b93c1b11111337142f89dd2fbfee92161225c99a97222f22e32656", size = 10108496, upload-time = "2026-09-10T18:03:50.563Z" },
-    { url = "https://files.pythonhosted.org/packages/ff/8c/667d83c16199a17a56adc6b0bd4c3beb5b767a2babcd16a56f76f9be7fd6/ruff-0.16.7-py3-none-musllinux_1_2_armv7l.whl", hash = "sha256:e6651f97a342d8b35d54d8991544ca22169b86dc54111cb604666940c431b750", size = 9860136, upload-time = "2026-09-10T18:03:52.621Z" },
-    { url = "https://files.pythonhosted.org/packages/99/75/78d401106731999a1dd20cc5a6961e37e1eb9397a3b589f73f3a5ce146a3/ruff-0.16.7-py3-none-musllinux_1_2_i686.whl", hash = "sha256:ef140c6eb935fa9a84c9c607dfb2cb1b85843c192e79265b0c54f35f557ea8e5", size = 10286290, upload-time = "2026-09-10T18:03:55.207Z" },
-    { url = "https://files.pythonhosted.org/packages/68/49/56f9c3a8b755df93a0ad318b2147bf4ef5dae9a7e5ec61c460109c67957f/ruff-0.16.7-py3-none-musllinux_1_2_x86_64.whl", hash = "sha256:53e39506a730fadeee0d998ed5946f30671f0db240c6c7c73bdabbe33604bb6f", size = 10745048, upload-time = "2026-09-10T18:03:57.299Z" },
-    { url = "https://files.pythonhosted.org/packages/5f/ea/7f9b938a63ece4bec677ad7f9f7fa02df3383db1949ed93a382441c09a87/ruff-0.16.7-py3-none-win32.whl", hash = "sha256:2ea3470fcebcbc5df2fb0c6f3b90333fa9084c534e0111c038fa4a6ab9f1c4b7", size = 10059082, upload-time = "2026-09-10T18:03:59.632Z" },
-    { url = "https://files.pythonhosted.org/packages/39/11/480a6973a927aa653e1cead6a6416008640e03a99d05b34c0434b8c6c366/ruff-0.16.7-py3-none-win_amd64.whl", hash = "sha256:7ac26aca826e9e21d0f1cb25b54ac660760a9fdd094d3e4df9848232be98cfc6", size = 10593368, upload-time = "2026-09-10T18:04:01.999Z" },
-    { url = "https://files.pythonhosted.org/packages/8b/4b/51327018d056f0dad2c2238f26d1fb0f53707a9d91b75dea6d1b3039f136/ruff-0.16.7-py3-none-win_arm64.whl", hash = "sha256:aab7f39e2c9df6c596216070f98eef1207b94f8516cca20c808826974971855b", size = 10412401, upload-time = "2026-09-10T18:04:04.098Z" },
+    { url = "https://files.pythonhosted.org/packages/ac/25/6071aabc530e9be7e2c195e8fe3f7aea2735405b6cf447212832d7811831/ruff-0.16.8-py3-none-linux_armv6l.whl", hash = "sha256:6ffbd6d87383c1edf5f6fa890f10200950240d7c1a16052a19a09d3a2307dd38", size = 10048966, upload-time = "2026-09-16T15:53:57.605Z" },
+    { url = "https://files.pythonhosted.org/packages/54/98/07f90ecbc74dd5fb5764f11f2bc774d6a7cffef92d2ff5f5b4e9e23c754e/ruff-0.16.8-py3-none-macosx_10_12_x86_64.whl", hash = "sha256:42ed6b878ed61e3acca92f2730a17acff39286944ea82398544696366a6f925e", size = 10165498, upload-time = "2026-09-16T15:54:01.14Z" },
+    { url = "https://files.pythonhosted.org/packages/fe/1f/e6a712e3b47cad4a40600134105ed193cb773f618a42eb7ba323cb812cc0/ruff-0.16.8-py3-none-macosx_11_0_arm64.whl", hash = "sha256:7ea781c7f2afba8c6a505ea0fb3f994020249e0c450635f5381286fea6b46170", size = 9830004, upload-time = "2026-09-16T15:54:03.998Z" },
+    { url = "https://files.pythonhosted.org/packages/23/f2/311a08776d75d81c7676e20b6b020ae63cbe881fcdc7a8dd64e6e18bdd93/ruff-0.16.8-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.whl", hash = "sha256:8efeae3bbe414a5efefda11a792dfb51ef90ac48d50c4830de2f644caf3e8659", size = 9986558, upload-time = "2026-09-16T15:54:06.804Z" },
+    { url = "https://files.pythonhosted.org/packages/f3/ed/37b6cb3d3ba8c73e68ae3eb1d502383beb5aa05a582bb7bb3a922f929f54/ruff-0.16.8-py3-none-manylinux_2_17_armv7l.manylinux2014_armv7l.whl", hash = "sha256:3a79b795469fef7fc6e908b218eed2eb17332afd85031db6480dc864560e69b2", size = 9877332, upload-time = "2026-09-16T15:54:09.552Z" },
+    { url = "https://files.pythonhosted.org/packages/22/cc/40873a8f36ad084cc540d55fcca7077264d5b13b24659e9180c176fb2b08/ruff-0.16.8-py3-none-manylinux_2_17_i686.manylinux2014_i686.whl", hash = "sha256:3fdc5563cdc50555e6fba39322850860e9267c1b3d12c26a74729d8604c3c812", size = 10507125, upload-time = "2026-09-16T15:54:12.152Z" },
+    { url = "https://files.pythonhosted.org/packages/c3/e4/fc91a642b78ccbab6b9477720f3644ae7a10a9bcce69a934679cd64f62bc/ruff-0.16.8-py3-none-manylinux_2_17_ppc64le.manylinux2014_ppc64le.whl", hash = "sha256:34508983c70665578dab88f5223d8e6228307e1135398ca8bfc8b7e9501e282b", size = 11336694, upload-time = "2026-09-16T15:54:15.489Z" },
+    { url = "https://files.pythonhosted.org/packages/c2/3d/bbd2a9a600a4e73dc3e7548a249c8d1671273464b55822c6fae50f602dff/ruff-0.16.8-py3-none-manylinux_2_17_s390x.manylinux2014_s390x.whl", hash = "sha256:644bb578569e0ffc575741232bd385dacdd6fbe123f1a729e7a225f54aa3957f", size = 10774448, upload-time = "2026-09-16T15:54:18.16Z" },
+    { url = "https://files.pythonhosted.org/packages/1a/41/d83af9879a7b6e8bf5fe16b1da0b134049d2f5d3afac12defb0897cb84bd/ruff-0.16.8-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl", hash = "sha256:15e7d226246961db9235098333caa13063906d3851136b84c2900b82f5daa1df", size = 10323796, upload-time = "2026-09-16T15:54:20.743Z" },
+    { url = "https://files.pythonhosted.org/packages/f5/2c/cefd07bfe914b84943ea769ade8d607bd22750b965d3228eefd7cebd15d0/ruff-0.16.8-py3-none-manylinux_2_31_riscv64.whl", hash = "sha256:a2bf6bc3e9ebdd4449abc6f06cf64b98051a2c61cf94d2fe9596518c881f1a1e", size = 10514115, upload-time = "2026-09-16T15:54:23.497Z" },
+    { url = "https://files.pythonhosted.org/packages/f3/9d/76a2e26c79a23be6e6e3664c57bec9e9fc8de155cfb9e4b67ea91b64f9d7/ruff-0.16.8-py3-none-musllinux_1_2_aarch64.whl", hash = "sha256:6ca111ba0849539165e9e59d2b442542f3c1e8060ebbdea82494f1ffbccb1e1f", size = 10072582, upload-time = "2026-09-16T15:54:26.185Z" },
+    { url = "https://files.pythonhosted.org/packages/2e/d4/f42edddb39668af1a559ceafa3823aedd65633a48dc9768e775485faa2c1/ruff-0.16.8-py3-none-musllinux_1_2_armv7l.whl", hash = "sha256:359a1e5b495448ee1e91018064382ebc86f90e8aac2fed222c7d0e4e8df85fd2", size = 9879644, upload-time = "2026-09-16T15:54:29.278Z" },
+    { url = "https://files.pythonhosted.org/packages/f8/d4/913e3195d95e0378786c6656945c865f534a3560e29139da4882aff630d1/ruff-0.16.8-py3-none-musllinux_1_2_i686.whl", hash = "sha256:59e8f5681349474110b24d62e93cfda6593f5fa3473446ca3705200cac1a08b9", size = 10231569, upload-time = "2026-09-16T15:54:32.036Z" },
+    { url = "https://files.pythonhosted.org/packages/2b/c4/8aa6ea0bdcedbd1bf87397e2fc4ed8406448ea5842f8660bc6e5f163039d/ruff-0.16.8-py3-none-musllinux_1_2_x86_64.whl", hash = "sha256:efa3e7a16d1baaa79957888dfdf8be9ef2e44db81cb032af06d76632ab59e773", size = 10663666, upload-time = "2026-09-16T15:54:34.838Z" },
+    { url = "https://files.pythonhosted.org/packages/3d/02/7f10ef4700bc223c30a3fdd10631a29830c45524b810a3c7ed947af64591/ruff-0.16.8-py3-none-win32.whl", hash = "sha256:55793ba85c69921e89be061426d91a78652d6e50317c962240922747a4eb713f", size = 10093472, upload-time = "2026-09-16T15:54:37.47Z" },
+    { url = "https://files.pythonhosted.org/packages/1e/5d/a509c07d714b6da88f2c518b4637cf6f1d46b074be8f0f1e5fb9ff5126fe/ruff-0.16.8-py3-none-win_amd64.whl", hash = "sha256:a6b85621fd3c81e31fc5f5add09c9c078b430db3595ca632efafdec9e64ebfaa", size = 10586899, upload-time = "2026-09-16T15:54:40.488Z" },
+    { url = "https://files.pythonhosted.org/packages/fe/a0/50787329e4f20bf9dc9f6230015d46ec69c51a97ace5bc202dae4755365d/ruff-0.16.8-py3-none-win_arm64.whl", hash = "sha256:d075e820af612102ce217f07cc93e69f9490b10ec13ea85fa87bd03d996cef8a", size = 10386316, upload-time = "2026-09-16T15:54:43.332Z" },
 ]
 
 [[package]]
@@ -1113,15 +1115,15 @@ wheels = [
 
 [[package]]
 name = "uvicorn"
-version = "0.52.4"
+version = "0.53.0"
 source = { registry = "https://pypi.org/simple" }
 dependencies = [
     { name = "click" },
     { name = "h11" },
 ]
-sdist = { url = "https://files.pythonhosted.org/packages/f2/0f/3f86e61397dd33bf2ccf28188c40db6a740658aeebbbf6e7dbc101a1f487/uvicorn-0.52.4.tar.gz", hash = "sha256:73acfee47a0b133c5de13d219492d62d8a31e935f4fe6e41a232451a15379f86", size = 100627, upload-time = "2026-08-19T06:27:41.821Z" }
+sdist = { url = "https://files.pythonhosted.org/packages/5d/ad/04bbb797c84fc1f26cb171f7394716f4865ffb8d8c5e1eef42565c2dfa6b/uvicorn-0.53.0.tar.gz", hash = "sha256:a9356f0cb89b3b8621529c5d5eebd69bfe154f4c3f68b4cf2de47e45fa855c2e", size = 110881, upload-time = "2026-09-14T07:44:23.815Z" }
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/f1/79/4a20b54ab0491485ccd8c077db2d39187c7f12b3e15485d38a7be37c81b4/uvicorn-0.52.4-py3-none-any.whl", hash = "sha256:f86e41a149d7d05a9969337e3946a9c171c06a5d42680896daaba624aeac8da1", size = 79871, upload-time = "2026-08-19T06:27:40.36Z" },
+    { url = "https://files.pythonhosted.org/packages/76/18/0eea75741ee812e9f598b687619ce2454f6c3a1c5cd21ea990ec6bd26f45/uvicorn-0.53.0-py3-none-any.whl", hash = "sha256:e8dca71ec86dce5f04e333f0d56cdedf942446e6643b9cea1af0d6d3a02cb03e", size = 87081, upload-time = "2026-09-14T07:44:22.179Z" },
 ]
 
 [[package]]
```

### Mensaje A

```
chore(dependencias): actualizar dependencias y mitigar vulnerabilidades

- Actualizar versiones de dependencias en uv.lock para mejorar la seguridad y estabilidad.
- Añadir anyio a pyproject.toml para mitigar vulnerabilidades de seguridad en el wheel.
- Documentar la necesidad de declarar un suelo para anyio en la wiki del repositorio.
- Registrar los cambios de seguridad y actualizaciones en el changelog.

[local-delegate warning: el mensaje se redactó por partes: ninguna parte vio el diff entero, así que el sentido de un cambio puede salir invertido; revísalo contra el diff antes de usarlo]

(leído server-side: 28051 chars ≈ 12635 tokens de Claude que no entraron a tu contexto)

(resumido de 3 partes en 4 pasadas por local-delegate)

(alcance: 4 archivos, 28051 chars leídos enteros)
```

### Mensaje B

```
chore(deps): fija anyio>=4.14.2 y actualiza dependencias

- Añade la declaración transitiva `anyio>=4.14.2,<5` en `pyproject.toml` y `uv.lock`, con techo de major y motivo de advisories GHSA; documenta la excepción en `docs/wiki/Repo-hardening.md`.
- Actualiza `uv.lock` por Dependabot (PRs #206–#210): `anyio` 4.14.2, `httpx2` y `httpcore2` 2.13.0, `uvicorn` 0.53.0, `platformdirs` 4.11.10, y en desarrollo `ruff` 0.16.8 y `playwright` 1.63.0.
- Documenta en `CHANGELOG.md` `[Unreleased]` las secciones `### Security` y `### Changed` con el suelo de `anyio` y los avisos GHSA-82r6-8w77-94w6, GHSA-3w57-8xmc-8v26 y GHSA-5p39-cfhj-2xmp.

[local-delegate warning: el mensaje se redactó por partes: ninguna parte vio el diff entero, así que el sentido de un cambio puede salir invertido; revísalo contra el diff antes de usarlo]

(leído server-side: 28051 chars ≈ 12635 tokens de Claude que no entraron a tu contexto)

(resumido de 3 partes en 4 pasadas por local-delegate)

(alcance: 4 archivos, 28051 chars leídos enteros)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 26

Diff: 1 ficheros, +3 −4

```diff
diff --git a/tests/test_dashboard_cost.py b/tests/test_dashboard_cost.py
index ba8270ac..6d5cc657 100644
--- a/tests/test_dashboard_cost.py
+++ b/tests/test_dashboard_cost.py
@@ -14,7 +14,6 @@ import inspect
 import io
 import json
 import os
-import pathlib
 import re
 import shutil
 import socket
@@ -437,9 +436,9 @@ def test_the_dashboard_does_not_read_claude(env, monkeypatch):
 
     monkeypatch.setattr(builtins, "open", _open)
     monkeypatch.setattr(io, "open", _io_open)
-    monkeypatch.setattr(pathlib.Path, "open", _path_open)
-    monkeypatch.setattr(pathlib.Path, "read_text", _read_text)
-    monkeypatch.setattr(pathlib.Path, "read_bytes", _read_bytes)
+    monkeypatch.setattr(Path, "open", _path_open)
+    monkeypatch.setattr(Path, "read_text", _read_text)
+    monkeypatch.setattr(Path, "read_bytes", _read_bytes)
 
     # Control positivo: el espía ve una lectura bajo `~/.claude` cuando la hay (la misma lectura
     # pasa por varias capas: `read_text` → `open` → `io.open`, de ahí el conjunto).
```

### Mensaje A

```
test(dashboard_cost): reemplaza pathlib.Path por Path

- Elimina el import de `pathlib` del archivo de pruebas.
- Usa `Path` directamente para los `monkeypatch` de `open`, `read_text` y `read_bytes`.
- Mantiene el control positivo que detecta lecturas bajo `~/.claude` sin cambiar el comportamiento esperado.

(leído server-side: 1021 chars ≈ 459 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
test(dashboard_cost): corregir referencia a Path en los mocks

- Eliminar la importación innecesaria de pathlib para limpiar el código.
- Usar la clase Path directamente en lugar de pathlib.Path para los mocks.
- Evitar errores de referencia al asegurar la consistencia con las importaciones existentes.

(leído server-side: 1021 chars ≈ 459 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): s
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 27

Diff: 4 ficheros, +302 −3

```diff
diff --git a/src/local_delegate/cli.py b/src/local_delegate/cli.py
index 43dbf9ef..67d7ebac 100644
--- a/src/local_delegate/cli.py
+++ b/src/local_delegate/cli.py
@@ -1,4 +1,4 @@
-"""cli.py — subcomandos opt-in de línea de comandos: check-llamaswap / init-llamaswap.
+"""cli.py — subcomandos de línea de comandos de local-delegate.
 
 Ver docs/recipes/llama-swap-groups.md. El binario ``local-delegate`` SIN argumentos sigue
 arrancando el servidor MCP stdio exactamente igual que siempre (ver server.main()); este
@@ -22,7 +22,14 @@ from pathlib import Path
 from . import doctor
 from . import llamaswap_config as lc
 
-KNOWN_COMMANDS = {"check-llamaswap", "init-llamaswap", "doctor"}
+KNOWN_COMMANDS = {"check-llamaswap", "init-llamaswap", "doctor", "serve"}
+
+
+def cmd_serve(args: argparse.Namespace) -> int:
+    """Arranca el daemon singleton MCP HTTP + dashboard."""
+    from . import daemon
+
+    return daemon.serve(host=args.host, port=args.port, log_level=args.log_level)
 
 
 def _print_breakdown(
@@ -377,6 +384,24 @@ def build_parser() -> argparse.ArgumentParser:
     )
     doc.set_defaults(func=doctor.run_doctor)
 
+    serve = sub.add_parser(
+        "serve",
+        help="Sirve MCP Streamable HTTP (/mcp) y dashboard (/) como daemon singleton.",
+    )
+    serve.add_argument(
+        "--host", default=None, help="host de escucha (default: web host / 127.0.0.1)"
+    )
+    serve.add_argument(
+        "--port", type=int, default=None, help="puerto único MCP+web (default: 9393)"
+    )
+    serve.add_argument(
+        "--log-level",
+        choices=("critical", "error", "warning", "info", "debug"),
+        default="warning",
+        help="nivel de log de uvicorn (default: warning)",
+    )
+    serve.set_defaults(func=cmd_serve)
+
     return parser
 
 
diff --git a/src/local_delegate/daemon.py b/src/local_delegate/daemon.py
new file mode 100644
index 00000000..1157cf26
--- /dev/null
+++ b/src/local_delegate/daemon.py
@@ -0,0 +1,164 @@
+"""Daemon HTTP singleton de local-delegate.
+
+Sirve el transporte MCP Streamable HTTP y el dashboard de métricas en un único
+proceso persistente. Los clientes MCP se conectan a ``/mcp`` y el navegador usa
+``/``. Un ``FileLock`` por usuario evita que dos clientes o tareas programadas
+levanten daemons competidores.
+"""
+
+from __future__ import annotations
+
+import json
+import os
+import socket
+import time
+from pathlib import Path
+
+import httpx
+import uvicorn
+from filelock import FileLock, Timeout
+from starlette.applications import Starlette
+from starlette.requests import Request
+from starlette.responses import JSONResponse
+from starlette.routing import Mount, Route
+
+from . import autostart, config, server
+from .web import metrics
+
+MCP_PATH = "/mcp"
+DAEMON_STATUS_PATH = "/api/daemon"
+
+
+def _lock_path() -> Path:
+    return config.LOG_DIR / "daemon.lock"
+
+
+def _state_path() -> Path:
+    return config.LOG_DIR / "daemon.json"
+
+
+def _daemon_payload(host: str, port: int) -> dict:
+    base = f"http://{host}:{port}"
+    return {
+        "service": "local-delegate",
+        "mode": "daemon",
+        "version": server._get_version(),
+        "pid": os.getpid(),
+        "host": host,
+        "port": port,
+        "mcp_url": f"{base}{MCP_PATH}",
+        "dashboard_url": f"{base}/",
+    }
+
+
+def _write_state(payload: dict) -> None:
+    path = _state_path()
+    path.parent.mkdir(parents=True, exist_ok=True)
+    tmp = path.with_suffix(f".{os.getpid()}.tmp")
+    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
+    os.replace(tmp, path)
+
+
+def _remove_own_state() -> None:
+    path = _state_path()
+    try:
+        data = json.loads(path.read_text(encoding="utf-8"))
+        if data.get("pid") == os.getpid():
+            path.unlink(missing_ok=True)
+    except (OSError, ValueError, TypeError):
+        pass
+
+
+def _port_available(host: str, port: int) -> bool:
+    try:
+        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
+            return sock.connect_ex((host, port)) != 0
+    except OSError:
+        return False
+
+
+def query_daemon(host: str, port: int, timeout: float = 1.0) -> dict | None:
+    """Devuelve el estado del daemon si el puerto pertenece a local-delegate."""
+    try:
+        with httpx.Client(timeout=timeout) as client:
+            response = client.get(f"http://{host}:{port}{DAEMON_STATUS_PATH}")
+            response.raise_for_status()
+            data = response.json()
+        if data.get("service") == "local-delegate" and data.get("mode") == "daemon":
+            return data
+    except (httpx.HTTPError, ValueError, TypeError):
+        pass
+    return None
+
+
+def build_app(host: str | None = None, port: int | None = None) -> Starlette:
+    """Construye el ASGI combinado preservando el lifespan de FastMCP."""
+    host = host or config.WEB_HOST
+    port = port or config.WEB_PORT
+
+    server.mcp.settings.streamable_http_path = MCP_PATH
+    mcp_app = server.mcp.streamable_http_app()
+
+    async def daemon_status(_request: Request) -> JSONResponse:
+        return JSONResponse(_daemon_payload(host, port))
+
+    # Las rutas exactas deben quedar antes del mount raíz del dashboard.
+    mcp_app.routes.insert(0, Route(DAEMON_STATUS_PATH, daemon_status, methods=["GET"]))
+    mcp_app.routes.append(Mount("/", app=metrics.app))
+    return mcp_app
+
+
+def serve(host: str | None = None, port: int | None = None, log_level: str = "warning") -> int:
+    """Sirve MCP+dashboard en primer plano; es idempotente por usuario/puerto."""
+    host = host or config.WEB_HOST
+    port = port or config.WEB_PORT
+    lock = FileLock(str(_lock_path()))
+
+    try:
+        lock.acquire(timeout=0)
+    except Timeout:
+        current = query_daemon(host, port)
+        if current:
+            print(f"local-delegate daemon ya está activo (pid={current['pid']})")
+            print(current["mcp_url"])
+            return 0
+        print(f"local-delegate: lock ocupado pero no responde un daemon en {host}:{port}")
+        return 1
+
+    try:
+        if not _port_available(host, port):
+            current = query_daemon(host, port)
+            if current:
+                print(f"local-delegate daemon ya está activo (pid={current['pid']})")
+                return 0
+            print(f"local-delegate: {host}:{port} está ocupado por otro proceso")
+            return 1
+
+        if config.AUTOSTART:
+            autostart.ensure_backend(wait=0)
+
+        payload = _daemon_payload(host, port)
+        payload["started_at"] = int(time.time())
+        _write_state(payload)
+        print(f"local-delegate daemon -> {payload['mcp_url']}")
+        print(f"dashboard -> {payload['dashboard_url']}")
+
+        app = build_app(host, port)
+        uvicorn_config = uvicorn.Config(
+            app,
+            host=host,
+            port=port,
+            log_level=log_level,
+            access_log=False,
+        )
+        uvicorn_server = uvicorn.Server(uvicorn_config)
+        try:
+            uvicorn_server.run()
+        except KeyboardInterrupt:
+            # Algunos runners (incluido uvicorn sobre asyncio en Windows) vuelven a
+            # propagar Ctrl+C después de cerrar limpiamente el lifespan.
+            return 0
+        return 0 if uvicorn_server.started else 1
+    finally:
+        _remove_own_state()
+        lock.release()
diff --git a/src/local_delegate/server.py b/src/local_delegate/server.py
index 9013fb22..082640b5 100644
--- a/src/local_delegate/server.py
+++ b/src/local_delegate/server.py
@@ -1232,7 +1232,12 @@ def local_status() -> str:
     return "\n".join(lines)
 
 
-_CLI_COMMANDS = {"check-llamaswap", "init-llamaswap", "doctor"}  # subcomandos opt-in, ver cli.py
+_CLI_COMMANDS = {
+    "check-llamaswap",
+    "init-llamaswap",
+    "doctor",
+    "serve",
+}  # subcomandos explícitos, ver cli.py
 
 
 def main() -> None:
diff --git a/tests/test_daemon.py b/tests/test_daemon.py
new file mode 100644
index 00000000..810954c1
--- /dev/null
+++ b/tests/test_daemon.py
@@ -0,0 +1,105 @@
+"""Tests del daemon singleton MCP HTTP + dashboard."""
+
+from __future__ import annotations
+
+import json
+
+from fastapi.testclient import TestClient
+from filelock import FileLock
+
+from local_delegate import cli, config, daemon
+
+
+def test_combined_app_serves_daemon_status_dashboard_and_mcp_route():
+    app = daemon.build_app("127.0.0.1", 19393)
+
+    with TestClient(app) as client:
+        status = client.get(daemon.DAEMON_STATUS_PATH)
+        assert status.status_code == 200
+        assert status.json()["service"] == "local-delegate"
+        assert status.json()["mcp_url"] == "http://127.0.0.1:19393/mcp"
+
+        dashboard = client.get("/")
+        assert dashboard.status_code == 200
+        assert "<!doctype html>" in dashboard.text.lower()
+
+        # Sin un payload MCP válido debe fallar como protocolo, no como ruta ausente.
+        mcp = client.post("/mcp")
+        assert mcp.status_code != 404
+
+
+def test_serve_writes_state_holds_singleton_and_cleans_up(tmp_path, monkeypatch):
+    observed = {}
+
+    class FakeUvicornServer:
+        def __init__(self, uvicorn_config):
+            self.config = uvicorn_config
+            self.started = False
+
+        def run(self):
+            observed["state"] = json.loads((tmp_path / "daemon.json").read_text(encoding="utf-8"))
+            observed["lock_exists"] = (tmp_path / "daemon.lock").exists()
+            self.started = True
+
+    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
+    monkeypatch.setattr(config, "AUTOSTART", False)
+    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
+    monkeypatch.setattr(daemon.uvicorn, "Server", FakeUvicornServer)
+
+    assert daemon.serve("127.0.0.1", 19393) == 0
+    assert observed["state"]["pid"] > 0
+    assert observed["state"]["mcp_url"] == "http://127.0.0.1:19393/mcp"
+    assert observed["lock_exists"] is True
+    assert not (tmp_path / "daemon.json").exists()
+
+
+def test_serve_is_idempotent_when_daemon_lock_is_held(tmp_path, monkeypatch, capsys):
+    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
+    current = {
+        "service": "local-delegate",
+        "mode": "daemon",
+        "pid": 4321,
+        "mcp_url": "http://127.0.0.1:19393/mcp",
+    }
+    monkeypatch.setattr(daemon, "query_daemon", lambda _host, _port: current)
+
+    lock = FileLock(str(tmp_path / "daemon.lock"))
+    with lock.acquire(timeout=0):
+        assert daemon.serve("127.0.0.1", 19393) == 0
+
+    output = capsys.readouterr().out
+    assert "ya está activo" in output
+    assert "pid=4321" in output
+
+
+def test_serve_treats_ctrl_c_as_clean_shutdown(tmp_path, monkeypatch):
+    class InterruptingServer:
+        started = True
+
+        def __init__(self, _uvicorn_config):
+            pass
+
+        def run(self):
+            raise KeyboardInterrupt
+
+    monkeypatch.setattr(config, "LOG_DIR", tmp_path)
+    monkeypatch.setattr(config, "AUTOSTART", False)
+    monkeypatch.setattr(daemon, "_port_available", lambda _host, _port: True)
+    monkeypatch.setattr(daemon.uvicorn, "Server", InterruptingServer)
+
+    assert daemon.serve("127.0.0.1", 19393) == 0
+    assert not (tmp_path / "daemon.json").exists()
+
+
+def test_cli_serve_dispatches_daemon(monkeypatch):
+    calls = []
+    monkeypatch.setattr(
+        daemon,
+        "serve",
+        lambda **kwargs: calls.append(kwargs) or 7,
+    )
+
+    result = cli.run(["serve", "--host", "127.0.0.1", "--port", "19393", "--log-level", "info"])
+
+    assert result == 7
+    assert calls == [{"host": "127.0.0.1", "port": 19393, "log_level": "info"}]
```

### Mensaje A

```
feat(daemon): añade subcomando serve singleton

- Añade daemon.py con app ASGI combinada: MCP Streamable HTTP en /mcp y dashboard en /, más ruta /api/daemon.
- Registra el subcomando "serve" en cli.py y server.py, con --host, --port y --log-level.
- Usa FileLock y daemon.json para garantizar singleton por usuario y limpieza del estado al salir.
- Reutiliza un daemon activo si el lock o el puerto ya responden local-delegate.
- Incluye tests para la app combinada, ciclo de vida, idempotencia, Ctrl+C y dispatch CLI.

(leído server-side: 11732 chars ≈ 5284 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
feat(cli): añadir comando serve para el daemon HTTP

- Implementa el subcomando `serve` para arrancar el daemon singleton.
- Añade el módulo `daemon.py` para gestionar el transporte MCP HTTP y el dashboard.
- Incorpora un sistema de bloqueo mediante `FileLock` para evitar procesos duplicados.
- Agrega pruebas unitarias para validar el comportamiento del daemon y su idempotencia.

(leído server-side: 11732 chars ≈ 5284 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 28

Diff: 5 ficheros, +16 −12

````diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index f6bde532..e8d4479d 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,10 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+### Changed
+- La documentación del backend remoto fija ya **0.11.0** en vez de 0.10.0: el rollout controlado
+  de la Mac pasa a la versión vigente.
+
 ## [0.11.0] - 2026-07-27
 
 ### Added
diff --git a/README.md b/README.md
index ec684eee..547fc8b1 100644
--- a/README.md
+++ b/README.md
@@ -69,7 +69,7 @@ pueden compartir esa URL sin levantar procesos MCP duplicados. Guía completa:
 
 Para usar la GPU de otra máquina manteniendo los paths locales del cliente, usa un MCP local que
 apunte al backend remoto. La versión estable recomendada para el rollout es
-`uvx --from local-delegate-mcp==0.10.0 local-delegate-mcp`: [guía Mac → PC](./docs/wiki/Remote-backend.md)
+`uvx --from local-delegate-mcp==0.11.0 local-delegate-mcp`: [guía Mac → PC](./docs/wiki/Remote-backend.md)
 y [recipe técnica completa](./docs/recipes/remote-backend.md).
 
 En Windows, si lo registras como tarea al iniciar sesión, ejecuta el `pythonw.exe` del entorno
diff --git a/docs/recipes/remote-backend.md b/docs/recipes/remote-backend.md
index 6dfa779e..f3ef2798 100644
--- a/docs/recipes/remote-backend.md
+++ b/docs/recipes/remote-backend.md
@@ -97,16 +97,16 @@ uvx --from git+https://github.com/ZahiriNatZuke/local-delegate.git@<COMMIT_SHA>
 
 Esto no publica una release y evita que un cambio posterior en la rama altere la prueba. Despues
 de aprobar el canary se crea la version nueva, se publica en PyPI y se vuelve al comando estable.
-Para el rollout aprobado de 0.10.0 ya no uses el SHA de canary:
+Para el rollout aprobado de 0.11.0 ya no uses el SHA de canary:
 
 ```text
-uvx --from local-delegate-mcp==0.10.0 local-delegate-mcp
+uvx --from local-delegate-mcp==0.11.0 local-delegate-mcp
 ```
 
 En la configuracion MCP estable, reemplaza los argumentos del bloque de canary por:
 
 ```json
-"args": ["--from", "local-delegate-mcp==0.10.0", "local-delegate-mcp"]
+"args": ["--from", "local-delegate-mcp==0.11.0", "local-delegate-mcp"]
 ```
 
 En la entrada `local-delegate` del cliente MCP conserva `command: uvx` y añade este entorno:
@@ -118,7 +118,7 @@ En la entrada `local-delegate` del cliente MCP conserva `command: uvx` y añade
       "command": "uvx",
       "args": [
         "--from",
-        "local-delegate-mcp==0.10.0",
+        "local-delegate-mcp==0.11.0",
         "local-delegate-mcp"
       ],
       "env": {
@@ -206,7 +206,7 @@ text = re.sub(pattern, "", text).rstrip()
 base_url = json.dumps(os.environ["LOCAL_DELEGATE_BASE_URL"])
 block = f'''[mcp_servers.local-delegate]
 command = "uvx"
-args = ["--from", "local-delegate-mcp==0.10.0", "local-delegate-mcp"]
+args = ["--from", "local-delegate-mcp==0.11.0", "local-delegate-mcp"]
 env_vars = ["LOCAL_DELEGATE_API_KEY"]
 
 [mcp_servers.local-delegate.env]
diff --git a/docs/wiki/Home.md b/docs/wiki/Home.md
index 3558887f..f1842c93 100644
--- a/docs/wiki/Home.md
+++ b/docs/wiki/Home.md
@@ -21,4 +21,4 @@ Documentación extendida del MCP `local-delegate`. Para empezar rápido, ve al
 - **[llama-swap (RTX 5060 Ti Blackwell)](../recipes/llama-swap-blackwell.md)**
 - **[Ollama](../recipes/ollama.md)**
 - **[Integración con Claude Code](../recipes/claude-code-integration.md)** (subagentes + skill)
-- **[Recipe técnica del backend remoto](https://github.com/ZahiriNatZuke/local-delegate/blob/v0.10.0/docs/recipes/remote-backend.md)** (canary, rollback y alternativa MCP remoto completo)
+- **[Recipe técnica del backend remoto](https://github.com/ZahiriNatZuke/local-delegate/blob/v0.11.0/docs/recipes/remote-backend.md)** (canary, rollback y alternativa MCP remoto completo)
diff --git a/docs/wiki/Remote-backend.md b/docs/wiki/Remote-backend.md
index eefdd1f9..f7a1cc39 100644
--- a/docs/wiki/Remote-backend.md
+++ b/docs/wiki/Remote-backend.md
@@ -5,7 +5,7 @@ PC. Así `local_summarize(path="/Users/...")` abre el archivo en la Mac y conser
 contexto; un MCP ejecutado entero en Windows no puede abrir ese path.
 
 ```text
-Codex/Claude (Mac) -> local-delegate 0.10.0 (Mac) -> HTTPS privado -> llama-swap (PC) -> GPU
+Codex/Claude (Mac) -> local-delegate 0.11.0 (Mac) -> HTTPS privado -> llama-swap (PC) -> GPU
 ```
 
 ## Requisitos ya listos en la PC
@@ -67,7 +67,7 @@ source "$HOME/.zshrc"
 
 ## Claude Code en la Mac
 
-La entrada se fija a 0.10.0 durante el rollout. La key no se pega en el JSON: Claude expande la
+La entrada se fija a 0.11.0 durante el rollout. La key no se pega en el JSON: Claude expande la
 variable que cargaste desde Keychain al iniciar la sesión.
 
 ```bash
@@ -78,7 +78,7 @@ claude mcp add-json --scope user local-delegate "$(cat <<JSON
   \"command\": \"uvx\",
   \"args\": [
     \"--from\",
-    \"local-delegate-mcp==0.10.0\",
+    \"local-delegate-mcp==0.11.0\",
     \"local-delegate-mcp\"
   ],
   \"env\": {
@@ -113,7 +113,7 @@ text = re.sub(pattern, "", text).rstrip()
 base_url = json.dumps(os.environ["LOCAL_DELEGATE_BASE_URL"])
 block = f'''[mcp_servers.local-delegate]
 command = "uvx"
-args = ["--from", "local-delegate-mcp==0.10.0", "local-delegate-mcp"]
+args = ["--from", "local-delegate-mcp==0.11.0", "local-delegate-mcp"]
 env_vars = ["LOCAL_DELEGATE_API_KEY"]
 
 [mcp_servers.local-delegate.env]
@@ -168,6 +168,6 @@ Después de reiniciar el cliente:
 4. abre el dashboard con `open "https://${PC_MAGICDNS}:9393"`.
 
 El canary completo y el rollback están en la
-[recipe técnica de v0.10.0](https://github.com/ZahiriNatZuke/local-delegate/blob/v0.10.0/docs/recipes/remote-backend.md).
+[recipe técnica de v0.11.0](https://github.com/ZahiriNatZuke/local-delegate/blob/v0.11.0/docs/recipes/remote-backend.md).
 El canary autenticado pasó 20/20,
 concurrencia 2, dos arranques, `path` exclusivo de macOS y 401 sin key.
````

### Mensaje A

```
docs(docs): actualizar versión del backend remoto a 0.11.0

- Actualiza la versión de `local-delegate-mcp` de 0.10.0 a 0.11.0 en la documentación para el rollout controlado.
- Modifica los comandos de `uvx` en README y guías técnicas para usar la versión vigente.
- Actualiza los enlaces de la wiki y las recetas técnicas para apuntar a la versión 0.11.0.
- Registra el cambio en el changelog bajo la sección de cambios realizados.

(leído server-side: 5853 chars ≈ 2636 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
docs(backend-remoto): fija rollout a 0.11.0

- Actualiza README y documentación de backend remoto para recomendar `local-delegate-mcp==0.11.0` en el rollout estabilizado.
- Corrige ejemplos de uvx, configuración MCP y bloques TOML para usar la versión vigente.
- Ajusta enlaces del wiki al tag `v0.11.0` y añade nota en CHANGELOG Unreleased.

(leído server-side: 5853 chars ≈ 2636 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 29

Diff: 1 ficheros, +5 −3

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index 5331580d..c8c1c7c6 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -55,9 +55,11 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
   `persistedOutputPath`—. Medido con control positivo y negativo: cinco comandos fallidos de
   18 900 bytes y ni un archivo persistido, frente al de código 0 que sí lo dejó entero.
 
-  Eran 590 líneas de módulos y 475 de tests que además viajaban dentro del wheel. Quedan
-  declarados en la lista de **scripts retirados** de `install`, para que las copias ya instaladas
-  en `~/.claude/hooks/` se limpien en vez de volverse inmortales.
+  Eran 590 líneas de módulos y 475 de tests. Nunca llegaron a PyPI —se crearon después de la
+  0.26.0, así que esta habría sido la primera release en empaquetarlos— pero sí estaban copiados
+  en `~/.claude/hooks/`, puestos ahí por una instalación desde el repo. Quedan declarados en la
+  lista de **scripts retirados** de `install`, para que esas copias se limpien en vez de volverse
+  inmortales.
 
 - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
   ejecutarlo, y la medición de 21 días de uso real le dio **366 disparos y 1 acierto** (0,3 %), con
```

### Mensaje A

```
docs(changelog): aclarar detalles sobre la eliminación de módulos y tests

- Actualizar la descripción de los módulos y tests eliminados para mayor precisión.
- Aclarar que dichos archivos nunca se distribuyeron vía PyPI.
- Explicar que la limpieza afecta a las copias instaladas desde el repositorio.
- Mejorar la claridad sobre el propósito de incluirlos en la lista de scripts retirados.

(leído server-side: 1248 chars ≈ 562 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
docs(changelog): ajusta nota de scripts retirados

- Corrige que los módulos retirados nunca llegaron a PyPI antes de la release actual.
- Aclara que sí estaban copiados en ~/.claude/hooks/ por instalaciones desde el repo.
- Reafirma el registro en "scripts retirados" para limpiar copias ya instaladas.

(leído server-side: 1248 chars ≈ 562 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 30

Diff: 2 ficheros, +2 −2

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 99aaf487..ef3647da 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -17,7 +17,7 @@ jobs:
       - uses: actions/checkout@v7
 
       - name: Install uv
-        uses: astral-sh/setup-uv@v6
+        uses: astral-sh/setup-uv@v7
         with:
           python-version: "3.11"
 
diff --git a/.github/workflows/publish.yml b/.github/workflows/publish.yml
index 4395ffbf..bc48e329 100644
--- a/.github/workflows/publish.yml
+++ b/.github/workflows/publish.yml
@@ -23,7 +23,7 @@ jobs:
       - uses: actions/checkout@v7
 
       - name: Install uv
-        uses: astral-sh/setup-uv@v6
+        uses: astral-sh/setup-uv@v7
         with:
           python-version: "3.11"
 
```

### Mensaje A

```
ci(workflow): actualizar setup-uv a la versión v7

- Actualizar la acción astral-sh/setup-uv de v6 a v7 en los flujos de CI y publicación.
- Asegurar la compatibilidad con las últimas versiones de la herramienta uv.

(leído server-side: 762 chars ≈ 343 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
ci(workflows): actualizar setup-uv a v7

- Actualiza astral-sh/setup-uv de v6 a v7 en .github/workflows/ci.yml.
- Actualiza la misma acción en .github/workflows/publish.yml.
- Mantiene Python 3.11 y el flujo de CI/publish sin cambios funcionales.

(leído server-side: 762 chars ≈ 343 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 31

Diff: 7 ficheros, +24 −18

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index b6c01356..8a330ee1 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -30,7 +30,7 @@ jobs:
   # Cada paso del navegador lleva su propio límite, y el job suma esos límites más un margen
   # para el resto; `tests/test_ci_gate.py` lo ata.
   lint:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     timeout-minutes: 12
     steps:
       - uses: actions/checkout@v7
@@ -138,7 +138,12 @@ jobs:
       fail-fast: false
       matrix:
         os: [ubuntu-latest, windows-latest, macos-latest]
-    runs-on: ${{ matrix.os }}
+    # `matrix.os` keeps the `ubuntu-latest` label because it names the check (`test (ubuntu-latest)`),
+    # which the `protect-main` ruleset requires and `scripts/ci_gate.py` expects by name; the Linux
+    # runner itself is pinned to ubuntu-26.04 so the image never changes under us when GitHub moves
+    # the `latest` label (actions/runner-images#14748). Not `matrix.include`: `tests/test_ci_gate.py`
+    # refuses it. macOS and Windows keep their `-latest` labels.
+    runs-on: ${{ matrix.os == 'ubuntu-latest' && 'ubuntu-26.04' || matrix.os }}
     timeout-minutes: 15
     steps:
       - uses: actions/checkout@v7
@@ -203,7 +208,7 @@ jobs:
   # panel con Playwright, que REQ-043 nombra expresamente y que con `CI=true` no puede saltarse.
   # En Windows `LANG` no decide el idioma (REQ-018 mira la interfaz), así que solo Linux discrimina.
   test-lang-es:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     timeout-minutes: 15
     env:
       LANG: es_ES.UTF-8
@@ -253,7 +258,7 @@ jobs:
       fail-fast: false
       matrix:
         python: ["3.11", "3.12", "3.13", "3.14", "3.15"]
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     timeout-minutes: 10
     steps:
       - uses: actions/checkout@v7
@@ -285,7 +290,7 @@ jobs:
   # caché limpia, y con una versión vieja cacheada este job pasaría siempre — sería un check
   # incapaz de fallar.
   install-smoke:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     # El más holgado de los cuatro, y por una razón concreta: es el único que depende de PyPI
     # en vivo, donde un índice lento es una espera legítima y no un cuelgue.
     timeout-minutes: 10
@@ -357,7 +362,8 @@ jobs:
       fail-fast: false
       matrix:
         os: [ubuntu-latest, windows-latest, macos-latest]
-    runs-on: ${{ matrix.os }}
+    # Same as `test`: the label names the check, the Linux runner is pinned to ubuntu-26.04.
+    runs-on: ${{ matrix.os == 'ubuntu-latest' && 'ubuntu-26.04' || matrix.os }}
     timeout-minutes: 15
     defaults:
       run:
@@ -551,7 +557,7 @@ jobs:
         run: uv run python scripts/check_plugin_install.py "$CLAUDE_BIN"
 
   secrets:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     timeout-minutes: 5
     steps:
       - uses: actions/checkout@v7
@@ -584,7 +590,7 @@ jobs:
   # `actions: read` es todo lo que pide, y solo lee: nunca cancela ni relanza nada. Concederle
   # `actions: write` habría sido la otra vía, y se descartó por eso mismo.
   ci-gate:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     # Cubre cola + ejecución del job más lento, no solo su ejecución: el script espera hasta 25 min.
     timeout-minutes: 30
     permissions:
diff --git a/.github/workflows/codeql.yml b/.github/workflows/codeql.yml
index 7cbde446..aa281d0a 100644
--- a/.github/workflows/codeql.yml
+++ b/.github/workflows/codeql.yml
@@ -21,7 +21,7 @@ permissions:
 jobs:
   analyze:
     name: Analyze (python)
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     timeout-minutes: 20
     permissions:
       contents: read
diff --git a/.github/workflows/pages.yml b/.github/workflows/pages.yml
index cd7ccc50..6d6f1365 100644
--- a/.github/workflows/pages.yml
+++ b/.github/workflows/pages.yml
@@ -24,7 +24,7 @@ concurrency:
 
 jobs:
   build:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     steps:
       - uses: actions/checkout@v7
 
@@ -57,7 +57,7 @@ jobs:
 
   deploy:
     needs: build
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     # Solo este job recibe los permisos de escritura de Pages; el build corre sin ellos.
     permissions:
       pages: write
diff --git a/.github/workflows/price-watcher.yml b/.github/workflows/price-watcher.yml
index d5de9805..6e8b9a50 100644
--- a/.github/workflows/price-watcher.yml
+++ b/.github/workflows/price-watcher.yml
@@ -39,7 +39,7 @@ concurrency:
 
 jobs:
   prices:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     # Cubre la espera a los checks del PR, que el script corta a los 45 min.
     timeout-minutes: 60
     steps:
@@ -55,7 +55,7 @@ jobs:
           WATCHER_DRY_RUN: ${{ inputs.dry_run }}
 
   limits:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     timeout-minutes: 60
     steps:
       - uses: actions/checkout@v7
diff --git a/.github/workflows/publish.yml b/.github/workflows/publish.yml
index 446c0154..8ab3c1c7 100644
--- a/.github/workflows/publish.yml
+++ b/.github/workflows/publish.yml
@@ -25,7 +25,7 @@ jobs:
   # tienen que decir la misma versión. Olvidar el bump de server.json es el error clásico, y
   # cuesta mucho más deshacerlo después de publicar en PyPI (donde no se puede sobreescribir).
   check-version:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     permissions:
       contents: read
     outputs:
@@ -52,7 +52,7 @@ jobs:
 
   pypi:
     needs: check-version
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     environment: pypi
     permissions:
       contents: read
@@ -97,7 +97,7 @@ jobs:
 
   mcp-registry:
     needs: [check-version, pypi]
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     permissions:
       contents: read
       id-token: write # necesario para `mcp-publisher login github-oidc`
diff --git a/.github/workflows/vendor-audit.yml b/.github/workflows/vendor-audit.yml
index d87efc55..6d589cd7 100644
--- a/.github/workflows/vendor-audit.yml
+++ b/.github/workflows/vendor-audit.yml
@@ -23,7 +23,7 @@ permissions:
 
 jobs:
   audit:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     timeout-minutes: 10
     steps:
       - uses: actions/checkout@v7
diff --git a/.github/workflows/wiki.yml b/.github/workflows/wiki.yml
index e5ff3b3d..a1576c14 100644
--- a/.github/workflows/wiki.yml
+++ b/.github/workflows/wiki.yml
@@ -32,7 +32,7 @@ concurrency:
 
 jobs:
   sync:
-    runs-on: ubuntu-latest
+    runs-on: ubuntu-26.04
     steps:
       - uses: actions/checkout@v7
 
```

### Mensaje A

```
ci(workflows): fijar versión de runner a ubuntu-26.04

- Cambia `ubuntu-latest` por `ubuntu-26.04` en todos los flujos de trabajo.
- Evita cambios inesperados en el entorno de ejecución al actualizar la etiqueta `latest`.
- Mantiene la compatibilidad con las reglas de protección y scripts de CI mediante lógica condicional en matrices.

(leído server-side: 6519 chars ≈ 2936 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
ci(workflows): fija Linux a ubuntu-26.04

- Cambia runs-on de ubuntu-latest a ubuntu-26.04 en los jobs Linux de CI, CodeQL, Pages, price-watcher, publish, vendor-audit y wiki para fijar la imagen del runner.
- En matrices mantiene las etiquetas ubuntu-latest/windows-latest/macos-latest para preservar los nombres de los checks requeridos y contratados por scripts.
- El runner Linux de las matrices se fija con la expresión condicional; no se usa matrix.include, que tests/test_ci_gate.py rechaza.
- Windows y macOS conservan sus etiquetas -latest.

(leído server-side: 6519 chars ≈ 2936 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B

## Par 32

Diff: 10 ficheros, +902 −25

```diff
diff --git a/CHANGELOG.md b/CHANGELOG.md
index b3bca8c1..266c501f 100644
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -6,6 +6,23 @@ y el proyecto usa [Versionado Semántico](https://semver.org/lang/es/).
 
 ## [Unreleased]
 
+### Añadido
+
+- **Una operación larga cede el turno a otra que choca con ella** (cambio SDD
+  `concurrencia-pc-mac`, lote 2). Si la primera de la cola lleva `LOCAL_DELEGATE_TURN_YIELD_S`
+  (120 s) esperando un modelo que choca con el de una operación que ya tiene el turno desde hace al
+  menos ese tiempo, esa operación lo suelta entre dos trozos y vuelve a pedirlo al final de la cola.
+  Así una delegación troceada de muchos minutos ya no deja esperando a otra hasta que acaba: la
+  espera queda acotada por ese tiempo más el trozo en curso. El evento de la operación que cedió
+  lleva `turn_yields` (cuántas veces cedió) y la espera de después suma en `turn_wait_ms`.
+  Si una operación cedió con la afinidad puesta, al volver se decide de nuevo (vuelve al alternativo
+  si sigue cargado). Coste: cuando dos operaciones largas chocan, como mucho una pareja de cargas de
+  modelo cada `LOCAL_DELEGATE_TURN_YIELD_S`; `LOCAL_DELEGATE_TURN_YIELD_S=0` lo apaga
+  (comportamiento anterior). Por dentro, el turno del
+  daemon gana una API sin bloqueo (`enqueue`, `poll`, `expire`, `remote_flight`, `wait_change`)
+  que usará el turno compartido con la Mac, y al soltar o abandonar el turno se reevalúa la cola en
+  el acto (la misma concesión que antes, sin esperar al siguiente tic).
+
 ## [0.45.1] - 2026-10-29
 
 Versión de correcciones: el reintento partido de un trozo cortado ya no vuelve a cortarse en
diff --git a/README.md b/README.md
index 9682838a..8fa65c2a 100644
--- a/README.md
+++ b/README.md
@@ -252,6 +252,7 @@ cámbialos por los de tu backend.
 | `LOCAL_DELEGATE_COMMIT_LANGUAGE` | *(vacío = el idioma vigente)* | Idioma del mensaje de `local_commit_msg`: `es`, `en`, `fr`, `pt`, `de`, `it` o un nombre libre. Vacío: el idioma vigente del producto; `diff`: el idioma predominante de los textos del diff |
 | `LOCAL_DELEGATE_OUTPUT_LANGUAGE` | *(vacío = el idioma vigente)* | Idioma en que las tools de texto libre (`local_summarize`, `local_lint_summary`, `local_explain_code`, `local_describe_image`) piden responder al modelo: `fr`, `pt`, `português`… No cambia la interfaz ni `local_commit_msg` |
 | `LOCAL_DELEGATE_TURN_MAX_S` | `600` | Turno del daemon entre modelos que chocan en llama-swap: si la primera de la cola lleva estos segundos esperando **y** el daemon lleva otros tantos sin que empiece ni termine ninguna llamada al backend, se le concede el turno igual (`turn: "forced"` en el log) |
+| `LOCAL_DELEGATE_TURN_YIELD_S` | `120` | Cesión del turno entre trozos: si la primera de la cola lleva estos segundos esperando un modelo que choca con el de una operación que tiene el turno desde hace otro tanto, esa operación lo suelta antes de su siguiente trozo y vuelve al final de la cola (`turn_yields` en el log). Coste: como mucho una pareja de cargas de modelo cada este tiempo cuando dos operaciones largas chocan. `0` lo desactiva |
 | `LOCAL_DELEGATE_CALL_MAX_S` | `1800` | Plazo propio del daemon para una llamada, cola incluida: al pasarlo se cancela y queda en el log como fallo (`cancel_reason: "deadline"`). `0` lo desactiva |
 | `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` | `20` | Cada cuántos segundos una llamada viva manda `notifications/progress` con su fase (puesto en la cola, plaza, trozo k/N), para que el cliente no la corte por inactividad (Claude Code: 300 s). `0` lo desactiva |
 | `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` | `900` | Máximo de segundos que quien espera turno o plaza aguanta **sin que la cola avance** (una cola lenta que avanza no corta a nadie): al pasarlo la llamada falla en el acto con «cola saturada» (`error: "queue_saturated"`). `0` lo desactiva |
diff --git a/docs/wiki/Architecture.md b/docs/wiki/Architecture.md
index 32fc4250..5c6c18c5 100644
--- a/docs/wiki/Architecture.md
+++ b/docs/wiki/Architecture.md
@@ -148,7 +148,14 @@ operación ──▶ turno (¿choca con lo que está en uso?) ──▶ plaza (M
   primera de la cola se concede si alguno de sus modelos es compatible con lo que está en uso; una
   que llega después solo se adelanta si no choca ni con lo que está en uso ni con lo que piden las de
   delante (E-1), así que nadie espera para siempre. Si la cola no avanza en
-  `LOCAL_DELEGATE_TURN_MAX_S` sin llamadas en vuelo, la cabeza se concede forzada. Un salto de
+  `LOCAL_DELEGATE_TURN_MAX_S` sin llamadas en vuelo, la cabeza se concede forzada. Una operación
+  que tiene el turno desde hace `LOCAL_DELEGATE_TURN_YIELD_S` (120 s) y bloquea a una cabeza que
+  lleva ese mismo tiempo esperando **cede** entre dos trozos: lo suelta antes de su siguiente envío,
+  olvida la afinidad y vuelve a pedirlo al final de la cola (`turn.must_yield`, en `ensure`). Con
+  eso la espera de la cabeza queda acotada por ese tiempo más el trozo en curso; las que llegan
+  después con el modelo en uso no la adelantan (E-1). Soltar o abandonar el turno reevalúa la cola
+  en el acto, y el turno tiene una API sin bloqueo (`enqueue`, `poll`, `expire`, `remote_flight`,
+  `wait_change`) para las operaciones que no tienen hilo en el daemon. Un salto de
   respaldo suelta la plaza y vuelve a pedir turno. El estado se ve en `local_status`, en
   `/api/inflight` (`local_wait`, `turn_in_use`, `turn_position`) y en el panel.
 - **Afinidad.** Con la plaza en la mano, en la primera llamada de la operación y solo si la tool
diff --git a/docs/wiki/Configuration.md b/docs/wiki/Configuration.md
index a1c13a98..7e6e4508 100644
--- a/docs/wiki/Configuration.md
+++ b/docs/wiki/Configuration.md
@@ -193,6 +193,7 @@ está en [Architecture](Architecture.md#turno-afinidad-y-lentitud); aquí, lo qu
 | Variable | Default | Qué hace |
 |---|---|---|
 | `LOCAL_DELEGATE_TURN_MAX_S` | `600` | red de seguridad del turno: la primera de la cola se concede **forzada** si lleva estos segundos esperando **y** el daemon lleva otros tantos sin que empiece ni termine ninguna llamada al backend (el reloj se pone a cero con cada llamada que empieza o termina, y no corre mientras hay alguna en vuelo). Su evento lleva `turn: "forced"` |
+| `LOCAL_DELEGATE_TURN_YIELD_S` | `120` | cesión entre trozos: si la primera de la cola lleva estos segundos esperando un modelo que choca con el de una operación que ya tiene el turno desde hace al menos lo mismo, esa operación lo suelta antes de su siguiente trozo y vuelve a pedirlo al final de la cola. Acota la espera de la primera de la cola a este tiempo más el trozo en curso, aunque la otra sea una delegación troceada de muchos minutos. Si cedió con la afinidad puesta, al volver se decide de nuevo. Coste: cuando dos operaciones largas chocan, como mucho una pareja de cargas de modelo cada este tiempo. Su evento lleva `turn_yields`. `0` lo desactiva (la espera depende entonces de la operación más larga) |
 | `LOCAL_DELEGATE_CALL_MAX_S` | `1800` | plazo propio del daemon para **una** llamada a una tool, espera en cola incluida. Al pasarlo la llamada se cancela, quien la pidió recibe un error que dice por qué, y queda en el log con `ok: false`, `error: "cancelled"` y `cancel_reason: "deadline"`. Existe porque un cliente que se rinde (el plazo de Claude Code) no siempre se lo dice al daemon, que seguía trabajando sin dejar rastro. `0` lo desactiva |
 | `LOCAL_DELEGATE_PROGRESS_INTERVAL_S` | `20` | cada cuántos segundos una llamada viva manda `notifications/progress` al cliente, con su fase: «esperando turno, puesto N», «esperando una plaza libre», «procesando el trozo k/N». Claude Code corta una tool que pasa 300 s sin respuesta ni progreso; con esto, una delegación en cola o en una inferencia larga ya no se corta mientras el daemon trabaja. Solo se manda si la petición trae `progressToken`. `0` lo desactiva |
 | `LOCAL_DELEGATE_QUEUE_MAX_WAIT_S` | `900` | cuánto aguanta quien espera turno o plaza **sin que la cola avance**: ninguna llamada al backend termina y ni el turno ni una plaza cambian de manos. No es la duración de la espera, así que una cola lenta que avanza no corta a nadie. Al pasarlo la llamada falla en el acto con «cola saturada…» (cuántas hay por delante y qué hacer) y `error: "queue_saturated"` en el log, en vez de gastar el plazo del cliente en la cola. Está por encima de `LOCAL_DELEGATE_TURN_MAX_S`, para que la red de seguridad del turno actúe antes, y por debajo de `LOCAL_DELEGATE_CALL_MAX_S`. Una llamada sola, sin cola, no espera nunca. `0` lo desactiva |
diff --git a/docs/wiki/Savings-and-metrics.md b/docs/wiki/Savings-and-metrics.md
index 2e54e066..16c0990c 100644
--- a/docs/wiki/Savings-and-metrics.md
+++ b/docs/wiki/Savings-and-metrics.md
@@ -127,7 +127,9 @@ con saltos pudo contaminarla un swap.
     llamada lenta lleva además `free_ram_mb` (la RAM libre en ese momento, best-effort), porque la
     causa más común es que Windows haya echado parte del modelo de la VRAM.
 - **Turno del daemon:** `turn_wait_ms` (solo si > 0) es lo que la operación esperó turno; `turn:
-  "forced"` marca una concesión forzada por `LOCAL_DELEGATE_TURN_MAX_S`.
+  "forced"` marca una concesión forzada por `LOCAL_DELEGATE_TURN_MAX_S`; `turn_yields` (solo
+  si > 0) cuenta las veces que la operación cedió el turno entre dos trozos por
+  `LOCAL_DELEGATE_TURN_YIELD_S`, y la espera de después suma en `turn_wait_ms`.
 - **Afinidad** (ver [Tools](Tools.md#afinidad-usar-el-modelo-que-ya-está-cargado)): `routing:
   "affinity"` cuando respondió un alternativo ya cargado en lugar del modelo del rol, con
   `model_requested` (el del rol), `affinity_foreign_flight` (peticiones de otros clientes en vuelo
diff --git a/scripts/data/spanish_lexicon.json b/scripts/data/spanish_lexicon.json
index 690f435d..b2f28f02 100644
--- a/scripts/data/spanish_lexicon.json
+++ b/scripts/data/spanish_lexicon.json
@@ -2815,6 +2815,7 @@
   "concurrent",
   "cond",
   "condition",
+  "conditions",
   "confidential",
   "config",
   "configs",
@@ -3027,6 +3028,7 @@
   "delimiters",
   "deliver",
   "delivering",
+  "delivers",
   "delivery",
   "delta",
   "demo",
@@ -3258,6 +3260,7 @@
   "enetunreach",
   "english",
   "enough",
+  "enqueue",
   "ensure",
   "ent",
   "enter",
@@ -3496,6 +3499,7 @@
   "floor",
   "flow",
   "flush",
+  "flying",
   "fm",
   "fmt",
   "fn",
@@ -4448,6 +4452,7 @@
   "operator",
   "operators",
   "opposite",
+  "ops",
   "opt",
   "option",
   "optional",
@@ -4494,6 +4499,7 @@
   "override",
   "overrides",
   "overserialized",
+  "overtook",
   "overwritable",
   "overwrite",
   "overwrites",
@@ -4914,6 +4920,7 @@
   "redirected",
   "redo",
   "reduce",
+  "reduced",
   "reduces",
   "reducing",
   "reenter",
@@ -5339,6 +5346,7 @@
   "simplicity",
   "simulate",
   "simulated",
+  "simulation",
   "simultaneous",
   "since",
   "single",
@@ -5446,6 +5454,7 @@
   "starts",
   "starttag",
   "startup",
+  "starvation",
   "stat",
   "state",
   "statement",
@@ -6085,6 +6094,7 @@
   "within",
   "without",
   "withstand",
+  "woke",
   "word",
   "wording",
   "words",
@@ -6129,6 +6139,7 @@
   "yes",
   "yesterday",
   "yet",
+  "yield",
   "yields",
   "ym",
   "yml",
diff --git a/src/local_delegate/config.py b/src/local_delegate/config.py
index 4d95b295..25228c5f 100644
--- a/src/local_delegate/config.py
+++ b/src/local_delegate/config.py
@@ -405,6 +405,11 @@ FALLBACK_CHAINS: dict[str, str | None] = {
 # Red de seguridad del turno: la cabeza de la cola se concede forzada si lleva este tiempo
 # esperando Y el daemon lleva este tiempo sin ninguna llamada al backend en vuelo.
 TURN_MAX_S = _env_float("LOCAL_DELEGATE_TURN_MAX_S", 600.0)
+# Concurrency PC+Mac (REQ-030): an operation that has held the turn this long yields it between two
+# chunks when the head of the queue has waited this long for a model that clashes with its own; it
+# goes back to the end of the queue. Bounds how long a long operation keeps a clashing one waiting
+# (REQ-031). `0` disables yielding (the wait then depends on the longest operation, as before).
+TURN_YIELD_S = max(0.0, _env_float("LOCAL_DELEGATE_TURN_YIELD_S", 120.0))
 
 # --- Aborted delegations and a saturated queue (issue #476) ----------------------------------
 # The daemon's own budget for ONE tool call, queue included: past it the call is cancelled with
diff --git a/src/local_delegate/server.py b/src/local_delegate/server.py
index c127a55f..60cfc11f 100644
--- a/src/local_delegate/server.py
+++ b/src/local_delegate/server.py
@@ -1051,6 +1051,7 @@ def _log_event(
     connection_failure: str | None = None,
     turn_wait_ms: int | None = None,
     turn: str | None = None,
+    turn_yields: int | None = None,
     routing: str | None = None,
     affinity_foreign_flight: int | None = None,
     affinity_failed: bool | None = None,
@@ -1247,6 +1248,9 @@ def _log_event(
             rec["turn_wait_ms"] = int(turn_wait_ms)
         if turn is not None:
             rec["turn"] = turn
+        # PC+Mac, REQ-032: how many times the operation yielded the turn between chunks, only if any.
+        if turn_yields:
+            rec["turn_yields"] = int(turn_yields)
         # Afinidad (REQ-016): respondió un alternativo ya cargado en lugar del modelo del rol
         # (`model_requested`). No es un respaldo ni lleva aviso. `affinity_foreign_flight`: las
         # peticiones de otros clientes contra ese modelo en la foto; `affinity_failed`, sin
@@ -1998,7 +2002,12 @@ def _refresh_topology() -> None:
 def _new_turn() -> turn.Turn:
     # La relación de choques real llega con la primera foto (`_on_snapshot_seen`), antes de que nadie
     # pida turno; la de partida no decide nada.
-    return turn.Turn(lambda _a, _b: False, turn_max_s=config.TURN_MAX_S, on_tick=_refresh_topology)
+    return turn.Turn(
+        lambda _a, _b: False,
+        turn_max_s=config.TURN_MAX_S,
+        on_tick=_refresh_topology,
+        yield_s=config.TURN_YIELD_S,
+    )
 
 
 _turn = _new_turn()
@@ -2016,7 +2025,7 @@ _turn_version = _TurnVersion()
 
 
 def _reset_turn() -> None:
-    """El estado del turno, a cero, con el `TURN_MAX_S` vigente (lo usan los tests)."""
+    """El estado del turno, a cero, con el `TURN_MAX_S` y el `TURN_YIELD_S` vigentes (tests)."""
     global _turn
     with _turn_lock:
         _turn = _new_turn()
@@ -2289,6 +2298,8 @@ class _OperationTurn:
         self.model: str | None = None
         self.wait_ms = 0
         self.forced = False
+        #: Veces que la operación cedió el turno entre dos trozos (PC+Mac, REQ-030 y REQ-032).
+        self.yields = 0
         self._turn: turn.Turn | None = None
         self._snapshot: topology.Snapshot | None = None
         self._chain: tuple[str, ...] = ()
@@ -2298,6 +2309,8 @@ class _OperationTurn:
         self._loaded_hop = False
         #: Ya hubo una primera llamada: la afinidad solo se decide en ella.
         self._started = False
+        #: Tras ceder el turno (PC+Mac, REQ-030), la siguiente petición decide la afinidad de nuevo.
+        self._decide_again = False
         #: El alternativo que eligió la afinidad mientras siga siendo el modelo de la operación.
         self.affinity: str | None = None
         #: El alternativo que eligió la afinidad, aunque después un salto la apagara: el motivo de
@@ -2400,6 +2413,21 @@ class _OperationTurn:
     def ensure(
         self, model: str, chain: Sequence[str] = (), *, hop: bool = False, size: int = 0
     ) -> None:
+        if not hop and self._turn is not None and self._turn.must_yield(self.op_id):
+            # PC+Mac, REQ-030: ceder entre dos trozos, antes de las dos salidas tempranas de
+            # abajo. Los trozos de una operación van en serie y `ensure` corre sin plaza, así que
+            # no queda ningún envío propio en vuelo. Suelta el turno, olvida la afinidad y vuelve
+            # a pedirlo al final de la cola (la espera suma en `turn_wait_ms` y en la fase `turn`).
+            # La afinidad se decide de nuevo al volver (REQ-030): ceder no es un fallo del
+            # alternativo, así que tampoco deja `affinity_dropped` en el evento. Si un salto ya la
+            # había apagado por un fallo (`affinity_tried` sin `affinity`), no se vuelve a probar.
+            if self.affinity is not None:
+                self.affinity_tried = None
+                self.affinity_foreign_flight = None
+            self._decide_again = self.affinity_tried is None
+            self.affinity = None
+            self._reset()
+            self.yields += 1
         if not hop and self.affinity is not None and model == self.role:
             return  # los trozos siguientes siguen en el alternativo que eligió la afinidad
         if hop:
@@ -2414,7 +2442,9 @@ class _OperationTurn:
             self.model = model
             return
         acceptable = {model}
-        if not hop and not self._started and not self.explicit and model == self.role:
+        decide = not self._started or self._decide_again
+        self._decide_again = False
+        if not hop and decide and not self.explicit and model == self.role:
             acceptable.update(
                 _approved_alternatives(self.tool, self.role_name, self.role, snapshot, size)
             )
@@ -2551,6 +2581,8 @@ class _OperationTurn:
             "turn_wait_ms": self.wait_ms,
             "turn": "forced" if self.forced else None,
         }
+        if self.yields:
+            fields["turn_yields"] = self.yields
         if self.affinity is not None:
             fields["routing"] = "affinity"
             fields["affinity_foreign_flight"] = self.affinity_foreign_flight
diff --git a/src/local_delegate/turn.py b/src/local_delegate/turn.py
index cf47bd11..6055824e 100644
--- a/src/local_delegate/turn.py
+++ b/src/local_delegate/turn.py
@@ -77,11 +77,17 @@ class Wait:
 
 @dataclass(frozen=True)
 class Active:
-    """Una operación con turno: su reserva (un modelo = elegido) y si entró forzada."""
+    """Una operación con turno: su reserva (un modelo = elegido) y si entró forzada.
+
+    `granted_at` es el instante de la concesión (concurrencia PC+Mac, REQ-030 c). Va al final y
+    fuera de la comparación: dos `Active` iguales lo siguen siendo aunque se concedieran en otro
+    instante, y quien construye uno a mano no tiene que darlo.
+    """
 
     wait: Wait
     reserve: frozenset[str]
     forced: bool = False
+    granted_at: float = field(default=0.0, compare=False)
 
     @property
     def id(self) -> str:
@@ -210,7 +216,7 @@ def evaluate(
     had_forced = False
 
     def do_grant(wait: Wait, reserve: frozenset[str], forced: bool) -> None:
-        actives.append(Active(wait, reserve, forced))
+        actives.append(Active(wait, reserve, forced, granted_at=now))
         queue.remove(wait)
         grants.append(Grant(wait.id, reserve, forced))
 
@@ -243,6 +249,32 @@ def evaluate(
     return Decision(State(tuple(actives), tuple(queue)), tuple(grants))
 
 
+def must_yield(state: State, op_id: str, now: float, yield_s: float, clashes: Clashes) -> bool:
+    """La operación activa `op_id` debe ceder el turno entre dos trozos (PC+Mac, REQ-030).
+
+    Las tres condiciones a la vez:
+
+    (a) la cabeza de la cola no es concedible frente a `actives` y alguno de sus modelos choca
+        con la reserva de esta operación (así ceden **todas** las activas que la bloquean, cada
+        una al cumplir su propia condición c);
+    (b) la cabeza lleva `yield_s` esperando;
+    (c) esta operación tiene el turno desde hace al menos `yield_s` (`Active.granted_at`).
+
+    `yield_s <= 0` apaga la cesión. Sin cola o sin la operación en `actives`, nunca cede.
+    """
+    if yield_s <= 0 or not state.queue:
+        return False
+    own = state.active(op_id)
+    if own is None:
+        return False
+    head = state.queue[0]
+    if grantable(head.request, state.actives, clashes):
+        return False  # la cabeza entra en la siguiente evaluación: ceder no la adelanta
+    if all(compatible(m, own.reserve, clashes) for m in head.request.A):
+        return False  # esta operación no es la que la bloquea
+    return now - head.since >= yield_s and now - own.granted_at >= yield_s
+
+
 def compatible_when_choosing(state: State, op_id: str, clashes: Clashes) -> frozenset[str]:
     """Modelos de la reserva de `op_id` compatibles con `actives` sin contar la propia operación.
 
@@ -344,6 +376,9 @@ class _Flight:
     calls: int = 0
     last_change: float = 0.0
     abandoned: set[str] = field(default_factory=set)
+    #: Operaciones remotas (sin hilo en el daemon) que declaran una llamada al backend en vuelo
+    #: (PC+Mac, REQ-013): mientras haya alguna, el reloj de la red de seguridad no corre.
+    remote: set[str] = field(default_factory=set)
 
 
 class Turn:
@@ -351,7 +386,12 @@ class Turn:
 
     `clock` es inyectable (por defecto `time.monotonic`); `tick` es el tope de cada `wait`
     (REQ-003, punto 6: 1 s por defecto). `on_tick`, opcional, se llama fuera del cerrojo antes de
-    cada reevaluación por tic (añadido en T10 para releer la topología, REQ-009).
+    cada reevaluación por tic (añadido en T10 para releer la topología, REQ-009). `yield_s` es el
+    `TURN_YIELD_S` de la cesión entre trozos (PC+Mac, REQ-030); `0`, el de partida, la apaga.
+
+    Además de la espera con hilo (`request`), las operaciones remotas usan una API **sin bloqueo**
+    (PC+Mac, REQ-011): `enqueue`, `poll`, `expire` y `remote_flight`; `wait_change` bloquea hasta
+    el siguiente cambio del estado (la espera larga del endpoint).
     """
 
     def __init__(
@@ -362,18 +402,25 @@ class Turn:
         tick: float = 1.0,
         clock: Callable[[], float] = time.monotonic,
         on_tick: Callable[[], None] | None = None,
+        yield_s: float = 0.0,
     ) -> None:
         self._clashes = clashes
         #: Se llama FUERA del cerrojo antes de cada reevaluación por tic de una espera. El daemon
         #: lo usa para releer la topología: una espera ya en cola ve la config nueva (REQ-009).
         self._on_tick = on_tick
         self._turn_max_s = turn_max_s
+        self._yield_s = max(0.0, yield_s)
         self._tic = tick
         self._clock = clock
-        self._cond = threading.Condition()
+        lock = threading.RLock()
+        self._cond = threading.Condition(lock)
+        #: Misma cerradura que `_cond`: la espera larga de `wait_change` (ver `_bump`).
+        self._changed = threading.Condition(lock)
         self._state = State()
         self._granted: dict[str, Grant] = {}
         self._flight = _Flight(last_change=clock())
+        #: Sube con cada cambio del estado del turno (`_notify`); lo mira `wait_change`.
+        self._version = 0
 
     # --- lectura -----------------------------------------------------------------------------
 
@@ -385,10 +432,30 @@ class Turn:
         with self._cond:
             return tuple(sorted(models(self._state.actives)))
 
+    def version(self) -> int:
+        """El contador de cambios del estado: lo que `wait_change(since=…)` compara."""
+        with self._cond:
+            return self._version
+
+    def wait_change(self, timeout: float, since: int | None = None) -> bool:
+        """Bloquea hasta el siguiente cambio del estado del turno o hasta `timeout` segundos.
+
+        `since` es una `version()` leída antes: si ya cambió desde entonces, vuelve en el acto (así
+        no se pierde un cambio que llegó entre dos llamadas). Devuelve si hubo cambio.
+        """
+        with self._cond:
+            start = self._version if since is None else since
+            return self._changed.wait_for(lambda: self._version != start, timeout=max(0.0, timeout))
+
+    def must_yield(self, op_id: str) -> bool:
+        """`must_yield` puro con el reloj, la topología y el `yield_s` de este turno (REQ-030)."""
+        with self._cond:
+            return must_yield(self._state, op_id, self._clock(), self._yield_s, self._clashes)
+
     # --- red de seguridad --------------------------------------------------------------------
 
     def _no_progress_since(self) -> float | None:
-        if self._flight.calls > 0:
+        if self._flight.calls > 0 or self._flight.remote:
             return None
         return self._flight.last_change
 
@@ -405,8 +472,38 @@ class Turn:
                 self._flight.calls -= 1
                 self._flight.last_change = self._clock()
 
+    def remote_flight(self, op_id: str, in_backend: bool) -> None:
+        """Una operación remota declara (o deja de declarar) una llamada al backend en vuelo.
+
+        Como `in_flight` para las locales: cada cambio pone a cero el reloj de la red de seguridad
+        y, mientras alguna la declara, ese reloj no corre (REQ-013). `expire` la quita.
+        """
+        with self._cond:
+            if in_backend == (op_id in self._flight.remote):
+                return
+            if in_backend:
+                self._flight.remote.add(op_id)
+            else:
+                self._flight.remote.discard(op_id)
+            self._flight.last_change = self._clock()
+            self._bump()
+
     # --- evaluación (con el cerrojo tomado) --------------------------------------------------
 
+    def _bump(self) -> None:
+        """Un cambio del estado: sube la versión y despierta solo a `wait_change`.
+
+        Va en su propia condición (sobre el mismo cerrojo) para no despertar a las esperas con
+        hilo en cambios que antes no las despertaban: su ritmo de tics no cambia.
+        """
+        self._version += 1
+        self._changed.notify_all()
+
+    def _notify(self) -> None:
+        """Un cambio del estado que además despierta a todas las esperas con hilo."""
+        self._bump()
+        self._cond.notify_all()
+
     def _apply(self) -> None:
         decision = evaluate(
             self._state,
@@ -423,7 +520,7 @@ class Turn:
                 # el mismo tic, antes de que la forzada llegue a hacer su primera llamada.
                 self._flight.last_change = self._clock()
         if decision.grants:
-            self._cond.notify_all()
+            self._notify()
 
     def _warning(self, op_id: str) -> tuple[int, tuple[str, ...]]:
         position = next(i for i, e in enumerate(self._state.queue, 1) if e.id == op_id)
@@ -490,7 +587,7 @@ class Turn:
                 if pending is not None:
                     self._state = release_slot(self._state, op_id)
                 if exited or pending is not None:
-                    self._cond.notify_all()
+                    self._notify()
             raise
         if on_grant is not None:
             try:
@@ -516,14 +613,74 @@ class Turn:
         """
         _check_without_slot()
         with self._cond:
-            if self._busy(request.id):
-                raise ValueError(t("cli.turn.already_in_turn", op=repr(request.id)))
-            self._state = replace(
-                self._state, queue=(*self._state.queue, Wait(request, self._clock()))
-            )
-            self._apply()  # punto 1: llega una petición
+            self._enqueue(request)
         return self._wait(request.id, on_wait, on_grant, should_stop)
 
+    def _enqueue(self, request: PendingRequest) -> None:
+        if self._busy(request.id):
+            raise ValueError(t("cli.turn.already_in_turn", op=repr(request.id)))
+        self._state = replace(self._state, queue=(*self._state.queue, Wait(request, self._clock())))
+        self._bump()
+        self._apply()  # punto 1: llega una petición
+
+    # --- API sin bloqueo (operaciones remotas, PC+Mac REQ-011) -------------------------------
+
+    def enqueue(self, request: PendingRequest) -> Grant | tuple[int, tuple[str, ...]]:
+        """Pide turno **sin** esperar: la operación entra al final de la cola y se reevalúa.
+
+        Devuelve lo que daría `poll` justo después: la concesión si ya la hay, o
+        `(posicion, en_uso)`. La concesión se entrega una sola vez (aquí o en un `poll`).
+        """
+        with self._cond:
+            self._enqueue(request)
+            result = self._poll(request.id)
+        if result is None:  # pragma: no cover - recién encolada: o concedida o en la cola
+            raise RuntimeError(request.id)
+        return result
+
+    def poll(self, op_id: str) -> Grant | tuple[int, tuple[str, ...]] | None:
+        """El estado de una operación sin hilo, tras reevaluar con el reloj de ahora.
+
+        `Grant` la primera vez que se mira tras concederse (la saca de las pendientes, como
+        `_wait`); `(posicion, en_uso)` mientras está en la cola; `None` si ya tiene el turno
+        entregado o no se conoce. Reevalúa porque nadie hace tic por ella: la red de seguridad
+        (`TURN_MAX_S`) de una cabeza remota depende de esta llamada o del tic de otra espera.
+        """
+        with self._cond:
+            self._apply()
+            return self._poll(op_id)
+
+    def _poll(self, op_id: str) -> Grant | tuple[int, tuple[str, ...]] | None:
+        grant = self._granted.pop(op_id, None)
+        if grant is not None:
+            return grant
+        if self._state.queued(op_id) is not None:
+            return self._warning(op_id)
+        return None
+
+    def expire(self, op_id: str) -> bool:
+        """La operación sale de todo: cola, `actives`, concesión pendiente y vuelo remoto.
+
+        Idempotente: devuelve si había algo que quitar. Reevalúa, así lo que esperaba detrás se
+        concede en este mismo `expire`.
+        """
+        with self._cond:
+            exited = self._dequeue(op_id)
+            active = self._state.active(op_id) is not None
+            if active:
+                self._state = release_slot(self._state, op_id)
+            pending = self._granted.pop(op_id, None) is not None
+            flying = op_id in self._flight.remote
+            if flying:
+                self._flight.remote.discard(op_id)
+                self._flight.last_change = self._clock()
+            self._flight.abandoned.discard(op_id)
+            changed = exited or active or pending or flying
+            if changed:
+                self._notify()
+                self._apply()
+            return changed
+
     def choose_without_waiting(self, op_id: str, candidates: Sequence[str]) -> str | None:
         """La elección atómica de REQ-003, sin esperar: válida con una plaza en la mano.
 
@@ -535,7 +692,7 @@ class Turn:
         """
         with self._cond:
             self._state, model = choose(self._state, op_id, candidates, self._clashes)
-            self._cond.notify_all()  # punto 3 (se reduce) o punto 2 (sale de `actives`)
+            self._notify()  # punto 3 (se reduce) o punto 2 (sale de `actives`)
             if model is None:
                 self._apply()
             return model
@@ -587,7 +744,7 @@ class Turn:
         """La reserva se reduce al modelo elegido (punto 3). Para elegir, usa `choose`."""
         with self._cond:
             self._state = reduce(self._state, op_id, model)
-            self._cond.notify_all()
+            self._notify()
 
     def back(
         self,
@@ -599,15 +756,20 @@ class Turn:
         _check_without_slot()
         with self._cond:
             self._state = back_to_head(self._state, op_id)
-            self._cond.notify_all()  # punto 2: sale de `actives`
+            self._notify()  # punto 2: sale de `actives`
             self._apply()
         return self._wait(op_id, on_wait, on_grant)
 
     def release_slot(self, op_id: str) -> None:
-        """La operación sale de `actives` (punto 2). Idempotente."""
+        """La operación sale de `actives` (punto 2). Idempotente.
+
+        Reevalúa en el acto (PC+Mac, REQ-011): una espera sin hilo se concede en este mismo
+        `release_slot` y no en el siguiente tic de otra espera. La concesión es la misma de antes.
+        """
         with self._cond:
             self._state = release_slot(self._state, op_id)
-            self._cond.notify_all()
+            self._notify()
+            self._apply()
 
     def abandon(self, op_id: str) -> bool:
         """Saca una espera de la cola (punto 4); su `request` lanza `AbandonedWait`."""
@@ -615,7 +777,8 @@ class Turn:
             if not self._dequeue(op_id):
                 return False
             self._flight.abandoned.add(op_id)
-            self._cond.notify_all()
+            self._notify()
+            self._apply()  # PC+Mac, REQ-011: lo que esperaba detrás se concede ya
             return True
 
     def wake(self) -> None:
@@ -627,4 +790,4 @@ class Turn:
         """La topología nueva rige desde la siguiente concesión (punto 5, REQ-009)."""
         with self._cond:
             self._clashes = clashes
-            self._cond.notify_all()
+            self._notify()
diff --git a/tests/test_turn_remote_core.py b/tests/test_turn_remote_core.py
new file mode 100644
index 00000000..226ef460
--- /dev/null
+++ b/tests/test_turn_remote_core.py
@@ -0,0 +1,638 @@
+"""Concurrencia PC+Mac, lote 2: API sin bloqueo del turno, vuelo remoto y cesión entre trozos.
+
+REQ-011 (API de `Turn`), REQ-013 (vuelo remoto frente a la red de seguridad), REQ-030 (cesión),
+REQ-031 (sin inanición, con una simulación de reloj falso) y REQ-032 (`turn_yields` en el log).
+
+Los tests del núcleo no duermen. Los de la envoltura y del daemon esperan con tope propio y
+fallan con mensaje propio. Cada uno lleva una guarda de que el guion llega de verdad a lo que mide.
+"""
+
+from __future__ import annotations
+
+import json
+import threading
+import time
+from collections.abc import Callable
+from dataclasses import dataclass, field
+from pathlib import Path
+
+import backend_mock
+import pytest
+from test_affinity import affinity  # noqa: F401  (fixture)
+
+from local_delegate import config, server, turn
+from local_delegate.turn import Active, Grant, PendingRequest, State, Turn, Wait
+
+M4B = "gemma3-4b"
+M26B = "gemma4-26b-a4b"
+QWEN = "qwen3.6-35b-a3b"
+CAP_S = 2.0
+
+
+def clashes_today(a: str, b: str) -> bool:
+    return a != b
+
+
+def req(op_id: str, role: str, *alternatives: str) -> PendingRequest:
+    return PendingRequest(op_id, frozenset({role, *alternatives}), role)
+
+
+class Clock:
+    def __init__(self, t: float = 0.0) -> None:
+        self.t = t
+
+    def __call__(self) -> float:
+        return self.t
+
+
+def _until(condition: Callable[[], object], cap: float = CAP_S) -> object:
+    end = time.monotonic() + cap
+    while time.monotonic() < end:
+        value = condition()
+        if value:
+            return value
+        time.sleep(0.005)
+    return None
+
+
+# --- `must_yield` puro (REQ-030) ------------------------------------------------------------
+
+
+def _blocked_state(granted_at: float = 0.0, head_since: float = 10.0) -> State:
+    """X activa con el 26B; Y (Qwen) en la cabeza, bloqueada por X."""
+    x = Active(Wait(req("x", M26B), 0.0), frozenset({M26B}), granted_at=granted_at)
+    return State(actives=(x,), queue=(Wait(req("y", QWEN), head_since),))
+
+
+def test_must_yield_when_all_three_conditions_hold():
+    assert turn.must_yield(_blocked_state(), "x", 130.0, 120.0, clashes_today)
+
+
+@pytest.mark.parametrize(
+    ("state", "op_id", "now", "yield_s", "clashes", "why"),
+    [
+        (_blocked_state(), "x", 129.9, 120.0, clashes_today, "(b) la cabeza no lleva 120 s"),
+        (
+            _blocked_state(granted_at=50.0),
+            "x",
+            130.0,
+            120.0,
+            clashes_today,
+            "(c) la operación no lleva 120 s con el turno",
+        ),
+        (
+            _blocked_state(),
+            "x",
+            130.0,
+            120.0,
+            lambda _a, _b: False,
+            "(a) la cabeza es concedible",
+        ),
+        (_blocked_state(), "x", 10_000.0, 0.0, clashes_today, "TURN_YIELD_S=0 la apaga"),
+        (_blocked_state(), "otra", 130.0, 120.0, clashes_today, "no está en actives"),
+        (
+            State(actives=_blocked_state().actives),
+            "x",
+            130.0,
+            120.0,
+            clashes_today,
+            "sin cola",
+        ),
+    ],
+)
+def test_must_yield_each_condition_false_alone(state, op_id, now, yield_s, clashes, why):
+    assert turn.must_yield(_blocked_state(), "x", 130.0, 120.0, clashes_today)  # guarda
+    assert not turn.must_yield(state, op_id, now, yield_s, clashes), why
+
+
+def test_must_yield_only_the_actives_that_clash_with_the_head():
+    """(a): una activa con un modelo que no choca con la cabeza no cede (el 4B no choca con nada)."""
+
+    def clashes(a: str, b: str) -> bool:
+        return M4B not in (a, b) and a != b
+
+    x = Active(Wait(req("x", M26B), 0.0), frozenset({M26B}), granted_at=0.0)
+    small = Active(Wait(req("small", M4B), 0.0), frozenset({M4B}), granted_at=0.0)
+    state = State(actives=(x, small), queue=(Wait(req("y", QWEN), 0.0),))
+    assert turn.must_yield(state, "x", 200.0, 120.0, clashes)  # guarda: la cabeza sí está bloqueada
+    assert not turn.must_yield(state, "small", 200.0, 120.0, clashes)
+
+
+def test_two_actives_blocking_the_head_both_yield_each_on_its_own_clock():
+    x1 = Active(Wait(req("x1", M26B), 0.0), frozenset({M26B}), granted_at=0.0)
+    x2 = Active(Wait(req("x2", M26B), 0.0), frozenset({M26B}), granted_at=100.0)
+    state = State(actives=(x1, x2), queue=(Wait(req("y", QWEN), 10.0),))
+    assert turn.must_yield(state, "x1", 130.0, 120.0, clashes_today)
+    assert not turn.must_yield(state, "x2", 130.0, 120.0, clashes_today)
+    assert turn.must_yield(state, "x2", 220.0, 120.0, clashes_today)
+
+
+def test_does_not_yield_right_after_getting_the_turn():
+    """Control de (c): la cabeza lleva mucho esperando, pero la activa acaba de recibir el turno.
+
+    Sin (c), la que entra tras una cesión cedería en su primer trozo y nadie avanzaría.
+    """
+    state = _blocked_state(granted_at=500.0, head_since=0.0)
+    assert not turn.must_yield(state, "x", 501.0, 120.0, clashes_today)
+    assert turn.must_yield(state, "x", 620.0, 120.0, clashes_today)  # guarda
+
+
+def test_evaluate_stamps_granted_at_and_reduce_keeps_it():
+    decision = turn.evaluate(
+        State(queue=(Wait(req("a", M26B, QWEN), 0.0),)), clashes_today, 42.0, None, 600.0
+    )
+    own = decision.state.active("a")
+    assert own is not None and own.granted_at == 42.0
+    reduced = turn.reduce(decision.state, "a", M26B).active("a")
+    assert reduced is not None and reduced.granted_at == 42.0
+    # `compare=False`: dos `Active` que solo difieren en el instante siguen siendo iguales.
+    assert Active(own.wait, own.reserve) == own
+
+
+# --- API sin bloqueo (REQ-011) ------------------------------------------------------------
+
+
+def test_enqueue_and_poll_grant_like_request():
+    """La misma secuencia con `request` (hilos) y con `enqueue`/`poll`: las mismas concesiones."""
+
+    def with_threads() -> list[set[str]]:
+        t = Turn(clashes_today, tick=0.02)
+        t.request(req("a", M26B))
+        results: dict[str, Grant] = {}
+        threads = []
+        for op_id, model in (("b", QWEN), ("c", M26B)):
+            r = req(op_id, model)
+            th = threading.Thread(
+                target=lambda r=r: results.__setitem__(r.id, t.request(r)), daemon=True
+            )
+            th.start()
+            threads.append(th)
+            assert _until(lambda op_id=op_id: t.snapshot().queued(op_id)), op_id
+        steps = [set(results)]
+        t.release_slot("a")
+        assert _until(lambda: "b" in results)
+        steps.append(set(results))
+        t.release_slot("b")
+        assert _until(lambda: "c" in results)
+        steps.append(set(results))
+        for th in threads:
+            th.join(CAP_S)
+        return steps
+
+    def without_threads() -> list[set[str]]:
+        t = Turn(clashes_today, tick=60.0)
+        granted: set[str] = set()
+        for op_id, model in (("a", M26B), ("b", QWEN), ("c", M26B)):
+            if isinstance(t.enqueue(req(op_id, model)), Grant):
+                granted.add(op_id)
+        assert granted == {"a"}
+        steps = [set()]
+        t.release_slot("a")
+        for op_id in ("b", "c"):
+            if isinstance(t.poll(op_id), Grant):
+                granted.add(op_id)
+        steps.append(granted - {"a"})
+        t.release_slot("b")
+        if isinstance(t.poll("c"), Grant):
+            granted.add("c")
+        steps.append(granted - {"a"})
+        return steps
+
+    assert with_threads() == without_threads() == [set(), {"b"}, {"b", "c"}]
+
+
+def test_poll_delivers_the_grant_once_and_reports_position():
+    t = Turn(clashes_today, tick=60.0)
+    assert isinstance(t.enqueue(req("a", M26B)), Grant)
+    assert t.enqueue(req("b", QWEN)) == (1, (M26B,))
+    assert t.poll("b") == (1, (M26B,))
+    t.release_slot("a")
+    grant = t.poll("b")
+    assert isinstance(grant, Grant) and grant.model == QWEN
+    assert t.poll("b") is None  # entregada una sola vez
+    assert t.poll("nadie") is None
+
+
+def test_enqueue_twice_raises():
+    t = Turn(clashes_today)
+    t.enqueue(req("a", M26B))
+    with pytest.raises(ValueError):
+        t.enqueue(req("a", M26B))
+
+
+def test_wait_without_thread_is_granted_in_the_same_release_slot():
+    """Sin la reevaluación en `release_slot`, B sigue en la cola hasta que alguien haga tic."""
+    t = Turn(clashes_today, tick=60.0)
+    t.enqueue(req("a", M26B))
+    t.enqueue(req("b", QWEN))
+    assert t.snapshot().queued("b") is not None  # guarda: B espera de verdad
+    t.release_slot("a")
+    assert t.snapshot().active("b") is not None, "B no se concedió en el mismo release_slot"
+
+
+def test_wait_without_thread_is_granted_in_the_same_abandon():
+    t = Turn(clashes_today, tick=60.0)
+    t.enqueue(req("a", M26B))
+    t.enqueue(req("head", QWEN))
+    t.enqueue(req("c", M26B))
+    assert t.snapshot().queued("c") is not None  # guarda: E-1 la frena detrás de la cabeza
+    assert t.abandon("head")
+    assert t.snapshot().active("c") is not None
+    assert t.poll("head") is None
+
+
+def test_expire_cleans_queue_actives_pending_grant_and_flight():
+    t = Turn(clashes_today, tick=60.0)
+    t.enqueue(req("a", M26B))
+    t.remote_flight("a", True)
+    t.enqueue(req("b", QWEN))
+    t.enqueue(req("c", QWEN))
+    assert t._flight.remote == {"a"}  # guarda
+
+    assert t.expire("a")  # activa y en vuelo: sale, y B y C se conceden en el acto
+    state = t.snapshot()
+    assert state.active("a") is None and not t._flight.remote
+    assert state.active("b") is not None and state.active("c") is not None
+
+    assert t.expire("b")  # concedida pero sin entregar: también sale la concesión pendiente
+    assert "b" not in t._granted and t.snapshot().active("b") is None
+
+    t.enqueue(req("d", M26B))  # choca con C: en cola
+    assert t.expire("d") and t.snapshot().queued("d") is None
+    assert not t.expire("d")  # idempotente
+    assert t.poll("d") is None
+
+
+def test_wait_change_wakes_on_each_change_and_respects_its_deadline():
+    t = Turn(clashes_today, tick=60.0)
+    t0 = time.monotonic()
+    assert not t.wait_change(0.05)
+    assert time.monotonic() - t0 >= 0.05
+
+    woke: list[bool] = []
+    th = threading.Thread(target=lambda: woke.append(t.wait_change(5.0)), daemon=True)
+    th.start()
+    time.sleep(0.05)
+    t.enqueue(req("a", M26B))
+    th.join(CAP_S)
+    assert woke == [True]
+
+    seen = t.version()
+    t.enqueue(req("b", QWEN))
+    assert t.wait_change(5.0, since=seen)  # el cambio llegó antes de esperar: vuelve ya
+    seen = t.version()
+    t.remote_flight("a", True)
+    assert t.version() != seen
+    seen = t.version()
+    t.release_slot("a")
+    assert t.version() != seen
+
+
+def test_remote_flight_prevents_forcing_and_expire_allows_it_again():
+    """Una operación remota con `in_backend` cuenta como llamada en vuelo (REQ-013)."""
+    clock = Clock()
+    t = Turn(clashes_today, tick=60.0, clock=clock, turn_max_s=600.0)
+    t.enqueue(req("local", M26B))  # tiene el turno pero no llama al backend
+    t.enqueue(req("remote", M26B))  # misma reserva: concedida también
+    t.remote_flight("remote", True)
+    t.enqueue(req("head", QWEN))
+
+    clock.t = 700.0
+    assert t.poll("head") == (1, (M26B,)), "forzada con una llamada remota en vuelo"
+
+    t.expire("remote")  # el arrendamiento caduca: deja de contar y el reloj arranca a 700
+    clock.t = 1299.0
+    assert t.poll("head") == (1, (M26B,))
+    clock.t = 1300.0
+    grant = t.poll("head")
+    assert isinstance(grant, Grant) and grant.forced
+
+
+def test_turn_must_yield_uses_its_clock_and_yield_s():
+    clock = Clock()
+    t = Turn(clashes_today, tick=60.0, clock=clock, yield_s=120.0)
+    t.enqueue(req("x", M26B))
+    t.enqueue(req("y", QWEN))
+    clock.t = 119.0
+    assert not t.must_yield("x")
+    clock.t = 120.0
+    assert t.must_yield("x")
+    off = Turn(clashes_today, tick=60.0, clock=clock)  # `yield_s` de partida: 0, apagada
+    off.enqueue(req("x", M26B))
+    off.enqueue(req("y", QWEN))
+    clock.t = 10_000.0
+    assert not off.must_yield("x")
+
+
+# --- Simulación de inanición (REQ-031) ------------------------------------------------------
+
+
+@dataclass
+class _Op:
+    request: PendingRequest
+    arrival: float
+    chunks: int
+    busy_until: float = 0.0
+    granted: list[float] = field(default_factory=list)
+
+
+@dataclass
+class _Result:
+    y_arrival: float
+    y_granted: float
+    yields: int
+    overtook: list[str]
+    x_end_before_y: float
+
+
+def _simulate(yield_s: float, *, chunk_s: float = 20.0, x_chunks: int = 30) -> _Result:
+    """«La Mac» abre una operación de X cada 5 s (30 trozos de 20 s: 600 s cada una); «la PC» pide
+    Y a los 50 s. Paso de 1 s; antes de cada trozo, `must_yield`. Siempre hay llamadas en vuelo
+    (`no_progress_since=None`), así que la red de seguridad no fuerza nada: se mide solo la cesión.
+    """
+    x_model, y_model = M26B, QWEN
+    ops: dict[str, _Op] = {}
+    state = State()
+    yields = 0
+    y_arrival = 50.0
+    y_granted: float | None = None
+    order: list[tuple[str, float]] = []
+    now = 0.0
+    while now <= 5000.0:
+        if now < 3000.0 and now % 5.0 == 0.0:
+            op_id = f"x{int(now)}"
+            ops[op_id] = _Op(req(op_id, x_model), now, x_chunks)
+            state = State(state.actives, (*state.queue, Wait(ops[op_id].request, now)))
+        if now == y_arrival:
+            ops["y"] = _Op(req("y", y_model), now, 1)
+            state = State(state.actives, (*state.queue, Wait(ops["y"].request, now)))
+        decision = turn.evaluate(state, clashes_today, now, None, 600.0)
+        state = decision.state
+        for g in decision.grants:
+            ops[g.id].granted.append(now)
+            order.append((g.id, now))
+            if g.id == "y" and y_granted is None:
+                y_granted = now
+        for a in list(state.actives):
+            op = ops[a.id]
+            if op.busy_until > now:
+                continue  # su trozo sigue en vuelo
+            if op.chunks == 0:
+                state = turn.release_slot(state, a.id)
+                continue
+            if turn.must_yield(state, a.id, now, yield_s, clashes_today):
+                yields += 1
+                state = turn.release_slot(state, a.id)
+                state = State(state.actives, (*state.queue, Wait(op.request, now)))
+                continue
+            op.chunks -= 1
+            op.busy_until = now + chunk_s
+        if y_granted is not None:
+            break
+        now += 1.0
+    assert y_granted is not None, "Y no obtuvo el turno en toda la simulación"
+    overtook = [
+        op_id
+        for op_id, at in order
+        if op_id != "y" and ops[op_id].arrival > y_arrival and at < y_granted
+    ]
+    x_before = [o for o in ops.values() if o.request.id != "y" and o.arrival < y_arrival]
+    x_end = max(o.granted[0] + x_chunks * chunk_s for o in x_before)
+    return _Result(y_arrival, y_granted, yields, overtook, x_end)
+
+
+def test_starvation_simulation_bounds_the_wait_with_yield():
+    chunk_s = 20.0
+    result = _simulate(120.0, chunk_s=chunk_s)
+    waited = result.y_granted - result.y_arrival
+    assert result.yields > 0, "la simulación no llegó a ceder: no mide nada"  # guarda
+    # Cota de REQ-031 en el núcleo: TURN_YIELD_S + el trozo en curso (+1 s de paso de la simulación).
+    # En vivo se suman `heartbeat_s` y la carga del modelo.
+    assert waited <= 120.0 + chunk_s + 1.0, waited
+    assert result.overtook == [], "operaciones de X llegadas después adelantaron a Y"
+
+
+def test_starvation_simulation_without_yield_waits_for_the_active_x():
+    result = _simulate(0.0)
+    waited = result.y_granted - result.y_arrival
+    assert result.yields == 0
+    assert result.overtook == []
+    # Sin cesión, Y espera a que acaben TODAS las X que ya tenían el turno: depende de la más larga.
+    assert result.y_granted >= result.x_end_before_y
+    assert waited > 120.0 + 20.0 + 1.0  # guarda: la simulación distingue los dos casos
+
+
+# --- En el daemon: `_OperationTurn.ensure` cede (REQ-030, REQ-032) --------------------------
+
+BASE = "http://127.0.0.1:9292/v1"
+LONG = "gemma4-26b-a4b"
+CODE = "qwen36-35b-a3b"
+TODAY = Path(__file__).parent / "fixtures" / "topology" / "today.yaml"
+
+
+@pytest.fixture
+def with_topology(tmp_path, monkeypatch) -> Path:
+    copy = tmp_path / "llamaswap.yaml"
+    copy.write_bytes(TODAY.read_bytes())
+    monkeypatch.setenv("LLAMASWAP_CONFIG", str(copy))
+    monkeypatch.setattr(config, "BASE_URL", BASE)
+    monkeypatch.setattr(server, "_chat_slots", threading.BoundedSemaphore(2))
+    return copy
+
+
+def _events(tmp_path: Path) -> list[dict]:
+    lines: list[str] = []
+    for file in sorted(tmp_path.glob("usage*.jsonl")):
+        lines += file.read_text(encoding="utf-8").splitlines()
+    return [json.loads(line) for line in lines if line.strip()]
+
+
+def _of_tool(events: list[dict], tool: str) -> dict:
+    return next((e for e in events if e.get("tool") == tool), {})
+
+
+class _Thread(threading.Thread):
+    def __init__(self, name: str, function: Callable, *args, **kwargs) -> None:
+        super().__init__(name=name, daemon=True)
+        self._call = (function, args, kwargs)
+        self.result: object = None
+        self.error: Exception | None = None
+
+    def run(self) -> None:
+        function, args, kwargs = self._call
+        try:
+            self.result = function(*args, **kwargs)
+        except Exception as e:  # el test lo mira
+            self.error = e
+
+
+def _paragraphs(n: int, long: int = 450) -> str:
+    return "\n\n".join(f"p{i} " + ("palabra " * (long // 8)).strip() for i in range(1, n + 1))
+
+
+def _long_op_with_one_waiting(monkeypatch, tmp_path, yield_s: float) -> tuple[dict, dict, bool]:
+    """X (26B) trocea en 8 trozos de 0,1 s; Y (Qwen, choca) llega tras el primero."""
+    monkeypatch.setattr(config, "TURN_YIELD_S", yield_s)
+    server._reset_turn()
+    first_chunk = threading.Event()
+    calls: list[tuple[str, float, float]] = []  # (hilo, inicio, fin) de cada envío al backend
+
+    def post_chat(model, _payload):
+        start = time.monotonic()
+        if threading.current_thread().name == "X":
+            first_chunk.set()
+            time.sleep(0.1)
+        calls.append((threading.current_thread().name, start, time.monotonic()))
+        return server.ChatResult(text="ok", ok=True, finish_reason="stop")
+
+    monkeypatch.setattr(server, "_post_chat", post_chat)
+    x = _Thread(
+        "X",
+        server._chat_chunked,
+        LONG,
+        "s",
+        _paragraphs(8),
+        lambda piece: piece,
+        tool="op_x",
+        source="inline",
+        role="long",
+        chunk_chars=500,
+    )
+    y = _Thread("Y", server._chat, CODE, "s", "u", 8, tool="op_y", role="code")
+    try:
+        x.start()
+        assert first_chunk.wait(CAP_S), "X no llegó al backend"
+        y.start()
+        x.join(10)
+        y.join(10)
+    finally:
+        x.join(5)
+        y.join(5)
+    assert x.error is None and y.error is None, (x.error, y.error)
+    x_ends = [end for name, _start, end in calls if name == "X"]
+    y_starts = [start for name, start, _end in calls if name == "Y"]
+    assert len(x_ends) >= 8 and len(y_starts) == 1, calls  # guarda: X troceó de verdad
+    events = _events(tmp_path)
+    # Por los envíos y no por el fin de los hilos: X suelta el turno antes de escribir su evento,
+    # así que Y puede acabar antes que el hilo de X sin que nadie haya cedido.
+    return _of_tool(events, "op_x"), _of_tool(events, "op_y"), y_starts[0] < max(x_ends)
+
+
+def test_long_local_operation_yields_to_a_waiting_one(with_topology, monkeypatch, tmp_path):
+    x_line, y_line, y_first = _long_op_with_one_waiting(monkeypatch, tmp_path, 0.3)
+    assert y_line.get("turn_wait_ms", 0) > 0  # guarda: Y esperó turno de verdad
+    assert x_line.get("turn_yields") == 1
+    assert x_line.get("turn_wait_ms", 0) > 0  # la espera tras ceder suma en la de X
+    assert y_first, "Y no llegó al backend antes del último trozo de X"
+
+
+def test_without_yield_nobody_yields(with_topology, monkeypatch, tmp_path):
+    x_line, y_line, y_first = _long_op_with_one_waiting(monkeypatch, tmp_path, 0.0)
+    assert y_line.get("turn_wait_ms", 0) > 0  # guarda
+    assert "turn_yields" not in x_line
+    assert not y_first, "Y llegó al backend antes del último trozo de X sin cesión"
+
+
+def test_operation_with_affinity_also_yields(with_topology, monkeypatch):
+    """La salida temprana de la afinidad no se salta la cesión.
+
+    El turno del daemon con reloj falso: X tiene el turno (con una afinidad puesta a mano), Y
+    espera sin hilo. Mutante: comprobar la cesión después de la salida de afinidad → X no cede.
+    """
+    clock = Clock()
+    server._reset_turn()
+    fake = Turn(lambda _a, _b: False, tick=0.02, clock=clock, yield_s=120.0)
+    monkeypatch.setattr(server, "_turn", fake)
+    op = server._OperationTurn(4242, LONG)
+    op.ensure(LONG)
+    assert fake.in_use() == (LONG,)  # guarda: X tiene el turno y la topología rige
+    op.affinity = "alternativo"  # los trozos siguientes saldrían por la salida de afinidad
+    fake.enqueue(PendingRequest("y", frozenset({CODE}), CODE))
+    clock.t = 120.0
+
+    th = _Thread("X-ensure", op.ensure, LONG)
+    th.start()
+    try:
+        granted_y = _until(lambda: isinstance(fake.poll("y"), Grant) or None)
+        assert granted_y, "X no cedió: Y sigue en la cola"
+        assert _until(lambda: fake.snapshot().queued(op.op_id))  # X, al final de la cola
+        fake.expire("y")
+        th.join(CAP_S)
+        assert not th.is_alive() and th.error is None
+    finally:
+        fake.expire("y")
+        th.join(CAP_S)
+        op.release_slot()
+    assert op.yields == 1
+    assert op.affinity is None
+    assert op.log_fields()["turn_yields"] == 1
+
+
+# --- Ceder con afinidad real: se decide de nuevo y no deja `affinity_dropped` ----------------
+
+
+@backend_mock.mock
+@pytest.mark.usefixtures("affinity")
+@pytest.mark.parametrize("still_loaded", [True, False])
+def test_yield_with_real_affinity_decides_it_again_and_logs_no_drop(monkeypatch, still_loaded):
+    """La afinidad la elige `ensure` + `pick` con la config y el llama-swap simulados (el 26B
+    cargado, la tarea es del rol mecánico). Llega Qwen, que choca; la operación cede y, al volver,
+    la afinidad se decide de nuevo: con el 26B aún cargado vuelve a él; si ya no lo está, va al
+    rol. En ningún caso la cesión cuenta como fallo del alternativo (`affinity_dropped`).
+
+    Mutante (código de la primera versión del lote): al volver pide solo el rol → `affinity` queda
+    en `None` y `log_fields` escribe `affinity_dropped` como si el alternativo hubiera fallado.
+    """
+    from test_affinity import CODE as A_CODE
+    from test_affinity import LONG as A_LONG
+    from test_affinity import MECH as A_MECH
+    from test_affinity import _Backend
+
+    from local_delegate import matrix
+
+    # Solo la celda del 26B: con la de Qwen, la operación entraría junto a Y en Qwen (E-1).
+    monkeypatch.setattr(matrix, "CELLS", tuple(c for c in matrix.CELLS if c.alternative == A_LONG))
+    _Backend().install(ready={A_LONG: 120}, ended_ago={A_LONG: 10})
+    clock = Clock()
+    server._reset_turn()
+    fake = Turn(lambda _a, _b: False, tick=0.02, clock=clock, yield_s=120.0)
+    monkeypatch.setattr(server, "_turn", fake)
+    op = server._OperationTurn(4343, A_MECH, "local_translate", role_name="mechanical")
+
+    op.ensure(A_MECH, size=10)
+    model, skip = op.pick()
+    assert (model, skip) == (A_LONG, False)  # guarda: la afinidad eligió el 26B de verdad
+    op.note_attempt(server.Attempt(A_LONG, True, None, None, 5))
+    assert op.affinity == A_LONG and op.affinity_tried == A_LONG
+
+    fake.enqueue(PendingRequest("y", frozenset({A_CODE}), A_CODE))
+    assert fake.snapshot().queued("y") is not None  # guarda: Qwen choca con el 26B en uso
+    clock.t = 120.0
+    assert fake.must_yield(op.op_id), (fake.snapshot(), op._turn is fake)
+
+    if not still_loaded:
+        backend_mock._routes.clear()  # la primera ruta que casa gana: fuera la del 26B cargado
+        _Backend().install(ready={A_CODE: 120}, ended_ago={A_CODE: 1})
+    th = _Thread("X-ensure", op.ensure, A_MECH, size=10)
+    th.start()
+    try:
+        assert _until(lambda: isinstance(fake.poll("y"), Grant) or None), "X no cedió"
+        assert _until(lambda: fake.snapshot().queued(op.op_id))
+        fake.expire("y")
+        th.join(CAP_S)
+        assert not th.is_alive() and th.error is None, th.error
+        model, skip = op.pick()
+    finally:
+        fake.expire("y")
+        th.join(CAP_S)
+        op.release_slot()
+    assert op.yields == 1
+    fields = op.log_fields()
+    assert "affinity_dropped" not in fields, fields
+    assert fields["turn_yields"] == 1
+    if still_loaded:
+        assert (model, skip) == (A_LONG, False), "tras ceder no volvió al alternativo cargado"
+        assert op.affinity == A_LONG and fields.get("routing") == "affinity"
+    else:
+        assert (model, skip) == (A_MECH, False)  # guarda: esta vez la decisión es otra
+        assert op.affinity is None and "routing" not in fields
```

### Mensaje A

```
chore(turno-daemon): cede el turno entre trozos y API sin bloqueo

- Añade LOCAL_DELEGATE_TURN_YIELD_S (default 120 s; `0` lo apaga): la operación con el turno cede entre trozos cuando la cabeza de la cola lleva ese tiempo esperando un modelo incompatible, olvida la afinidad y vuelve a la cola al final.
- Turn gana API sin bloqueo (`enqueue`, `poll`, `expire`, `remote_flight`, `wait_change`); soltar o abandonar el turno reevalúa la cola en el acto y `granted_at` queda fuera de la comparación.
- Tras ceder, la afinidad se decide de nuevo y los eventos registran `turn_yields` cuando hay cesiones; la espera posterior suma en `turn_wait_ms`.
- Actualiza configuración, README, wiki, CHANGELOG, lexicón y tests de concurrencia PC+Mac sin añadir conceptos nuevos.

[local-delegate warning: el mensaje se redactó por partes: ninguna parte vio el diff entero, así que el sentido de un cambio puede salir invertido; revísalo contra estas condiciones cambiadas, copiadas del diff (- antes, + después):
  src/local_delegate/server.py:
    - if not hop and not self._started and not self.explicit and model == self.role:
    + decide = not self._started or self._decide_again
    + if not hop and decide and not self.explicit and model == self.role:
  src/local_delegate/turn.py:
    - if self._flight.calls > 0:
    + if self._flight.calls > 0 or self._flight.remote:
  src/local_delegate/server.py:
    + if turn_yields:
    + if not hop and self._turn is not None and self._turn.must_yield(self.op_id):
    + if self.affinity is not None:
    + if self.yields:
  (y 6 cambios de condición más, omitidos por espacio)]

(leído server-side: 58314 chars ≈ 26267 tokens de Claude que no entraron a tu contexto)

(resumido de 5 partes en 6 pasadas por local-delegate)

(alcance: 10 archivos, 58314 chars leídos enteros)
```

### Mensaje B

```
chore(local_delegate): implementar mecanismo de cesión de turno

- añade la lógica de cesión de turno mediante `must_yield` para evitar bloqueos por operaciones largas
- implementa una API sin bloqueo con `enqueue`, `poll` y `expire` para gestionar operaciones remotas
- introduce la variable de configuración `LOCAL_DELEGATE_TURN_YIELD_S` para controlar los tiempos de cesión
- añade gestión de vuelos remotos y sincronización mediante versiones y condiciones para hilos
- actualiza la documentación, el registro de métricas y el léxico con los nuevos conceptos técnicos

[local-delegate warning: el mensaje se redactó por partes: ninguna parte vio el diff entero, así que el sentido de un cambio puede salir invertido; revísalo contra estas condiciones cambiadas, copiadas del diff (- antes, + después):
  src/local_delegate/server.py:
    - if not hop and not self._started and not self.explicit and model == self.role:
    + decide = not self._started or self._decide_again
    + if not hop and decide and not self.explicit and model == self.role:
  src/local_delegate/turn.py:
    - if self._flight.calls > 0:
    + if self._flight.calls > 0 or self._flight.remote:
  src/local_delegate/server.py:
    + if turn_yields:
    + if not hop and self._turn is not None and self._turn.must_yield(self.op_id):
    + if self.affinity is not None:
    + if self.yields:
  (y 6 cambios de condición más, omitidos por espacio)]

(leído server-side: 58314 chars ≈ 26267 tokens de Claude que no entraron a tu contexto)

(resumido de 5 partes en 6 pasadas por local-delegate)

(alcance: 10 archivos, 58314 chars leídos enteros)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): A

## Par 33

Diff: 1 ficheros, +3 −3

```diff
diff --git a/uv.lock b/uv.lock
index 886f3318..4fd89752 100644
--- a/uv.lock
+++ b/uv.lock
@@ -29,15 +29,15 @@ wheels = [
 
 [[package]]
 name = "anyio"
-version = "4.15.1"
+version = "4.16.0"
 source = { registry = "https://pypi.org/simple" }
 dependencies = [
     { name = "idna" },
     { name = "typing-extensions", marker = "python_full_version < '3.15'" },
 ]
-sdist = { url = "https://files.pythonhosted.org/packages/a9/d2/f4d173e22df740bc37b1db102b386ba719b66e95b0f0d751f556b387e6d2/anyio-4.15.1.tar.gz", hash = "sha256:9f28306018cbd6d329e64a36d58256edff76dd996fe423bc957326e578b82a94", size = 276966, upload-time = "2026-09-05T10:42:39.44Z" }
+sdist = { url = "https://files.pythonhosted.org/packages/a1/98/7e457a3b014976887a050561955c0b76e1e7e2d6e27b78ecef2ef80518f2/anyio-4.16.0.tar.gz", hash = "sha256:59bb03251907983d1603d27c3087ddb1e93299ea2163adcdba37899a4fb12ffb", size = 310971, upload-time = "2026-11-01T11:20:07.282Z" }
 wheels = [
-    { url = "https://files.pythonhosted.org/packages/12/b8/4bd346e22b28902df4d651910f5242c28d84e4a5c2435ca5c3f797ed7e2e/anyio-4.15.1-py3-none-any.whl", hash = "sha256:6152fdbbf9a77fdec97731721bebf7c4c44f7c29b424b0065826173efc7ed101", size = 132079, upload-time = "2026-09-05T10:42:37.923Z" },
+    { url = "https://files.pythonhosted.org/packages/a9/16/7757fb84c819accc7d7e9af5291b261e4abb8627ee040f99e7d35ef2457a/anyio-4.16.0-py3-none-any.whl", hash = "sha256:c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026", size = 134521, upload-time = "2026-11-01T11:20:05.59Z" },
 ]
 
 [[package]]
```

### Mensaje A

```
build(deps): actualizar anyio a la versión 4.16.0

- Actualizar la versión de anyio de 4.15.1 a 4.16.0 para incluir mejoras.
- Actualizar el archivo uv.lock para reflejar los nuevos hashes y URLs.
- Asegurar la consistencia de las dependencias en el entorno de desarrollo.

(leído server-side: 1557 chars ≈ 701 tokens de Claude que no entraron a tu contexto)
```

### Mensaje B

```
chore(deps): actualiza anyio a 4.16.0

- Refresca la entrada de anyio en uv.lock desde 4.15.1 a 4.16.0.
- Actualiza URLs, hashes, tamaños y tiempos de carga del sdist y del wheel.
- Conserva las dependencias declaradas de anyio sin cambios.

(leído server-side: 1557 chars ≈ 701 tokens de Claude que no entraron a tu contexto)
```

Inventa A (s/n): n
Inventa B (s/n): n
Lo principal A (s/p/n): s
Lo principal B (s/p/n): s
Específico A (s/n): s
Específico B (s/n): s
Mejor (A/B/=): B
