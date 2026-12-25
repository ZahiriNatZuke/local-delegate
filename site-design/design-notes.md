# Dirección de diseño de la web

Fecha: 2026-12-25. Alcance: la portada, las dos páginas de servicios y la imagen social. El código está en
`frontend/apps/site`; los tokens y las fichas, en `frontend/packages/ui`. Modo de Impeccable: *Persuade*.

## A quién le habla

A alguien que programa con un agente y vigila su cuota. Llega desde GitHub o PyPI, casi siempre en
horario de trabajo y con el tema de su sistema, y quiere tres cosas: qué hace, si es verdad y cómo se
instala.

## La dirección en cinco líneas

- **Concepto:** estadística dibujada (Isotype, Viena, años 30): la cantidad se cuenta en fichas iguales.
  40 000 tokens son 133 hojas y un tercio; el resumen, una.
- **Paleta:** cuatro papeles fijos. Cielo azul = la nube; tierra verde = tu máquina; amarillo = lo que
  vuelve al agente; tinta = texto y acciones.
- **Tipografía:** Jost variable, alojada aquí, heredera de la Futura que usaban aquellas láminas. Mono del
  sistema solo para comandos y nombres de tools.
- **Movimiento:** un gesto propio, las hojas que dejan de subir una a una al bajar por la página. La misma
  gramática rellena el recibo. Nada se mueve solo.
- **Llamativa pero seria:** el impacto sale del tamaño, el color plano y una cuenta que se puede
  comprobar, no de efectos.

## Contrato

- **THESIS:** la página es una lámina estadística del ahorro. Rechaza el héroe centrado con captura, las
  tarjetas iguales y el fondo negro con neón.
- **OWN-WORLD:** campos planos de cielo y tierra, un horizonte, fichas idénticas en retícula, esquinas
  rectas, sin sombras ni degradados.
- **STORY:** veo 133 hojas contra una; entiendo que el fichero no entra en mi ventana; leo la regla, las
  tools y las cifras con su fuente; instalo.
- **FIRST VIEWPORT:** titular a todo el ancho sobre el cielo; debajo, explicación y comando de instalación
  a la izquierda y la retícula de 19 × 7 hojas a la derecha, apoyada en el horizonte; debajo, la tierra
  verde con una sola hoja amarilla, a la misma escala. El horizonte se ve sin bajar: y=653 a 1440 × 790 e
  y=752 a 390 × 844. En una columna estrecha «Copiar» es un icono, para que el comando quepa en una línea.
- **FORM:** lámina Isotype, quinta de siete candidatas (mapa de flujo de Minard, plano hidráulico, ficha
  de biblioteca, línea de carga de un barco, Isotype, recibo de imprenta, mapa meteorológico). La asignó el
  sorteo de Impeccable. seed: none (unavailable)
- **FINISH:** unreviewed and undocumented is unfinished; this build ends with the finish review, the
  verdict, DESIGN.md, and every shipping raster carrying its provenance

Las cinco cartas externas del sorteo (jardín de lluvia, brocado jacquard, mascota pastel, quiosco de
ekiben, instrumentos de vuelo) se descartaron: ninguna explica mejor el producto. Del brocado queda una
disciplina: cada figura se compone de unidades enteras y contables.

## Reglas de las fichas

- Una ficha vale lo mismo y mide lo mismo dentro de una lámina, y el valor se escribe al lado. Para dar
  peso a una cantidad pequeña se agranda la cifra, nunca la ficha.
- Portada: 1 hoja = 300 tokens. 40 000 / 300 = 133,3, o sea 7 filas de 19 y un tercio de hoja.
- Recibo: 1 hoja = 60 000 tokens. 75 + 25 + 4 + 2 + 1 = 107 hojas = 6,42 M. Va sobre tierra: es el
  trabajo que se quedó en casa y el segundo momento fuerte de la página.
- Cifras medidas: 1 hoja = 1 caso, en grupos de diez. Los modelos comparados son todos locales, así que van
  todos en verde y sobre papel; el ganador se distingue por la cuenta y el peso de su etiqueta.
- Servicios: 1 círculo = 500 USD; 3 llenos y 7 vacíos dan el rango de 1500 a 5000. En tinta: el
  dinero no es «tu máquina».
- La cifra en dólares se calcula al construir con `src/local_delegate/resources/data/prices.json`: 6,42 M por
  el precio de entrada de Claude Opus 5.5. La página dice modelo, precio y fecha de la tabla.
- Decimales con coma en español y con punto en inglés.
- Verde solo para «se queda en tu máquina». Nunca para la nube ni para marcar un estado de la interfaz.

## Tokens

Viven en `frontend/packages/ui/src/theme.css`, que también los expone como tema de Tailwind (la paleta, los
radios y las sombras de Tailwind están apagados). El tema oscuro cambia solo los colores.

