# Dirección de diseño del panel

Fecha: 2026-12-25. Alcance: la página del daemon (`frontend/apps/panel`). El mundo visual ya existe: es el
de la web pública (`site-design/design-notes.md`). Aquí se decide cómo trabaja ese mundo cuando lo que se
abre es una herramienta. Producto y público, en `PRODUCT.md`.

## La dirección en cinco líneas

- **Concepto:** el parte del día de tu máquina. Arriba, un campo de color a todo el ancho dice qué pasa
  ahora; debajo, sobre papel, las cuentas del periodo; al final, el registro.
- **El campo es un dato, no un adorno:** verde si la inferencia corre en una máquina tuya, cielo si el
  backend es una API de pago (la nube) y pizarra si no hay conexión. Se nota antes de leer.
- **Fichas contables:** una delegación troceada enseña una hoja por trozo, llena la hecha y vacía la que
  falta. Es la misma hoja de la web, aquí con el progreso real.
- **Papel reglado en vez de tarjetas:** bloques separados por líneas finas y espacio, esquinas rectas, sin
  sombras ni cajas dentro de cajas. La densidad la da la retícula.
- **Sobria:** un solo tamaño grande por sección (el estado y el neto). Lo demás, texto de tabla.

## Contrato

- **THESIS:** primero ahora, después cuánto, al final qué pasó. Rechaza la rejilla de tarjetas iguales con
  icono y el fondo negro con brillos.
- **OWN-WORLD:** campos planos, Jost, líneas de 1 px, hojas contables; mono del sistema solo para nombres
  de máquina (tools, modelos, rutas).
- **STORY:** abro, veo el color y el estado; veo qué modelo está montado y qué se está procesando; bajo y
  leo el neto; si algo me extraña, abro la fila.
- **FIRST VIEWPORT:** barra con marca, versión, indicador, secciones, idioma, tema y ayuda; debajo, el
  campo de «Ahora» con el backend y sus modelos a la izquierda y lo que está en curso, con la última
  terminada, a la derecha. A 1440 × 790 asoma además el neto. A 390 × 844 caben estado, modelos y la
  primera delegación en curso.
- **FORM:** estructura fijada por el encargo (REQ-002), así que no hubo sorteo de composiciones: superficie
  nueva dentro de un mundo ya establecido.
- **FINISH:** termina con capturas miradas en los dos temas y con la revisión final independiente (T13).

## Orden de la información

1. **Ahora** (no depende del rango): backend y causa, dónde corre, modelos con su rol; en curso, por grupos
   (procesando, esperando al backend, en cola); última terminada, siempre visible y no solo en reposo.
2. **Ahorro** (depende del rango): la barra de filtros vive aquí, pegada arriba al bajar, porque no afecta
   a «Ahora». Neto con bruto, devuelto y acumulado; libro de cinco cifras (delegaciones, generado, coste
   local, latencia, errores); equivalente a precio de API; gasto real, cuota e imágenes si los hay; gráficas.
3. **Detalle** (depende del rango): actividad; quién delegó; por proyecto; hooks si los hay.
4. **Máquina** (no depende del rango): sistema, procesos, rendimiento del backend y tools. Va aparte para
   que el filtro de arriba no parezca mandar sobre ella.

> Cambio del 2026-12-26 (0.58.1), a pedido del dueño tras ver el panel publicado: «Máquina» sube justo
> debajo del bloque principal de «Ahorro», y lo que venía después de ese bloque (precio de API, gasto,
> cuota, imágenes y gráficas) pasa a una sección propia, «Desglose», antes de «Detalle». Son cinco
> secciones y cinco enlaces. Se acepta el coste que este apartado quería evitar: la barra de filtros
> queda pegada arriba también sobre «Máquina», que no depende de ella.

Cambios de sitio respecto al panel de antes: sistema, tools y rendimiento bajan a «Máquina»; los filtros
pasan de la cabecera a la sección que gobiernan; las cinco cifras dejan de ser tarjetas; la gráfica de dos
ejes se parte en dos (neto y delegaciones) que comparten los días.

## Tokens

En `frontend/packages/ui/src/theme.css`, junto a los de la web. El tema lo manda `data-theme` en `<html>`; sin
ese atributo manda el sistema, y la web, que no lo usa, queda igual.

