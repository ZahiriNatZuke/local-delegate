# Specification: Rediseño del panel del daemon sobre Astro y Tailwind

## Summary

El panel que sirve el daemon en `http://127.0.0.1:9393` pasa a ser una aplicación de `frontend/` hecha con
Astro y Tailwind, con los tokens de diseño de la web pública, aspecto nuevo y la información reorganizada.
Enseña todo lo que enseña hoy, habla con la misma API a través de una capa de cliente, y el paquete lo
lleva ya construido: quien instala no necesita Node ni internet.

## Requirements

<!-- One block per requirement. Request quotes the literal fragment of the request, or says
"derived: <reason>". Verify starts with one method: test, cmd, manual or review. -->

### Diseño y contenido

- **REQ-001** — El panel tiene una dirección de diseño nueva, escrita antes de construir (a quién le habla,
  jerarquía, color, tipografía, espaciado, estados y movimiento), coherente con la web pública y hecha con
  la skill Impeccable.
  - Request: «intentar darle un look fresco, nuevo»
  - Verify: review `evidence/ui/design-notes.md` existe antes del primer commit de interfaz y la revisión
    final la usa como contrato
- **REQ-002** — La información se reorganiza por lo que el usuario viene a mirar: primero el estado de
  ahora (backend, modelos, lo que está en curso), después el ahorro del rango elegido, después el detalle
  (actividad, quién delegó, proyectos, hooks, sistema). Una sola página, con secciones.
  - Request: «a lo mejor reubicar la información o mostrarla de una mejor manera»
  - Verify: review capturas a 1440 y 390 px contra el orden descrito en las notas de diseño
  - Enmienda del 2026-12-26 (tras publicar la 0.58.0, a pedido del dueño al revisar el panel): «y la seccion de maquina yo la moveria del final y la pondria luego de ahorro y antes de equivalente a precio de api». El orden pasa a ser: ahora, ahorro (bloque principal), máquina (el «sistema» de este requisito), desglose (precio de API, gasto, cuota, imágenes y gráficas) y detalle. Va en la 0.58.1.
- **REQ-003** — Ningún dato del inventario de `research.md` se pierde: cada fila de la tabla «Inventario de
  contenido» está en el panel nuevo, con las mismas condiciones de aparición (solo de pago, solo si hay
  imágenes, solo si la cuota está calibrada, solo si los hooks están activos).
  - Request: derived: un rediseño no puede quitarle datos al usuario
  - Verify: test un test por sección que carga el panel con una API simulada y comprueba cada dato
- **REQ-004** — Todos los controles de hoy siguen: rango de fechas (hoy, 7, 30, mes anterior, todo y
  personalizado, en hora local), interruptor de pruebas, selector de proyecto, auto y recargar, idioma y
  tema (sigue al sistema o a la elección), y sus elecciones se recuerdan igual (`ld-tests`, `ld-lang`,
  `ld-theme`).
  - Request: derived: paridad de funciones
  - Verify: test tests de navegador por control
- **REQ-005** — El panel es un tablero: sin párrafos de prosa a la vista; las explicaciones van en
  diálogos; tema claro y oscuro cuidados; contraste AA; navegable con teclado, con foco visible.
  - Request: derived: rechazo del dueño del 2026-10-08 a un panel con prosa
  - Verify: test contraste y foco en los dos temas; review capturas
- **REQ-006** — Se ve bien y sin desbordes a 1440, 1024 y 390 px.
  - Request: derived: el panel se abre también desde el móvil por la tailnet
  - Verify: test anchos sin barra horizontal; review capturas
- **REQ-007** — El movimiento acompaña a los datos (entrada de una delegación en curso, cambio de una
  cifra) y nunca se repite solo ni distrae; con `prefers-reduced-motion` no hay movimiento y todo se ve.
  - Request: derived: regla del dueño (sin demos animadas) y coherencia con la web
  - Verify: test con movimiento reducido todo el contenido está visible; review del CSS

### Arquitectura del front

- **REQ-008** — El panel es una app de Astro con Tailwind en `frontend/apps/`, que usa los tokens de
  `frontend/packages/ui`; los tokens ganan tema manual y colores de estado (bien, aviso, error) y de
  series de gráfica, sin cambiar el aspecto de la web pública.
  - Request: «implementarlo en un framework de front de JavaScript […] por ejemplo, Astro con Tailwind»
  - Verify: test la web pública construida no cambia sus colores; cmd `pnpm build` en `frontend/`
