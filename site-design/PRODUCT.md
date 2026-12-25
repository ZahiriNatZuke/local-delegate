# Product

<!-- impeccable:product-schema 1 -->

<!-- Escrito sin ronda de preguntas: sale del encargo del dueño, de la web anterior y del README.
     Lo marcado como «inferido» no está confirmado. -->

## Platform

web

## Stack

Astro y Tailwind, por decisión del dueño (2026-12-25), con la misma base para el panel más adelante. Es un
workspace de pnpm en `frontend/`: `apps/site` es la web y `packages/ui`, los tokens compartidos. La salida
es estática; `scripts/build_site.py` le pone la versión y GitHub Pages la sirve bajo `/local-delegate/`.

## Users

Personas que programan a diario con un agente de código (Claude Code, Codex) bajo una suscripción con
cuota, y que ya tienen o quieren tener un modelo corriendo en su propia GPU. Llegan desde GitHub, PyPI o
un enlace compartido y deciden en un par de minutos si lo instalan (inferido).

## Product Purpose

Servidor MCP que delega los pasos mecánicos (resumir, clasificar, extraer, mensajes de commit) a un
modelo local, para guardar la cuota y el contexto del modelo grande para lo difícil.

## Positioning

El servidor lee el fichero en la propia máquina con `path=`: el contenido nunca entra en la ventana del
agente, solo vuelve el resultado.

## Operating Context

Terminal, Claude Code y Codex; backends llama-swap, Ollama, LM Studio, vLLM o cualquier endpoint
compatible con OpenAI. Panel de ahorro en `127.0.0.1:9393`.

## Capabilities and Constraints

- Once tools `local_*`; instalación en dos comandos; `doctor` para diagnosticar.
- Gratuito, licencia MIT; Windows, macOS y Linux.
- La página principal es bilingüe (español servido, inglés en cliente); servicios tiene una por idioma.
- La versión nunca se escribe a mano: marcador `__LD_VERSION__`.

## Brand Commitments

- Nombre `local-delegate`, en minúsculas, y su marca (corchetes y punta de flecha, verde `#10b981`).
- El color de la vía local significa solo «tu máquina»: nunca resalta la nube ni marca estados de la UI.
- Voz directa, concreta y sin exagerar.
- Prohibido por el dueño: GIF, vídeo, demos animadas o simuladas, y bucles que se repiten solos.

## Evidence on Hand

- 27 de 30 mensajes de commit preferidos a ciegas; 10 de 11 explicaciones de código correctas. Cada cifra
  con su fuente enlazada.
- El recibo mensual es volumen de ejemplo, no una medición, y así se dice.
- No hay cifra publicada de porcentaje de cuota ahorrada, ni clientes, ni testimonios.

## Accessibility & Inclusion

Contraste AA, teclado, `prefers-reduced-motion`, claro y oscuro según el sistema, legible sin JavaScript.
