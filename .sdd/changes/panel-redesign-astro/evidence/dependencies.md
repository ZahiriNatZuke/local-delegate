# Dependencias del panel

Fecha: 2026-12-25.

El panel no añade ninguna dependencia nueva al repositorio. Usa las tres que ya usaba la web, en la misma
versión exacta. Notas de Socket consultadas ese día (cadena de suministro / vulnerabilidades / calidad):

| Paquete | Versión | Para qué | Socket |
| --- | --- | --- | --- |
| `astro` | 7.5.3 | Construir la página | 97 / 100 / 88 |
| `tailwindcss` | 4.3.5 | Estilos | 100 / 100 / 83 |
| `@tailwindcss/vite` | 4.3.5 | Conector de Tailwind con la construcción | 99 / 100 / 88 |

- `pnpm-lock.yaml` solo gana la entrada de la app (`frontend/apps/panel`), sin paquetes nuevos.
- Chart.js sigue siendo la copia que el paquete ya lleva en `resources/` (4.5.1 en la 0.58.0, 4.6.4 desde la 0.58.1); no pasa por pnpm.
- Los tests del panel usan `node --test`, sin librería de pruebas.
- Nada de esto llega a quien instala local-delegate: el paquete lleva la página ya construida.
