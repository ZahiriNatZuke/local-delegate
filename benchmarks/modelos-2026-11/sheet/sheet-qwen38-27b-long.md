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

**src/local_delegate/benchmark.py**
*   **COM812**: Falta coma final en múltiples líneas.
*   **D101, D102, D103, D105, D107**: Falta docstring en clases, métodos, funciones y métodos mágicos.
*   **TRY003, EM101, EM102**: Mensajes de excepción largos o literales sin asignar a variable.
*   **T201**: Uso de `print` en lugar de logging.
*   **PLR2004**: Valores mágicos en comparaciones.
*   **PLC0415**: Importaciones fuera del nivel superior.
*   **PLR0913, PLR0912, PLR0915, C901**: Funciones con demasiados argumentos, ramas o declaraciones; complejidad alta.
*   **S603, PLW1510**: Llamadas a `subprocess` sin verificación de entrada o `check`.
*   **E501**: Líneas demasiado largas.
*   **TC003**: Importaciones de biblioteca estándar fuera del bloque de verificación de tipos.
*   **CPY001**: Falta aviso de copyright.
*   **D401, D205, D209, D301, FBT003, RUF036, TRY301**: Errores menores de formato, docstrings y tipos.

**src/local_delegate/agents.py**
*   **CPY001**: Falta aviso de copyright.
*   **TC003**: Importación de `pathlib.Path` fuera del bloque de tipos.
*   **COM812**: Falta coma final.
*   **D401**: Primera línea de docstring no en modo imperativo.
*   **PLR2004**: Valor mágico en comparación.

**src/local_delegate/autostart.py**
*   **CPY001**: Falta aviso de copyright.
*   **D401**: Primera línea de docstring no en modo imperativo.
*   **S603**: Llamada a `subprocess` con entrada no confiable.

**src/local_delegate/__init__.py**
*   **CPY001**: Falta aviso de copyright.

**src/local_delegate/__main__.py**
*   **CPY001**: Falta aviso de copyright.

[local-delegate warning: el resumen da otras cifras que el log: «src/local_delegate/benchmark.py»: D401 (el log no lo tiene en ese fichero); valen los recuentos del programa]

(leído server-side: 8589 chars ≈ 4473 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): B

