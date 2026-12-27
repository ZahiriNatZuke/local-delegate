# Textos del panel que nombran a Claude (REQ-010, T6)

Rutas relativas a `src/local_delegate/` salvo que se diga otra cosa. Las claves son de
`resources/i18n/{es,en}/panel.json`.

## Qué calcula el programa

- **Densidades (caracteres por token) solo de Claude:** `resources/data/density.json` (familias `new` y
  `previous`, medidas con modelos Claude), `cost.py:159-175`. Una fila sin modelo, y toda fila de Codex
  (`cost.py:192-194`), usa el modelo de respaldo `claude-opus-5-5` (`cost.py:30`, `cost.py:162`).
- **Única conversión a tokens:** `server.py:2137-2159` (`claude_tokens`), usada por `_accounting`
  (`server.py:2186`) y su espejo `frontend/apps/panel/src/lib/accounting.ts:17`. Se aplica a las filas de
  **cualquier** cliente: el contexto conservado incluye Codex y OpenCode, estimado con densidades de Claude.
- **Precio en dólares solo con Claude:** `valuation.py:61-66` y `valuation.py:114-139`. Fuera quedan las
  pruebas y los dos clientes de `attribution.py:44-49` (`codex-mcp-client`, `local-delegate-codex-read`),
  por `attribution.py:765-776`, `cost.py:281-282` y `valuation.py:203-206`.
- **OpenCode no estaba en esa lista** al empezar la tarea: sus delegaciones se valoraban a precio de
  Claude, con el modelo de respaldo. Se corrigió en esta misma versión (ver «Después de la entrega»,
  abajo): hoy se excluye como Codex.
- **Imágenes sin tokens para nadie:** `cost.py:164-166`, `valuation.py:381-394`.

## Decisión por clave

| Clave | Decisión | Motivo | Código |
|---|---|---|---|
| `panel.label.client.claude-ai` | conserva | Nombre del cliente. | `frontend/apps/panel/src/lib/labels.ts:11` |
| `panel.label.client.claude-code` | conserva | Nombre del cliente. | `frontend/apps/panel/src/lib/labels.ts:11` |
| `panel.label.client.claude-desktop` | conserva | Nombre del cliente. | `frontend/apps/panel/src/lib/labels.ts:11` |
| `panel.kpi.saved.stayed` | cambia: «tu asistente» | La cifra suma todos los clientes. | `server.py:2186`, `web/metrics.py:516-524` |
| `panel.kpi.saved.came_back` | cambia: «tu asistente» | Igual. | `server.py:2186`, `web/metrics.py:516-524` |
| `panel.kpi.saved.tip` | cambia; sigue nombrando a Claude | El contexto es el del asistente; los tokens se estiman con densidades de Claude. | `server.py:2137-2159`, `cost.py:159-175` |
| `panel.kpi.cost.tip` | cambia: «tu asistente» | Son tokens del modelo local, de ningún asistente. | `server.py:2240-2253` |
| `panel.kpi.cost.tip_backend` | cambia: «tu asistente» | Igual con un backend de pago. | `server.py:2240-2253` |
| `panel.images.returned` | cambia: «tu asistente» | Caracteres devueltos a cualquier cliente. | `valuation.py:381-394` |
| `panel.images.line` | cambia: «tu asistente» | Igual. | `valuation.py:381-394` |
| `panel.images.no_tokens` | cambia: sin nombrar a nadie | No hay cifra de tokens de imagen para ningún cliente. | `cost.py:164-166` |
| `panel.foot.tokens` | cambia; sigue nombrando a Claude | Densidades de Claude, aplicadas a todos los clientes. | `cost.py:159-175`, `cost.py:194` |
| `panel.cost.title` | cambia: ahora nombra a Claude | La cifra en dólares solo existe a precio de Claude y el título no lo decía. | `valuation.py:114-139` |
| `panel.quota.title` | cambia: ahora nombra a Claude | La cuota solo se calcula para la suscripción de Claude y el título no lo decía. | `web/metrics.py:828`, `web/metrics.py:842-860` |
| `panel.cost.valued_hint` | conserva | Son tokens de Claude y solo de las delegaciones con precio. | `valuation.py:103-111`, `valuation.py:203-206` |
| `panel.cost.line.counterfactual` | conserva | La comparación de precio es «Claude lo lee con Read». | `valuation.py:114-139` |
| `panel.cost.line.coverage` | cambia: «pruebas y Codex» (después, «pruebas, Codex y OpenCode») | Es lo que se excluye de verdad; «clientes que no son Claude» daba por excluido a OpenCode. | `attribution.py:44-49`, `attribution.py:765-776` |
| `panel.help.body_html` | cambia; sigue nombrando a Claude | La ventana de contexto es la del asistente; las densidades son de Claude. | `server.py:2137-2159` |

## Lista cerrada

Solo pueden nombrar a Claude (la comprueba `tests/test_panel_texts_clients.py`):
`panel.label.client.claude-ai`, `panel.label.client.claude-code`, `panel.label.client.claude-desktop`,
`panel.kpi.saved.tip`, `panel.foot.tokens`, `panel.cost.title`, `panel.cost.valued_hint`,
`panel.cost.line.counterfactual`, `panel.help.body_html`, `panel.quota.title`.

## Añadido por la sesión principal tras la entrega

- La entrega señaló que OpenCode se valoraba a precio de la API de Claude: `attribution.NON_CLAUDE_CLIENTS`
  solo tenía los dos clientes de Codex. Ahora `attribution.non_claude_reason` aparta también todo cliente
  cuyo nombre lleve `opencode`, y `panel.cost.line.coverage` dice «(pruebas, Codex y OpenCode)». El nombre
  con que se presenta el cliente MCP de OpenCode no se comprobó contra una sesión real (no está instalado en
  esta PC): por eso la regla busca la marca dentro del nombre y no un nombre exacto.
- `panel.label.client.opencode` («OpenCode») entra en los dos idiomas y en la lista `KNOWN.client` de
  `frontend/apps/panel/src/lib/labels.ts`; el panel construido se regeneró con `scripts/build_panel.py`.
