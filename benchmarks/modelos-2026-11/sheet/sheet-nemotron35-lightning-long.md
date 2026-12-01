# Hoja ciega: 9 pares

Lee cada par y escribe `A`, `B` o `=` (empate) después de `Preferencia:`. Elige la respuesta que diga lo correcto con menos relleno y sin inventar. No hay nombres de modelo en esta hoja.

## Par 1
### Respuesta A
```
Recuentos del log (leídos por programa, mandan sobre el texto): src/local_delegate/benchmark.py 86 (COM812 15, TRY003 8, D102 7, T201 7, EM102 6, D107 5, D101 4, D105 4, D103 4, PLR2004 3, E501 3, TC003 2, EM101 2, PLC0415 2, PLR0913 2, CPY001 1, S603 1, PLW1510 1, D301 1, FBT003 1, RUF036 1, D205 1, D209 1, TRY301 1, C901 1, PLR0912 1, PLR0915 1) | src/local_delegate/agents.py 5 (CPY001 1, TC003 1, COM812 1, D401 1, PLR2004 1) | src/local_delegate/autostart.py 3 (CPY001 1, D401 1, S603 1) | src/local_delegate/__init__.py 1 (CPY001 1) | src/local_delegate/__main__.py 1 (CPY001 1) · por código: COM812 16, TRY003 8, D102 7, T201 7, EM102 6, D107 5, CPY001 5, D101 4, D105 4, D103 4 (y 18 códigos más).

**src/local_delegate/benchmark.py**
* **COM812**: Falta una coma final.
* **TRY003**: Evitar especificar mensajes largos fuera de la clase de excepción.
* **D102**: Falta la cadena de documentación en un método público.
* **D107**: Falta la cadena de documentación en el método `__init__`.
* **D101**: Falta la cadena de documentación en una clase pública.
* **EM102**: La excepción no debe usar un literal de cadena f-string, asigne primero a una variable.
* **D105**: Falta la cadena de documentación en un método mágico.
* **D103**: Falta la cadena de documentación en una función pública.
* **PLR2004**: Se utiliza un valor mágico en una comparación, considere reemplazarlo por una variable constante.
* **T201**: Se encontró una instrucción `print`.
* **EM101**: La excepción no debe usar un literal de cadena, asigne primero a una variable.
* **E501**: La línea es demasiado larga.
* **PLC0415**: La importación debería estar en el nivel superior del archivo.
* **S603**: Llamada a `subprocess`: compruebe la ejecución de entradas no confiables.
* **PLR0913**: Demasiados argumentos en la definición de la función.
* **PLR0912**: Demasiadas ramificaciones.
* **PLR0915**: Demasiadas sentencias.
* **C901**: La función `run_benchmark` es demasiado compleja.
* **D209**: Las comillas de cierre de una cadena de documentación multilínea deberían estar en una línea separada.
* **D205**: Se requiere una línea en blanco entre la línea de resumen y la descripción.
* **PLW1510**: `subprocess.run` sin el argumento `check` explícito.
* **FBT003**: Valor booleano posicional en la llamada a una función.
* **RUF036**: `None` no está al final de la unión de tipos.
* **D301**: Use `r"""` si hay barras invertidas en una cadena de documentación.
* **TRY301**: Abstraiga el `raise` a una función interna.

**src/local_delegate/agents.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.
* **COM812**: Falta una coma final.
* **PLR2004**: Se utiliza un valor mágico en una comparación, considere reemplazarlo por una variable constante.
* **TC003**: Mover la importación de la biblioteca estándar `pathlib.Path` a un bloque de comprobación de tipos.
* **D401**: La primera línea de la cadena de documentación debe estar en modo imperativo.
* **S603**: Llamada a `subprocess`: compruebe la ejecución de entradas no confiables.

**src/local_delegate/autostart.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.
* **D401**: La primera línea de la cadena de documentación debe estar en modo imperativo.
* **S603**: Llamada a `subprocess`: compruebe la ejecución de entradas no confiables.

**src/local_delegate/__init__.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.

**src/local_delegate/__main__.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.

[local-delegate warning: el resumen da otras cifras que el log: «src/local_delegate/agents.py»: S603 (el log no lo tiene en ese fichero); valen los recuentos del programa]

[local-delegate warning: el modelo escribió 423 palabras para max_words=200 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

(leído server-side: 8589 chars ≈ 4473 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
Recuentos del log (leídos por programa, mandan sobre el texto): src/local_delegate/benchmark.py 86 (COM812 15, TRY003 8, D102 7, T201 7, EM102 6, D107 5, D101 4, D105 4, D103 4, PLR2004 3, E501 3, TC003 2, EM101 2, PLC0415 2, PLR0913 2, CPY001 1, S603 1, PLW1510 1, D301 1, FBT003 1, RUF036 1, D205 1, D209 1, TRY301 1, C901 1, PLR0912 1, PLR0915 1) | src/local_delegate/agents.py 5 (CPY001 1, TC003 1, COM812 1, D401 1, PLR2004 1) | src/local_delegate/autostart.py 3 (CPY001 1, D401 1, S603 1) | src/local_delegate/__init__.py 1 (CPY001 1) | src/local_delegate/__main__.py 1 (CPY001 1) · por código: COM812 16, TRY003 8, D102 7, T201 7, EM102 6, D107 5, CPY001 5, D101 4, D105 4, D103 4 (y 18 códigos más).

# Resumen de problemas por archivo

## src/local_delegate/benchmark.py
- **COM812**: 16 apariciones de comas finales faltantes
- **TRY003**: 8 advertencias sobre mensajes largos fuera de la clase de excepción
- **EM102**: 6 advertencias sobre f-strings en excepciones
- **EM101**: 2 advertencias sobre literales de cadena en excepciones
- **D107**: 7 advertencias sobre docstrings faltantes en `__init__`
- **D105**: 4 advertencias sobre docstrings faltantes en métodos mágicos
- **D103**: 4 advertencias sobre docstrings faltantes en funciones públicas
- **D102**: 4 advertencias sobre docstrings faltantes en métodos públicos
- **D101**: 3 advertencias sobre docstrings faltantes en clases públicas
- **TC003**: 3 advertencias sobre importaciones de stdlib en bloques de verificación de tipos
- **PLR2004**: 3 advertencias sobre valores mágicos en comparaciones
- **S603**: 2 advertencias sobre llamadas a subprocess con entrada no confiable
- **D401**: 2 advertencias sobre el imperativo en docstrings
- **PLR0913**: 2 advertencias sobre demasiados argumentos en definiciones de función
- **PLR0912**: 1 advertencia sobre demasiadas ramas
- **PLR0915**: 1 advertencia sobre demasiadas sentencias
- **C901**: 1 advertencia sobre complejidad ciclomática alta
- **T201**: 7 advertencias sobre uso de `print`
- **E501**: 3 advertencias sobre líneas demasiado largas
- **PLC0415**: 2 advertencias sobre imports en nivel de módulo
- **RUF036**: 1 advertencia sobre `None` no al final de la unión de tipos
- **PLW1510**: 1 advertencia sobre `subprocess.run` sin argumento `check` explícito

## src/local_delegate/agents.py
- **CPY001**: 3 advertencias sobre aviso de copyright faltante
- **TC003**: 1 advertencia sobre importación de `pathlib.Path`
- **COM812**: 1 advertencia sobre coma final faltante
- **D401**: 1 advertencia sobre imperativo en docstring

## src/local_delegate/autostart.py
- **CPY001**: 1 advertencia sobre aviso de copyright faltante
- **D401**: 1 advertencia sobre imperativo en docstring
- **S603**: 1 advertencia sobre llamada a subprocess

## src/local_delegate/__init__.py
- **CPY001**: 1 advertencia sobre aviso de copyright faltante

## src/local_delegate/__main__.py
- **CPY001**: 1 advertencia sobre aviso de copyright faltante

[local-delegate warning: el resumen da otras cifras que el log: «src/local_delegate/benchmark.py»: COM812 16 (el log: 15); «src/local_delegate/benchmark.py»: D107 7 (el log: 5); «src/local_delegate/benchmark.py»: D102 4 (el log: 7); «src/local_delegate/benchmark.py»: D101 3 (el log: 4); «src/local_delegate/benchmark.py»: TC003 3 (el log: 2) y 3 más; valen los recuentos del programa]

(leído server-side: 8589 chars ≈ 4473 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): A

## Par 2
### Respuesta A
```
Recuentos del log (leídos por programa, mandan sobre el texto): src/local_delegate/benchmark.py 86 (COM812 15, TRY003 8, D102 7, T201 7, EM102 6, D107 5, D101 4, D105 4, D103 4, PLR2004 3, E501 3, TC003 2, EM101 2, PLC0415 2, PLR0913 2, CPY001 1, S603 1, PLW1510 1, D301 1, FBT003 1, RUF036 1, D205 1, D209 1, TRY301 1, C901 1, PLR0912 1, PLR0915 1) | src/local_delegate/agents.py 5 (CPY001 1, TC003 1, COM812 1, D401 1, PLR2004 1) | src/local_delegate/autostart.py 3 (CPY001 1, D401 1, S603 1) | src/local_delegate/__init__.py 1 (CPY001 1) | src/local_delegate/__main__.py 1 (CPY001 1) · por código: COM812 16, TRY003 8, D102 7, T201 7, EM102 6, D107 5, CPY001 5, D101 4, D105 4, D103 4 (y 18 códigos más).

**src/local_delegate/benchmark.py**
- COM812: 16
- TRY003: 8
- D102: 7
- T201: 7
- EM102: 6
- PLR2004: 5
- D107: 5
- D105: 4
- D103: 4
- D101: 4
- TC003: 3
- E501: 3
- D401: 2
- S603: 2
- EM101: 2
- PLC0415: 2
- PLR0913: 2
- PLW1510: 1
- D301: 1
- FBT003: 1
- RUF036: 1
- D205: 1
- D209: 1
- TRY301: 1
- C901: 1
- PLR0912: 1
- PLR0915: 1

**src/local_delegate/agents.py**
- CPY001: 3
- TC003: 1
- COM812: 1
- D401: 1
- PLR2004: 1

**src/local_delegate/autostart.py**
- CPY001: 1
- D401: 1
- S603: 1

**src/local_delegate/__init__.py**
- CPY001: 1

**src/local_delegate/__main__.py**
- CPY001: 1

[local-delegate warning: el resumen da otras cifras que el log: «src/local_delegate/benchmark.py»: COM812 16 (el log: 15); «src/local_delegate/benchmark.py»: PLR2004 5 (el log: 3); «src/local_delegate/benchmark.py»: TC003 3 (el log: 2); «src/local_delegate/benchmark.py»: D401 (el log no lo tiene en ese fichero); «src/local_delegate/benchmark.py»: S603 2 (el log: 1) y 1 más; valen los recuentos del programa]

(leído server-side: 8589 chars ≈ 4473 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
Recuentos del log (leídos por programa, mandan sobre el texto): src/local_delegate/benchmark.py 86 (COM812 15, TRY003 8, D102 7, T201 7, EM102 6, D107 5, D101 4, D105 4, D103 4, PLR2004 3, E501 3, TC003 2, EM101 2, PLC0415 2, PLR0913 2, CPY001 1, S603 1, PLW1510 1, D301 1, FBT003 1, RUF036 1, D205 1, D209 1, TRY301 1, C901 1, PLR0912 1, PLR0915 1) | src/local_delegate/agents.py 5 (CPY001 1, TC003 1, COM812 1, D401 1, PLR2004 1) | src/local_delegate/autostart.py 3 (CPY001 1, D401 1, S603 1) | src/local_delegate/__init__.py 1 (CPY001 1) | src/local_delegate/__main__.py 1 (CPY001 1) · por código: COM812 16, TRY003 8, D102 7, T201 7, EM102 6, D107 5, CPY001 5, D101 4, D105 4, D103 4 (y 18 códigos más).

**src/local_delegate/__init__.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.

**src/local_delegate/__main__.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.

**src/local_delegate/agents.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.
* **TC003**: Mover la importación de la biblioteca estándar `pathlib.Path` a un bloque de comprobación de tipos.
* **COM812**: Falta la coma final.
* **D401**: La primera línea de la cadena de documentación debe estar en modo imperativo.
* **PLR2004**: Se utiliza un valor mágico en una comparación; considere reemplazar `2` por una variable constante.

**src/local_delegate/autostart.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.
* **D401**: La primera línea de la cadena de documentación debe estar en modo imperativo.
* **S603**: Llamada a `subprocess`: compruebe la ejecución de entradas no confiables.

**src/local_delegate/benchmark.py**
* **COM812**: Falta la coma final.
* **TRY003**: Evite especificar mensajes largos fuera de la clase de excepción.
* **D101**: Falta la cadena de documentación en la clase pública.
* **EM102**: La excepción no debe usar un literal de cadena f; asigne primero a una variable.
* **TC003**: Mover las importaciones de la biblioteca estándar a un bloque de comprobación de tipos.
* **EM101**: La excepción no debe usar un literal de cadena; asigne primero a una variable.
* **PLC0415**: La importación debe estar en el nivel superior del archivo.
* **S603**: Llamada a `subprocess`: compruebe la ejecución de entradas no confiables.
* **PLW1510**: `subprocess.run` sin el argumento `check` explícito.
* **D107**: Falta la cadena de documentación en `__init__`.
* **D105**: Falta la cadena de documentación en el método mágico.
* **D102**: Falta la cadena de documentación en el método público.
* **D301**: Utilice `r"""` si hay barras invertidas en una cadena de documentación.
* **D103**: Falta la cadena de documentación en la función pública.
* **FBT003**: Valor posicional booleano en la llamada a la función.
* **PLR0913**: Demasiados argumentos en la definición de la función.
* **RUF036**: `None` no está al final de la unión de tipos.
* **T201**: Se encontró `print`.
* **D205**: Se requiere una línea en blanco entre la línea de resumen y la descripción.
* **D209**: Las comillas de cierre de una cadena de documentación multilínea deben estar en una línea separada.
* **E501**: Línea demasiado larga.
* **PLR2004**: Se utiliza un valor mágico en una comparación.
* **TRY301**: Abstener el `raise` a una función interna.
* **C901**: `run_benchmark` es demasiado complejo.
* **PLR0912**: Demasiadas ramificaciones.
* **PLR0915**: Demasiadas sentencias.

[local-delegate warning: el modelo escribió 414 palabras para max_words=200 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

(leído server-side: 8589 chars ≈ 4473 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): B

## Par 3
### Respuesta A
```
Recuentos del log (leídos por programa, mandan sobre el texto): src/local_delegate/benchmark.py 86 (COM812 15, TRY003 8, D102 7, T201 7, EM102 6, D107 5, D101 4, D105 4, D103 4, PLR2004 3, E501 3, TC003 2, EM101 2, PLC0415 2, PLR0913 2, CPY001 1, S603 1, PLW1510 1, D301 1, FBT003 1, RUF036 1, D205 1, D209 1, TRY301 1, C901 1, PLR0912 1, PLR0915 1) | src/local_delegate/agents.py 5 (CPY001 1, TC003 1, COM812 1, D401 1, PLR2004 1) | src/local_delegate/autostart.py 3 (CPY001 1, D401 1, S603 1) | src/local_delegate/__init__.py 1 (CPY001 1) | src/local_delegate/__main__.py 1 (CPY001 1) · por código: COM812 16, TRY003 8, D102 7, T201 7, EM102 6, D107 5, CPY001 5, D101 4, D105 4, D103 4 (y 18 códigos más).