| Token | Papel |
| --- | --- |
| `--ok`, `--warn`, `--bad` | Estado, siempre con palabra o icono al lado. No son el verde de «tu máquina» |
| `--series-1` … `--series-4` | Series de gráficas, en este orden: verde, azul, ocre, magenta |
| `--on-ground-soft` | Texto secundario sobre la tierra |
| `--field-sky`, `--field-sky-soft`, `--field-slab` | Los campos «API de pago» y «sin conexión». En claro son `--sky` y `--slab`; en oscuro se separan entre sí y del papel. Viven en `panel.css`: la web no los ve |
| `--local-text` | Cifras que se quedaron en tu máquina, como texto sobre papel |

Las cuatro series pasan el validador en los dos temas (banda de luminosidad, separación para daltonismo
≥ 16 y contraste ≥ 3:1 con el papel). Cada gráfica usa una sola serie, salvo el origen de la entrada, que
lleva sus etiquetas escritas: nada se distingue solo por el color. Amarillo (`--answer`) para lo devuelto y
para la elección activa.

**Tipografía:** escala fija en rem (0,8125 / 0,875 / 1 / 1,125 / 1,5 / 2,25 / 3,5). Cifras alineadas a la
derecha. **Espaciado:** pasos de 4 px; 12–16 dentro de un bloque, 40–56 entre bloques, 72 entre secciones.
Controles de 36 px en escritorio y 44 en móvil. Foco de 3 px con `--focus`, que cada campo define.

## Estados

| Sección | Cargando | Vacío | Error de su ruta | Parcial |
| --- | --- | --- | --- | --- |
| Backend | «Consultando el backend…» | El backend no expone modelos | Línea de aviso; se conserva lo último, atenuado | Un fallo suelto no cambia nada; al segundo, «caído» con su causa y filas del catálogo en «desconocido» |
| En curso | Igual | «Nada en curso» y la última terminada | Línea de aviso | Campos que falten no se pintan |
| Cifras y coste | «–» en su sitio | Ceros y «–» en latencia; el coste no sale | Línea de aviso en la sección | Gasto, cuota e imágenes solo si tienen datos |
| Gráficas | Hueco del mismo alto | Ocultas: lo dice «Actividad». Con el registro vacío, «Sin delegaciones todavía» | Línea de aviso en su sitio | Sin Chart.js lo dicen y salen las tablas que hay detrás de cada dibujo |
| Actividad | «Cargando…» | «Sin actividad en el rango seleccionado» y el botón «Ver todo el histórico»; con el registro vacío, «Sin delegaciones todavía» | Línea de aviso en la tabla | Eventos viejos sin campos nuevos |
| Clientes, proyectos | Ocultos | Ocultos | Ocultos: el aviso ya lo da «Ahorro» | — |
| Hooks | Oculto | Oculto si no hay telemetría | La sección sale con su línea de aviso | Sin motivos, solo la primera tabla |
| Máquina | «Leyendo métricas…» | «Ningún proceso del backend detectado» | Línea de aviso | «—» en lo que no se mide |

Si el propio daemon deja de contestar, el campo pasa a pizarra con «Sin conexión», el indicador de arriba a
«Sin conexión», sale la hora del último dato y lo que se supo queda en tinta suave y sin verde, también en
«Ahorro» y «Detalle». Se atenúa con color, no con opacidad, para conservar el contraste. El indicador mira
primero el backend: caído o sin acceso, lo dice él también, y nunca «En vivo».

Sin JavaScript: solo la marca y un aviso en los dos idiomas. Nada parpadea mientras carga.

**Umbrales.** RAM: aviso desde 85 % («justa») y alarma desde 93 % («al límite»). VRAM: solo desde 97 %, porque
llenarla es su trabajo. La carga de la GPU no avisa nunca. Errores en rojo desde el 5 % del rango.

**Backend de pago.** «Generado» y «Entrada procesada» no hablan de modelos locales ni de GPU; el gasto real va
antes que el equivalente, que baja a tamaño de tabla. Vale también si el rango mezcla los dos orígenes.

## En el móvil

Hasta 760 px la cabecera tiene marca e indicador, y debajo los cuatro enlaces, de 44 px, que son lo único que
queda pegado arriba al bajar. Al ir a «Ahorro» se ve también el rango. Las tablas anchas pasan a filas de dos
líneas con lo importante en la primera; un modelo frío ocupa una sola.

## Movimiento

Solo tres gestos, de 180 a 600 ms y con salida suave: una delegación que entra abre su fila; una cifra que
cambia por datos nuevos se subraya en amarillo y se apaga; un trozo que termina llena su hoja. Cambiar de
rango, idioma o tema no anima cifras. Con `prefers-reduced-motion`, ninguno. Nada en bucle.
