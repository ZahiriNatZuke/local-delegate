# Research: Cierre de la 0.59.0: puerto sin token, textos y pendientes

## Current behavior

- **Puerto sin token.** `web/auth.py:531` (`refuses_to_listen`) solo se niega fuera de loopback sin token si
  una extensión exige la puerta (`extensions.load().gate_required`). Sin extensión, `daemon._serve`
  (`daemon.py:748`, `:759`) y la web del modo stdio (`web/metrics.py:1917`) escuchan igual; `local_status`
  (`server.py:12428`) y `doctor` (`checks.py:4009`) solo avisan. `SECURITY.md:41` ya lo describe como
  superficie conocida.
- **Entrada de desarrollo.** `python -m local_delegate.web.metrics` (`web/metrics.py:1930-1949`) se niega
  fuera de loopback solo si no hay token; con token sirve la aplicación sin la puerta del puerto ni la
  guarda de `Host` (el comentario de `metrics.py:1345` lo reconoce).
- **Orden de las comprobaciones.** `daemon._port_available` (`daemon.py:497`) usa `AF_INET`: con un host
  IPv6 falla antes de llegar a la negativa y el mensaje es «puerto ocupado». En `_serve`, relevar a un
  daemon colgado (`daemon.py:729`) ocurre antes de la negativa.
- **Token.** El daemon decide con `token_source.daemon_token()` (entorno y almacén); `local_status` y
  `doctor` miran `web_token()`, que en Windows lee además el registro (`token_source.py:139`).
- **`update`.** `update.restart_daemon` (`update.py:1303`) para el daemon y espera al nuevo; si no sube
  dice `install.update.daemon_down` sin causa. El log de errores del daemon está acotado
  (`RotatingFileHandler`, `daemon.py:138`), así que un servicio que reintenta no lo hace crecer.
- **Comprobado por ejecución el 2026-12-26** con un daemon aislado del árbol (0.58.2), solo en loopback: sin
  token el puerto atiende a quien llega; la lista de rutas protegidas rechaza; un `Host` ajeno da 421 y un
  `Origin` ajeno 403; con `LOCAL_DELEGATE_ALLOWED_DIRS` se rechaza lo de fuera; con token, 401 sin él.
  `refuses_to_listen("0.0.0.0", "")` da `False`.
- **Sitio.** El titular y su descripción están en `frontend/apps/site/src/content/home.ts` (`hero_h1`,
  `hero_prop`, `up_k`, `r_total_k`, es y en) y `components/HomeHead.astro`; la imagen para compartir
  (`public/og-image.png`, fuente `og-image.src.html`) lleva dibujados el titular, «a la nube», «tu modelo
  local» y «en tu máquina». `tests/test_site.py:344` fija qué resalta el titular. `home.ts` (`p_note`)
  dice que la medición de control está pendiente, y ya se hizo (60 corridas, en el CHANGELOG).
- **Panel.** 13 textos de `resources/i18n/{es,en}/panel.json` atribuyen a Claude el contexto conservado
  (`kpi.saved.*`, `images.*`, `foot.tokens`, `cost.*`, `help.body_html`, `kpi.cost.tip*`). La conversión a
  tokens usa densidades de Claude y el precio solo se calcula para clientes de Claude.
- **Issue 825.** Un resumen de 76 KB por stdio con citas apagadas y carpeta de datos nueva pasa de 7 min
  con trozos que se vuelven a dividir; por el daemon tarda 67 s. Cambian tres variables a la vez. Los
  parámetros por rol quedan descartados: la carpeta real no tiene ninguno para `long`.
- **Plan ante incidentes.** `docs/trust/incident-response.md:24` y `:130` listan como carencias que nadie
  sustituye al mantenedor y que una etiqueta `v*` publica sin aprobación ni regla de etiquetas. El repo
  tiene un solo ruleset (`protect-main`, de ramas). `publish.yml:22` se dispara con `v*`; la etiqueta la
  crea `scripts/release.py` con `gh release create` y la credencial del dueño.
- **CodeQL.** Cero alertas abiertas en `main` y en la referencia del PR 824 (consulta del 2026-12-26).

## Impact map

| Area | Current responsibility | Expected impact | Evidence |
| --- | --- | --- | --- |
| `web/auth.py`, `daemon.py`, `web/metrics.py`, `update.py` | Decidir si el puerto se abre y decir por qué no | Negarse siempre fuera de loopback sin token; la entrada de desarrollo, siempre fuera de loopback | `web/auth.py:531`, `daemon.py:690`, `web/metrics.py:1933` |
| `server.py` (`_describe_config_warnings`), `checks.py` | Avisos de configuración | Decir que no se escucha, y avisar de escuchar fuera sin carpetas permitidas | `server.py:12420`, `checks.py:4003` |
| `resources/i18n/{es,en}/{cli,doctor,mcp}.json` | Textos de esos avisos | Textos nuevos en los dos idiomas | claves `*.refuse_open_host`, `*.warn.host`, `*.config_warnings.host` |
| `SECURITY*.md`, `docs/wiki/{Daemon,Architecture,Configuration,Security,Integration-install,Troubleshooting}*`, `README*.md`, `docs/trust/vsaq.md` | Documentar el puerto | Decir el comportamiento nuevo | `SECURITY.md:41`, `Daemon.md:168-175` |
| `frontend/apps/site`, `tests/test_site.py`, `README*`, `pyproject.toml`, fichas del plugin | Eslogan y textos | Frases que valen con modelo local o de pago aparte | `home.ts:23`, `HomeHead.astro:6` |
| `resources/i18n/{es,en}/panel.json` y el panel | Textos del ahorro | No atribuir a Claude lo que vale para cualquier cliente | 13 claves |
| `server.py` (troceo y reintentos de `local_summarize`) | Resumen por trozos | Según la causa del issue 825 | issue 825 |
| `docs/trust/*` | Plan y cuestionario | Compromisos decididos | `incident-response.md:19-24`, `:130` |
| Reglas del repositorio | Protección de `main` | Regla para etiquetas `v*` | `gh api repos/…/rulesets` |

## Existing conventions

- Textos de salida en español e inglés, con control bilingüe en los tests de documentación.
- Código, comentarios y nombres en inglés.
- Una protección se mira en la puerta, en las tools propias y en el camino de error.
- Los daemons hijos de los tests no leen el almacén de credenciales real (`tests/child_isolation`).
- Lo visual se comprueba con capturas en claro y en oscuro.
- Una versión toca CHANGELOG, README y `docs/wiki/`; suite completa después de `bump_version.py`.

## Dependencies and integrations

- Sin dependencias nuevas.
- El repo `local-delegate-team` arranca el daemon con una extensión que ya exige la puerta: no cambia.
- La Mac del dueño llega al daemon de la PC con token; el daemon de esta PC escucha en `127.0.0.1`.

## Risks and unknowns

- Confirmado: instalaciones que publican en la red local sin token dejan de arrancar hasta poner uno.
- Supuesto por validar: que ningún test ni flujo de CI arranque un daemon fuera de loopback sin token.
- Sin aclarar: la causa del issue 825; se investiga variable por variable con el backend real.
- Queda sin cubrir, a sabiendas: otro usuario de la misma máquina y un proxy delante de loopback (tarjeta
  del token también en loopback).