src/local_delegate/benchmark.py: COM812 (16 [el programa: 15]), TRY003 (8), D102 (7), T201 (7), EM102 (6), CPY001 (5 [el programa: 1]), D107 (5), PLR2004 (4 [el programa: 3]), D101 (4), D105 (4), D103 (4), D401 (2), S603 (2 [el programa: 1]), EM101 (2), PLC0415 (2), S603 (2), PLR0913 (2), PLR0912 (2 [el programa: 1]), PLR0915 (2 [el programa: 1]), D301 (1), FBT003 (1), RUF036 (1), D205 (1), D209 (1), TRY301 (1), C901 (1), PLW1510 (1)

Resumen: Archivo benchmark.py concentra la mayoría de problemas (COM812, TRY003, D102, T201, EM102, D107, D101, D105, D103, PLR2004, D401, S603, PLC0415, PLW1510, RUF036, D205, D209, TRY301, C901, PLR0913, PLR0912, PLR0915, E501). Archivos __init__.py, __main__.py, agents.py y autostart.py solo reportan CPY001 y algunas reglas puntuales (D401, TC003).

[local-delegate warning: el resumen da otras cifras que el log: «src/local_delegate/benchmark.py»: COM812 16 (el log: 15); «src/local_delegate/benchmark.py»: CPY001 5 (el log: 1); «src/local_delegate/benchmark.py»: PLR2004 4 (el log: 3); «src/local_delegate/benchmark.py»: D401 (el log no lo tiene en ese fichero); «src/local_delegate/benchmark.py»: S603 2 (el log: 1) y 2 más; valen los recuentos del programa]

