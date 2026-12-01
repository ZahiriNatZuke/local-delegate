# T82 — Envíos fuera del repo (2026-12-01)

Todo enviado con la cuenta de `gh` (ZahiriNatZuke); sin correo ni datos personales en los textos.

| Destino | Regla | Estado |
|---|---|---|
| karanb192/awesome-claude-code-mods (catálogo de mods; activo, 1113 estrellas) | PR con una línea en `data/seeds.txt`, orden alfabético sin distinguir mayúsculas; no se añade a README | **PR enviado**: https://github.com/karanb192/awesome-claude-code-mods/pull/615 (check `scan` pendiente al escribir esto; valida que el seed clone y que el mod pase) |
| punkpeye/awesome-mcp-servers (la lista principal, 98 k estrellas) | PR en README, categoría y orden alfabético, y **enlace de vuelta (backlink) a la ficha de glama.ai en el README del proyecto o su web**, comprobado antes de mezclar | **Retenido**: la ficha de Glama existe (https://glama.ai/mcp/servers/ZahiriNatZuke/local-delegate) pero el README no tiene el enlace ni la insignia, y no se toca el repo. Pendiente de la sesión principal |
| hesreallyhim/awesome-claude-code (59 k estrellas) | Solo por el formulario web de issues (usar `gh` arriesga una restricción) | **Para el usuario** |
| Directorio de plugins de Claude Code (anthropics/claude-plugins-official) | Solo en https://claude.ai/directory/manage; los PR no se miran | **Para el usuario** (pasa a T41) |
| cline/mcp-marketplace | Issue con formulario; exige logo 400x400 por URL y marcar «he probado que Cline instala el servidor solo con el README» | **No enviado**: esa prueba no está hecha y no se puede afirmar. El repo no tiene commits desde junio de 2025 aunque sigue recibiendo issues. Logo listo: https://raw.githubusercontent.com/ZahiriNatZuke/local-delegate/main/docs/launch/icon/local-delegate-400.png |
| wong2/awesome-mcp-servers | «We do not accept PRs»; solo https://mcpservers.org/submit | **Para el usuario** (formulario web) |
| ComposioHQ/awesome-claude-plugins, ccplugins/awesome-claude-code-plugins | Piden una carpeta de plugin dentro de su repo (copiar código), no una línea | Descartado |
| jqueryscript/awesome-claude-code | Lista ordenada por estrellas, guía de contribución «en construcción» | Descartado |
| appcypher/awesome-mcp-servers | Archivado | Descartado |

## Para la sesión principal / el usuario

1. Si se quiere entrar en punkpeye/awesome-mcp-servers: añadir en el README del proyecto el enlace o insignia a la ficha de Glama (PR propio en local-delegate) y luego abrir el PR con la línea de `docs/launch/awesome-prs.md` bajo la categoría que corresponda (p. ej. «Developer Tools» o «Other Tools and Integrations», en orden alfabético), anotando el backlink en la descripción.
2. Formularios web: mcpservers.org/submit, formulario de issues de hesreallyhim, claude.ai/directory/manage.
3. Cline: tras probar la instalación desde el README, abrir el issue con la plantilla `[Server Submission]`.
4. Vigilar el check del PR #615 (si el seed no valida porque el mod está en `src/.../claude-plugin/local-delegate`, ajustar según lo que diga el mantenedor).

## Después (sesión principal, 2026-12-01)

- Enlace a la ficha de Glama añadido al README (PR #754, mezclado).
- PR a punkpeye/awesome-mcp-servers enviado: https://github.com/punkpeye/awesome-mcp-servers/pull/21314