## Par 2
### Respuesta A
```
Recuentos del log (leídos por programa, mandan sobre el texto): src/local_delegate/benchmark.py 86 (COM812 15, TRY003 8, D102 7, T201 7, EM102 6, D107 5, D101 4, D105 4, D103 4, PLR2004 3, E501 3, TC003 2, EM101 2, PLC0415 2, PLR0913 2, CPY001 1, S603 1, PLW1510 1, D301 1, FBT003 1, RUF036 1, D205 1, D209 1, TRY301 1, C901 1, PLR0912 1, PLR0915 1) | src/local_delegate/agents.py 5 (CPY001 1, TC003 1, COM812 1, D401 1, PLR2004 1) | src/local_delegate/autostart.py 3 (CPY001 1, D401 1, S603 1) | src/local_delegate/__init__.py 1 (CPY001 1) | src/local_delegate/__main__.py 1 (CPY001 1) · por código: COM812 16, TRY003 8, D102 7, T201 7, EM102 6, D107 5, CPY001 5, D101 4, D105 4, D103 4 (y 18 códigos más).

**src/local_delegate/benchmark.py**
- **COM812** (16): Falta coma final en múltiples líneas.
- **TRY003** (8): Mensajes largos fuera de la clase de excepción.
- **D102** (7): Falta docstring en métodos públicos.
- **T201** (7): Uso de `print` detectado.
- **EM102** (6): Excepciones con f-strings literales.
- **CPY001** (5): Falta aviso de copyright.
- **D107** (5): Falta docstring en `__init__`.
- **PLR2004** (4): Valores mágicos en comparaciones.
- **D101** (4): Falta docstring en clases públicas.
- **D105** (4): Falta docstring en métodos mágicos.
- **D103** (4): Falta docstring en funciones públicas.
- **TC003** (3): Importaciones de biblioteca estándar fuera de bloque de verificación de tipos.
- **E501** (3): Líneas demasiado largas.
- **D401** (2): Primera línea de docstring no en modo imperativo.
- **S603** (2): Llamadas a `subprocess` sin verificar entrada no confiable.
- **EM101** (2): Excepciones con literales de cadena.
- **PLC0415** (2): Importaciones fuera del nivel superior.
- **PLR0913** (2): Demasiados argumentos en definición de función.
- **PLW1510** (1): `subprocess.run` sin argumento `check` explícito.
- **D301** (1): Falta `r"""` en docstring con barras invertidas.
- **FBT003** (1): Valor booleano posicional en llamada a función.
- **RUF036** (1): `None` no al final de la unión de tipos.
- **D205** (1): Falta línea en blanco entre resumen y descripción.
- **D209** (1): Comillas de cierre de docstring multilínea en línea separada.
- **TRY301** (1): `raise` abstracto a función interna.
- **C901** (1): Complejidad de `run_benchmark` excesiva.
- **PLR0912** (1): Demasiadas ramas.
- **PLR0915** (1): Demasiadas sentencias.

**src/local_delegate/agents.py**
- **CPY001**: Falta aviso de copyright.
- **TC003**: Importación de `pathlib.Path` fuera de bloque de verificación de tipos.
- **COM812**: Falta coma final.
- **D401**: Primera línea de docstring no en modo imperativo.
- **PLR2004**: Valor mágico en comparación.

**src/local_delegate/autostart.py**
- **CPY001**: Falta aviso de copyright.
- **D401**: Primera línea de docstring no en modo imperativo.
- **S603**: Llamada a `subprocess` sin verificar entrada no confiable.

**src/local_delegate/__init__.py**
- **CPY001**: Falta aviso de copyright.

**src/local_delegate/__main__.py**
- **CPY001**: Falta aviso de copyright.

[local-delegate warning: el resumen da otras cifras que el log: «src/local_delegate/benchmark.py»: COM812 16 (el log: 15); «src/local_delegate/benchmark.py»: CPY001 5 (el log: 1); «src/local_delegate/benchmark.py»: PLR2004 4 (el log: 3); «src/local_delegate/benchmark.py»: TC003 3 (el log: 2); «src/local_delegate/benchmark.py»: D401 (el log no lo tiene en ese fichero) y 1 más; valen los recuentos del programa]

[local-delegate warning: el modelo escribió 324 palabras para max_words=200 (más de 1,5 veces; sin contar títulos ni las líneas del programa)]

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

**src/local_delegate/benchmark.py**
El archivo acumula la mayor parte de las detecciones. Destacan las reglas de documentación D101, D102, D103, D105 y D107 por falta de docstrings en clases, métodos y funciones públicas. También abundan TRY003 y EM102/EM101 por mensajes de excepción largos o literales sin asignar a variables. COM812 aparece repetidamente por comas finales faltantes. T201 señala el uso de `print`. Otras reglas relevantes incluyen PLR2004 (valores mágicos), PLC0415 (imports fuera del nivel superior), S603/PLW1510 (llamadas a `subprocess` inseguras), C901/PLR0912/PLR0915 (complejidad excesiva en `run_benchmark`), E501 (líneas largas), TC003 (imports de biblioteca estándar fuera del bloque de verificación de tipos), D301, D205, D209, FBT003, RUF036, PLR0913 (demasiados argumentos) y TRY301.

**src/local_delegate/agents.py**
Presenta CPY001 (falta de aviso de copyright), TC003 (import de `pathlib.Path` fuera del bloque de tipos), COM812 (coma final faltante), D401 (primera línea de docstring no en modo imperativo) y PLR2004 (valor mágico en comparación).

**src/local_delegate/autostart.py**
Incluye CPY001 (falta de aviso de copyright), D401 (docstring no en modo imperativo) y S603 (llamada a `subprocess` con entrada no confiable).

**src/local_delegate/__init__.py**
Solo registra CPY001 por falta de aviso de copyright.

**src/local_delegate/__main__.py**
Solo registra CPY001 por falta de aviso de copyright.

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

Preferencia (A/B/=): A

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
La versión 0.27.0 introduce un cambio crítico donde `local_boilerplate` escribe código directamente en disco mediante una ruta absoluta obligatoria, devolviendo solo un recibo para ahorrar contexto. Se valida la ruta antes de llamar al modelo y se evita sobreescribir archivos por defecto. El panel ahora contabiliza el ahorro de tokens al escribir salidas en archivos. Se eliminaron módulos obsoletos como `output_policy.py` y el hook `suggest_lint_summary.py`, que mostraba una tasa de acierto muy baja. Además, se corrigió la detección de desbordes de contexto en el reintento de map-reduce para reconocer errores de proveedores diversos. La versión 0.26.0 añadió una verificación en `doctor` para detectar fallos de autenticación contra el daemon, corrigiendo un problema donde la instalación sin token enviaba peticiones no autorizadas, lo que causaba errores HTTP 401 y la desaparición de herramientas.

Datos con su línea:
- L1: «0.27.0» → ## [0.27.0] - 2026-09-08
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L53: «0.26.0» → 0.26.0, así que esta habría sido la primera release en empaquetarlos— pero sí estaban copiados
- L84: «doctor» → - **`doctor` ve cuando una entrada MCP no puede autenticarse contra el daemon.** Check nuevo
- L90: «401» → cae al flujo OAuth y responde «Dynamic Client Registration rejected (HTTP 401)»: las once tools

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
La versión 0.27.0 introduce un cambio rotundo donde `local_boilerplate` escribe código directamente en disco mediante una ruta absoluta obligatoria, devolviendo solo un recibo para ahorrar contexto. Se valida la ruta antes de gastar recursos y se actualizan las anotaciones MCP. El panel ahora contabiliza el ahorro de salida sumando tokens reales. Se eliminan módulos obsoletos como `output_policy.py` y el hook `suggest_lint_summary.py`, cuya baja precisión justificaba su retiro. Además, se corrige la detección de desbordes de contexto en el reintento de map-reduce para reconocer diversos códigos de error. La versión 0.26.0 añade una comprobación en `doctor` para verificar la autenticación de entradas MCP contra el daemon, corrigiendo fallos de conexión que ocurrían cuando faltaban cabeceras de autorización.

Datos con su línea:
- L1: «0.27.0» → ## [0.27.0] - 2026-09-08
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L37: «output_policy.py» → - **Retirados `output_policy.py`, `output_stats.py` y `emit_updated_input()`.** Eran las piezas del
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L53: «0.26.0» → 0.26.0, así que esta habría sido la primera release en empaquetarlos— pero sí estaban copiados
- L84: «doctor» → - **`doctor` ve cuando una entrada MCP no puede autenticarse contra el daemon.** Check nuevo

(leído server-side: 6952 chars ≈ 3476 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): =

## Par 6
### Respuesta A
```
La versión 0.27.0 introduce un cambio rompedor en `local_boilerplate`, que ahora escribe el código directamente en disco mediante una ruta absoluta obligatoria, devolviendo solo un recibo para ahorrar contexto. Se elimina el mecanismo de reescritura de salidas y el hook `suggest_lint_summary.py` por su baja eficacia, limpiando así los scripts obsoletos. Además, se corrige la detección de desbordes de contexto en el reintento de map-reduce para cubrir más casos de error.

La versión 0.26.0 añade una nueva comprobación en `doctor` para verificar la autenticación de las entradas MCP contra el daemon, corrigiendo un fallo donde la falta de cabeceras de autorización impedía el acceso al servicio. Este control detecta si las variables de entorno necesarias están presentes, evitando errores de conexión que antes pasaban desapercibidos en el diagnóstico.

Datos con su línea:
- L1: «0.27.0» → ## [0.27.0] - 2026-09-08
- L4: «local_boilerplate» → - **BREAKING — `local_boilerplate` escribe el código en disco y ya no lo devuelve.** La firma pasa
- L58: «suggest_lint_summary.py» → - **Retirado el hook `suggest_lint_summary.py`.** Decidía con una regex sobre el comando, antes de
- L53: «0.26.0» → 0.26.0, así que esta habría sido la primera release en empaquetarlos— pero sí estaban copiados
- L84: «doctor» → - **`doctor` ve cuando una entrada MCP no puede autenticarse contra el daemon.** Check nuevo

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
El documento describe los hooks de Claude Code para sugerir delegación. El único recomendado es `UserPromptSubmit`, que detecta tareas mecánicas sin bloquear acciones. El hook `PreToolUse/Read` es experimental, desactivado por defecto, y usa umbrales de 8 y 100 KB para sugerir o recomendar delegación, con una opción de bloqueo opcional. El hook `PreToolUse/Bash` se retiró por baja precisión. La instalación se realiza mediante `local-delegate install`, que copia scripts en Python puro a `~/.claude/hooks/local-delegate/` y los registra en `settings.json`. La configuración se gestiona mediante variables de entorno, como `LD_HOOK_ENABLED` para activar o desactivar la telemetría. Un piloto A/B demostró que la configuración adoptada, con `UserPromptSubmit` activo y `Read` apagado, redujo los falsos positivos a cero y mantuvo una adopción alta, validando la eficacia del enfoque consultivo sobre el bloqueo automático.

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L3: «Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L34: «100» → - 8-100 KB (`LD_HOOK_READ_SUGGEST_KB`): sugerencia si se necesita una transformación global.
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).
- L99: «settings.json» → `~/.claude/settings.json` los que van encendidos. Es idempotente (reinstalar no duplica entradas),
- L54: «LD_HOOK_ENABLED» → lanzador—, un backend local que no responde, o `LD_HOOK_ENABLED=0`.
- L132: «A/B» → | `LD_HOOK_ENABLED` | `1` | `0` apaga sugerencias y telemetría para una sesión A/B |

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
El documento describe los hooks de Claude Code para sugerir delegación, destacando que solo `UserPromptSubmit` está recomendado y activo por defecto. El hook de `PreToolUse/Read` es experimental, apagado inicialmente, y el de `PreToolUse/Bash` fue retirado por baja precisión. Los scripts, escritos en Python puro, se instalan mediante `local-delegate install`. El hook principal detecta intenciones mecánicas como resumir o traducir, omitiendo tareas de arquitectura o seguridad. El hook experimental de lectura usa umbrales de 8 y 100 KB para sugerir delegación, ajustados tras medir que la documentación se concentraba en rangos menores. Se incluye una opción de bloqueo para archivos grandes, aunque desactivada por defecto. La instalación es idempotente y permite configurar variables de entorno para telemetría o desactivación. Las pruebas manuales y el piloto A/B confirman que el hook principal mejora la adopción sin falsos positivos significativos, mientras que el de lectura requiere más iteración. La telemetría es opt-in y protege la privacidad al no registrar datos sensibles.

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L5: «PreToolUse/Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).
- L34: «100» → - 8-100 KB (`LD_HOOK_READ_SUGGEST_KB`): sugerencia si se necesita una transformación global.
- L132: «A/B» → | `LD_HOOK_ENABLED` | `1` | `0` apaga sugerencias y telemetría para una sesión A/B |

(leído server-side: 10319 chars ≈ 5159 tokens de Claude que no entraron a tu contexto)
```

Preferencia (A/B/=): B

## Par 9
### Respuesta A
```
El documento describe los hooks de Claude Code para sugerir delegación, destacando que solo `UserPromptSubmit` está recomendado y activo por defecto. Los hooks de `PreToolUse/Read` y `Bash` son experimentales o retirados, respectivamente, debido a ruidos o baja precisión. Los scripts, escritos en Python puro, se instalan mediante `local-delegate install`, que es idempotente y reversible. El hook de lectura, desactivado por defecto, usa umbrales de 8 y 100 KB para sugerir delegación, basándose en mediciones que revelaron que el umbral anterior ignoraba documentación pequeña. Se incluye una opción de bloqueo para archivos grandes, aunque desactivada por defecto. La configuración se gestiona mediante variables de entorno, como `LD_HOOK_ENABLED`, y la telemetría es opt-in, guardando solo metadatos seguros. El documento detalla la verificación manual, un piloto A/B que mostró mejoras con los hooks activos, y la retirada del hook de lint por su alta tasa de falsos positivos.

Datos con su línea:
- L3: «UserPromptSubmit» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L3: «PreToolUse/Read» → Queda **un** hook consultivo recomendado, `UserPromptSubmit`. El de `PreToolUse/Read` se
- L5: «Bash» → arquitectura; el de `PreToolUse/Bash` se **retiró** el 2026-09-08 por puntería (ver abajo).
- L34: «100» → - 8-100 KB (`LD_HOOK_READ_SUGGEST_KB`): sugerencia si se necesita una transformación global.
- L54: «LD_HOOK_ENABLED» → lanzador—, un backend local que no responde, o `LD_HOOK_ENABLED=0`.
- L132: «A/B» → | `LD_HOOK_ENABLED` | `1` | `0` apaga sugerencias y telemetría para una sesión A/B |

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

Preferencia (A/B/=): A

