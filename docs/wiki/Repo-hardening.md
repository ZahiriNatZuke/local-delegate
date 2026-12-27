**Español** · [English](Repo-hardening.en.md)

# Configuración del repositorio

`local-delegate` es un paquete público que se instala con `uvx` y publica en PyPI: quien lo
usa confía en que lo que hay en `main` es lo que se publicó. Esta página recoge la
configuración mínima que sostiene esa confianza, separada en lo que vive **en el repo** (y por
tanto se revisa en un PR) y lo que solo existe en los **ajustes de GitHub**.

## En el repo

| Archivo | Qué aporta |
|---|---|
| `.github/workflows/ci.yml` | tests, ruff, formato, build y pruebas del panel y escaneo de secretos en cada PR. `permissions: contents: read` (mínimo privilegio) |
| `scripts/ci_gate.py` | el job `ci-gate`: da el veredicto del run mirando los **steps** de cada job, para que un job que GitHub deja sin cerrar no bloquee un merge |
| `.github/workflows/codeql.yml` | análisis estático de seguridad (semanal + en cada PR) |
| `.github/workflows/publish.yml` | publicación por OIDC/Trusted Publishing: **sin tokens en secrets**. `permissions: {}` global, ampliado solo en el job |
| `.github/workflows/price-watcher.yml` | cada lunes compara la tabla oficial de precios y el artículo de límites de uso con los del repo, y abre un PR si cambian. **Único workflow con permisos de escritura** (ver [Vigilante de precios y límites](#vigilante-de-precios-y-límites)) |
| `.github/dependabot.yml` | PRs semanales de dependencias Python, de GitHub Actions y de los paquetes npm del frontend web (`/frontend`) |
| `.github/CODEOWNERS` | asignación automática de revisión |
| `SECURITY.md` | canal privado de reporte y superficie a tener en cuenta |
| `.pre-commit-config.yaml` | gitleaks + ruff antes de cada commit local |

### Cuando un job dice `in_progress` y no avanza

Pasó **tres veces en dos días** (PRs #77, #86 y #88): `test (windows-latest)` se quedó en
`in_progress` y bloqueó el merge —1954 s, 651 s y 10+ min— mientras GitHub Status decía «All
Systems Operational».

**Antes de culpar al código, mira los *steps*, no el reloj:**

```bash
gh api repos/ZahiriNatZuke/local-delegate/actions/jobs/<job-id> \
  --jq '{status, completed_at, pasos: [.steps[] | {name, conclusion}]}'
```

Las dos veces salió lo mismo: **todos los pasos en `success`, incluido `Complete job`**, con
`completed_at: null`. O sea, el runner terminó en ~86 s y lo que falta es que GitHub cierre el
job. **El reloj de la interfaz cuenta desde el encolado y no distingue «tarda» de «terminó y nadie
lo marcó».**

Se descartó por ejecución la causa que primero se sospecha en Windows —un proceso hijo huérfano
reteniendo los handles del job—: la suite corrida en Windows no deja ni un proceso vivo.

Qué hacer: `gh run cancel <run-id>` y luego `gh run rerun <run-id>`. Ojo, **el estado va con
retraso en las dos direcciones**: la cancelación puede tardar en verse, y `gh run rerun --job`
responde «cannot be rerun» mientras el job siga `in_progress`.

### `timeout-minutes` sí actúa, y su firma son 30 minutos (20 hasta el 2026-11-23, 13 hasta el 2026-10-13)

> **Revisado el 2026-11-23** (SDD ci-root-cause). Los tests `real_io` corren en un paso propio, en
> serie, después del paralelo; eso suma ~3 min en Windows, que ya iba por 8 de máximo. El job `test`
> tiene que superar la suma de los límites de sus pasos (10 + 8 + 6 = 24): sube a 25 y la firma pasa
> a **25 + 5 = 30:00**.

> **Revisado el 2026-10-13.** La suite ya tardaba ~5 min en Windows y el límite de 5 del paso
> cortó tres corridas sin ningún test fallido. El paso sube a 10 y el job a 15, así que la firma
> pasa a **15 + 5 = 20:00**. La medición de abajo es de cuando el límite del job era 8.

> **Corregido el 2026-07-31.** Aquí ponía que `timeout-minutes` «no dispara», deducido de ver el
> job más de 10 minutos vivo con el límite en 8 (PR #88). Era un diagnóstico falso: lo que se
> estaba viendo era el **periodo de gracia**.

Lo que lo tumba son los tres runs `cancelled` de `main` de ese día (`30652987094`, `30654961990`,
`30660878897`):

- los tres murieron a los **13:00 exactos** desde el inicio del job;
- y con **estados internos distintos** — dos con `Tests (pytest)` todavía `in_progress`, uno con
  **todos** los pasos en `success`, `Complete job` incluido (el fantasma puro).

Trece minutos clavados con tres estados distintos solo lo explica un temporizador. Y **13 = 8 del
límite + los 5 minutos de gracia** que GitHub da al runner para atender la cancelación antes de
matarlo a la fuerza. De ahí que la conclusión sea `cancelled` y no `timed_out`.

**Cómo se lee un `cancelled` de este repo, entonces:**

| Lo que ves | Qué es |
|---|---|
| `cancelled` en `main`, job de ~30:00, resto en `success` | El cuelgue conocido de GitHub. **No hay avería.** No bloquea nada: en un push a `main` no hay merge esperando |
| `cancelled` en un PR | Lo mismo, pero ahí sí bloquearía. Lo resuelve `ci-gate`, que da el veredicto por los pasos en segundos |
| `failure` en el paso `Tests (pytest)` a los ~10 min | Eso **sí** es nuestro: el límite propio del paso, que corta un pytest colgado y deja log |

El límite del paso se añadió por lo segundo que enseñó la medición: en dos de los tres casos quien
seguía corriendo era **pytest**, no el runner. Ahí un límite de paso corta pronto y con log, en vez
de arrastrar treinta minutos que además acaban sin log (`BlobNotFound`).

Los números están atados en `tests/test_ci_gate.py`: si alguien cambia el límite, el test exige que
el texto que explica la firma se actualice. Un comentario no falla nunca por su cuenta, y este ya
estuvo equivocado una vez.

**Es un problema conocido de GitHub y sin solución oficial** — ver la
[discusión #161434](https://github.com/orgs/community/discussions/161434), con el mismo síntoma
exacto (job en `success`, estado que nunca llega al PR, merge bloqueado) y sin más respuesta que
la del bot.

### El gate que lo resuelve

Desde este cambio, `ci.yml` declara un job **`ci-gate`** (`scripts/ci_gate.py`) que consulta
`GET /actions/runs/{id}/jobs` y decide por los **steps** de cada job, no por su estado agregado.
Como los steps sí terminan, un run cuyos runners llegaron todos al final se puede mergear aunque
GitHub deje uno sin cerrar. Y un step fallido **sigue bloqueando**.

Su regla, y el orden importa:

| Estado del job | Veredicto |
|---|---|
| `conclusion` `success` o `skipped` | OK |
| `conclusion` `cancelled` en una pata `(macos-latest)`, **sin runner asignado y sin ningún paso ejecutado** | OK **con aviso**: GitHub no le dio máquina |
| `conclusion` cualquier otra | **falla**, sin esperar al resto |
| sin `conclusion`, con algún step concluido en algo que no sea `success`/`skipped` | **falla** |
| sin `conclusion`, y el **último step listado es `Complete job` en `success`** | OK — el job fantasma |
| el resto | sigue esperando, hasta 40 min |

Tres detalles que no son cosméticos:

- **El criterio es el nombre del último step, nunca contar**: comprobado contra la API, la
  numeración salta (un job de Windows lista los pasos 1-5 y luego 9-11).
- **Los steps malos se miran ANTES que el fantasma.** Cuando un step falla, GitHub cierra el job con
  su `Complete job` en `success` igualmente; al revés, esto sería un falso verde de manual.
- **El plazo de 40 min cubre cola + ejecución**, que no es lo que mide `timeout-minutes`. Con el
  plazo ajustado a la ejecución, un job que espere runner daría fallo estando todo bien.

- **El job sin máquina no es un fallo** (SDD ci-root-cause). Del 2026-11-03 al 2026-11-23, 71 jobs
  de macOS salieron `cancelled` sin runner (`runner_id` y `runner_name` vacíos, `steps: []`): 31 de
  los 90 rojos del gate. Ahí no corrió nada del repo; el gate lo da por bueno, lo nombra en el
  informe y deja un `::warning::`. Basta un runner asignado o un paso ejecutado para que un
  `cancelled` vuelva a fallar, y `timed_out` falla siempre. `scripts/check_main.py`, en cambio, sí
  lo lista: tras mezclar se mira todo lo que no está en verde en `main`. macOS se sigue exigiendo cuando corre. Solo se perdona a macOS: si Ubuntu o Windows salen así, el PR no se probó y el gate falla.

`needs` + `if: always()`, que es el patrón habitual, **no sirve**: `needs` espera a que el job
*termine*, que es justo lo que no pasa. El gate corre en paralelo y hace polling.

El gate **solo lee** (`actions: read`). La otra vía era automatizar `cancel` + `rerun`, y se
descartó porque pedía `actions: write`, contra el mínimo privilegio del repo.

**Qué deja de estar cubierto, dicho claro:**

- `test (windows-latest)` **ya no se exige por nombre** en el ruleset. Lo cubre el gate. Los otros
  contextos siguen exigiéndose por su cuenta: si el gate tuviera un defecto, se desprotege un
  job, no todos.
- `test (macos-latest)` **tampoco**, desde el 2026-11-23: cuando GitHub no le da máquina, el job sale
  `cancelled` sin pasos y exigirlo por nombre bloqueaba el merge aunque el gate lo diera por bueno
  con aviso. El gate lo sigue exigiendo cuando sí corre.
- **`install-smoke` pasa a bloquear de hecho**, cosa que antes no hacía, porque está en la lista de
  jobs que el gate espera. Fue una decisión, no un efecto colateral, y tiene su pero: ese job
  depende de PyPI en vivo, así que **un índice degradado bloqueará PRs sin que nada esté roto**.
- Si el **gate mismo** se colgara así, volveríamos al remedio manual. Corre en Ubuntu, donde el
  fallo no se ha observado, pero no hay garantía.
- `Complete job` es un nombre que pone GitHub. Si lo renombraran, el gate dejaría de reconocer al
  fantasma y esperaría hasta agotar el plazo: degrada al comportamiento de antes, **nunca a un falso
  verde**.

### Qué corre dónde, y por qué el CI no da rojos sin fallo de código

El análisis de 400 corridas (2026-11-03 a 2026-11-23) dio cinco causas de rojo que no eran el
código. Cada una tiene ahora su regla, no un parche por test:

| Causa | Regla | Dónde |
|---|---|---|
| macOS cancelado sin runner (31 rojos del gate) | el gate lo da por bueno con aviso | `scripts/ci_gate.py` |
| Topes en segundos o en CPU bajo `-n auto`; `process_time` de Windows a saltos de 15,6 ms (~28) | coste = crecimiento entre dos tamaños con `tests/perf.py` y `@pytest.mark.perf`, en el job `perf` (Ubuntu, sin `-n`, un reintento) | `tests/perf.py`, `tests/test_timing_marker_guard.py` |
| Daemons, sockets y plazos reales (12) | `@pytest.mark.real_io`: paso propio en los tres sistemas, en serie, un reintento (`scripts/ci_pytest_retry.sh`) | `ci.yml`, `tests/timing_scan.py` |
| pwsh de la imagen que aborta al arrancar | salto con su versión y aviso en la guarda de shells | `tests/completion_shells.py` |
| Huellas, versión de la captura, nombres, catálogo (17) | `scripts/check_local.py` en pre-commit; `bump_version.py X` regenera huellas y capturas; `release.py` no publica sin ellas | `.pre-commit-config.yaml` |

La descarga del navegador de Playwright se reintenta (`scripts/ci_retry.sh`, 3 intentos de 60 s),
como ya se reintentaba apt.

**Después de mezclar**, `uv run python scripts/check_main.py`: los checks del último commit de
`main` que no estén en verde y las **alertas abiertas de CodeQL en `main`**, que no salen en los
hilos de ningún PR (así pasaron días abiertas las #228 y #231).

`ci.yml` declara además `concurrency`, para que un push nuevo a una rama de trabajo cancele el run
anterior — en `main` no, porque ahí el run es el registro de que ese estado pasó el CI.

## En los ajustes de GitHub

No se pueden versionar, así que van en un script idempotente:

```bash
./scripts/setup_repo_security.sh --dry-run   # enseña cada llamada
./scripts/setup_repo_security.sh             # aplica
```

Aplica:

- **Regla sobre la rama por defecto** (`~DEFAULT_BRANCH`, así sigue a la rama y no a su nombre):
  exige PR, prohíbe `force-push` y el borrado, exige la CI en verde con la rama al día, y no deja
  mergear con hilos de revisión sin resolver. Solo squash merge.
- **`code_scanning`**: que el job de CodeQL acabe en verde no basta —puede terminar bien habiendo
  encontrado una alerta—, así que la regla mira las alertas. Se omite con `--no-code-scanning`.
- **Secret scanning** con *push protection*: GitHub rechaza el push que contenga un secreto.
- **Dependabot**: alertas de vulnerabilidades y parches de seguridad automáticos.
- **Private vulnerability reporting**: el canal que anuncia `SECURITY.md`.
- **Ajustes de merge**: solo squash, borrado automático de la rama, auto-merge disponible.

### Usarlo en otro repositorio

Los checks requeridos son los nombres de los jobs de *su* CI, así que se pasan por parámetro:

```bash
./scripts/setup_repo_security.sh --repo OWNER/REPO \
  --checks "Lint, typecheck and unit tests|End-to-end tests" --no-code-scanning
```

El separador es `|` y no la coma **a propósito**: los nombres de job llevan comas
(`Lint, typecheck and unit tests`) y paréntesis (`test (ubuntu-latest)`) con toda naturalidad.
`--check "X"` es la forma repetible para nombres con cualquier cosa rara.

**Antes de aplicar, el script comprueba que alguien reporta cada check pedido** y aborta si no.
Es el error más caro de este script: un check exigido que nadie publica —una errata, un job
renombrado, una matriz que cambió— deja **todos** los PR esperando para siempre. La comprobación
mira la rama por defecto y el PR más reciente, y consulta *check-runs* **y** *commit statuses*:
Actions publica lo primero, pero integraciones como Vercel publican lo segundo. Con
`--skip-verify` se salta, para el caso de un repo cuyo CI todavía no ha corrido nunca.

### Dos decisiones que no son las de por defecto

**Cero aprobaciones requeridas.** Con un único mantenedor, exigir una aprobación bloquea el
repositorio: no puedes aprobar tu propio PR. La barrera que sí aporta aquí es *"todo entra por
un PR con la CI en verde"*, no el conteo de revisiones. Cuando haya más gente:
`./scripts/setup_repo_security.sh --reviews 1`.

**Sin bypass de administrador.** Si el dueño puede saltarse la regla sin darse cuenta, la regla
no protege del descuido — que es exactamente el riesgo en un repo de una persona. Si en algún
momento necesitas la vía de escape: `--admin-bypass`.

### Etiquetas de versión: solo el administrador

El ruleset `protect-release-tags` (activo desde el 2026-12-26) impide **crear, mover y borrar**
etiquetas `v*` a quien no sea administrador del repositorio. Una etiqueta `v*` es lo que dispara
`publish.yml`, así que quien no es administrador (un colaborador, un workflow con el token del
repositorio) no puede crearla. `scripts/release.py` la crea con la credencial del dueño
(`gh release create`), que sí puede. No lo cierra todo: una credencial del propio administrador
sigue pudiendo.

El entorno `pypi` solo admite despliegues desde etiquetas `v*`, y el publicador de confianza de PyPI exige
ese entorno y `publish.yml`: una rama con un workflow cambiado no puede publicar. En PyPI no queda ningún
token de API que sirva para subir el paquete.

```bash
gh api repos/ZahiriNatZuke/local-delegate/environments/pypi/deployment-branch-policies   # `v*`, tipo `tag`
```

```bash
gh api repos/ZahiriNatZuke/local-delegate/rulesets          # ver su id y que está `active`
# Si bloquea una publicación legítima: desactivar, publicar y volver a activar.
gh api -X PUT repos/ZahiriNatZuke/local-delegate/rulesets/<id> -f enforcement=disabled
gh api -X PUT repos/ZahiriNatZuke/local-delegate/rulesets/<id> -f enforcement=active
```

No lo pruebes creando una etiqueta `v*` de verdad: publicaría. La aprobación manual del entorno
`pypi` sigue sin ponerse (abajo).

### Lo que queda a mano

- **Environment `pypi`**: *required reviewers*, para que una etiqueta creada por error no publique sin
  confirmación (*Settings → Environments → pypi*). Con un solo administrador se aprobaría a sí mismo.
- **Settings → Actions**: *Workflow permissions* en **read-only** y desmarcar *Allow GitHub
  Actions to create and approve pull requests*.

## Política de techos de major en las dependencias

Quien instala desde PyPI **resuelve libre y para siempre**: el wheel publicado es inmutable, así que
un major nuevo de una dependencia puede tumbar instalaciones de una versión que llevaba meses
funcionando. Pasó de verdad: `mcp` 2.0.0 salió el 2026-07-28 y dejó la 0.12.1 —ya publicada— muerta
en el import, con el cliente viendo solo `MCP error -32000: Connection closed`.

**`install-smoke` no puede cubrir eso.** Resuelve con `--resolution highest`, sí, pero **cuando corre
el CI** y contra lo que exista en PyPI ese día. El CI de la 0.12.1 pasó en verde porque `mcp` 2.0.0
todavía no existía. Un techo declarado, en cambio, viaja **dentro del wheel** y sigue protegiendo
después de publicar. No son alternativas: `install-smoke` protege hacia atrás y el techo hacia
adelante.

### El criterio

Un techo se pone donde **protege de verdad** y donde el fallo sería **silencioso**. Las dos
condiciones a la vez:

1. **La dependencia está en el camino de import de arranque** — si rompe, el proceso muere antes de
   hablar MCP y el cliente no puede distinguirlo de un problema de conexión.
2. **Su versionado tiene major real.** En `0.x` la ruptura llega por *minor*, así que un `<1` es
   decorativo: da cobertura aparente sin cambiar nada.

| Dependencia | Techo | Por qué |
|---|---|---|
| `mcp` | **sí** | arranque + major real; es la que ya nos costó un incidente |
| `platformdirs` | **sí** | arranque (vía `config.py`) + major real |
| `filelock` | **sí** | arranque + major real |
| `httpx` | no | `0.x`, y **sale del proyecto** con la migración a `mcp` 2.x (su sustituto `httpx2` sí lo lleva, con major real) |
| `fastapi` | no | `0.x` **y** fuera del arranque: `web/metrics.py` entra por import perezoso |
| `uvicorn` | no | `0.x`; **sí** se carga al arrancar, pero lo arrastra el SDK (`mcp` → `sse_starlette`), no este paquete: quien gobierna esa compatibilidad es `sse-starlette`, que ni declaramos |

**El techo se sube, no se quita.** Cuando salga un major nuevo se adopta en un cambio propio, con la
suite y `install-smoke` en verde. Retirarlo «porque molesta» es volver al estado que produjo el
incidente.

### Alcance: solo dependencias directas

Esta política **no cubre el árbol transitivo**, y conviene tenerlo claro para no confiarse. Un
ejemplo real: `starlette` saltó de `0.x` a `1.3.1` arrastrada por un **minor** de `fastapi`, cambió
la preferencia de `TestClient` de `httpx` a `httpx2` y dejó un `DeprecationWarning` en la suite
durante semanas. Ningún techo de este `pyproject.toml` lo habría evitado. Lo mismo vale para
`sse_starlette`, `pydantic`, `anyio` o `httpcore`, que entran por `mcp` y `fastapi` — y de las que
`sse_starlette` está **en el camino de arranque**.

**La excepción es de seguridad, no de compatibilidad.** Una transitiva se declara cuando hace falta
un **suelo** que el wheel lleve consigo: desde la 0.31.1, `anyio>=4.14.2,<5`, porque por debajo
arrastra GHSA-82r6-8w77-94w6 (crítica: suplantación de certificado TLS por la codificación IDNA 2003
del nombre de host), GHSA-3w57-8xmc-8v26 y GHSA-5p39-cfhj-2xmp. Subir `uv.lock` arregla el CI, pero no
a quien instala desde PyPI. El techo acompaña por el criterio de arriba: `anyio` está en el camino de
arranque (la importa el SDK) y su versionado tiene major real.
Con el mismo razonamiento, `opentelemetry-api>=1.45.1,<2` (la traen `mcp` y `fastapi`): hasta la
1.45.0 arrastra GHSA-xcq7-p3pf-p88h (alerta 26 de Dependabot, media: parseo de `tracestate` sin
límite), y el SDK la importa al arrancar (`mcp/shared/_otel.py`).

Lo que cubre el resto: `install-smoke` por detección, los PRs semanales de Dependabot con el CI
detrás, y `uv.lock` para desarrollo y CI (que **no** protege a quien instala desde PyPI).

### Lo que cuesta

1. **Adoptar un major nuevo exige publicar una versión.** Con `scripts/release.py` es un comando.
2. **Un techo olvidado envejece en silencio.** `install-smoke` no avisa: resuelve *dentro* del rango
   declarado, así que un techo viejo le parece correcto. Lo que vigila esto son los PRs de
   Dependabot; si alguna vez deja de proponer subidas de rango, hace falta otra salvaguarda.
3. **Puede chocar con otras dependencias** del entorno de quien instala. Riesgo bajo: el modo
   recomendado es `uvx`, que aísla por herramienta, y un choque de resolución es un error visible,
   no un fallo mudo.

### La premisa que hay que vigilar

Que `fastapi` no lleve techo depende de que `web/metrics.py` y `daemon.py` sigan entrando por import
**perezoso**. Un refactor que los suba al nivel de módulo invalidaría la política sin que nadie se
diera cuenta, así que hay un test que lo fija
(`tests/test_core.py::test_importing_the_package_does_not_pull_in_its_own_web_stack`): corre en un
subproceso limpio y falla apuntando a esta página.

## Vigilancia del JavaScript vendorizado

La política de arriba cubre lo que se **declara** en `pyproject.toml`. `resources/vendor/` es
justo lo contrario: 205 KB de Chart.js dentro del repositorio que **ninguna herramienta mira**.
Dependabot solo ve manifiestos, CodeQL analiza el Python y Socket cubre dependencias declaradas
— un blob no es ninguna de esas cosas. Hasta este cambio no había ni un hash registrado: modificar
ese fichero no dejaba rastro, y un CVE publicado mañana no avisaba a nadie.

Vendorizar sigue siendo correcto (el dashboard tiene que funcionar sin internet). Lo que faltaba
era el proceso que lo vigile:

| Pieza | Qué aporta |
|---|---|
| `src/local_delegate/resources/vendor/vendor.json` | manifiesto: nombre, versión, ecosistema, origen, licencia y **SHA-256** de cada fichero. Fuente de verdad de la versión. Viaja en el wheel, así que quien instala puede comprobar qué lleva |
| `scripts/check_vendor.py` | la comprobación. **Solo stdlib**: es herramienta de CI, no puede engordar el árbol de quien instala |
| `.github/workflows/vendor-audit.yml` | lo corre en cada PR/push a `main` **y** en un cron semanal |
| `.gitattributes` | `-text` sobre `resources/vendor/`: git no puede tocarle un byte al contenido vendorizado |

**Lo del `.gitattributes` no es un detalle.** Con `core.autocrlf=true` —el valor por defecto de Git
for Windows, y el del runner `windows-latest`— git convierte los LF del blob en CRLF al hacer
checkout: 205 139 bytes en vez de 205 125 y el hash deja de cuadrar **sin que nadie haya tocado
nada**. Peor: un wheel construido en esa máquina llevaría un JavaScript distinto del que se publica
desde Linux. Se descubrió porque el CI de Windows lo cazó mientras Ubuntu y macOS pasaban en verde,
y por eso hay un test que fija ese `-text`. Si algún día el hash falla solo en Windows, la causa es
esa y el propio script lo dice en la salida.

### Qué rompe el CI y qué solo avisa

El criterio es que **lo que puede poner un job en rojo tiene que ser determinista**:

| Comprobación | Efecto | Por qué |
|---|---|---|
| El sha256 del fichero no coincide con el manifiesto | **falla** | offline, sin red: siempre fiable |
| Falta un fichero declarado, o hay uno en `vendor/` sin declarar | **falla** | un vendorizado no declarado es el punto ciego que esto cierra |
| OSV.dev reporta una vulnerabilidad de la versión declarada | **falla** | es un problema real |
| npm publicó una versión más nueva | avisa | que alguien publique algo no es un fallo de este repo |
| OSV o npm no responden, o responden algo ininteligible | avisa | un servicio ajeno caído no puede bloquear PRs legítimos — la lección ya anotada sobre `install-smoke` |

El cron semanal no es adorno: **los CVE se publican cuando les toca, no cuando hay PRs**. Un repo
tranquilo no se enteraría nunca.

**Límite conocido, no resuelto:** un aviso dentro de un job verde no lo lee nadie — es exactamente
así como Chart.js llegó a estar dos minors atrasado sin que nadie se enterara. Se mitiga escribiendo
el informe al *summary* del job (`GITHUB_STEP_SUMMARY`), que se ve sin abrir la corrida. No se crean
issues automáticos: sería alcance nuevo.

El job **no** se exige como check requerido en la protección de rama, por la misma razón que
`install-smoke`: depende de servicios en vivo.

### Cómo actualizar el vendorizado

Que sea tarea repetible y no arqueología. Este procedimiento **está ejecutado**, no imaginado: es el
que se siguió para subir Chart.js de 4.4.1 a 4.5.1. Con Chart.js como ejemplo, para subir a `X.Y.Z`:

```bash
# 1. Bajar el TARBALL OFICIAL de npm, no un CDN. Un CDN puede transformar lo que sirve, y de
#    hecho lo hace (ver la trampa del banner, abajo). El tarball es la fuente canónica.
curl -sL https://registry.npmjs.org/chart.js/-/chart.js-X.Y.Z.tgz -o /tmp/chart.tgz

# 2. Sacar el dist, calcular su hash y comprobar la licencia — que también cambia.
python - <<'PY'
import hashlib, tarfile, json
with tarfile.open("/tmp/chart.tgz") as tf:
    blob = tf.extractfile("package/dist/chart.umd.min.js").read()
    lic  = tf.extractfile("package/LICENSE.md").read()
    pkg  = json.loads(tf.extractfile("package/package.json").read())
print(hashlib.sha256(blob).hexdigest(), len(blob), "licencia:", pkg.get("license"))
open("chart.umd.min.js", "wb").write(blob)
open("chart.js-LICENSE.md", "wb").write(lic)   # al subir a 4.5.1 cambió el rango de años
PY

# 3. Mover los dos ficheros a resources/vendor/ y actualizar en vendor.json:
#    `version`, `source`, `sha256`, `bytes` y la nota de procedencia.
# 4. Comprobar. Tiene que decir "está al día" y no avisar de nada:
python scripts/check_vendor.py
# 5. Suite completa: hay tests que leen la versión del manifiesto.
uv run pytest -q
# 6. Abrir el dashboard y mirar que los gráficos siguen pintando (ojo con la caché, abajo).
```

**La trampa del banner de jsDelivr.** Descargar de jsDelivr y comparar el sha256 con el del
manifiesto puede dar **distinto** sin que el fichero esté adulterado: a veces antepone 274 bytes
propios (`/** Skipped minification because the original files appears to be already minified.`). Le
pasó a la 4.4.1 —de ahí que la copia vieja se verificara quitándoselos— y **no** le pasó a la 4.5.1.
Que sea intermitente es justo lo que lo hace traicionero. No confundirlo con el banner **legítimo**
de Chart.js, que empieza por `/*!` y sí forma parte del fichero distribuido. **cdnjs no sirve como
referencia**: distribuye otra minificación. Bajando del tarball no hay nada de esto que sortear, que
es por lo que el procedimiento cambió.

**La caché de 24 h engaña al verificar.** El endpoint sirve el JS con
`Cache-Control: public, max-age=86400`, así que tras actualizar el blob **el navegador sigue
enseñando el viejo**: al comprobar la 4.5.1, `window.Chart.version` seguía diciendo `4.4.1` con el
servidor sirviendo ya los bytes nuevos. Hace falta recarga forzada. Vale también para el usuario que
actualice el paquete: verá los gráficos viejos hasta un día después, lo cual es inofensivo pero
conviene saberlo antes de salir a buscar un bug que no existe.

La comprobación diaria compara contra el **manifiesto**, no contra la red — si no, dependería de un
servicio ajeno y dejaría de ser determinista. La *procedencia* se verifica cuando cambia, es decir
al actualizar la versión, que es lo que documenta el procedimiento de arriba.

## Vigilante de precios y límites

El equivalente a precio de API del panel (ver
[Savings & metrics](Savings-and-metrics.md#coste-equivalente-a-precio-de-api)) sale de una tabla
de precios que viaja **en el paquete** (`src/local_delegate/resources/data/prices.json`): el
panel no usa la red para calcular. Una tabla así se queda vieja en silencio, y por eso hay un
vigilante. Sigue el patrón de `vendor-audit.yml`: workflow propio con cron y un script de **solo
stdlib** (`scripts/price_watcher.py`), sin instalar nada. Es el **único** sitio del proyecto
que usa la red para esto.

| Job | Qué mira | Qué hace si cambia |
|---|---|---|
| `prices` | la tabla «Model pricing» de la página oficial, contra `prices.json` | abre (o actualiza) **un** PR en la rama fija `vigilante/precios` con la tabla nueva y `consulted` = fecha del día. Lista los ids nuevos para revisarlos a mano (los deduce del nombre comercial, porque la página no trae ids); un modelo que desaparece de la página **no** se borra de la tabla, porque los transcripts viejos lo siguen necesitando: el PR lo dice |
| `limits` | el texto del artículo de límites de uso, contra `.github/vigilante/limites-de-uso.txt` | abre un PR en `vigilante/limites` que actualiza ese texto: **el diff es el aviso**, y el cuerpo explica cómo reiniciar la calibración de la cuota (`local-delegate recompute-cost --reset-calibration …`) |

**Falla en voz alta**, nunca como «sin cambios», si la página no responde, si no encuentra la
cabecera de la tabla, si extrae menos de 5 filas o si un precio no se lee como número; en el de
límites, si el texto extraído tiene menos de 500 caracteres o no aparece el título. Un parseo vacío
que pasara por «sin cambios» sería el peor resultado posible: el vigilante callado y la tabla
vieja. Los controles del parseo corren en la suite normal, sin red, con copias guardadas de las dos
páginas en `tests/` y la tabla esperada congelada en el propio test (así el PR del vigilante, que
cambia la del paquete, no los rompe).

**Permisos, y por qué cada uno:**

- `contents: write`. Los commits del PR se crean por la **API de contenidos**, que GitHub firma
  en nombre del bot. Un `git commit` + `push` desde el runner saldría sin firma, y el ruleset de
  `main` lo dejaría `BLOCKED` con el CI entero en verde.
- `pull-requests: write`, para abrir o actualizar el PR y comentar en él.
- `actions: write`. Un PR abierto con `GITHUB_TOKEN` **no** dispara los workflows de
  `pull_request`, así que el ruleset nunca vería sus checks requeridos. El propio vigilante lanza
  por `workflow_dispatch` `ci.yml` y `codeql.yml` sobre la rama del PR (los dos tienen ese
  disparador para esto) y espera a que terminen. Si `main` avanzó, antes actualiza la rama por la
  API («update branch») y vuelve a lanzarlos.

**Queda bloqueado, y la salida es cerrarlo y reabrirlo a mano** (comprobado en GitHub el
2026-10-06, PR de ensayo #236 y #237). Aunque los checks lanzados por `workflow_dispatch` salen en
verde y van ligados al commit, **no entran en el resumen de checks que usa la mezcla**
(`statusCheckRollup`), así que el ruleset no ve sus checks requeridos y el PR queda `BLOCKED` con
todo en verde. El vigilante lo dice en un comentario del PR. Con `gh pr close <n>` y
`gh pr reopen <n>` desde la cuenta del dueño del repo, los workflows de `pull_request` (CI, CodeQL,
auditoría del vendorizado) arrancan solos, sin aprobación manual, y el PR queda `CLEAN`. No era
`require_extra_approval_for_unattributed_changes`: sigue activa y no impidió el `CLEAN`. Si CodeQL
abriera hilos de revisión, `required_review_thread_resolution` obligaría además a resolverlos.
Socket y GitGuardian no son checks requeridos y no bloquean. Se descartó una GitHub App o un token
personal guardados como secreto: para un PR que sale pocas veces al año, no compensan la superficie
de seguridad que añaden.

Con `workflow_dispatch` y la entrada `dry_run` se fuerza un diff inocuo en la rama
`vigilante/ensayo`: una marca `_dry_run` con el id del run, que la carga de la tabla ignora (no se
toca `consulted`, que es la fecha del último cambio real). El PR lleva «[ensayo]» en el título:
sirve para probar el circuito entero en GitHub, y se cierra sin mezclar.

## Qué se publica y qué no

Se publican **dos** artefactos y no son lo mismo. El wheel lo define
`packages = ["src/local_delegate"]` y es lo que instala todo el mundo. El sdist, en cambio, empaqueta
el árbol entero salvo lo que se excluya a mano — y **es el que analizan los auditores de cadena de
suministro**: la URL de las alertas de Socket para este paquete termina en `/tar-gz`.

Confundir los dos costó una alerta real. Se dio por hecho que `scripts/` no se publicaba porque «el
wheel no lo empaqueta», y era cierto; pero el sdist sí lo llevaba, con
`install_claude_code_hooks_macos.sh` dentro: un instalador que bajaba cuatro `.py` de
`raw.githubusercontent.com` y los ejecutaba sin verificar hash ni firma. Socket lo marcó con impacto
0.75 y tenía razón.

El criterio, desde entonces:

| Qué | Wheel | Sdist | Por qué |
|---|---|---|---|
| `src/local_delegate/` | sí | sí | es el paquete |
| `tests/`, `docs/`, `benchmarks/` | no | sí | quien reconstruye el paquete puede querer verificarlo |
| `scripts/` | no | **no** | es el taller: release, bump de versión, canarios, handshake. Nadie que instale lo ejecuta, y publicarlo solo amplía la superficie a auditar |
| `frontend/` | no | **no** | es la fuente de la web pública (Astro): se construye en Pages y no forma parte del paquete |
| `.sdd/`, `.codex/`, `.venv/`, `dist/` | no | no | ruido de trabajo |

**El taller no se publica, pero los tests sí**, y dos de ellos cargan un script del taller
(`test_vendor.py` y `test_bump_version.py`). Se saltan cuando `scripts/` no está — y la condición
mira el **directorio**, nunca el fichero suelto. La diferencia importa: si `scripts/` existe pero el
script no, eso es un borrado accidental y la suite tiene que romperse. Un `skip` condicionado al
fichero convertiría ese borrado en un CI verde, que es justo el fallo contra el que existe el resto
de esta página.

## Convención de ramas

Rama por cambio, con prefijo según lo que hace y un nombre que describa el cambio:

```
feat/<qué-añade>      fix/<qué-arregla>      docs/<qué-documenta>
chore/<mantenimiento> refactor/<qué-reordena>
```

El prefijo del PR y del commit sigue [Conventional Commits](https://www.conventionalcommits.org/es/),
que es lo que alimenta el `CHANGELOG.md`.
