# Revisión final del rediseño (revisor independiente, 2026-12-25)

Veredicto: **lista para publicar con los arreglos materiales**. La dirección es buena y no necesita otra
pasada. Los arreglos 1 a 4 y 6 van antes de publicar y piden capturas nuevas. Se mantienen: la retícula de
133 hojas contables, el horizonte cielo/tierra, los campos planos con Jost y la honestidad de `p_note`.
No añadir más efectos: con dos momentos ligados al scroll basta.

Aviso: varias capturas eran anteriores al código final (`site.css` cambió después). Todas se rehacen al
terminar.

## Arreglos materiales, por orden

### 1. El argumento no cabe en la primera pantalla
- A 1440 px el horizonte está en y=822; a 900 px de alto «~300 tokens» sale cortado; en un portátil con
  ~790 px útiles no se ve nada de verde; a 390×844, «40 000 tokens» empieza en y≈855. La web vive de
  comparar 133 con 1 y el visitante solo ve la mitad.
- Escritorio (`index.astro:39-65`, `site.css:39-40`), meta: horizonte ≤ 680 px a 1440×790:
  `--text-display: clamp(2.7rem, min(7.6vw, 11svh), 6rem)`; `h1` con `lg:pt-4` y `split` con `lg:pt-7`; un
  solo `--u: min(100cqi / 19, 3.4svh)` para la altura de fila y las hojas; el contador, en la fila del
  tercio de hoja, que está casi vacía.
- Móvil: `hero_facts` debajo de la figura y quitar el `pt-6` de `unit`.
- Leyenda: «Cada hoja son 300 tokens…» pasa al `figcaption`, pegada a la retícula (hoy está en la otra
  columna, tras un hueco de unos 100 px).

### 2. La hoja amarilla rompe la escala
- Mide ~84×122 px frente a 28×41 de las grises, unas 9 veces su área (`index.astro:90`). La imagen social
  tiene el mismo fallo (`og-image.src.html`: `--u: 88px` frente a `29px`). «Cada hoja son 300 tokens» deja
  de ser verdad en el dibujo: el 133 a 1 se ve como 133 a 9.
- Cambio: la misma `--u` que la retícula, alineada con la primera columna y tocando el horizonte. El peso
  lo pone el vacío verde alrededor. Si queda floja, se agranda la cifra «~300 tokens» a `text-head`, no la
  ficha. Regenerar `og-image.png`.

### 3. Los colores se contradicen en las cifras
- Sección `proof` de `index.astro`: Gemma 4 26B y Qwen3.6 35B salen en gris «nube», pero son modelos
  locales; toda la sección va sobre cielo, que significa nube. En servicios, el dinero va en verde «tu
  máquina» (`ServicesPage.astro:36`). El lector entenderá «local gana a la nube», que no se midió.
- Cambio: las dos series en `--local`; el ganador se distingue por la cuenta y el peso 600 de su etiqueta.
  Fondo de `proof` a `bg-paper`. Leyenda y círculos de precio en `--ink`. Título: «27 de 30 mensajes de
  commit preferidos a ciegas frente a Gemma 4 26B», diciendo ahí mismo que el juez fue un agente.

### 4. El foco del teclado desaparece en varios controles
- Causa: `base.css:17` usa `outline: currentColor`, así que el anillo toma el color del texto del botón.
  Contraste del anillo: «Copiar» en instalación 1,0:1 (claro) y 1,2:1 (oscuro); «Copiar» en la portada
  oscura 1,1:1; ES/EN pulsado 1,0:1; «Ver en GitHub» 2,4:1 y 1,7:1.
- Cambio: `:focus-visible { outline: 3px solid var(--focus, var(--ink)) }`, con `--focus: var(--on-slab)`
  en `.install` y `--focus: var(--on-ground)` en las zonas verdes. Comprobar con capturas de foco en los
  dos temas.

### 5. El remate de la animación principal se pierde y el recibo parece a medias
- Portada (`site.css:87`): termina a `46vh` de scroll, pero el contador está en y≈416; a 900 px llega a
  133/133 justo al salir de pantalla, a 1080 px nadie ve el final. Usar `animation-range: 0 260px` y medir
  de nuevo tras el arreglo 1.
- Recibo (`site.css:92-96`): en reposo se ve «4.50 M» con 66 de 75 hojas y «0.12 M» con ninguna; además el
  contorno significa «no subió» en la portada y «aún sin dibujar» aquí. Quitar la capa `.empty` del recibo
  y acabar antes: `animation-range: entry 0% cover 20%`.

