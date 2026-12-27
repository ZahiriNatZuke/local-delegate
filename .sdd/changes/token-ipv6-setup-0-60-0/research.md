# Research: 0.60.0: token también en loopback, IPv6, arranque rápido, instalación interactiva y los dos fallos de la Mac

## Current behavior

- **Arranque.** `entrypoint.py:23` importa `server` arriba. Mediana de 6 en esta PC: `--version` 0,99 s, `install --help`
  1,00 s, `setup --help` 1,01 s, `doctor --help` 1,00 s. `cli` por sí solo no carga ni `mcp` ni `server` (comprobado con
  `sys.modules`). `doctor` sí los carga: `checks.py` importa `daemon` (5 sitios) y `server` (4 sitios) para sondas
  HTTP y funciones puras.
- **Token.** `token_source.daemon_token()` = entorno y, si falta, almacén. `auth.protect` no pone puerta sin token y
  `auth.refuses_to_listen` solo actúa fuera de loopback. `ensure_web_token` ya sabe generar y verificar. En Linux sin
  `secret-tool` no hay almacén (`credential_store.backend()` es `None`).
- **Clientes.** Claude Code: `headersHelper` (`token --header`). Claude Desktop: puente stdio `desktop-bridge`. Codex:
  `bearer_token_env_var`. opencode: `{env:VAR}`. El mod: la variable y, en macOS, el Llavero; en Windows y Linux, solo
  la variable (`mod/common.js`, `token`).
- **IPv6.** `_port_available` (`daemon.py:497`), `metrics.run_in_thread`, `checks._port_taken` y
  `server._port_listening` usan un socket IPv4; las URL se montan sin corchetes en `daemon.py`, `llamaswap_api.py`,
  `install.daemon_mcp_url` y `cli.py`.
- **Backend.** `autostart.ensure_backend` pasa `LLAMASWAP_LISTEN` tal cual; nadie mira si es de loopback.
- **#826.** `update._wait_after_launch` espera 20 s, aconseja reinstalar, descarga el agente y lanza un `serve` suelto;
  `_refusal_cause` solo se mira si después sigue sin responder.
- **#827.** `desktop_config._save` y `_backup` crean ficheros con la umask; `install._atomic_write` sí copia el modo.
- **`setup` sin opciones** imprime la detección y termina.

## Impact map

| Area | Current responsibility | Expected impact | Evidence |
| --- | --- | --- | --- |
| `entrypoint.py`, `checks.py`, `daemon.py`, `server.py` | despacho, diagnóstico, daemon | sondas y funciones puras a módulos hoja | imports citados arriba |
| `token_source.py`, `credential_store.py`, `keychain.py` | leer y guardar el token | respaldo en fichero 0600 y arranque que lo genera | `credential_store.py:316` |
| `web/auth.py`, `web/metrics.py` | puerta del puerto | exigir token también en loopback; entrada del navegador | `auth.py:531` |
| `install.py`, `update.py`, `desktop_config.py` | entradas de los clientes | Codex y opencode por el puente; migración | `install.py:3400-3500` |
| `mod/common.js` | token del mod | pedirlo al programa cuando no hay variable | `common.js:130` |
| `config.py` y quien monta URL | host y puerto | una sola función para URL y familia del socket | `config.py:248` |
| `setup.py`, `cli.py` | preparar modelos | motor JSON y preguntas | `cli.py:677` |

## Existing conventions

- Textos en `i18n` (es y en), nada escrito a mano; código y comentarios nuevos en inglés.
- Los HOME simulados no tocan almacén, registro ni la CLI de los clientes.
- Escritura atómica, copia previa y solo nuestras claves en ficheros ajenos.

## Dependencies and integrations

- Ninguna dependencia nueva. Codex, opencode y Claude Code leen sus ficheros; el Administrador de credenciales, el
  Llavero y `secret-tool` ya están en uso.

## Risks and unknowns

- Confirmado: las sesiones abiertas al actualizar tienen que reconectar el MCP; la cabecera se decide al conectar.
- Supuesto a validar: `omit_tools_from` y los plazos valen igual en Codex para una entrada stdio.
- Supuesto a validar: `serve` puede correr sin sesión de escritorio, donde `secret-tool` existe pero no guarda.
