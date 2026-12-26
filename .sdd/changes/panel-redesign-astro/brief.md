# Brief: Rediseño del panel del daemon sobre Astro y Tailwind

## Problem

El panel del daemon (`http://127.0.0.1:9393`) sale entero de una cadena de Python de `web/metrics.py`
(HTML, CSS y unas 1850 líneas de JavaScript incrustadas). Es difícil de cambiar y de probar, carga fuentes
de Google y su aspecto quedó atrás respecto de la web pública, que el 2026-12-25 se rehízo con Astro y
Tailwind (PR #808).

## Desired outcome

Un panel con aspecto nuevo y la información mejor organizada, construido sobre la misma base que la web
(`frontend/`, tokens de `packages/ui`), con una capa de cliente para hablar con la API del daemon, y sin
perder ningún dato de los que hoy enseña (inventario en `research.md`).

## In scope

- App del panel en `frontend/apps/` con Astro y Tailwind, y los tokens compartidos ampliados (tema manual,
  colores de estado y de series).
- Capa de cliente tipada para `/api/*`.
- Servir el panel construido desde `metrics.app`, bajo la misma puerta del puerto.
- Empaquetado: la rueda y el sdist llevan el panel ya construido.
- Tests, scripts de captura y CI adaptados; capturas del README regeneradas.
- Dirección de diseño con Impeccable y revisión final independiente sobre capturas en claro y oscuro.

## Out of scope

- Cambiar rutas o claves de `/api/*` que usan el mod, `doctor` o la CLI.
- La autenticación del puerto, `host_guard` y el contrato de extensiones.
- El panel de la edición para equipos (`/team/dashboard`, otro repo): hereda los tokens más adelante.

## Constraints and risks

- Condiciones fijadas al aceptar el encargo: quien instala desde PyPI no necesita Node; el panel funciona
  sin internet y solo en la máquina; la autenticación del puerto no cambia.
- Sin recursos externos. Textos solo por catálogo, en los dos idiomas.
- El panel es un tablero: sin prosa, lo largo va en diálogos, tipografía cuidada y modo oscuro (rechazo
  del 2026-10-08). Nada en el producto que solo sirva al desarrollador.
- pnpm endurecido, versiones exactas y nota de Socket (≥ 0,7) por dependencia.
- Los estáticos no pueden montarse en `/`: taparían las rutas de las extensiones.
- Riesgos y decisiones abiertas, en `research.md`.

## Open questions

Ninguna abierta. Decididas por Yohan el 2026-12-25 («De acuerdo con todos», sobre estas cuatro
recomendaciones):

- **La salida construida del panel se versiona en el repo**, con un chequeo de CI que confirma que
  coincide con la reconstrucción. Nadie necesita Node para instalar, tampoco desde un clon.
- **Chart.js sigue vendorizado**, con su auditoría actual.
- **Una sola página**, con secciones.
- **Las gráficas salen de los agregados que calcula el servidor**, no de los últimos 5000 eventos.

## Log

<!-- L1 is the original request, verbatim. Redact secrets and personal data (for example an e-mail
address becomes <email redacted>) before recording. Add one short entry per session: where the work
stopped and what remains. -->

- L1 2026-12-25 Original request, verbatim:

  > Y como ya te vas a poner con la web, con eso que te dije, creo que también deberíamos darle una vuelta
  > al dashboard. Aprovechar que hace toda esa revisión para el rediseño de la web, también hacerlo para el
  > dashboard, para intentar darle un look fresco, nuevo, a lo mejor reubicar la información o mostrarla de
  > una mejor manera, y a lo mejor todo esto implementarlo en un framework de front de JavaScript, que a lo
  > mejor puede ser, por ejemplo, Astro, que es así como fácil de implementar, es bastante ligero, es
  > maleable. A lo mejor ahí te da un plus de poder utilizar otras herramientas para que el front quede de
  > una manera más fácil de implementar. Por ejemplo, Astro con Tailwind, y a lo mejor te potencia un poco
  > y lo hace salir, lo sacas un poco más rápido, y a la hora de comunicarse con el backend te queda más
  > sencillo de implementar, por ejemplo, algún tipo de servicio, alguna capa de conectividad de red, y a
  > lo mejor es más escalable y funcional. Tanto el front de la aplicación, que con Astro quedaría brutal,
  > como el dashboard.

- L2 2026-12-25 20:55 (hora de Uruguay) — Cambio abierto con la investigación hecha (`research.md`: cómo
  está hecho hoy el panel, la API que consume, el inventario de contenido, los tests que lo fijan y los
  riesgos). La web pública ya está rehecha y publicada sobre la misma base (PR #808). Sigue: la
  especificación (decidir las preguntas abiertas), el plan y la dirección de diseño con Impeccable. Se
  implementa después de publicar la 0.58.0. Tarjeta del tablero: «Rediseño del panel del daemon con Astro y
  Tailwind».

- L3 2026-12-25 21:00 (hora de Uruguay) — Yohan aprobó las cuatro decisiones de arriba. Sigue la
  especificación.
- L4 2026-12-26 (madrugada, hora de Uruguay) — Publicado en la 0.58.0 (PR #814). Al revisar el panel publicado, Yohan pidió dos ajustes, literales: «los select les falta espacio a la derecha» y «la seccion de maquina yo la moveria del final y la pondria luego de ahorro y antes de equivalente a precio de api» («con esos 2 ajustes estariamos bien»). Están hechos en la rama de la 0.58.1 (PR #821), junto con lo que sacaron los dos jueces del resultado: tests del corte restaurados, guardia de textos ampliada, caché solo con huella, sin `/docs` ni `/redoc`, comprobación del panel desde la rueda en CI, `frame-ancestors 'none'` y README y wiki al día. REQ-002 lleva la enmienda del orden.
