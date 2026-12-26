**Español** · [English](Tools.en.md)

# Catálogo de tools

Las **doce** tools `local_*` que expone el servidor MCP, con su firma exacta, lo que devuelven y la
letra pequeña que solo estaba en el código. El [README](../../README.md) tiene la tabla de una
ojeada; esta página es la referencia.

## La regla que gobierna todas: pasa `path`, no el contenido

Casi todas aceptan `text` (o `code`, o `diff`) **y** `path`. No son equivalentes:

- Con **`text`**, el contenido pasa por tu contexto antes de llegar a la tool. Ya lo pagaste.
- Con **`path`**, el archivo lo lee el **servidor**, y el contenido no entra a tu contexto jamás.
  Ahí está el ahorro, y por eso todo lo que hay debajo insiste en lo mismo.

Con backend remoto (la Mac delegando en la PC), la ruta se resuelve **en la máquina donde corre el
MCP**, no donde está el modelo. Ver [Backend remoto](Remote-backend.md).

**Codificación del fichero (desde #672).** El servidor lee el `path` como UTF-8. Si no lo es, no
sustituye los caracteres que no entiende como antes: un fichero con BOM de UTF-16 (lo que escribe
la redirección de PowerShell 5) se lee como UTF-16, y cualquier otro se lee como Windows-1252
(Latin-1 más `€`, `…` y las comillas tipográficas), o como Latin-1 si trae uno de los cinco bytes
que Windows-1252 no define. Las seis tools que leen `path` con texto (`local_summarize`,
`local_extract`, `local_explain_code`, `local_lint_summary`, `local_commit_msg` y
`local_translate`) lo avisan con un `[local-delegate warning: el fichero no es UTF-8 válido y se
leyó como cp1252; …]` delante de la respuesta, y `local_extract` en `_local_delegate.warning` y en
`_local_delegate.input_encoding`. Un error del backend conserva su prefijo `[local-delegate error]`
al principio. Si el texto sale raro (era otra codificación, como cp1251), convierte el fichero a
UTF-8 y vuelve a llamar.

**Ficheros binarios (desde #693).** Antes de decodificar, esas seis tools miran los bytes: un
fichero con firma de imagen (PNG, JPEG, GIF, WebP), de PDF, ZIP, gzip o 7z, con más de un 1 % de
bytes nulos (salvo UTF-16 con BOM) o con más de un 10 % de bytes de control en sus primeros 64 KiB
(y al menos 8) no es texto
y da un error, sin llamar al modelo. Para una imagen, el error remite a `local_describe_image`;
para un PDF, conviértelo antes a texto (por ejemplo con `pdftotext`). Decide el contenido, no la
extensión. Un UTF-16 sin BOM cae aquí por sus bytes nulos: guárdalo como UTF-8.

## De un vistazo

| Tool | Qué hace | Modelo | Si la entrada no cabe |
|---|---|---|---|
| [`local_summarize`](#local_summarize) | Resume texto o archivo | mecánico / largo (auto) | **map-reduce** |
| [`local_classify`](#local_classify) | Devuelve UNA etiqueta de una lista | mecánico | trunca |
| [`local_extract`](#local_extract) | Extrae campos → objeto ya validado | mecánico / largo (auto; una tabla pequeña, largo) | **map-reduce** (con schema) |
| [`local_boilerplate`](#local_boilerplate) | Genera código y lo **escribe en disco** | código | (la spec es corta) |
| [`local_delegate`](#local_delegate) | Escape genérico texto→texto | mecánico, o el que pases | **trozo a trozo** |
| [`local_lint_summary`](#local_lint_summary) | Resume salida de lint/tests/CI | mecánico / largo (auto) | **map-reduce** |
| [`local_commit_msg`](#local_commit_msg) | Mensaje de commit desde un diff | código | **map-reduce** |
| [`local_translate`](#local_translate) | Traduce texto o archivo | mecánico / largo (auto) | **trozo a trozo** |
| [`local_explain_code`](#local_explain_code) | Explica código en prosa | código | **map-reduce** (por definiciones) |
| [`local_describe_image`](#local_describe_image) | Imagen → texto | visión | — |
| [`local_job`](#local_job) | Corre en segundo plano una tool de lectura con `path` | el de la tool | el de la tool |
| [`local_status`](#local_status) | Diagnóstico de solo lectura | — | — |

Las dos formas de trocear **no** son la misma, y la diferencia se nota en el resultado:

- **map-reduce** — resume cada trozo y funde los resúmenes. Sirve para *reducir*: el resultado es
  más corto que la entrada.
- **trozo a trozo** — transforma cada trozo y concatena. Sirve para *transformar* conservando el
  tamaño (traducir, reescribir); fundir aquí perdería contenido.

El presupuesto de cada trozo se mide en **caracteres** y sale del modelo destino
(`LOCAL_DELEGATE_MAX_CHARS_*`, ver [Configuration](Configuration.md)).

---

## `local_summarize`

```python
local_summarize(text=None, path=None, max_words=150, focus=None) -> str
```

Resume un texto o archivo. Prefiérela a leer el archivo con `Read` cuando pasa de ~200 líneas o
~10 KB y solo necesitas el sentido, no el literal.

| Parámetro | | |
|---|---|---|
| `text` | opcional | El texto a resumir. Usa esto **o** `path`. |
| `path` | opcional | Ruta al archivo, leído por el servidor. **Preferible.** |
| `max_words` | `150` | Tope de palabras del resumen. |
| `focus` | opcional | Qué te interesa (p. ej. `"cifras de configuración"`): el resumen lo prioriza y conserva literales sus datos concretos. Va saneado a una línea de 200 caracteres. |

**Una entrada pequeña con tabla va al modelo largo** (#650), con la misma regla y el mismo
detector que `local_extract` (HTML, ARIA, Markdown/GFM, CSV o TSV; ver más abajo): el modelo
mecánico rellenó una celda vacía de un CSV con la celda vecina. El resumen termina con un
`[local-delegate warning: …]` que nombra el formato visto, la fila del log de uso lleva
`role_reason: "table"` y ese resumen no toma el camino por secciones aunque
`LOCAL_DELEGATE_STRUCTURED_SUMMARY=1` (ese camino lo abre solo el tamaño). Cuesta lo mismo que en
`local_extract`: más latencia y quizá cargar el modelo largo. `LOCAL_DELEGATE_SUMMARIZE_TABLE_LONG=0`
en el entorno del servidor lo apaga (se lee al arrancar).

Enruta sola al modelo de contexto largo cuando la entrada es grande. Si aun así no cabe, hace
map-reduce: el log del panel guarda **una** entrada con `chunks: N`, no N entradas. Si algún
trozo se corta por `max_tokens`, se parte y se reintenta (desde la 0.43.0; antes el parcial cortado
se daba por bueno). Si aun así queda alguno cortado, el resultado lo avisa con el trozo y sus líneas
(«trozos afectados: 2 (líneas 41-80)») y el log lo registra (`finish_reason: length`,
`truncated_out`). Desde la 0.49.0 (#580) el tope de salida deja unos 3 tokens por palabra pedida y
el resumen termina en la última frase o línea completa, no a mitad de palabra; y con `focus` (#558)
el mensaje al modelo nombra las secciones Markdown que tratan el enfoque y, si el resumen no
menciona ninguna de sus palabras aunque la entrada sí las tiene, la salida lleva un aviso.
Desde la 0.50.0, con una entrada de más de 16 000 caracteres ese tope crece con la entrada (884
tokens para 23 400 caracteres con el `max_words` por defecto), sin pasar de
`LOCAL_DELEGATE_CHUNK_MAX_TOKENS` ni de lo que el contexto deja tras la entrada, también en el
resumen por secciones (#580); y un título del resumen con el término del enfoque y contenido propio
debajo cuenta como mención, así que ya no dispara el aviso (#593).

Desde la 0.51.0 (#630) el servidor compara el resumen con la entrada entera, por programa
y en todos los caminos (llamada única, map-reduce y por secciones), y avisa con
`[local-delegate warning: …]` cuando el resumen trae algo que la entrada no tiene tal cual:

- una sigla expandida entre paréntesis («SDD (Sistema de Diagnóstico Dinámico)», o al revés) cuyas
  palabras forman la sigla y que la entrada no expande así;
- una palabra con letras que no son del idioma del resumen (`ç`, `ã`, `ê`… en un resumen en
  español; cualquier tilde en uno en inglés) y que no sale en la entrada («deviações»). Solo
  cuentan las letras: `m²` o `m³` no son palabras de otro idioma (#672), y una tilde escrita como
  letra más acento combinante cuenta igual que la letra compuesta;
- solo si la entrada trae una tabla HTML, ARIA o Markdown (también GFM; un CSV o un TSV, como un
  log de CI con tabuladores, no abre esta revisión, #650), una cifra que la
  entrada no trae en ninguna grafía (`2 862` = `2862`, `2,5` = `2.5`, «tres» = `3`). Fuera de las
  tablas no se mira: un resumen cuenta por su cuenta («3 errores» de un log) y el aviso sería
  ruido. Las cifras escritas con letra, de cero a cien, en español y en inglés, se comprueban igual
  que las escritas con dígitos («veintiséis», «treinta y dos», «twenty-six», «a hundred»); quedan
  fuera «uno», «una», «un» y «one» sueltos, los ordinales, lo que pasa de cien y las frases hechas
  («al cien por cien», «desde cero», «los dos») (#817);
- un recuento de filas de una tabla que no es el real. El programa cuenta las filas de datos (tablas
  Markdown/GFM, HTML y ARIA; un CSV o TSV solo cuando toda la entrada lo es), se las da ya contadas
  al modelo y, si el resumen dice otro total («la tabla tiene veintiséis elementos» con 30 filas),
  el aviso trae el correcto. Un recuento de una parte («3 filas con error») no se juzga (#817);
- un nombre propio o término técnico que la entrada no trae. El plural de una sigla que sí trae
  (`GPUs` con «GPU») no cuenta como inventado (#818).

El resumen no se cambia (una cifra puede ser un cálculo y una sigla puede estar bien expandida): el
aviso dice qué comprobar contra la fuente. Lo que va entre comillas invertidas no se juzga. Lo que
no ve: una causa cambiada o una cifra de la tabla puesta en otra fila, si la cifra existe en la
entrada.

**Salida de tests (#684).** Si la entrada trae la línea de totales de un runner (pytest
`750 passed, 2 skipped in 81.33s`, jest `Tests: 1 failed, 10 passed, 11 total`, `cargo test`
`test result: …; 2 ignored; …` o las líneas `--- FAIL:`/`--- SKIP:` de `go test -v`) y una frase
del resumen niega una categoría que el runner cuenta por encima de cero («No se reportaron fallos
ni saltos», «without failures», «0 skipped»), el aviso nombra la frase y la línea del runner. Una
negación cuenta si va antes de la palabra en la misma frase, a menos de seis palabras y sin una
cifra (también en letras: «dos», «two»), una coma ni un «y»/«pero» en medio. «Errores» solo se
compara con los `error`/`errors` del runner; «fallos», con fallos y errores juntos (#714). El
resumen no cambia. Para salida de tests la tool indicada es `local_lint_summary`.

**Totales y versión por programa (#714).** Con una línea de totales de pytest, jest o cargo en la
entrada, la respuesta de `local_summarize` y de `local_lint_summary` lleva, justo tras el resumen
y antes de los avisos, una línea que escribe el programa: «Totales de la salida de tests (leídos por programa, mandan sobre el texto):
216 passed, 3 skipped · Python 3.11.15, pytest 8.3.4.» (la versión, solo con cabecera de pytest).
El modelo cambiaba esas cifras («Python 3.11.5», «Veintiocho» pruebas por 216); lo que el programa
sabe leer no se le pide. Si el resumen nombra otra versión de Python que la cabecera, además sale
un aviso. Las cifras de la prosa no se comparan (un «3 fallos en test_a.py» de un fichero es
legítimo): la línea del programa va al lado.

### Datos con su línea (T65, REQ-083)

Al final del resumen, el programa añade el bloque **«Datos con su línea»**: cada cifra, ruta o
identificador del resumen que aparece en la entrada, con el número de su línea y el texto literal de
esa línea (recortado a 160 caracteres). Como mucho 8 entradas. Lo que la entrada no trae no se cita.
Los números los pone el programa al buscar el texto en el fichero, nunca el modelo. Solo se citan
entradas leídas con `path`: con `text` no hay líneas que dar. Las líneas se cuentan desde 1 y solo se
parten por LF. Se apaga con `LOCAL_DELEGATE_CITATIONS=0`; viene encendido.

### Transcripts de Claude Code y Codex (REQ-088)

Si la entrada es un transcript JSONL de Claude Code o de Codex, el programa lo reconoce por su forma
(mira las primeras 40 líneas) y lo condensa antes de que lo lea el modelo. Se conservan los turnos
(600 caracteres cada uno), los nombres de las tools, los ficheros tocados y los errores (200
caracteres cada uno). Se descartan los resultados de las tools y los bloques grandes. Si hay más de
300 turnos, se quedan los primeros 60 y los últimos 240, con una marca de los que se omitieron. El
aviso del resumen dice que el transcript se condensó y cuánto pesaba antes y después. Un fichero que
no tiene esa forma se resume como cualquier texto.

### Resumen por secciones (experimental, apagado)

Con `LOCAL_DELEGATE_STRUCTURED_SUMMARY=1` y un documento Markdown que va al modelo largo, el
resumen sigue la estructura: una línea `## <título>` por sección, en orden, con la introducción y
las subsecciones, y el servidor completa las que el modelo se salte. Está **apagado por defecto**:
mejora mucho la salida (100 % de títulos en los documentos de prueba, frente a 0–11 % en prosa),
pero en la medición con `claude -p` no redujo las veces que Claude vuelve a leer el fichero, que
lo hace para comprobar datos. Detalle en `.sdd/changes/resumen-por-secciones/verification.md`.

Desde la 0.47.0 (issue #499) un diff unificado (`git diff`, `git show`, `gh pr diff`,
`git format-patch`, `diff -u`/`-r`, `svn diff`, con su hunk `@@`) nunca tiene estructura de
documento: aunque lleve un `CHANGELOG.md` cuyas líneas de contexto parecen títulos, se resume en
prosa, y el prompt le explica al modelo cómo leerlo (cabecera de cada fichero, `+`/`-` frente al
contexto).

Desde la 0.48.0 (issue #539) un `path` con extensión de código nunca va por el resumen por
secciones, y si un título del resumen copia una línea de un literal de cadena multilínea que es
dato (un fixture Markdown dentro de un test, por ejemplo), la respuesta lo avisa con
`[local-delegate warning: …]`.

Desde la 0.54.0 (issue #691), en un documento troceado las secciones que el
modelo se saltó o dejó sin contenido se piden otra vez, **una sola vez**, en una llamada más de la
misma operación (paso `sections_retry` en el log), y entran en su sitio. Lo que siga faltando no se
rellena con «(sin resumir)» en el cuerpo: el aviso dice cuántas son y nombra cada título una vez.
Tampoco queda su título vacío en el cuerpo cuando la sección salió vacía en su trozo y otra vez en
el reintento.
Con una sola llamada (sin trocear) el resumen sigue igual que antes.

## `local_classify`

```python
local_classify(text, labels) -> str
```

Devuelve **una** de las etiquetas de `labels`, sin prosa alrededor. Los dos parámetros son
obligatorios. Una llamada, siempre: si el texto no cabe, se trunca.

## `local_extract`

```python
local_extract(fields, text=None, path=None) -> dict
```

Extrae campos estructurados. **Devuelve un objeto ya validado**, con exactamente las claves que
pediste — no una cadena que haya que parsear.

| Parámetro | | |
|---|---|---|
| `fields` | **obligatorio** | Nombres de los campos, que son las claves del JSON. |
| `text` / `path` | opcional | La fuente. `path` no gasta contexto. |

Dos cosas que conviene saber y solo estaban en el código:

- **Lo que no es dato va en el propio objeto**, bajo la clave reservada `_local_delegate`
  (`truncated`/`warning` si una llamada acabó por `max_tokens`, `read_server_side`, `fallback`,
  `error`/`raw`; contrato y tabla de nombres viejos en
  [Configuration](Configuration.md#local_extract--json-con-schema)). Antes ese aviso iba como texto
  delante del JSON, donde obligaba a limpiar la cadena antes de poder parsearla.
- Pide al backend un JSON restringido por schema (`LOCAL_DELEGATE_JSON_SCHEMA=auto`); si el backend
  no lo soporta, reintenta en modo libre.
- **Lee la entrada entera** (desde la 0.36.0). Si no cabe en el rol, extrae de cada trozo un objeto
  parcial (`null` en lo que no aparece) y un paso final, también con schema, los combina. Si solo
  un parcial trae datos, ese es el resultado y no hay paso final. Antes truncaba al tope del rol.
  Un campo que el paso final deja `null` toma el primer valor no nulo de los parciales, en orden.
  Si tras trocear algún campo queda `null` en todos los trozos, `_local_delegate.chunked` lo dice
  (`pieces`, `null_fields` y `notice`) y `warning` lleva ese aviso si no hay otro: ese `null` puede
  significar «no visto», no «no existe» (#473).
- **Si respondió un modelo de respaldo**, lo dice en `_local_delegate.fallback` (qué modelo
  respondió, en lugar de cuál y por qué), nunca dentro de los campos pedidos.
- **Exactamente las claves pedidas, también en modo libre** (desde la 0.48.0, #541). Si el modelo
  omite una, vuelve como `null` (`_local_delegate.missing_keys`); si la escribe de otra forma
  (`Name` ~ `name`, `endDate` ~ `end_date`) y el emparejamiento es único, se renombra
  (`renamed_keys`); la que sobra sale de los datos y su valor queda en `_local_delegate.dropped`
  (`dropped_keys`). `fields` vacío o solo con blancos da un error sin llamar al backend.
- **Un marcador de «sin dato» no pasa por valor** (#586). Si el modelo responde entero `N/A`,
  `unknown`, `desconocido`, `no consta`, `-`, `?` o una cadena vacía, la clave vuelve como `null`,
  entra en `missing_keys` y su texto original queda en `_local_delegate.placeholder_keys`, con
  aviso. También las cadenas `"null"` y `"undefined"` (su texto queda en `placeholder_keys`).
  `none`, `NA`, `0`, `"."`, `"--"`, `"..."` o un texto que solo contiene un marcador no se tocan.
- **La cuenta inflada de una lista la corrige el programa** (#586). Si la entrada es un objeto JSON
  y se pide la cuenta de una lista de primer nivel (`number_of_comments`, `num_comments`,
  `commentCount` con `"comments": [...]`), y el modelo no dio nada o dio una cifra MAYOR que la
  lista, el valor es su longitud y la cifra del modelo queda en `_local_delegate.recounted_keys`,
  con aviso. Una cifra menor se respeta. No se recuenta si el JSON ya trae un número cuyo nombre
  nombra la lista (`total_comments`, `meta.file_count`) o un total genérico (`total_count`,
  `total`, `count`), si la lista está anidada o si dos claves encajan.
- **El programa cuenta la longitud de una lista JSON raíz** (#773). Un campo sin calificadores
  como `number_of_items` (o `number_of_rules` cuando cada registro declara el tipo `rule`) se
  recuenta aunque el modelo se quede corto; `recounted_keys` registra la corrección con
  `source: "$"`. Si otro recuento difiere de la longitud y podría referirse a un subconjunto,
  se conserva con un aviso y una entrada en `_local_delegate.unverified_count_keys` con la
  respuesta del modelo y `root_length`.
- **Tipo por campo** (desde la 0.54.0, #692). Cada campo tiene su tipo en el esquema JSON según
  su nombre: una pregunta (`tiene_tests`, `is_public`, o un nombre que acaba en `?`) es sí/no; un
  recuento (`number_of_comments`, `total_lines`, `commentCount`) es un número; un nombre que pide
  varias cosas (un numeral como `tres_reglas`, un cuantificador como `todos_los_autores` o un
  plural como `licensed_user_limits`) es una lista o un número, **nunca** un booleano; el resto
  admite texto, número o booleano. Si un valor no cuadra con su tipo hay **un** reintento que le
  dice al modelo qué campo falló; si vuelve a fallar, el campo queda `null` y va en
  `_local_delegate.type_mismatch_keys` (`{campo: {"expected", "got"}}`) con aviso. Al trocear no
  hay reintento: el valor del trozo que no cuadra se descarta antes de unir y se informa igual.
  El tope de salida se calcula por campo (512 como mínimo, 4096 como máximo) en vez de 512 fijo.
  Con un JSON mayor que el tope, un campo cuya clave el prefiltro halla entera (una sola ruta, un objeto
  o una lista) se devuelve con la forma de la fuente, sin pasar por el modelo ni por la regla del
  nombre, y se lista en `_local_delegate.prefilter.exact` (#748).
- **Prefiltro de YAML de estilo bloque (REQ-096).** El mismo prefiltro sirve para un YAML de estilo
  bloque mayor que la ventana del rol: el programa indexa sus claves por sangría, sin dependencias
  nuevas, y manda al modelo solo los subárboles de los campos pedidos. Un YAML con varios documentos
  (`---`) antepone el número de documento a cada ruta, para que las rutas repetidas no se pisen. Un
  YAML de estilo flujo no entra en el prefiltro: sigue el camino de siempre, con aviso.
- **Datos con su línea (REQ-084).** Con `path`, `local_extract` añade `_local_delegate.citations`: para
  cada valor escalar que aparece literal en el fichero, `{campo: {"line": N, "text": "..."}}`, calculado
  por el programa. Un valor que no aparece tal cual no lleva cita. Se apaga con
  `LOCAL_DELEGATE_CITATIONS=0`.
- **Líneas con `path`: las calcula siempre el programa** (desde la 0.54.0, #694, #696, #697,
  #698; **cambio incompatible**). Si un campo pide líneas por su nombre (`sections_with_lines`,
  `funciones_con_lineas`, `heading_line`, `REQ_012_linea`…; no `location` ni una cantidad como
  `total_lines`), su valor es una **lista** de `{"name", "start", "end"}` en orden de fichero
  (también con un nombre en singular: una lista de un elemento), o `null` si no hay ninguno. Para
  leer un elemento: `offset=start`, `limit=end-start+1`. Ningún número escrito por el modelo llega
  al valor:
  - un **índice del fichero** (Python por `ast`, TS/JS, títulos de Markdown, ficheros de un diff
    unificado, ids como `REQ-012`) contesta solo, sin llamar al modelo, cuando el nombre dice qué
    quiere en plural (`funciones_con_lineas`, `clases_con_lineas`, `secciones_con_lineas`,
    `requisitos_con_lineas`, `ficheros_con_lineas`, `lista_de_ficheros_con_sus_lineas`); si todos
    los campos se contestan así no hay llamada al backend y la fila del panel es `program_only`;
  - si el nombre añade un filtro (`funciones_que_validan_entrada_con_lineas`) o pide un solo
    elemento (`heading_line`), el modelo **elige nombres** del catálogo del índice y el programa
    pone sus líneas;
  - en el resto, el modelo **copia un trozo literal** de una línea (un ancla) y el programa la
    busca exacta (mayúsculas y acentos cuentan; los espacios se normalizan). Si la línea está
    dentro de una tabla, un elemento de lista o un bloque de código, o empieza una declaración o
    una sección, el valor cubre ese bloque.
  
  `_local_delegate.located` dice cómo se contestó cada campo (`{campo: {"by":
  "program"|"selection"|"anchor", "index", "items", "unlocated"}}`). Un elemento que no se pudo
  ubicar queda con líneas `null` y va en `_local_delegate.unlocated` con su motivo (`not_found`,
  `ambiguous` con hasta 5 `candidates`, `too_short`, `in_comment`, `not_in_index`), con aviso:
  búscalo con `grep -n`. El modelo ya no ve números de línea en el contenido ni en el catálogo. Un
  campo de ubicación que necesita al modelo va al rol `code` (Python, TS/JS) o `long`, nunca al
  mecánico (`role_reason` con `"reason": "location"`). Si un campo pide elementos
  (`tareas_con_lineas`) y solo llegan rangos de apartados, va en `section_only_keys` (#633). Un
  `.patch` sin cabeceras de fichero lo dice en `warning`. Ya no existen en extract
  `lines_unverified`, `outline_copies` ni `diff_files`. Con `text=`, un campo de ubicación es un
  campo más.

  Antes y después:

  ```json
  "funciones_con_lineas": "StepsPanel.onSaveOrder: líneas 317-321"
  "funciones_con_lineas": [{"name": "StepsPanel.onSaveOrder", "start": 317, "end": 321}]
  ```
- **Una respuesta de líneas cortada por `max_tokens` se rehace en mitades** (#666). Si la llamada
  única con un campo de líneas se corta, se repite troceada (y el troceo vuelve a partir lo que
  siga cortado), y los elementos se unen por programa. Si aun así no queda JSON, el error dice que
  el corte fue por `max_tokens`. Al trocear, cada trozo corta en los límites de los bloques del
  índice y un ancla se busca primero dentro de su trozo.
- **Campos de tabla o lista, y respuesta cortada** (#819). Un campo cuyo nombre pide una tabla,
  sus filas o una lista recibe más presupuesto de salida. Si la respuesta de un campo que no es de
  líneas (lista o texto) llega cortada por `max_tokens` y no queda JSON, se repite una sola vez con
  el tope (4096). Si sigue cortada, el resultado lleva el error, `truncated` y su aviso.
- **Valor de otra fila** (#650). Si el valor de una clave solo aparece en una fila o línea
  etiquetada de la entrada (tabla HTML, Markdown, CSV o TSV, clave de un JSON, `etiqueta: valor`)
  cuya etiqueta casa mejor con otra clave pedida, la clave va en
  `_local_delegate.cross_filled_keys` (`{clave: {"row", "other_key"}}`) con aviso. El valor no se
  toca. El valor tiene que ser la celda (con o sin unidad) o estar hecho de celdas de la fila, no
  un trozo ni prosa alrededor. Calla si el valor se repite en la entrada, si ninguna otra clave casa
  de verdad con la fila (dos palabras, o una si una contiene a la otra), con empates, con valores
  triviales (booleanos, sí/no, una cifra) y con los campos de ubicación.
- **Negación cambiada** (#667). Si una frase de un valor lleva una negación (`no`, `not`,
  `don't`, `never`, `nunca`, `ni`, `evitar`...) que su frase de la entrada no tiene, o perdió la
  que la entrada tiene, la clave va en `_local_delegate.polarity_flipped_keys`
  (`{clave: {"value", "source", "flip"}}`, con `flip` = `added` o `removed`) con aviso. El valor no
  se toca. La frase del valor se busca en la entrada por las cuatro primeras letras de sus palabras
  (al menos dos y el 60 %), así que también la encuentra traducida entre español e inglés
  (`revisar`/`review`); y la palabra que niega la negación tiene que estar en la otra frase y no
  contar entre las dos palabras compartidas. Un salto de línea dentro de un párrafo no corta la
  frase; una línea en blanco, un elemento de lista, un encabezado o una celda de tabla, sí. Calla si
  la frase no aparece, si la entrada dice las dos cosas, si la negación de la entrada viene de antes
  en la misma oración («no revises X, los adaptadores») o de un encabezado o una línea `...:` sobre
  su lista («## No hacer»), con una doble negación («no mezclar sin CI verde»), con claves cuyo
  nombre lleva una negación o una prohibición (`no_reintentar`, `do_not_retry`), con frases de menos
  de tres palabras con contenido, con entradas de más de 400 000 caracteres y con los campos de
  ubicación. No ve una frase que el modelo une con otra hasta no parecerse a ninguna de la entrada,
  ni idiomas que no comparten raíces con el de la entrada.
- **Una entrada pequeña con tabla va al modelo largo** (#586). Por debajo de
  `LOCAL_DELEGATE_LONG_INPUT_CHARS`, si la entrada trae una etiqueta `<table` o `<tr` (seguida de
  blanco, `>` o `/`) o una línea con dos o más `|` seguida de su línea separadora (con `--`), la
  llamada va al rol `long`, también con un solo campo. Motivo: el modelo mecánico contestaba con el
  valor de otra fila en 8 de las 16 tablas pequeñas medidas (y en 7 de 8 claves pedidas solas);
  medido por la propia tool, el largo no cruzó en ninguna de esas 8 (0 de 8 casos) ni falló
  ninguna de las 44 claves de las limpias. Desde el #650 también cuentan como tabla una tabla GFM
  sin tuberías externas (`Seats | Domains` sobre `--- | ---`), el separador compacto `|-|-|`, un
  `role="table"`/`"grid"`/`"row"` de ARIA y tres o más filas seguidas de CSV (con comas o punto y
  coma, dos o más por fila) o de TSV, con el mismo número de separadores fuera de comillas y sin
  pinta de prosa ni de código. La respuesta lo dice en `_local_delegate.role_reason`
  (`{"role": "long", "reason": "table", "format": "html"|"aria"|"markdown"|"csv"|"tsv",
  "notice": …}`), también en una respuesta con
  `error`/`raw`; no lo lleva si la entrada ya iba a `long` por tamaño y no toca `warning`. La fila
  del log de uso lleva `role_reason: "table"`. El prompt es el mismo; la llamada usa los
  parámetros del rol `long` y su respaldo.
  - **Lo que cuesta**: mediana de inferencia de 2,944 s con el modelo largo frente a 0,84 s con el
    mecánico; de 10 a 13 s más si el modelo largo no estaba cargado (p90 histórico de la espera con
    cambio de modelo: 31,9 s), y la siguiente llamada mecánica paga la vuelta (unos 5 s). Si el
    modelo largo falla, responde el de `code`, el de carga más cara. Mientras el backend cambia de
    modelo, los demás clientes que lo comparten lo ven arrancando.
  - **Cómo se apaga**: `LOCAL_DELEGATE_EXTRACT_TABLE_LONG=0` en el entorno del servidor, que la
    lee al arrancar.
  - **Lo que no ve**: un CSV de dos columnas (una coma por línea es media prosa), filas con celdas
    entre comillas que ocupan varias líneas, una fila TSV que empieza con la celda vacía, un CSV
    escrito con blanco tras cada coma y la última celda vacía, una fila con `=`, `[` o `: ` fuera
    de comillas (una URL con `?id=5`) o con una celda de más de 8 palabras, una tabla GFM detrás
    de `> ` o del `+` de un diff, tablas alineadas con espacios y las rejillas de
    `<div>` que solo lo dicen con clases (`row`, `cell`, `grid`, que también maquetan páginas sin
    tabla) siguen en el modelo mecánico y pueden cruzar. Del lado de subir de más: un `<tr` en una
    cadena de un JSON, un bloque de código o un diff también sube, y una enumeración corta en
    prosa (`Rojo, verde, azul y rosa.` en tres líneas seguidas) puede pasar por CSV, y una página
    que solo nombra `role="row"` pasa por ARIA. Una coma entre dos dígitos (`4,2`, `1,234`) no
    cuenta como estilo de CSV, así la prosa con cifras no sube.
  - **Lo que queda fuera**: el caso que abrió el #586 (33 KB, ya iba a `long`, el valor de una fila
    que nadie pidió) no queda arreglado, y no hay aviso de valor cruzado (su detector dio un aviso
    en falso en la prueba y vuelve a diseño). Un cruce que quede sale en silencio.

## `local_boilerplate`

```python
local_boilerplate(spec, language, target, overwrite=False) -> str
```

Genera código desde una especificación. **Escribe el resultado en `target` y devuelve solo un
recibo** de dos líneas (ruta, tamaño y los tokens que no entraron al contexto). Si respondió un
modelo de respaldo, el aviso va en el recibo, detrás; el fichero solo lleva lo que generó el modelo.

| Parámetro | | |
|---|---|---|
| `spec` | **obligatorio** | Qué debe hacer el código. |
| `language` | **obligatorio** | `python`, `typescript`, … |
| `target` | **obligatorio** | Ruta **absoluta** del archivo. Los directorios que falten se crean. |
| `overwrite` | `False` | Pisar `target` si existe. Sin él **falla antes de generar nada**. |

`target` es obligatorio **a propósito**: como parámetro opcional, el ahorro dependería de que quien
llama se acuerde de usarlo, y de eso hay tres mediciones seguidas con cero adopción. El código
generado no vuelve a tu contexto; para verlo, abre el archivo.

Desde la 0.48.0 (#542), con `overwrite=False` la escritura es de creación exclusiva: si `target`
aparece mientras el modelo genera, la tool da el error de «ya existe» y no lo trunca.

> **Cambió en la 0.27.0.** Antes devolvía el código. Si tienes una integración vieja que esperaba
> recibirlo, ahora recibe el recibo.

## `local_delegate`

```python
local_delegate(task, input, output_format, model=None, chunk="auto") -> str
```

La tool de escape: cualquier tarea texto→texto que no tenga tool propia.

| Parámetro | | |
|---|---|---|
| `task` | **obligatorio** | Qué hacer, en una frase. |
| `input` | **obligatorio** | El texto de entrada. |
| `output_format` | **obligatorio** | Qué forma debe tener la salida. **No es decorativo**: es lo que hace revisable el resultado. |
| `model` | auto | Fuerza un modelo del catálogo permitido. |
| `chunk` | `"auto"` | Cómo trocear si no cabe. |

Trocea **trozo a trozo**, porque una tarea genérica puede ser una transformación y fundir los
trozos perdería contenido.

## `local_lint_summary`

```python
local_lint_summary(path=None, text=None, max_words=200) -> str
```

Resume la salida de lint, tests o CI: qué falló, dónde y por qué, sin las mil líneas de ruido. Es
la tool para cuando un comando escupe más de lo que cabe — vuelca la salida a un archivo y pasa
`path`. Map-reduce si hace falta.

Con un log largo (el que va al rol largo, en una llamada o troceado), el programa pone delante la
lista de ficheros y códigos de regla que nombra el log, y si el resumen deja fuera alguno de los
diez ficheros o los diez códigos más nombrados, lo añade al final en una línea «Sin mencionar: …».

Con un log que no cabe en una llamada (troceado), el resumen tiene entrada solo para los **diez
ficheros más nombrados**; el programa añade al final cuántos ficheros más nombra el log («Y otros N
ficheros…»). Las cifras salen del programa: el total de cada uno de esos ficheros cuando el formato
lo permite (ruff, tsc) y las veces de cada código en todo el log; con logs que no dan cifras por
fichero (pytest, eslint), el resumen no da ninguna. Así un log de 150–210 k caracteres ya no deja el
resumen final cortado ni inventa recuentos de tests por fichero. Algún paso intermedio aún puede
acabar cortado, y entonces la respuesta lo avisa; lo que se pierde ahí lo cubre la lista del
programa.

**Recuentos por fichero y por código por programa (#717).** Con un log que dice el fichero de cada
código (ruff/flake8 conciso, ruff completo, tsc), la respuesta lleva, en cualquier tamaño, una línea
que escribe el programa, tras la de totales de tests y antes de los avisos: «Recuentos del log (leídos por programa, mandan sobre el texto):
pkg/core.py 3 (E501 2, E741 1) | pkg/util.py 1 (F401 1) · por código: E501 2, E741 1, F401 1.»
(hasta diez ficheros y diez códigos, y cuántos más hay). Si el resumen da otro total para un
fichero, otra cifra para un código (dentro de la entrada de un fichero o fuera de las entradas), o le
pone a un fichero un código que el log no le da, sale además `[local-delegate warning: el resumen da
otras cifras que el log: «pkg/core.py»: F401 (el log no lo tiene en ese fichero); …]`. Los números
de línea y columna no cuentan como cifras. Un párrafo sin sangría bajo un título de fichero
(`### a.py`) y lo que cuelga de él no se juzgan; una línea que nombra ficheros del log a media
línea solo avisa si su cifra no es ni la de esos ficheros ni la del log entero. Con otros
formatos (eslint stylish, pytest, CI) no se añade nada.

**Log de pytest con fallos.** Si el log trae el resumen de pytest (`FAILED …`/`ERROR …`) y sus
líneas cuadran con la de totales («1 failed, 660 passed in …»), el programa lee de ahí los fallos
reales, con el `fichero:línea` de cada traza, y se los da al modelo en lugar de la lista de
ficheros del log: un fichero que solo sale citado en el mensaje de un fallo es contexto de ese
fallo, y los ficheros sin fallos no tienen entrada (ni van en «Sin mencionar» ni en «Y otros N
ficheros…»). Después comprueba la respuesta contra esos fallos: si da entrada a un fichero sin
fallos, no nombra un fichero con fallos o cuenta mal sus fallos, la respuesta termina con
`[local-delegate warning: el resumen no cuadra con los fallos que el programa leyó en el log (N en
total: …). …]`, con los fallos reales. Si cuadra, sale tal cual.

**Entrada sin nada que resumir.** Si la entrada está vacía, solo trae espacios, es un informe JSON
sin diagnósticos (`[]`, `{}`, `null`, el `[{"filePath": …, "messages": []}]` de ESLint, el
`{"results": [], "errors": []}` de Semgrep o Bandit, el `"diagnostics": []` de Biome) o solo trae
líneas de «sin problemas» conocidas («All checks passed!», «0 problems», «✔ No problems found»,
«0 errors», «Success: no issues found…», un pytest donde todo pasó), responde el programa sin
llamar al modelo: «Sin hallazgos: la entrada no trae errores, avisos ni pruebas fallidas que
resumir», citando la línea del log cuando la hay, y con el recibo de lectura de siempre si se pasó
`path`. Como no corre ningún modelo, no se registra como delegación (igual que con el corte del
backend abierto). Cualquier otra cosa va al modelo, y si el resumen nombra ficheros que no aparecen
en la entrada, la respuesta termina con `[local-delegate warning: el resumen nombra ficheros que no aparecen en la entrada y
pueden ser inventados: …]`.

**Ficheros en verde de pytest (#688).** Un fichero que pytest solo nombra en líneas de progreso sin
fallos (`tests/test_a.py ....  [ 10%]`, también con colores, con `-v` y con `-v -n N`) no entra en
la lista de ficheros que se le da al modelo. Si el resumen aun así le da una entrada (el modelo lo
lee en el propio log), la respuesta termina con `[local-delegate warning: el resumen da entrada a
ficheros en los que el log no da ningún problema …]`, que nombra esos ficheros y los que el log sí
reporta. Con fallos en el log, ese caso ya lo avisa la comprobación de fallos de pytest.

**Líneas largas sin espacios.** Desde la 0.50.0 la búsqueda de ficheros del inventario y la de
contadores en las claves de un informe JSON van en tiempo lineal: la línea de puntos de
`python -m unittest` (20 000 puntos costaban unos 40 s de CPU) ya no bloquea el daemon, y los
ficheros encontrados son los mismos.

## `local_commit_msg`

```python
local_commit_msg(diff=None, path=None, style="conventional") -> str
```

Mensaje de commit a partir de un diff.

| Parámetro | | |
|---|---|---|
| `diff` / `path` | opcional | El diff. Para uno grande, vuélcalo a archivo y pasa `path`. |
| `style` | `"conventional"` | Estilo del mensaje. |

Hace map-reduce sobre el diff, y eso importa más de lo que parece: un diff que no cabe y se
**trunca** produce un mensaje que solo describe el principio del cambio.

**Idioma.** El prompt pide el mensaje entero (primera línea y cuerpo) en el idioma que fija
`LOCAL_DELEGATE_COMMIT_LANGUAGE` (`es`, `en`…; ver [Configuration](Configuration.md)). Sin la variable,
pide el idioma vigente del producto (desde la 0.36.0; con `diff`, el idioma predominante de los textos
del diff, la regla de antes, que en repos bilingües elegía uno u otro). Antes no pedía ninguno y el modelo elegía:
medido sobre 30 commits de un repo documentado en español, uno de los modelos escribió 17 en inglés.
Desde la 0.44.0 la precedencia es: `LOCAL_DELEGATE_COMMIT_LANGUAGE` → el idioma de los últimos commits
del repo que contiene el `path` (se leen los 20 últimos asuntos, sin lanzar `git`, y cuenta
solo si al menos 5 se pueden clasificar y el 70 % coincide en español o inglés) → el idioma del
producto. Un diff pasado como `diff=` o volcado en una carpeta temporal no tiene repo del que inferir.
Desde la 0.48.0, con `path`, si el idioma salió del producto porque no había repo o sus commits no
lo dejaban claro, el mensaje lleva detrás un `[local-delegate warning: …]` que dice qué idioma se
usó y cómo cambiarlo (#546). En un worktree recién creado, cuyo reflog aún no tiene commits, se lee
también el del git dir común (#548). Desde la 0.49.0, los asuntos salen de los
20 últimos commits de HEAD (siguiendo el primer padre), leídos del almacén de objetos de git (sueltos o
en packs, también como deltas) sin lanzar `git`; el reflog completa los votos si los objetos no se
pueden leer o dan muy pocos. De un commit de merge cuenta la primera línea del cuerpo (donde GitHub
pone el título del PR), no el asunto que escribe la herramienta («Merge pull request #N from…»). El reflog solo guarda lo que se tecleó en esa copia: una copia que recibe `main` con
`git pull` tiene líneas `pull: Fast-forward` sin asunto y unos pocos `commit:` antiguos, y votaba
«idioma no claro» en un repo con el historial en inglés (#548, reabierto). El comando `/local-commit` del mod guarda el diff dentro del
git dir del repo (se borra al terminar), así que toma el idioma del repo.

**Anclado al diff.** Desde la 0.44.0, en el map-reduce el paso final recibe, calculados sin modelo,
la lista de archivos con su estado (A/M/D/R) y las definiciones de primer nivel añadidas, quitadas o
tocadas, y se le pide no mencionar nada fuera de eso y de las notas: antes una nota vaga le dejaba
inventar conceptos que no estaban en el diff.

**Cuerpo.** Desde la 0.36.0 el mensaje lleva siempre un cuerpo de 2 a 6 viñetas que dicen qué
cambia y para qué, también en el paso final del map-reduce. Topes: 700 tokens en la llamada única y
250 palabras en el paso final. Antes el cuerpo era opcional, con 256 tokens y 90 palabras, y el
modelo paraba tras la primera línea (medido: 53–66 caracteres en 8 de 10 llamadas).

**Presupuesto de tiempo (desde la 0.50.0, #596).** Con un diff muy grande, si leer todas sus partes
no cabe en 95 s (el cliente MCP corta hacia los 120 s), deja de leer partes, y de repetir trozos
cortados o reagrupar notas cuando no da tiempo, y redacta el mensaje con lo leído y el inventario
completo de archivos. El mensaje avisa de cuánto se leyó.

**Condiciones cambiadas y tipo del diff (desde la 0.51.0, #636).** En el map-reduce, el paso final
recibe también las líneas `-`/`+` de las condiciones cambiadas, copiadas literales del diff (el
código antes que sus tests), y el tipo que marca el propio diff: una rama `fix/…`, un diff de solo
tests o solo documentación, o la sección del CHANGELOG donde entra la entrada (`### Corregido`,
`### Added`…) cuando su encabezado sale en el diff. Si el mensaje trae otro tipo, se cambia y se
avisa. Todo mensaje redactado por partes termina con un aviso que lo dice y lista esas condiciones,
para revisarlo sin tener el diff delante. Antes, con la condición en una sola parte, el mensaje
podía decir lo contrario de lo que hacía el cambio. Un diff que cabe en una llamada no cambia.

## `local_translate`

```python
local_translate(target_lang, text=None, path=None) -> str
```

Traduce. `target_lang` es obligatorio; la fuente va en `text` o `path`. Trocea **trozo a trozo**,
que es lo correcto al traducir: el resultado debe conservar el tamaño del original.

## `local_explain_code`

```python
local_explain_code(code=None, path=None, question=None) -> str
```

Explica código en prosa, con el modelo de código. Con `question` responde algo concreto en vez de
dar la explicación general. Si el archivo cabe en el rol de código, una llamada. Si no (desde la
0.36.0; antes se truncaba), map-reduce: lo parte por `def`/`class` de primer nivel sin cortar
ninguna definición (los decoradores van con la suya), toma notas por función en cada trozo y
redacta la explicación sobre las notas, la `question` y el **inventario de nombres de primer
nivel**, calculado en el servidor, para que no dé por completa una lista a la que le faltan
piezas. Desde la 0.43.0 las notas de cada trozo tienen un tope de salida propio, proporcional al
trozo y hasta `LOCAL_DELEGATE_CHUNK_MAX_TOKENS`, en vez del común de 764 tokens que las cortaba. Un fichero sin definiciones de ese tipo se parte por párrafos y líneas.

**Números de línea (desde la 0.44.0).** Con `path`, el modelo ve cada línea como `N| línea`, con su
número real en el fichero, también dentro de cada trozo del map-reduce; las notas dicen
`nombre (línea N)` y el paso final conserva `nombre: línea`. Así sirve para preguntar «¿en qué línea
está X?» y luego leer solo ese rango con `Read` (`offset`/`limit`) en vez del fichero entero. Con
`code=` en línea no se numera. Desde la 0.47.3 (issue #531), si el modelo copia ese prefijo `N| `
al principio de una línea de prosa de la respuesta, el servidor lo quita antes de verificar y de
devolverla; se conserva dentro de los bloques de código cercados y en una línea que reproduce tal
cual la línea N del fichero, porque ahí es una cita.

**La pregunta llega a cada paso (desde la 0.47.0, issue #504).** En un fichero troceado, cada trozo
anota solo lo que sirve para responder la `question` (o «Nada relevante en este fragmento») y el
paso final la responde o dice claramente que las notas no bastan. Con pregunta, la respuesta ya
no lleva la línea de nombres registrados no mencionados. Sin pregunta no cambia nada.

**Comprobación de las líneas citadas (desde la 0.47.0, issue #460).** Con `path` y `question`, el
servidor revisa al final la respuesta contra el fichero entero: las líneas citadas (`línea N`,
`líneas N-M`, `L123`, `nombre: 123`, `228/233/236`) en las que, ni en ellas ni una línea antes o
después, aparece nada de lo que nombra la frase que las cita salen en un aviso de líneas dudosas.
Además, cada identificador de código de la pregunta recibe una línea «Apariciones de `x` en el
fichero (búsqueda exacta): 233, 270, …», con un tope de 20. La prosa del modelo no se toca. Con
`code` o sin `question`, la salida no cambia. Desde la 0.50.0 (#616), si el fichero liga otro
nombre al citado (`TOOL = 'local_summarize'`, `summarize_fn = readSummarize`, `import … as`), una
línea que usa ese alias confirma la cita; una comparación o una expresión más larga no crean alias.
«La frase que las cita» es literal (#627): una cita se comprueba contra lo que nombra su frase y los
identificadores de la pregunta, no contra el resto del párrafo (ni un `;` ni «p. ej.» cortan la
frase); una cita entre paréntesis, contra su cláusula: lo que anotan los paréntesis y lo que les
sigue hasta la primera coma, `;`, `:` o conjunción. Si ahí no hay ningún identificador de código y
la pregunta tampoco nombra ninguno, la cita queda sin comprobar y no sale en el aviso. Una palabra
sin comillas invertidas justo antes del paréntesis cuenta solo si el fichero la escribe como
llamada, pegada a un `(`.

**Combinación de notas cortada (desde la 0.50.0, #598).** Troceado y con pregunta, un paso de
combinar notas cortado por `max_tokens` que no se puede partir se repite una vez con el doble de
margen de salida (dentro de lo que acepta el backend). Si sigue cortado, el aviso dice que fue al
combinar notas y que una afirmación de que algo no ocurre puede deberse al corte.

**Un «no hay información» que contradice la búsqueda exacta lleva aviso (issue #527).** Con `path`
y `question`, en un fichero troceado cada trozo recibe las líneas donde aparecen los identificadores
de la pregunta (calculadas por programa) y no puede despacharse con «Nada relevante»; el paso final
recibe esas líneas de todo el fichero. Si aun así la respuesta dice que no hay información
suficiente mientras la búsqueda exacta encuentra alguno de esos identificadores, se añade un aviso
`[local-delegate warning: …]`: la respuesta no se da por buena y conviene leer esas líneas.

**Premisa sin apoyo (desde la 0.48.0, issues #538 y #553).** Con `path` y `question`, si la
respuesta afirma una palabra de la pregunta que el fichero no contiene (por raíz, sin acentos, también
como cognado inglés), sin negarla en ninguna frase ni apoyarla en una línea citada o un identificador
del fichero, lleva un aviso: puede estar confirmando la premisa de la pregunta. Una respuesta que
niega la premisa («no hay retención: nunca borra») no avisa. Es una guarda por programa; el prompt
no cambia. Se comparan las nominalizaciones («retención», «rotación») y, desde el #538 reabierto,
los sustantivos en -ente/-ante («subagente», «cliente»). Si la respuesta da por hecho uno de esos
sustantivos solo en frases que sí se apoyan en código real («la partición por subagente se hace en
`by_side` (línea 9)»), lleva en cambio una nota: el fichero no nombra esa palabra y conviene
comprobar en esas líneas que el código haga eso de verdad.

**Diff troceado (desde la 0.49.0, #582).** Con `path` y un diff unificado, el modelo sabe que los
números de las cabeceras `@@` no son líneas del parche; al trocear, cada trozo sabe por programa qué
ficheros tiene y en qué líneas, se toma una nota por fichero y la respuesta termina con el índice
completo de ficheros y líneas, calculado sin modelo.

## `local_describe_image`

```python
local_describe_image(path, question=None, max_words=200) -> str
```

Describe una imagen o responde una pregunta sobre ella, con el modelo de visión. `path` es
obligatorio — la imagen la lee el servidor, no la adjuntas tú.

Es **imagen→texto** y nada más: no genera ni edita imágenes. El tope de tamaño lo pone
`LOCAL_DELEGATE_MAX_IMAGE_MB` (8 MB por defecto).

**No mide (desde #663).** Sirve para el contenido y la composición general, no para verificar
alineación, tamaños, distancias, espaciados ni si un texto salta de línea al píxel: el modelo de
visión afirmó que un botón estaba desalineado entre dos barras y que un valor se partía en dos
líneas, y las medidas del DOM (`getBoundingClientRect`, `Range.getClientRects`) lo desmintieron.
Eso se mide. Cuando la pregunta o la respuesta usan las palabras habituales de alineación,
centrado, píxeles, distancias, márgenes, desplazamientos, tamaños comparados, espaciado o saltos
de línea (en español o en inglés), detrás de la respuesta del modelo va un
`[local-delegate warning: un modelo de visión no mide: …]`, antes del recibo de ahorro. Es una
guarda por programa, por palabras: el prompt del rol `vision` no cambia, la respuesta del modelo
se devuelve como vino y una descripción que use esas palabras sin medir nada («un margen amplio»)
también lleva el aviso.

## `local_job`

```python
local_job(action, tool=None, arguments=None, job_id=None, wait_s=20) -> str
```

Corre una tool de lectura en segundo plano, para que una lectura larga (un fichero enorme, muchos
trozos) no te deje esperando ni la corte el plazo del cliente. Una sola tool con tres acciones:

- `action="start"`: `tool` es una tool de solo lectura que acepta `path` (`local_summarize`,
  `local_extract`, `local_lint_summary`, `local_commit_msg`, `local_translate`,
  `local_explain_code`, `local_describe_image`) y `arguments`, sus argumentos como en una llamada
  directa. Devuelve al momento `{"job_id", "state": "running"}`.
- `action="status"`: espera como mucho `wait_s` segundos (20 como máximo) a que termine y
  devuelve su `state`: `running` con `progress` e `inflight` (la fase: turno, plaza, trozo),
  `done` con `result` (lo mismo que daría la llamada directa), o `failed`/`cancelled` con `error`.
- `action="cancel"`: para el trabajo en su siguiente punto de parada y libera su turno y su plaza.

Un trabajo vive en el daemon: corre con el mismo turno, la misma plaza y el mismo plazo
(`LOCAL_DELEGATE_CALL_MAX_S`) que una llamada directa, y se guarda 30 minutos después de terminar.
No arranca con la delegación apagada. Como mucho 8 a la vez. Escribe **una sola fila** en el log de
uso, la de su tool, con el campo `job`; consultarlo no escribe nada, así que el ahorro no se cuenta
dos veces. No admite tools que escriben (`local_boilerplate`) ni argumentos con `target`.

## `local_status`

```python
local_status() -> str
```

Diagnóstico de solo lectura: backend, catálogo de modelos, ruta del log, VRAM y RAM del sistema,
las cadenas de respaldo resueltas (con el paso `loaded`, y «sin residente» o «residente: X» según
haya en la config de llama-swap algún modelo con TTL efectivo 0) y los modelos enfriados, con el
tiempo que les queda y cuántas veces seguidas han vuelto a entrar. Además, el **turno** del daemon
(«Turno: sí (choques: …; en uso: …; esperan: N)» o «Turno: no (<motivo>)») y el **ritmo de
referencia** de cada modelo (la mediana de tok/s con la que se decide «lento», y cuántas muestras
tiene).
**No llama al backend de chat**, así que sirve para saber si el backend responde, pero **no**
prueba que la credencial funcione — para eso hace falta una tool que ejerza el modelo de verdad.
Para el diagnóstico completo de la instalación, `local-delegate doctor` (ver
[Instalación](Integration-install.md)).

---

## Si el modelo entra en bucle

A veces un modelo termina su respuesta repitiendo la misma línea, frase o bloque hasta agotar
`max_tokens` (#807). Las tools de texto no entregan eso:

- Si el final repite lo mismo cuatro veces o más, se recorta y el resultado lleva un aviso.
- Si la salida se cortó por `max_tokens` o la repetición ocupa más de un tercio, se reintenta una vez
  con freno a la repetición (`frequency_penalty`), y se usa esa respuesta si sale limpia.
- La entrada dice cuánta repetición es legítima. Lo que ella repite se conserva tantas veces como lo
  repite, y en `local_translate` y `local_delegate` la salida puede llevar tantas filas iguales
  seguidas como la entrada, aunque el texto sea otro.
- En `local_boilerplate` y `local_describe_image`, donde diez filas iguales pueden ser lo pedido,
  solo cuenta como bucle la respuesta que agotó `max_tokens` repitiendo.
- `local_extract` y `local_classify` no pasan por aquí: su salida es JSON y tiene su propia validación.

## Qué modelo usa cada perfil

Cuatro perfiles, todos cambiables por entorno (ver [Configuration](Configuration.md)):

| Perfil | Variable | Por defecto | Lo usan |
|---|---|---|---|
| mecánico | `LOCAL_DELEGATE_MODEL_MECHANICAL` | `gemma3-4b` | resumir, clasificar, extraer, traducir, delegar |
| contexto largo | `LOCAL_DELEGATE_MODEL_LONG` | `qwen38-27b` (respaldo: `gemma4-26b-a4b`) | los mismos, cuando la entrada es grande |
| código | `LOCAL_DELEGATE_MODEL_CODE` | `inkling2-mini` (anterior: `qwen36-35b-a3b`) | boilerplate, commit-msg, explicar código, campos de líneas de `local_extract` en código |
| visión | `LOCAL_DELEGATE_MODEL_VISION` | `qwen36-35b-a3b-vision` (ligera: `gemma4-12b`) | describir imágenes |

Visión usa por defecto Qwen3.6 35B-A3B con `--mmproj` desde la 0.55.0: en la medición de #699 no
inventó ningún defecto de layout (gemma4-12b, 5 de 9). En una máquina con menos VRAM, `LOCAL_DELEGATE_MODEL_VISION=gemma4-12b`.

El salto de mecánico a largo es **automático** y se decide sondeando el tamaño: bytes del archivo
para `path`, caracteres para `text`.

## Turno: dos tools que no se quitan el modelo

En el daemon, con un llama-swap local y `LLAMASWAP_CONFIG` legible, cada delegación **pide turno**
antes de su plaza de concurrencia. Dos modelos **chocan** si cargar uno desaloja al otro, con la
misma regla que llama-swap (mismo grupo con `swap: true`, o uno `exclusive` y el otro no
`persistent`). Una delegación cuyo modelo choca con lo que está en uso **espera**, en cola; una con
un modelo compatible pasa sin esperar si tampoco choca con lo que piden las de delante. Así, un
resumen y un mensaje de commit lanzados a la vez ya no se desalojan el modelo el uno al otro: el
segundo espera y luego carga el suyo.

- El panel enseña esa espera como **espera local** («esperando turno del daemon (en uso: …)»), y el
  log guarda cuánto duró (`turn_wait_ms`).
- Un salto de respaldo **suelta** su plaza y pide turno para el modelo nuevo, al final de la cola.
- Red de seguridad: si la primera de la cola lleva `LOCAL_DELEGATE_TURN_MAX_S` (600 s) esperando
  **y** el daemon lleva otros tantos sin que empiece ni termine ninguna llamada al backend, se le
  concede igual (`turn: "forced"` en el log).
- Sin topología (sin `LLAMASWAP_CONFIG`, router `matrix`, backend remoto…) no hay turno y todo va
  como antes; `local_status` dice por qué. Los procesos que no pasan por el daemon (un `stdio`
  suelto, la Mac) no piden turno.
- Una espera de turno más la inferencia puede pasar del plazo de tu cliente MCP: ver
  [plazos de los clientes](Integration-install.md#plazos-de-los-clientes-mcp).

## Afinidad: usar el modelo que ya está cargado

Si el modelo grande ya está en memoria, a veces es mejor usarlo para una tarea mecánica que
desalojarlo para cargar el pequeño. El daemon lo hace **solo** donde una medición previa lo aprobó:
una celda «tool → modelo alternativo» que pasó, frente al modelo del rol, el criterio de aprobación
escrito antes de medir (`benchmarks/afinidad-2026-10/veredicto.json`). Hoy hay **cuatro celdas aprobadas** (la de lint, una por idioma), todas
frente al rol mecánico (`gemma3-4b`); la de commit se midió frente al rol de código:

| Tool | Alternativo | Estado |
| --- | --- | --- |
| `local_translate` | `gemma4-26b-a4b` | aprobada |
| `local_translate` | `qwen36-35b-a3b` | aprobada |
| `local_lint_summary` | `gemma4-26b-a4b` | aprobada en la 0.35, rechazada en la 0.36.0 (el modelo dejaba de nombrar los códigos de regla) y **aprobada de nuevo, una celda por idioma** (`es` y `en`), desde que la llamada mecánica lleva el inventario de códigos del log; la celda del otro idioma no se usa (`benchmarks/afinidad-2026-10/reevaluation-lint-counts/verdict.json`) |
| `local_delegate` | `gemma4-26b-a4b` | aprobada |
| `local_classify`, `local_extract` (los dos alternativos); `local_lint_summary` y `local_delegate` con `qwen36-35b-a3b` | — | rechazadas |
| `local_commit_msg` | `gemma4-26b-a4b` | rechazada, frente a `qwen36-35b-a3b` (el rol de código); además, por decisión del usuario, sin afinidad de commit |

`local_summarize` queda fuera, y nunca se va de código o largo al modelo mecánico ni con `model`
explícito. Con una celda aprobada, el alternativo se usa si está en uso por el propio daemon o
**cargado con margen**: `ready` en `/running`, sin un cambio de modelo pendiente de otro cliente que
lo desalojaría, y con TTL 0, una petición en vuelo o al menos `LOCAL_DELEGATE_AFFINITY_MARGIN_S` (5 s)
de TTL por delante. Si alguien espera turno, la afinidad no se cuela. Si el rol ya está cargado, se
usa el rol.

- **Huella.** Cada celda se midió con un GGUF, unos flags (`-ncmoe`, contexto, cachés, `--reasoning`,
  `--mmproj`) y unos prompts concretos. Si la config vigente difiere, la celda no se usa y `doctor`
  avisa («afinidad sin base»). En **otra máquina**, donde las rutas de los GGUF medidos no existen,
  la afinidad queda **inerte** y `doctor` lo dice en el detalle, sin `[WARN]`.
- **Si falla el alternativo**, se prueba el modelo del rol y luego su cadena, también por un fallo
  de capacidad (la afinidad la eligió el daemon, no quien llama). Fuera de la afinidad, un fallo de
  capacidad sigue sin respaldo si no hay nada en `loaded` (ver [Configuration](Configuration.md#respaldo-entre-modelos)).
- Con el modelo del rol en enfriamiento no hay afinidad: va a la cadena del rol, como siempre.
- En el log: `routing: "affinity"`, `model_requested` (el del rol), `affinity_foreign_flight` y, si
  el alternativo hubo que cargarlo, `affinity_failed`; si el alternativo falló, `affinity_dropped` y
  `affinity_dropped_class`. **No cuenta como respaldo** en el panel. Ver
  [Savings & metrics](Savings-and-metrics.md#qué-se-mide).

## Cuándo NO delegar

Estas tools son para pasos mecánicos con un formato de salida claro. Lo que pide criterio,
arquitectura, razonamiento encadenado o cruzar varias fuentes **no** se delega: el ahorro no
compensa un resultado que hay que rehacer.

## Ver también

- **[Savings & metrics](Savings-and-metrics.md)** — cómo se cuenta el ahorro de cada llamada.
- **[Backend remoto](Remote-backend.md)** — dónde se resuelve `path` cuando el modelo está en otra máquina.
- **[Troubleshooting](Troubleshooting.md)** — qué hacer cuando una tool responde `401` o el backend no está.
- **[Local, API o GPU alquilada](Cloud-or-local.md)** — cuándo conviene cada backend, qué sale de la máquina y cómo se midió la fidelidad de las tools de texto.