| Token | Papel |
| --- | --- |
| `--sky` | La nube, y la portada |
| `--paper` | Fondo de lectura |
| `--ink`, `--ink-soft` | Texto principal y secundario |
| `--cloud`, `--cloud-text` | Fichas y texto de la vía cara |
| `--ground`, `--on-ground` | Tu máquina, y el texto encima |
| `--local` | Fichas que se quedan en tu máquina, sobre papel |
| `--answer` | Lo que vuelve al agente |

El espaciado entre bloques sale de cuatro medidas con `clamp()`: `gutter`, `gap`, `stack` y `section`. Texto de lectura a 65 caracteres como
máximo. Esquinas rectas. Foco visible de 3 px en todos los controles: el
anillo toma `--focus`, que cada campo de color define, y nunca `currentColor`. En «Copiar» va por dentro,
sobre el amarillo.

## Movimiento y alternativa

| Técnica | Para qué | Sin soporte o con movimiento reducido |
| --- | --- | --- |
| `@property` + `animation-timeline: scroll()` | Vaciar las 133 hojas y llevar la cuenta | Las 133 hojas llenas, sin contador |
| `animation-timeline: view()` | Rellenar las filas del recibo | Filas ya llenas |
| `@view-transition` | Paso entre páginas | Navegación normal |
| `document.startViewTransition()` | Cambio de idioma | Cambio directo |
| Consultas de contenedor | Adaptar las láminas y el comando | Tamaños base |

Las hojas de la portada se vacían en los primeros 260 px de scroll, con el contador aún a la vista. El recibo
termina de dibujarse poco después de entrar y no lleva contornos: el contorno significa solo «no subió».
«Copiar» pasa a «Copiado» durante 1,8 s con el ancho fijo; sin permiso del portapapeles deja el comando
seleccionado y lo dice.

## Referencias

| Referencia | Qué se tomó |
| --- | --- |
| [Isotype, Neurath y Arntz](https://en.wikipedia.org/wiki/Isotype_(picture_language)) | Más cantidad son más fichas del mismo tamaño, nunca una ficha más grande |
| [Mapas de flujo de Minard](https://www.nationalgeographic.com/culture/article/charles-minard-cartography-infographics-history) | El dibujo es el argumento y lleva la escala escrita |
| [turbopuffer](https://turbopuffer.com/) | La arquitectura en la portada, sin adornos; y su contraejemplo, cifras sin base |
| [Oxide](https://oxide.computer/) | Figuras con leyenda de documento técnico, no de anuncio |
| [TigerBeetle](https://tigerbeetle.com/) | El comando de instalación muy arriba |
| [Evil Martians: 100 webs de herramientas](https://evilmartians.com/chronicles/we-studied-100-devtool-landing-pages-here-is-what-actually-works-in-2025) | Nada de lenguaje de venta; una acción principal concreta |
| [Veza: 14 webs de herramientas](https://www.vezadigital.com/post/best-devtool-website-design-examples) | De Linear, la contención; de Resend, código útil antes del primer scroll |
| [Hilo de Hacker News sobre landings](https://news.ycombinator.com/item?id=9440208) | Diagrama de «cómo funciona» arriba; no secuestrar el scroll; poco JavaScript |

Pinterest, Dribbble, Behance y Land-book no dieron nada útil por búsqueda; Lapa Ninja rechazó la lectura
automática (403) y Awwwards solo devolvió listados.

## Fuente alojada

Jost, variable, subconjunto latino (`frontend/packages/ui/src/fonts/`, del paquete
`@fontsource-variable/jost` 5.3.1). Licencia SIL OFL 1.1 en `jost-LICENSE.txt`, al lado.

## Trampas

- `animation` y `animation-timeline` van en reglas con selectores distintos. Si van juntas, Lightning CSS
  las mete en un solo atajo que Chrome rechaza y la animación desaparece sin aviso. Lo vigila un test.
- En una captura de página completa el recibo sale sin hojas, porque su animación espera al
  scroll. No es un fallo: para capturarlo lleno, usa movimiento reducido.
- Un token de espaciado no puede llamarse `block`: Tailwind convierte `inline-block` en un ancho con esa
  medida. Vale también para el panel.

## Revisión

Contraste medido en los dos temas: todo el texto pasa de 4,5:1 y las fichas de 3:1. El detector de
Impeccable solo dejó avisos descartados: «gris sobre color» en texto claro con contraste 12:1, interlineado
corto en titulares grandes y «sin margen» en bandas cuyo margen pone el contenedor. El
revisor independiente dejó sus arreglos en `finish-review.md`; están aplicados. No hay `DESIGN.md`: este
fichero hace ese papel.