- **REQ-009** — Toda llamada a `/api/*` pasa por una capa de cliente tipada (un módulo por recurso, con los
  tipos de cada respuesta, los parámetros de consulta y la cadencia de sondeo), y ningún componente llama a
  `fetch` por su cuenta.
  - Request: «a la hora de comunicarse con el backend te queda más sencillo de implementar, por ejemplo,
    algún tipo de servicio, alguna capa de conectividad de red»
  - Verify: test un test falla si aparece `fetch(` fuera de la capa de cliente
- **REQ-010** — La lógica que hoy vive en el script incrustado (contabilidad `acct`, estados de modelo y de
  backend, rangos de fechas, formatos) pasa a módulos con tests propios; `acct` se sigue comprobando contra
  la contabilidad de Python y los estados de backend salen de la misma fuente que usa el mod (`common.js`).
  - Request: «más escalable y funcional»
  - Verify: test los tests de `acct` contra Python y los de estados corren sobre los módulos nuevos
- **REQ-011** — Las gráficas (en el tiempo, por herramienta, por modelo, origen de la entrada) y la latencia
  media salen de agregados que calcula el servidor para el rango pedido, no de los últimos 5000 eventos:
  cuadran con los totales en cualquier rango.
  - Request: derived: decisión del dueño del 2026-12-25
  - Verify: test con más de 5000 eventos en el rango, la suma de cada gráfica coincide con el total
- **REQ-012** — Chart.js sigue vendorizado, con su manifiesto y su auditoría, y se sirve desde el daemon.
  - Request: derived: decisión del dueño del 2026-12-25
  - Verify: cmd `uv run python scripts/check_vendor.py`

### Servicio, seguridad y empaquetado

- **REQ-013** — El panel no carga nada de otro origen: ni fuentes, ni scripts, ni estilos. La tipografía va
  empaquetada con su licencia y `LOCAL_DELEGATE_WEB_FONTS` deja de hacer falta (se acepta y se ignora, con
  aviso de `doctor` como nombre retirado).
  - Request: derived: condición fijada al aceptar («sigue funcionando sin internet»)
  - Verify: test ninguna petición de la página sale del origen del daemon
- **REQ-014** — La autenticación no cambia: sin token configurado el panel abre igual que hoy; con token,
  la página y cada fichero suyo exigen credencial (401 sin ella) y `host_guard` responde igual. En modo
  stdio el panel se sirve con las mismas guardas.
  - Request: derived: condición fijada al aceptar
  - Verify: test los de `test_web_auth`, `test_host_guard` y `test_panel_stdio_token_and_empty_host` pasan
    sin tocar sus aserciones, ampliados con los ficheros nuevos
- **REQ-015** — La política de seguridad de contenido de la página es al menos tan estricta como la de hoy:
  sin `eval`, sin manejadores en atributos, scripts solo del propio origen o con su huella, y además
  `default-src 'self'`. Los datos del log se pintan siempre como texto.
  - Request: derived: no rebajar la seguridad
  - Verify: test los de XSS y escapado pasan contra el panel nuevo; test de la cabecera
- **REQ-016** — Las extensiones siguen pudiendo añadir sus rutas: los ficheros del panel cuelgan de un
  prefijo propio y `/team/dashboard` de una extensión de prueba responde.
  - Request: derived: riesgo confirmado en la investigación
  - Verify: test con la extensión de prueba instalada, su ruta responde y la del panel también
- **REQ-017** — Las rutas y las claves de `/api/*` que usan el mod, `doctor` y la CLI no cambian; lo nuevo
  se añade sin quitar nada.
  - Request: derived: otros consumidores
  - Verify: test los tests de API existentes pasan sin tocar sus aserciones
- **REQ-018** — La salida construida del panel está versionada dentro de `src/local_delegate/`, entra en la
  rueda y en el sdist, y un chequeo de CI falla si no coincide con reconstruir desde `frontend/`.
  - Request: derived: decisión del dueño del 2026-12-25
  - Verify: cmd el chequeo de CI; test la rueda construida contiene el panel
- **REQ-019** — Instalar desde PyPI, desde el sdist o desde un clon da un panel que funciona, sin Node.
  - Request: derived: condición fijada al aceptar
  - Verify: cmd `uv build` y abrir el panel desde la rueda instalada en un entorno limpio sin Node
- **REQ-020** — Tras actualizar de versión, el navegador no se queda con ficheros viejos: los ficheros
  llevan huella en el nombre o la página fija la caché de forma que se revalidan.
  - Request: derived: riesgo confirmado en la investigación
  - Verify: test dos construcciones con contenido distinto no comparten nombre de fichero cacheable

