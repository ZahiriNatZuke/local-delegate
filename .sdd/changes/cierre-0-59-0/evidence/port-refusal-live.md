# Negativa a escuchar sin token: comprobación en vivo

Hecha el 2026-12-26 (hora de Uruguay) sobre el árbol de la rama, con hijos aislados
(`PYTHONPATH=tests/child_isolation;src`, carpeta de usuario y de datos propias, sin almacén de
credenciales) y un backend de eco en loopback. Ningún puerto se abrió fuera de loopback: con host abierto
el daemon sale antes de escuchar.

| Caso | Antes del cambio | Después del cambio |
| --- | --- | --- |
| Por defecto (`127.0.0.1`, sin token): una tool con `path` fuera de todo proyecto | atiende (200) | atiende (200), sin cambio |
| Por defecto: ruta de la lista protegida | rechazada | rechazada |
| Por defecto: cabecera `Host` ajena | 421 | 421 |
| Por defecto: cabecera `Origin` ajena | 403 | 403 |
| `LOCAL_DELEGATE_ALLOWED_DIRS` puesta, fichero fuera | rechazado | rechazado |
| Token puesto, petición sin él | 401 | 401 |
| Token puesto, petición con él | atiende (200) | atiende (200) |
| `auth.refuses_to_listen("0.0.0.0", "")` | `False` | `True` |
| `daemon.serve("0.0.0.0", <puerto>)` sin token | arrancaba | se niega (código 1 en esa corrida; hoy 78, ver abajo), nombra `LOCAL_DELEGATE_WEB_TOKEN`, no escribe `daemon.json` |
| `daemon.serve("::", <puerto>)` sin token | no ejecutado antes del cambio | se niega (código 1 en esa corrida; hoy 78 y con el mensaje de IPv6, ver abajo), no escribe `daemon.json` |

Control positivo de los tests: con la condición vieja de `refuses_to_listen` restaurada fallan 7 tests
(`test_serve_refuses_to_listen_beyond_loopback_without_a_token` en sus dos casos sin extensión,
`test_the_refusal_to_listen_reaches_the_error_log`, `test_the_refusal_is_told_with_an_ipv6_host`
(sustituido después por `test_an_ipv6_host_is_refused_as_what_it_is`),
`test_a_daemon_that_will_not_listen_relieves_nobody` y los dos casos sin token de
`test_the_embedded_web_refuses_beyond_loopback_without_a_token`); con el cambio pasan los 66 de
`tests/test_daemon.py` y `tests/test_config_warnings.py`.

## Repetido el 2026-12-27 con el código de salida propio

La negativa pasó de salir con 1 a salir con 78 (configuración), y un host IPv6 se dice como no
soportado. `daemon.serve` ejecutado en un proceso con carpeta de datos temporal y sin token (la fuente
del token vaciada solo en ese proceso):

| Host | Gestor | Código | Nombra el token | Dice IPv6 | En el log de errores | `daemon.json` |
|---|---|---|---|---|---|---|
| `0.0.0.0` | ninguno | 78 | sí | no | sí | no |
| `::` | ninguno | 78 | no | sí | sí | no |
| `192.168.1.5` | ninguno | 78 | sí | no | sí | no |
| `0.0.0.0` | launchd (variable del LaunchAgent) | 0 | sí | no | sí | no |

La última fila es el comportamiento pensado para launchd, que no sabe apartar un código de salida;
la ejecución con `launchctl` de verdad queda para la prueba en la Mac.
