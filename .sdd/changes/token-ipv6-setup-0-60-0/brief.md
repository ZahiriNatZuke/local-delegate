# Brief: 0.60.0: token también en loopback, IPv6, arranque rápido, instalación interactiva y los dos fallos de la Mac

## Problem

En loopback el daemon sigue sin pedir credencial: otro usuario de la máquina o cualquier reenvío de puerto usa las
tools y lee ficheros con ellas. Codex y opencode solo saben leer el token de una variable en claro. Además: la orden
tarda 1 s en decir su versión, IPv6 no funciona, el backend puede quedar abierto a la red sin que nadie lo diga, no hay
instalación que pregunte, y la prueba en la Mac dejó dos fallos (#826 y #827).

## Desired outcome

Una 0.60.0 lista para publicar, en un solo PR, con las seis tarjetas que no necesitan modelos, la del token en claro
(menos su delegación real) y los dos issues de la Mac.

## In scope

- Tarjetas del Project 3: arranque rápido, `LLAMASWAP_LISTEN`, IPv6, token en loopback, token en claro, instalación
  interactiva, entorno `pypi` limitado a `v*` (solo se prepara: se aplica al publicar).
- Issues #826 y #827, y `service status` diciendo si el daemon está en marcha.
- El cierre sin commitear de `cierre-0-59-0`.

## Out of scope

- Piloto de citas, delegación real con Codex y opencode y publicación: los decide el dueño aparte.
- Cargar modelos locales: el dueño apagó el MCP para no cargar la PC.
- Rust, aplicación de escritorio, afinidad sin base.

## Constraints and risks

- Incompatible: un daemon que pide token deja en 401 a quien no lo mande. La migración es parte del trabajo.
- Un solo PR y una sola versión. Publicar necesita el visto bueno del dueño.
- Sin dependencias nuevas. Ningún secreto en logs, argumentos ni ficheros abiertos a otros.
- El daemon real de esta PC no se reinicia con la rama sin comprobar antes en uno aislado.

## Open questions

- Ninguna que bloquee. `LLAMASWAP_LISTEN`: la tarjeta deja elegir entre avisar y negarse; se avisa, porque negarse
  dejaría sin backend a quien lo comparte a propósito en su red.

## Log

<!-- L1 is the original request, verbatim. Redact secrets and personal data (for example an e-mail
address becomes <email redacted>) before recording. Add one short entry per session: where the work
stopped and what remains. -->

- L1 2026-12-27 Original request, verbatim:

  > bueno ya deshabilite el mcp, trabaja todas las que no necesiten del mcp, y las que queden pues ya veremos cuando las trabajamos, recuerda mover las tareas del board de github, adelante