### Textos, pruebas y entrega

- **REQ-021** — Todos los textos del panel salen del catálogo, en español e inglés, y la guardia de textos
  sin catálogo cubre las fuentes nuevas del panel.
  - Request: derived: convención del proyecto
  - Verify: test la guardia falla con un texto literal puesto en un componente del panel
- **REQ-022** — Los tests de navegador y de lógica del panel se reescriben sobre el panel nuevo sin perder
  comprobaciones: cada test de hoy tiene su equivalente o un motivo escrito para retirarlo.
  - Request: derived: no perder cobertura en silencio
  - Verify: review tabla antes/después en `evidence/tests-map.md`
- **REQ-023** — Las capturas del README y de la wiki se regeneran con el panel nuevo, en claro y oscuro, y
  `bump_version.py` sigue recapturando en cada versión.
  - Request: derived: una versión toca README y wiki
  - Verify: cmd `uv run python scripts/bump_version.py --boundaries` y el test de la captura
- **REQ-024** — Dependencias nuevas de `frontend/` con versión exacta y nota de Socket de 0,7 o más; pnpm
  sigue endurecido.
  - Request: derived: regla del dueño
  - Verify: test el de versiones exactas del frontend; review notas de Socket en la evidencia
- **REQ-025** — Una revisión final independiente (`impeccable-finish-reviewer`) mira las capturas de los
  dos temas y sus arreglos materiales se aplican antes de mezclar.
  - Request: derived: regla del dueño para toda interfaz
  - Verify: review informe del revisor y capturas posteriores a los arreglos
- **REQ-026** — Sale en una versión con CHANGELOG, README y wiki al día.
  - Request: derived: regla de versiones
  - Verify: cmd `gh pr checks`; `local-delegate --version`

## Acceptance scenarios

### Scenario: instalación sin Node ni internet

- **Given** una máquina sin Node y sin conexión, con la versión nueva instalada desde la rueda
- **When** se abre `http://127.0.0.1:9393`
- **Then** el panel carga completo, con su tipografía, y ninguna petición sale de la máquina

### Scenario: el estado de ahora, de un vistazo

- **Given** un backend arriba con un modelo cargado y una delegación en curso
- **When** se abre el panel
- **Then** lo primero que se ve es el estado del backend, el modelo cargado y la delegación en curso, sin
  desplazarse, a 1440×790 y a 390×844

### Scenario: rango largo

- **Given** más de 5000 delegaciones en el rango «todo»
- **When** se miran las gráficas
- **Then** la suma de cada gráfica coincide con los totales del rango

### Scenario: puerto con token

- **Given** el daemon con `LOCAL_DELEGATE_WEB_TOKEN`
- **When** un navegador sin credencial pide la página o cualquiera de sus ficheros
- **Then** recibe 401 en todos

### Scenario: extensión con rutas propias

- **Given** una extensión que añade `/team/dashboard`
- **When** se pide esa ruta y la raíz
- **Then** responden la extensión y el panel, cada una la suya

## Edge cases and failure behavior

- Backend caído, sin modelos, de pago, remoto: cada estado tiene su vista, como hoy.
- Sin datos en el rango: estados vacíos que dicen qué pasa, sin gráficas rotas.
- Una ruta de la API que falla o tarda: la sección afectada lo dice y el resto sigue; el sondeo no se
  acumula.
- Sin Chart.js (fichero dañado): el panel degrada sin gráficas, como hoy.
- Pestaña oculta: los sondeos rápidos se pausan y al volver se refresca.
- JavaScript apagado: la página dice que el panel lo necesita, en los dos idiomas.
- Nombres de proyecto, tool o modelo con HTML dentro: se pintan como texto.

## Non-functional requirements

- Seguridad: REQ-013 a REQ-017. Ningún dato nuevo sale del daemon.
- Rendimiento: la página lista para usar en menos de 1 s en local; el peso de los ficheros del panel no
  supera el doble del HTML de hoy sin Chart.js.
- Accesibilidad: AA, teclado y lector de pantalla en controles y diálogos.
- Compatibilidad: Chromium, Firefox y Safari actuales; las técnicas nuevas del navegador, como mejora
  progresiva.

## Non-goals

- Cambiar qué mide el panel o cómo se calcula el ahorro.
- El panel de la edición para equipos.
- Exportaciones, cuentas de usuario o edición de configuración desde el panel.
- Quitar rutas de la API.

## Traceability

Every requirement maps to a task in `plan.md` and to one row in `verification.md`;
`personal-harness sdd check <slug>` proves it.
