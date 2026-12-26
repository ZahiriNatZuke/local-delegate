**Español** · [English](Team-edition.en.md)

# Edición para equipos

**En desarrollo, sin fecha ni precio publicados.** Si te interesa, escribe en los
[issues del repositorio](https://github.com/ZahiriNatZuke/local-delegate/issues).

## Qué es

Un paquete aparte, de código cerrado y licencia comercial, que se instala junto al núcleo. El núcleo
`local-delegate` sigue siendo MIT y completo para una persona: la edición para equipos se apoya en sus
[puntos de extensión](Extensions.md).

## Qué añade

- Un token por persona o por máquina, que se puede emitir y revocar.
- Un registro de auditoría encadenado, que se puede verificar.
- Políticas de «esto nunca sale» sobre ficheros.
- Un panel del equipo con uso y ahorro por persona y por proyecto.
- Despliegue del servidor del equipo con Docker Compose, y `team join` en cada máquina.
- Licencia que se comprueba sin conexión.

## Cómo se reparte

| Dónde | Qué hace |
|---|---|
| Cada máquina | Conserva su daemon local, que es el que lee los ficheros y aplica las políticas |
| Servidor del equipo | Da el backend con GPU, emite y revoca los tokens y recibe las filas de uso, sin el contenido |

## Condiciones y límites

Gratis hasta 5 usuarios.

No incluye inicio de sesión único (SSO), gestión de una flota de GPU ni redacción de datos personales.