(leído server-side: 8589 chars ≈ 4473 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
Recuentos del log (leídos por programa, mandan sobre el texto): src/local_delegate/benchmark.py 86 (COM812 15, TRY003 8, D102 7, T201 7, EM102 6, D107 5, D101 4, D105 4, D103 4, PLR2004 3, E501 3, TC003 2, EM101 2, PLC0415 2, PLR0913 2, CPY001 1, S603 1, PLW1510 1, D301 1, FBT003 1, RUF036 1, D205 1, D209 1, TRY301 1, C901 1, PLR0912 1, PLR0915 1) | src/local_delegate/agents.py 5 (CPY001 1, TC003 1, COM812 1, D401 1, PLR2004 1) | src/local_delegate/autostart.py 3 (CPY001 1, D401 1, S603 1) | src/local_delegate/__init__.py 1 (CPY001 1) | src/local_delegate/__main__.py 1 (CPY001 1) · por código: COM812 16, TRY003 8, D102 7, T201 7, EM102 6, D107 5, CPY001 5, D101 4, D105 4, D103 4 (y 18 códigos más).

**src/local_delegate/benchmark.py**
* **COM812**: Falta una coma final.
* **TRY003**: Evitar especificar mensajes largos fuera de la clase de excepción.
* **D102**: Falta la cadena de documentación en un método público.
* **D107**: Falta la cadena de documentación en `__init__`.
* **D101**: Falta la cadena de documentación en una clase pública.
* **EM102**: La excepción no debe usar un literal de cadena f-string, asigne primero a una variable.
* **D105**: Falta la cadena de documentación en un método mágico.
* **D103**: Falta la cadena de documentación en una función pública.
* **T201**: Se encontró un `print`.
* **PLR2004**: Se usó un valor mágico en una comparación, considere reemplazarlo por una variable constante.
* **EM101**: La excepción no debe usar un literal de cadena, asigne primero a una variable.
* **E501**: Línea demasiado larga.
* **PLC0415**: La importación debería estar en el nivel superior del archivo.
* **S603**: Llamada a `subprocess`: compruebe la ejecución de entradas no confiables.
* **PLR0913**: Demasiados argumentos en la definición de la función.
* **PLR0912**: Demasiadas ramificaciones.
* **PLR0915**: Demasiadas sentencias.
* **C901**: La función `run_benchmark` es demasiado compleja.
* **PLW1510**: `subprocess.run` sin el argumento `check` explícito.
* **D209**: Las comillas de cierre de una cadena de documentación multilínea deberían estar en una línea separada.
* **D205**: Se requiere una línea en blanco entre la línea de resumen y la descripción.
* **D301**: Use `r"""` si hay barras invertidas en una cadena de documentación.
* **FBT003**: Valor posicional booleano en la llamada a la función.
* **RUF036**: `None` no está al final de la unión de tipos.
* **TRY301**: Abstraiga el `raise` a una función interna.

**src/local_delegate/agents.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.
* **COM812**: Falta una coma final.
* **TC003**: Mueva la importación de la biblioteca estándar `pathlib.Path` a un bloque de comprobación de tipos.
* **D401**: La primera línea de la cadena de documentación debe estar en modo imperativo.
* **PLR2004**: Se usó un valor mágico en una comparación, considere reemplazarlo por una variable constante.

**src/local_delegate/autostart.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.
* **D401**: La primera línea de la cadena de documentación debe estar en modo imperativo.
* **S603**: Llamada a `subprocess`: compruebe la ejecución de entradas no confiables.

**src/local_delegate/__init__.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.

**src/local_delegate/__main__.py**
* **CPY001**: Falta el aviso de derechos de autor al principio del archivo.

[local-delegate warning: el modelo escribió 406 palabras para max_words=200 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

(leído server-side: 8589 chars ≈ 4473 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): B

## Par 4
### Respuesta A
```
## [0.27.0] - 2026-09-08

### Cambios
La herramienta `local_boilerplate` sufre un cambio importante: ahora escribe directamente en un archivo mediante una ruta absoluta obligatoria y ya no devuelve el código al contexto para ahorrar tokens. Se han implementado validaciones preventivas para evitar errores de escritura y se han actualizado sus anotaciones MCP. Además, el panel ahora contabiliza el ahorro de tokens cuando los resultados se guardan en archivos.

Se han eliminado `output_policy.py`, `output_stats.py`, `emit_updated_input()` y el hook `suggest_lint_summary.py` debido a su baja utilidad o redundancia. Se ha confirmado la existencia del evento `PostToolUseFailure` para comandos Bash fallidos.

### Correcciones
El sistema de reintento de *map-reduce* ahora detecta correctamente los desbordamientos de contexto, independientemente del formato del error, y proporciona mensajes más descriptivos.

## [0.26.0] - 2026-08-18

### Añadido
El comando `doctor` incluye una nueva comprobación, `service.daemon_auth`, para detectar fallos de autenticación entre las entradas MCP y el *daemon*, resolviendo problemas de configuración de tokens.

Datos con su línea:
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «output_stats.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «emit_updated_input» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L43: «PostToolUseFailure» → La última puerta que les quedaba la cerró la medición de `PostToolUseFailure`, el evento que
- L84: «doctor» → - **`doctor` ve cuando una entrada MCP no puede autenticarse contra el daemon.** Check nuevo

(leído server-side: 6952 chars ≈ 3476 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
En la versión 0.27.0, la herramienta `local_boilerplate` cambió su firma para obligar a especificar una ruta absoluta de destino (`target`), dejando de devolver el código generado y en su lugar escribiéndolo en disco y retornando un recibo con la ruta, líneas, caracteres y tokens descartados. Esta modificación busca ahorro de contexto sin depender de que el modelo use el parámetro opcionalmente, validando la ruta y el permiso antes de llamar al backend, no pisando archivos por defecto y asegurando escritura con separador de línea consistente. Además, el panel de control ahora contabiliza el ahorro de tokens cuando la salida se escribe a archivo, sumando los tokens reales reportados por el backend. Se retiraron módulos obsoletos como `output_policy.py`, `output_stats.py` y el hook `suggest_lint_summary.py`, cuyo mecanismo de reescritura de comandos carecía de consumidor y presentaba baja efectividad, quedando declarados en una lista de scripts retirados para su limpieza en instalaciones futuras. En la versión 0.26.0, se añadió al comando `doctor` un chequeo `service.daemon_auth` que detecta entradas MCP sin autenticación contra el daemon, evitando que herramientas desaparezcan silenciosamente en flujos OAuth cuando falta el token, y se corrigió la detección de desborde de contexto en el reintento de map-reduce para que reconozca errores independientemente de mayúsculas y mencione el modelo que falló al agotar los reintentos.

Datos con su línea:
- L1: «0.27.0» → ## [0.27.0] - 2026-09-08
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L17: «destino» → - **Se valida antes de gastar backend.** Ruta relativa, destino que ya existe sin
- L5: «target» → a `local_boilerplate(spec, language, target, overwrite=False)`: `target` es obligatorio y debe
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «output_stats.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L53: «0.26.0» → 0.26.0, así que esta habría sido la primera release en empaquetarlos— pero sí estaban copiados

(leído server-side: 6952 chars ≈ 3476 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): B

## Par 5
### Respuesta A
```
## [0.27.0] - 2026-09-08

### Cambios
La herramienta `local_boilerplate` sufre un cambio radical: ahora escribe directamente en un archivo mediante una ruta absoluta obligatoria y ya no devuelve el código, evitando así el gasto innecesario de tokens en el contexto. Se han implementado validaciones de seguridad para evitar errores de escritura y se han actualizado sus anotaciones MCP. Además, el panel ahora contabiliza el ahorro de tokens cuando los resultados se escriben en archivos.

### Eliminados
Se han retirado `output_policy.py`, `output_stats.py` y `emit_updated_input()` debido a que el cliente ya gestiona la persistencia de salidas grandes. También se eliminó el hook `suggest_lint_summary.py` por su bajísima tasa de acierto. El proceso de instalación ahora limpia estos scripts para evitar archivos huérfanos.

### Corregidos
El sistema de reintento de *map-reduce* ahora detecta correctamente los errores de desbordamiento de contexto, independientemente de la sintaxis del proveedor, y ofrece mensajes más informadores.

## [0.26.0] - 2026-08-18

### Añadidos
El comando `doctor` incluye una nueva comprobación, `service.daemon_auth`, para detectar fallos de autenticación entre las entradas MCP y el daemon, corrigiendo errores previos donde el diagnóstico indicaba que todo funcionaba correctamente a pesar de faltar las cabeceras de autorización.

Datos con su línea:
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «output_stats.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «emit_updated_input» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L84: «doctor» → - **`doctor` ve cuando una entrada MCP no puede autenticarse contra el daemon.** Check nuevo

(leído server-side: 6952 chars ≈ 3476 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
En la versión 0.27.0, la herramienta `local_boilerplate` cambió su firma para obligar a especificar una ruta absoluta de destino (`target`), dejando de devolver el código generado y en su lugar escribiéndolo en disco y devolviendo un recibo con la ruta, líneas, caracteres y tokens descartados. Este diseño busca ahorro de contexto sin depender del cumplimiento del usuario, validando la ruta antes de llamar al backend, no sobrescribiendo por defecto y garantizando escritura con separador de línea Unix y salto final. Además, el panel de control ahora contabiliza el ahorro de tokens cuando la salida se escribe a archivo usando el recuento real del backend. Se retiraron módulos heredados (`output_policy.py`, `output_stats.py`, `emit_updated_input()`) y el hook `suggest_lint_summary.py`, cuya baja efectividad (0,3 % de aciertos) y bajo umbral de activación los hacía innecesarios, integrando su limpieza en la lista de scripts retirados del instalador. En la corrección de errores, el reintento del mapa-redundante ahora detecta adecuadamente los desbordes de contexto independientemente del proveedor o formato del mensaje de error, informando claramente qué modelo se quedó corto y qué parámetros ajustar. En la versión 0.26.0, se añadió al comando `doctor` un chequeo (`service.daemon_auth`) que detecta si las configuraciones de los clientes MCP faltan la cabecera de autorización necesaria para daemon con token, evitando falsos positivos de "todo a punto".

[local-delegate warning: el resumen trae datos que la entrada no contiene tal cual y pueden ser inventados: nombres propios o términos técnicos que la entrada no trae («Unix»); compruébalos contra la fuente antes de usarlos]

Datos con su línea:
- L1: «0.27.0» → ## [0.27.0] - 2026-09-08
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L17: «destino» → - **Se valida antes de gastar backend.** Ruta relativa, destino que ya existe sin
- L5: «target» → a `local_boilerplate(spec, language, target, overwrite=False)`: `target` es obligatorio y debe
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «output_stats.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «emit_updated_input» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de

(leído server-side: 6952 chars ≈ 3476 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): A

## Par 6
### Respuesta A
```
En la versión 0.27.0, la herramienta `local_boilerplate` cambió su firma para obligar a especificar una ruta absoluta de destino (`target`), dejando de devolver el código generado y en su lugar escribiéndolo en disco y retornando un recibo con la ruta, líneas, caracteres y tokens descartados. Esta modificación busca ahorro de contexto sin depender del cumplimiento del usuario, validando la ruta antes de llamar al backend, no sobrescribiendo por defecto y garantizando escritura con separador de línea consistente. Además, el panel de control ahora contabiliza el ahorro de tokens cuando la salida se escribe a archivo, sumando los tokens reales reportados por el backend. Se retiraron módulos obsoletos como `output_policy.py`, `output_stats.py` y el hook `suggest_lint_summary.py`, cuya baja efectividad (0,3 % de aciertos) y la dependencia de permisos los hicieron prescindibles, quedando declarados en una lista de scripts retirados para su limpieza en futuras instalaciones. En la versión 0.26.0, se añadió un check en `doctor` que detecta fallos de autenticación del daemon MCP cuando las entradas HTTP carecen de la cabecera de token necesaria, evitando así la desaparición de las herramientas ante un error 401. Asimismo, se mejoró la detección de desborde de contexto en el reintento del mapa-reduce, ampliando la comparación de errores a mayúsculas, códigos genéricos y presencia de palabras clave, y se ofrece un mensaje claro al agotar los reintentos indicando el modelo fallido y las posibles acciones.

[local-delegate warning: el modelo escribió 229 palabras para max_words=150 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

Datos con su línea:
- L1: «0.27.0» → ## [0.27.0] - 2026-09-08
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L17: «destino» → - **Se valida antes de gastar backend.** Ruta relativa, destino que ya existe sin
- L5: «target» → a `local_boilerplate(spec, language, target, overwrite=False)`: `target` es obligatorio y debe
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «output_stats.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L59: «0,3» → ejecutarlo, y la medición de 21 días de uso real le dio **366 disparos y 1 acierto** (0,3 %), con

(leído server-side: 6952 chars ≈ 3476 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
## [0.27.0] - 2026-09-08

### Cambios
La herramienta `local_boilerplate` sufre un cambio radical: ahora escribe directamente en un archivo mediante una ruta absoluta obligatoria y ya no devuelve el código, evitando así el gasto innecesario de tokens en el contexto. Se han implementado validaciones de seguridad para evitar errores de escritura y se han actualizado sus anotaciones MCP. Además, el panel ahora contabiliza el ahorro de tokens cuando la salida se redirige a un archivo.

Se han eliminado `output_policy.py`, `output_stats.py`, `emit_updated_input()` y el hook `suggest_lint_summary.py` debido a su baja utilidad o riesgos de seguridad. Se ha confirmado la existencia del evento `PostToolUseFailure` para comandos Bash fallidos.

### Correcciones
El mecanismo de reintento de *map-reduce* ahora detecta correctamente los desbordamientos de contexto de forma más robusta y proporciona mensajes de error más descriptivos.

## [0.26.0] - 2026-08-18

### Añadido
El comando `doctor` incluye ahora la comprobación `service.daemon_auth` para verificar la autenticación contra el *daemon*, solucionando problemas donde la falta de cabeceras de autorización impedía el funcionamiento de las herramientas.

Datos con su línea:
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «output_stats.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L37: «emit_updated_input» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L43: «PostToolUseFailure» → La última puerta que les quedaba la cerró la medición de `PostToolUseFailure`, el evento que
- L84: «doctor» → - **`doctor` ve cuando una entrada MCP no puede autenticarse contra el daemon.** Check nuevo

(leído server-side: 6952 chars ≈ 3476 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): A

## Par 7
### Respuesta A
```
Este resumen describe la configuración y funcionamiento de los hooks de delegación para Claude Code. Se recomienda el hook `UserPromptSubmit` como consejo consultivo, mientras que el hook `PreToolUse/Read` permanece experimentado y apagado por defecto debido a avisos ruidosos; el hook `PreToolUse/Bash` fue retirado por falta de efectividad.

Los scripts, escritos en Python puro, se instalan mediante `local-delegate install` y se ubican en `src/local_delegate/resources/hooks/`. El hook `suggest_delegate_prompt.py` detecta intenciones como resumir o traducir y añade un recordatorio corto, ignorando tareas de arquitectura o seguridad. El hook `suggest_delegate_read.py`, desactivado por omisión, se activa con `local-delegate install --enable-read-hook` o la variable `LD_HOOK_READ_ENABLED=1`. Cuando está activo, sugiere delegación para lecturas superiores a 8 KB y recomienda fuertemente `path` para archivos mayores a 100 KB; incluye un modo de bloqueo (`LD_HOOK_READ_BLOQUEAR`) para archivos `.md` o `.txt` grandes, el cual se evita poniendo la variable en `0` o si el backend falla. Por su parte, `suggest_delegate_shell.py` reconoce comandos simples como `cat` para volcar archivos, registrando todas las ejecuciones sin bloquear la mayoría.

Asimismo, `suggest_lint_summary.py` fue retirado el 2026-09-08 por baja efectividad (0,3% de aciertos). La configuración incluye variables de entorno como `LD_HOOK_ENABLED` para activar/desactivar y umbrales de tamaño. La telemetría es opt-in y anónima. Se sugiere un piloto A/B usando la suite `benchmarks/hooks/pilot-prompts.md` para medir adopción y falsos positivos, habiendo mostrado en una prueba del 23 de julio que activar los hooks mejoró la adopción de 83,3% a 100%, aunque con algunos falsos positivos en el hook de Read que llevaron a mantenerlo apagado por defecto.

[local-delegate warning: el modelo escribió 250 palabras para max_words=150 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).
- L9: «src/local_delegate/resources/hooks» → ([`src/local_delegate/resources/hooks/`](../../src/local_delegate/resources/hooks)): Python 3 puro,
- L9: «local_delegate» → ([`src/local_delegate/resources/hooks/`](../../src/local_delegate/resources/hooks)): Python 3 puro,
- L14: «suggest_delegate_prompt.py» → ### `suggest_delegate_prompt.py` — `UserPromptSubmit`
- L20: «suggest_delegate_read.py» → ### `suggest_delegate_read.py` — `PreToolUse`, matcher `Read`
- L27: «LD_HOOK_READ_ENABLED» → - `LD_HOOK_READ_ENABLED=1` en el entorno, para quien lo instale a mano con esta recipe.

(leído server-side: 10319 chars ≈ 5159 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
Este documento detalla la configuración de los hooks de Claude Code para sugerir la delegación de tareas. El hook principal es `UserPromptSubmit` (`suggest_delegate_prompt.py`), que detecta intenciones de resumen o clasificación sin bloquear acciones.

Existen otros componentes: el hook `PreToolUse/Read` (`suggest_delegate_read.py`) es experimental y está desactivado por defecto; permite sugerir transformaciones según el tamaño del archivo (ajustable mediante `LD_HOOK_READ_SUGGEST_KB` y `LD_HOOK_READ_STRONG_KB`). El hook `PreToolUse/Bash` (`suggest_delegate_shell.py`) identifica comandos de lectura de archivos como `cat` o `type`. El hook `suggest_lint_summary.py` ha sido retirado por su baja eficacia.

La instalación se realiza mediante `local-delegate install`. Los scripts son Python puro y se gestionan mediante variables de entorno para la configuración y la telemetría.

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L14: «suggest_delegate_prompt.py» → ### `suggest_delegate_prompt.py` — `UserPromptSubmit`
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L20: «suggest_delegate_read.py» → ### `suggest_delegate_read.py` — `PreToolUse`, matcher `Read`
- L146: «archivo» → La telemetría solo guarda timestamp, evento, categoría, tamaño/banda, la **extensión** del archivo,
- L34: «LD_HOOK_READ_SUGGEST_KB» → - 8-100 KB (`LD_HOOK_READ_SUGGEST_KB`): sugerencia si se necesita una transformación global.
- L35: «LD_HOOK_READ_STRONG_KB» → - más de 100 KB (`LD_HOOK_READ_STRONG_KB`): recomendación fuerte de `path`.
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).

(leído server-side: 10319 chars ≈ 5159 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): A

## Par 8
### Respuesta A
```
Este documento detalla los hooks de Claude Code diseñados para sugerir la delegación de tareas. El hook principal es `UserPromptSubmit` (`suggest_delegate_prompt.py`), que detecta intenciones mecánicas como resumir o traducir, omitiendo tareas de arquitectura o seguridad.

Existen otros componentes: el hook `PreToolUse/Read` (`suggest_delegate_read.py`) está apagado por defecto y funciona mediante umbrales de tamaño (8 KB para sugerencias y 100 KB para recomendaciones fuertes); permite bloquear lecturas de archivos de texto grandes mediante `LD_HOOK_READ_BLOQUEAR`. El hook `PreToolUse/Bash` (`suggest_delegate_shell.py`) identifica comandos simples de volcado de archivos. El hook `suggest_lint_summary.py` ha sido retirado por su baja eficacia.

La instalación se realiza con `local-delegate install`. La configuración se gestiona mediante variables de entorno y el archivo `settings.json`. El sistema incluye telemetría para mejorar la precisión de las sugerencias.

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L14: «suggest_delegate_prompt.py» → ### `suggest_delegate_prompt.py` — `UserPromptSubmit`
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L20: «suggest_delegate_read.py» → ### `suggest_delegate_read.py` — `PreToolUse`, matcher `Read`
- L38: «tamaño» → registradas, este hook callaba por tamaño 24 veces y **las 24 eran documentación**, 17 de ellas
- L34: «100» → - 8-100 KB (`LD_HOOK_READ_SUGGEST_KB`): sugerencia si se necesita una transformación global.
- L44: «LD_HOOK_READ_BLOQUEAR» → #### El bloqueo (`LD_HOOK_READ_BLOQUEAR`, apagado por defecto)
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).

(leído server-side: 10319 chars ≈ 5159 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
Este resumen describe la implementación de hooks de Claude Code para sugerir delegación de tareas. Se recomienda el hook `UserPromptSubmit`, mientras que el hook `PreToolUse/Read` está desactivado por defecto debido a avisos ruidosos en tareas de arquitectura. El hook `PreToolUse/Bash` fue retirado por falta de efectividad. Los scripts, escritos en Python puro, se instalan mediante `local-delegate install` y se ubican en `src/local_delegate/resources/hooks/`.

El funcionamiento varía según el hook: `suggest_delegate_prompt.py` detecta intenciones como resumir o traducir y añade un recordatorio corto; `suggest_delegate_read.py`, cuando está activado (por `--enable-read-hook` o variable de entorno), sugiere delegación para lecturas superiores a 8 KB, con un umbral fuerte en 100 KB, y puede bloquear lecturas completas de documentos grandes si está activada la variable `LD_HOOK_READ_BLOQUEAR`. Por el contrario, `suggest_lint_summary.py` fue retirado el 2026-09-08 tras una medición que mostró solo un acierto cada 366 disparos, considerándose ineficaz.

La configuración se gestiona mediante variables de entorno como `LD_HOOK_ENABLED` (para activar/desactivar) y `LD_HOOK_READ_SUGGEST_KB` (para ajustar el umbral de sugerencia, ajustado recientemente de 32 KB a 8 KB tras analizar que la franja de documentación quedaba silenciada). La instalación copia los scripts a `~/.claude/hooks/local-delegate/` y registra la configuración en `~/.claude/settings.json`. Un piloto A/B demostró que activar los hooks aumentó la adopción de 83,3% a 100%, mejorando en 20% la eficiencia, aunque el ahorro neto de tokens fue pequeño (~70 tokens) porque la base ya delegaba en la mayoría de oportunidades.

[local-delegate warning: el modelo escribió 230 palabras para max_words=150 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).
- L9: «src/local_delegate/resources/hooks» → ([`src/local_delegate/resources/hooks/`](../../src/local_delegate/resources/hooks)): Python 3 puro,
- L9: «local_delegate» → ([`src/local_delegate/resources/hooks/`](../../src/local_delegate/resources/hooks)): Python 3 puro,
- L14: «suggest_delegate_prompt.py» → ### `suggest_delegate_prompt.py` — `UserPromptSubmit`
- L20: «suggest_delegate_read.py» → ### `suggest_delegate_read.py` — `PreToolUse`, matcher `Read`
- L34: «100» → - 8-100 KB (`LD_HOOK_READ_SUGGEST_KB`): sugerencia si se necesita una transformación global.

(leído server-side: 10319 chars ≈ 5159 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): A

## Par 9
### Respuesta A
```
Este resumen describe la configuración y funcionamiento de los hooks de delegación para Claude Code. Se recomienda el hook `UserPromptSubmit` como consejero, mientras que el hook `PreToolUse/Read` permanece desactivado por defecto por generar avisos ruidosos en tareas de arquitectura. El hook `PreToolUse/Bash` fue retirado por imprecisión. Los scripts, escritos en Python puro, se instalan mediante `local-delegate install` y se ubican en el paquete `src/local_delegate/resources/hooks/`.

El hook `suggest_delegate_prompt.py` detecta intenciones claras como resumir o clasificar, añadiendo un recordatorio sin bloquear la acción original. El hook `suggest_delegate_read.py`, desactivado por defecto, se puede activar con `local-delegate install --enable-read-hook` o la variable de entorno `LD_HOOK_READ_ENABLED=1`. Cuando está activo, sugiere delegación para lecturas superiores a 8 KB y recomienda fuertemente `path` para archivos mayores a 100 KB; anteriormente el umbral era de 32 KB, pero se bajó a 8 KB tras medir que la franja de documentación (entre 8 y 16 KB) quedaba silenciada. Este hook incluye un modo de bloqueo (`LD_HOOK_READ_BLOQUEAR`) que rechaza lecturas completas de documentos grandes, forzando el uso de lecturas por franjas, aunque se puede desactivar poniendo la variable en `0`.

El hook `suggest_delegate_shell.py` reconoce comandos simples para volcar archivos enteros (como `cat` o `Get-Content`) y registra todas las ejecuciones, aunque no bloquea si el comando usa tuberías o flags. Por su parte, `suggest_lint_summary.py` fue retirado el 2026-09-08 tras una medición que mostró solo un acierto cada 366 disparos (0,3%), volviéndose inútil ya que los usuarios aprendían a ignorarlo. La configuración se gestiona mediante variables de entorno como `LD_HOOK_ENABLED` (para activar/desactivar todo) y `LD_HOOK_READ_SUGGEST_KB` (umbral de sugerencia).

[local-delegate warning: el modelo escribió 256 palabras para max_words=150 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

[local-delegate warning: salida truncada por max_tokens; se recortó hasta la última frase completa y puede faltar el final]

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).
- L9: «src/local_delegate/resources/hooks» → ([`src/local_delegate/resources/hooks/`](../../src/local_delegate/resources/hooks)): Python 3 puro,
- L9: «local_delegate» → ([`src/local_delegate/resources/hooks/`](../../src/local_delegate/resources/hooks)): Python 3 puro,
- L14: «suggest_delegate_prompt.py» → ### `suggest_delegate_prompt.py` — `UserPromptSubmit`
- L20: «suggest_delegate_read.py» → ### `suggest_delegate_read.py` — `PreToolUse`, matcher `Read`
- L27: «LD_HOOK_READ_ENABLED» → - `LD_HOOK_READ_ENABLED=1` en el entorno, para quien lo instale a mano con esta recipe.

(leído server-side: 10319 chars ≈ 5159 tokens de Claude que no entraron a tu contexto)
```


### Respuesta B
```
Este documento detalla la configuración de los hooks de Claude Code para sugerir la delegación de tareas. El hook principal es `UserPromptSubmit` (`suggest_delegate_prompt.py`), que detecta intenciones de resumen o traducción sin bloquear la acción.

Existen otros componentes: el hook `PreToolUse/Read` (`suggest_delegate_read.py`) está desactivado por defecto y funciona mediante umbrales de tamaño (8 KB para sugerencias y 100 KB para recomendaciones fuertes). El hook `PreToolUse/Bash` (`suggest_delegate_shell.py`) identifica comandos de volcado de archivos. El hook `suggest_lint_summary.py` fue retirado por su baja eficacia.

La instalación se realiza mediante `local-delegate install`. Los scripts son Python puro y se gestionan mediante variables de entorno como `LD_HOOK_ENABLED`. El sistema incluye telemetría para medir la adopción y los falsos positivos sin comprometer la privacidad.

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L14: «suggest_delegate_prompt.py» → ### `suggest_delegate_prompt.py` — `UserPromptSubmit`
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L20: «suggest_delegate_read.py» → ### `suggest_delegate_read.py` — `PreToolUse`, matcher `Read`
- L38: «tamaño» → registradas, este hook callaba por tamaño 24 veces y **las 24 eran documentación**, 17 de ellas
- L34: «100» → - 8-100 KB (`LD_HOOK_READ_SUGGEST_KB`): sugerencia si se necesita una transformación global.
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).
- L59: «suggest_delegate_shell.py» → ### `suggest_delegate_shell.py` — `PreToolUse`, matcher `Bash|PowerShell`

(leído server-side: 10319 chars ≈ 5159 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): B

