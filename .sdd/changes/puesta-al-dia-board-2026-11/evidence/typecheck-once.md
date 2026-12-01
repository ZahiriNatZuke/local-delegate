# Pasada única del comprobador de tipos (T70, REQ-092)

Herramienta: `basedpyright 1.40.2` (basada en pyright 1.1.414), lanzada con `uvx`, sin añadirla a
`pyproject.toml` como dependencia (decisión 26 de `decisiones.md`). Python 3.11 (el mínimo del
proyecto), entorno con las dependencias instaladas (`uv sync --group dev --all-extras`) para que los
imports se resuelvan.

Comando exacto:

```
uvx basedpyright@1.40.2 --pythonpath <python del entorno> src/
```

Configuración mínima (`[tool.basedpyright]` en `pyproject.toml`): `include = ["src"]`,
`pythonVersion = "3.11"`, `typeCheckingMode = "standard"`.

baseline-errors: 15

## Recuento antes y después

| Paso | Modo | Errores | Avisos |
| --- | --- | --- | --- |
| Primera pasada, sin configuración ni entorno | `recommended` (por defecto) | 1148 | 10449 |
| Con la configuración y el entorno | `standard` | 262 | 0 |
| Tras los arreglos (commits `20d09386` y `9f9daabf` de la rama `wt/t70`) | `standard` | 15 | 0 |

Se eligió `standard` y no el `recommended` por defecto: el segundo mide sobre todo ruido de
anotaciones ausentes (`reportUnknown*`, `reportAny`, `reportMissingTypeArgument`: unos 9000 avisos)
que no son defectos y que no se arreglan «sin cambiar el comportamiento» en una pasada. `standard`
deja los errores reales de tipos (opcionales sin comprobar, argumentos incompatibles, nombres
posiblemente sin asignar).

Por regla, antes (262) y después (15):

| Regla | Antes | Después |
| --- | --- | --- |
| `reportOptionalMemberAccess` | 82 | 0 |
| `reportArgumentType` | 74 | 0 |
| `reportAttributeAccessIssue` | 22 | 1 |
| `reportOptionalCall` | 20 | 0 |
| `reportPossiblyUnboundVariable` | 18 | 0 |
| `reportInvalidTypeForm` | 9 | 9 |
| `reportOperatorIssue` | 8 | 1 |
| `reportReturnType` | 7 | 0 |
| `reportOptionalOperand` | 7 | 1 |
| `reportCallIssue` | 5 | 0 |
| `reportRedeclaration` | 3 | 2 |
| `reportOptionalSubscript` | 3 | 0 |
| `reportAssignmentType` | 2 | 1 |
| `reportIndexIssue` | 1 | 0 |
| `reportGeneralTypeIssues` | 1 | 0 |

## Cómo se arregló (sin cambiar el comportamiento)

Solo anotaciones, `cast(...)`, `TypeGuard`, variables locales para estrechar un opcional y un par de
comentarios `# pyright: ignore[...]` con su motivo. Ningún cambio de lógica. Patrones:

- Importación opcional (`yaml = None` si falta el extra): `yaml: Any = _yaml` en `residency.py` y
  `llamaswap_config.py` (los tests que ponen `yaml` a `None` siguen funcionando).
- Campos que `__post_init__` rellena siempre (`runner`, `sleep`, `clock`, `daemon_status` de
  `update.Options`): tipados como ya asignados, con el ignore y su motivo.
- Estrechamientos que el programa garantiza y la herramienta no ve (`re.Match` tras una comprobación
  previa, un opcional ya descartado más arriba): `cast(...)` o una variable local.
- Anotaciones demasiado estrechas (`dict` donde se admite `Mapping`, `float` donde se pasa un
  `httpx2.Timeout`, `object` donde el código ya comprobó el tipo): ampliadas.
- `TypeGuard` en `quota._is_number`, `quota.well_formed`, `remote_turn._small_count`,
  `hook_common._valid_project_path` y `hook_common.is_project_hash`.
- El hook `hook_common.py` cambió solo en anotaciones; `bump_version.py --boundaries` da OK.

## Lo que queda (15) y por qué

| Dónde | Hallazgo | Motivo |
| --- | --- | --- |
| `update.py` (9: líneas 299, 322, 1335, 1342) | `Variable not allowed in type expression` por `checks.Check` y `checks.Result` | `checks = import_module(...)` es deliberado: evita el ciclo `update` y `checks` que marca CodeQL (`py/cyclic-import`). Importarlo bajo `TYPE_CHECKING` arriesga esa alerta, que bloquea `main`. Falso positivo asumido. |
| `server.py:6426` | Parámetro `build_reduce` oculto por la función local del mismo nombre | Patrón «valor por defecto que se rellena si es `None`»; renombrarlo cambia la firma pública con nombre. |
| `server.py:11154` (2) | `check_lines` declarado dos veces y `None` no asignable | Misma variable con `None` o con una función según `numbered`; arreglarlo es reordenar la lógica. |
| `codex_reads.py:370` | `__version__` desconocido | `version.py` lo genera el sistema de construcción (hatch) y no está en el árbol. Falso positivo. |
| `checks.py:3102` y `3107` (2) | `month < first_month` y `now - cost._instant(...)` con `None` | Posible defecto real: `recompute._log_files` devuelve mes `None` para el log legado (`LOCAL_DELEGATE_LOG` fijo) y `_instant` devuelve `None` con una fecha ilegible; en ambos casos hoy daría `TypeError`. No se toca porque cambia el comportamiento: queda anotado para decidir. |

## Cómo repetirlo

```
uv sync --group dev --all-extras
uvx basedpyright@1.40.2 --pythonpath .venv/bin/python src/     # Windows: .venv/Scripts/python.exe
```

El workflow `.github/workflows/typecheck.yml` lo corre en cada PR, escribe el recuento en el resumen
del paso y lo compara con `baseline-errors` de este fichero. Siempre sale con 0: no bloquea y no
está en `ci.yml`, ni en `EXPECTED_JOBS`, ni en el ruleset.