### 6. Frases que prometen de más o se contradicen (`home.ts`, los dos idiomas)
- `same`, «el mismo trabajo y el mismo resultado»: la propia web enseña 10 de 11 aciertos, y un fichero no
  «paga» una ventana. Propuesta: «Tu agente recibe el resumen que pidió. Lo que cambia es que **el fichero
  nunca entra en tu ventana**: ni la ocupa ni gasta tu cuota». En inglés: «Your agent gets the summary it
  asked for. What changes is that **the file never enters your window**: it takes up no room and uses none
  of your quota».
- `install_p`, «no estimaciones»: `p3_how` explica que los tokens se convierten con una tabla de densidad.
  Propuesta: «…con las llamadas reales a tu backend y el ahorro estimado al lado».
- «0 pagado a tu GPU»: sin unidad, y la luz cuesta. Quitar ese dato.
- «≈ 24 USD»: no dice la tarifa (sale a unos 3,74 USD por millón) y no se encontró la fuente. Escribir
  modelo, precio y fecha, o quitarlo. Decisión del responsable: la única fuente válida es la tabla de
  precios del propio producto, `src/local_delegate/resources/data/prices.json`; si de ahí sale un precio de
  entrada claro, se recalcula la cifra y se dice modelo, precio por millón y fecha de la tabla; si no, se
  quita el dato.

### 7. La segunda mitad pesa demasiado y pierde impacto
- 7188 px en escritorio y 8436 en móvil. Desde «Once tools» no hay ningún golpe visual. «Volumen de
  ejemplo» sale tres veces y «el fichero no entra», otras tres.
- Cambio: el recibo sobre `--ground`, con hojas en `--on-ground` (el sitio natural del trabajo que se quedó
  en tu máquina y el segundo momento fuerte). Unir el bloque `path` con «Una frase decide la vía». Quitar
  la última frase de `p_note` y la primera de `receipt_foot`. `--spacing-section: clamp(56px, 7.5vw,
  104px)`.

### 8. Servicios se quedó atrás
- Sin menú (solo la marca y «English»); «Paquetes» en plural anuncia uno solo; los dos párrafos de la
  derecha repiten que el precio final se acuerda; título y texto se alinean por abajo y «Servicios» flota.
- Cambio: el mismo encabezado que la portada, con el conmutador ES/EN como enlaces. «Paquete», o
  directamente «Puesta en marcha» como `h2`. Un solo párrafo: «El precio final se acuerda contigo dentro de
  ese rango, según el número de equipos y backends». `items-start` en lugar de `items-end`.

## Falta respecto del contrato
- Sin `popover`, el contrato decía «cambia el texto del botón»: el script no lo hace (ver pulido, «Copiado»).

## Pulido
- Números en español: conviven «4.50 M», «1.500» y «40 000». Dejar «4,50 M», «6,42 M», «1500 a 5000 USD»;
  el punto decimal solo en inglés.
- «Dos comandos» muestra tres: separar `doctor` con un subtítulo, «Para comprobarlo».
- Titular a 390 px: parte «por / qué». Espacios duros en «por qué ir».
- ES/EN: botones de 40 px de alto (`site.css:25`), subir a 44. Enlaces del pie, `py-2`.
- Aviso «Copiado»: tapa el final del texto de la portada. Mejor cambiar la etiqueta del botón a «Copiado»
  1,8 s, con ancho fijo; cubre también los navegadores sin `popover` y la denegación del portapapeles, que
  hoy calla.
- Lista de tools (`site.css:54`): al pasar el ratón el resto baja a opacidad 0,55 y su texto cae a ~2,7:1.
  Quitar el efecto o resaltar solo la fila señalada.
- Hojas de las cifras a 390 px: ~11 px, se cuentan mal. Partir las 27 en filas de 10, con `--u` cerca de
  20 px.
- Comando a 390 px: 13 px; el de la portada admite 14,5. En `doctor`, quitar «pid 5012».
- Tema oscuro: cuidado y con AA. Lo flojo es la sección de instalación, casi igual que el papel (1,1:1):
  subir `--slab` a `oklch(0.27 0.03 250)` y revisar los comandos.
- Inglés: «One sentence picks the track» → «One sentence decides the route». «The mechanical does not have
  to go to the cloud» → «Mechanical work doesn't have to go to the cloud». «preferred blind with» →
  «preferred in a blind test». «The context preserved you see» → «The preserved context you see».
- Pie: «Servicios» es el único enlace. Enlazar también MIT y el autor.
- A confirmar con captura nueva: «Skip to content» sin estilo empujaba la página 28 px en
  `index-800-light-en`; «40 000» en la versión inglesa debe ser `40,000`.
