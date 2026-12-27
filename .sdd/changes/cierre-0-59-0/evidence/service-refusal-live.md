# El servicio no relanza un daemon que se niega: prueba real en Linux

Ejecutado el 2026-12-27 (hora de Uruguay) en la distro WSL `Ubuntu-24.04` (systemd 255 como gestor de
usuario, Python 3.12.3), con la rueda construida del árbol de la rama e instalada en un entorno
propio. Servicio de prueba `local-delegate-test-refusal.service` (`LOCAL_DELEGATE_SERVICE_TEST_NAME`),
carpeta de datos y puerto aparte; todo se borró al terminar (unidad, carpeta y entorno) y no quedó
ningún proceso.

Configuración de los casos A y B: `LOCAL_DELEGATE_WEB_HOST=0.0.0.0`, sin token del puerto.

| Caso | Unidad | Resultado de `systemctl --user show` tras 12 s | Negativas en el log |
|---|---|---|---|
| A (control) | La que escribía `service install` antes: `Restart=on-failure` y nada más | `Result=exit-code`, `ExecMainStatus=78`, `NRestarts=5`, `failed` (límite de arranques de systemd) | 5 |
| B | La que escribe ahora: añade `RestartPreventExitStatus=78` | `Result=exit-code`, `ExecMainStatus=78`, `NRestarts=0`, `failed`; el diario dice `status=78/CONFIG`; no se escribe `daemon.json` | 1 |
| C (control) | La de ahora, en `127.0.0.1` | `active (running)`, `/api/daemon` responde 200; tras `kill -9` del proceso: `NRestarts=1`, `active`, pid nuevo | 0 |

`local-delegate doctor` en el caso A dice que el servicio instalado vuelve a arrancar el daemon una y
otra vez y nombra la unidad y `local-delegate service install`; en el caso B no dice nada del servicio.

El caso A es el control positivo: sin la línea nueva, la misma versión del daemon se relanza. El caso
C comprueba que no se perdió la reposición tras un fallo de verdad.

## Sin probar en real

macOS: no hay Mac en esta sesión. El LaunchAgent nuevo (`KeepAlive` con `SuccessfulExit` en falso y
`LOCAL_DELEGATE_SUPERVISOR=launchd`, con el daemon terminando con 0 al negarse) está cubierto por
tests de la definición y del código de salida, no por una ejecución con `launchctl`. Lo prueba el
dueño en su Mac.
