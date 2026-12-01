# Decisiones de producto pendientes (ordenadas por impacto)

Cada decisión dice qué tarea del plan la usa. La primera opción era la recomendada.
**Decidido 2026-11-29: Yohan aceptó la opción 1 (la recomendada) en las 22 primeras decisiones y, el mismo día, en las 10 siguientes (23 a 32), con un cambio en la 26.** Ninguna
tarea espera respuesta; el plan aplica la opción 1 de cada una. Solo la decisión 1 lleva una
precisión añadida por Yohan (turno común encendido por defecto y corte de P-4 filtrado por versión).

## 1. Turno común (T26, no reversible: cambia el reparto del backend compartido)

**Decidido 2026-11-29: opción 1.** Precisión de Yohan: el turno común va ENCENDIDO por defecto,
con tope (2 adelantos seguidos, 30 s extra por llamada, apagable en la config). Para no ensuciar la
medición P-4, el corte de 90 días del 2026-12-14 filtra las llamadas por versión (< 0.57.0): REQ-054 y T48.

1. **Activarlo con tope de equidad: como mucho 2 adelantos seguidos y 30 s de espera extra por llamada, con un ajuste en la config para apagarlo.** Recomendada: ataca el caso medido (4 cambios de modelo y 292 s de espera para 38 s de inferencia) sin dejar a nadie esperando sin fin.
2. Implementarlo apagado por defecto y encenderlo tras medir una semana. Más prudente, pero casi nadie lo encenderá.
3. Dejarlo fuera de esta versión. Sin riesgo, pero la tarjeta sigue abierta.

## 2. Forma del interruptor coherente (T25, no reversible: toca la config de cuatro clientes)

**Decidido 2026-11-29: opción 1.**

1. **Un fichero interruptor en el directorio de datos que leen hooks, mod y servidor, con `local-delegate on|off` y estado en `doctor`; y para el plugin, la opción (b): el servidor mira `enabledPlugins` y responde con un aviso sin delegar.** Recomendada: funciona igual en Claude Code, Codex, opencode y Desktop, y no mueve la entrada MCP de sitio.
2. Opción (a): servir el MCP desde el `.mcp.json` del plugin. Lo apaga Claude Code solo, pero Codex, opencode y Desktop siguen con su entrada y quedan incoherentes.
3. Solo el `on|off` global, sin seguir los interruptores de `/mcp` y `/plugin`. Más simple, deja a medias el pedido del 2026-11-16.

## 3. Bloqueo de lectura fuera de Claude Code (T22, no reversible: un bloqueo mal parseado impide lo que el usuario pidió)

**Decidido 2026-11-29: opción 1.**

1. **Medir primero con el script (qué escapa y cuánto) y cerrar solo los huecos que pasen del 5 % de las lecturas grandes, empezando por `cat` con tubería a `head`/`tail`.** Recomendada: el riesgo de bloquear de más es alto y hoy no se sabe cuánto escapa.
2. Cerrar ya tuberías, redirecciones y `sed`/`awk` en Codex. Más cobertura, con riesgo de bloquear comandos legítimos.
3. Dejarlo por diseño y cerrar la tarjeta. Sin riesgo, sin mejora.

## 4. Almacén de credenciales en Windows (T16, seguridad)

**Decidido 2026-11-29: opción 1.**

1. **Administrador de credenciales por `ctypes` sobre `advapi32` (`CredWriteW`/`CredReadW`), DPAPI de usuario, sin dependencia nueva.** Recomendada: cumple la regla de secretos cifrados y no añade nada que pasar por Socket.
2. Paquete `keyring`. Menos código propio, pero una dependencia nueva con su cadena de suministro.
3. Ficheros `.dpapi` como los del entorno personal de Yohan. Coherente con su máquina, pero no es un estándar para otros usuarios.

## 5. Token del panel hacia quien escuche en 127.0.0.1:9393 (T10, seguridad)

**Decidido 2026-11-29: opción 1.**

1. **Que el mod pida antes una prueba de identidad al daemon (un valor que solo conoce quien tiene el token, sin mandar el token) y no mande `Authorization` si no cuadra.** Recomendada: cierra el robo del token por otro proceso que ocupe el puerto, con un cambio pequeño.
2. Aceptarlo como riesgo del modelo local y documentarlo en la wiki. Sin código, pero queda el hueco.

## 6. Idioma principal del README (T33, T34)

**Decidido 2026-11-29: opción 1.**

1. **Inglés en `README.md` (lo muestra PyPI) y español en `README.es.md`, con selector arriba en los dos.** Recomendada: el lanzamiento y los marketplaces los leen revisores en inglés.
2. Español en `README.md` e inglés en `README.en.md`. Respeta el origen del proyecto, pero PyPI y GitHub enseñan el español por defecto.

## 7. Modelos por rol en cada proveedor de la nube (T19)

**Decidido 2026-11-29: opción 1.**

1. **Equivalentes directos de lo local: `mechanical` → Gemma 3 4B, `long` → Gemma 4 26B, `code` → Qwen3.6 35B (o Inkling si el proveedor lo tiene), `vision` → Qwen3.6 con visión; ids comprobados contra el catálogo del proveedor al instalar.** Recomendada: los prompts y topes ya están afinados para esos modelos.
2. Un solo modelo barato para todos los roles. Más simple y barato, peor en `code` y `long`.
3. Que el usuario los elija siempre a mano. Flexible, pero sin camino rápido.

## 8. Tabla de perfiles por VRAM y fuentes de descarga (T21)

**Decidido 2026-11-29: opción 1.**

1. **Cinco perfiles (8, 12, 16, 24 y 48 GB) con los modelos y cuantizaciones de hoy, llama.cpp fijado en b12845 y llama-swap en su versión instalada, descargas de las releases oficiales de GitHub y Hugging Face con hash SHA-256 en `profiles.json`.** Recomendada: reproduce la configuración que ya funciona en esta PC.
2. Solo tres perfiles (8, 16 y 24 GB). Menos que mantener, peor ajuste en los extremos.
3. Sin descarga: `setup` solo detecta y da los comandos. Menos riesgo, menos valor.

## 9. Qué hacer cuando el reparto de palabras es imposible (T5)

**Decidido 2026-11-29: opción 1.**

1. **Agrupar secciones vecinas hasta que cada grupo llegue al mínimo de palabras, y avisar en el recibo de cuántas se agruparon.** Recomendada: conserva la estructura del documento sin pedir «1 palabra» a nadie.
2. Resumen plano de todo el documento. Simple, pierde la estructura.
3. Avisar de entrada con la cifra mínima viable y no resumir. Honesto, pero no da resultado.

## 10. Proxy del entorno para llegar al backend (T8, T11)

**Decidido 2026-11-29: opción 1.**

1. **`trust_env=False` en todos los clientes y aviso de `doctor` si hay un proxy en el entorno; sin variable nueva.** Recomendada: cierra el envío de la clave a un proxy sin añadir configuración que casi nadie necesita.
2. Además, `LOCAL_DELEGATE_PROXY` para quien sí lo necesite. Cubre redes corporativas, a costa de otra opción que documentar y probar.

## 11. `install --agents` (T24)

**Decidido 2026-11-29: opción 1.**

1. **Ofrecer añadir las `local_*` solo a los agentes con `tools:` explícito, con una lista para elegir, y avisar antes de escribir en ficheros versionados.** Recomendada: es lo que pide la evidencia de la Mac (78 de 84 agentes con `tools:` explícito).
2. Instalar una plantilla `local-delegate-reader`. No toca ficheros del usuario, pero no arregla sus agentes.
3. Las dos cosas. Más completo, más superficie.

## 12. `pinned_tools` por defecto (T24)

**Decidido 2026-11-29: opción 1.**

1. **Mantener las 4 tools fijas hasta la medición de control con instalación limpia.** Recomendada: la medición del 2026-11-23 fue no concluyente y la regla del plan no se dispara sola.
2. Pasar a vacío ahora. Ahorra contexto en cada sesión, con riesgo de bajar la adopción.

## 13. Sugerencia del hook de shell (T22)

**Decidido 2026-11-29: opción 1.**

1. **Solo para comandos de tests y lint conocidos (`pytest`, `jest`, `cargo test`, `go test`, `ruff`, `eslint`, `tsc`), una línea: «vuelca la salida a un fichero y pásalo a `local_lint_summary` con `path`», y solo cuando la salida no la guarda ya Claude Code.** Recomendada: los avisos de más se ignoran.
2. Para cualquier comando con salida larga. Más cobertura, más ruido.

## 14. TLS del servidor propio: Caddy o Tailscale (T23)

**Decidido 2026-11-29: opción 1.**

1. **Tailscale por defecto y Caddy como opción.** Recomendada: es la topología que ya funciona entre la PC y la Mac y no abre puertos a internet.
2. Caddy por defecto. Sirve sin cuenta de Tailscale, pero expone un puerto público.

## 15. Tope de tamaño por defecto al leer `path` (T11)

**Decidido 2026-11-29: opción 1.**

1. **200 MB, configurable con una variable de entorno.** Recomendada: no corta entradas legítimas (el CHANGELOG real son 433 KB) y evita leer un disco entero por error.
2. 50 MB. Más protector, puede cortar logs grandes de CI.

## 16. `benchmark --n-cpu-moe`: aplicarlo o solo etiquetar (T12)

**Decidido 2026-11-29: opción 1.**

1. **Renombrarlo a `--label-n-cpu-moe` con aviso, y aceptar el nombre viejo una versión.** Recomendada: arregla el engaño en S; aplicarlo vía llama-swap es M y pocos lo usan.
2. Aplicarlo de verdad con un perfil de llama-swap con `-ncmoe N`. Más útil para medir, más trabajo.

## 17. Nombres retirados en `doctor` (T24)

**Decidido 2026-11-29: opción 1.**

1. **Buscarlos también en `settings.local.json` y `~/.claude.json`.** Recomendada: es S y evita un fallo silencioso tras una actualización.
2. Cerrar la tarjeta hasta que aparezca un caso real, como dice la tarjeta.

## 18. Frase de la propuesta (T32)

**Decidido 2026-11-29: opción 1.**

1. **«Delegate the mechanical steps of your coding agent to models on your own GPU, and keep your subscription quota for the hard parts.»** Recomendada: dice qué hace y qué ahorra sin nombrar a Claude ni prometer saltarse límites.
2. Una frase centrada en el ahorro medido («X % less quota»), cuando haya cifra de la medición de control.

## 19. Precios de la página de servicios y del plan de Polar (T31)

**Decidido 2026-11-29: opción 1.**

1. **Dejar los borradores con los rangos de la investigación (1.500–5.000 USD por paquete; 5–10 USD al mes en Polar) marcados como propuesta, sin publicar la página hasta que Yohan los cierre.** Recomendada: el texto queda listo y el precio lo decide él.
2. Fijar ya un precio por paquete y publicar la página. Más rápido, decide por él.

## 20. Dónde viven los borradores del lanzamiento (T31)

**Decidido 2026-11-29: opción 1.**

1. **En `docs/launch/` del repo, fuera del paquete y sin datos personales.** Recomendada: quedan versionados junto al código que describen.
2. En el vault de Obsidian, fuera del repo público. Más privado, se desfasan del código.

## 21. Cuándo se activa `.github/FUNDING.yml` (T31)

**Decidido 2026-11-29: opción 1.**

1. **Dejarlo en `docs/launch/` y moverlo a `.github/` en cuanto Yohan dé de alta Sponsors.** Recomendada: un botón de patrocinio que lleva a una página inexistente queda mal.
2. Ponerlo ya en `.github/` con solo Polar. Visible desde hoy, depende de que Polar esté de alta.

## 22. Recortar el bloque de CLAUDE.md y de los agentes (fuera de este PR)

**Decidido 2026-11-29: opción 1.**

1. **No recortarlo hasta tener la cifra de la medición de control con instalación limpia.** Recomendada: la medición del 2026-11-05 fue no concluyente.
2. Bajarlo ya a dos líneas. Ahorra contexto, sin evidencia de que las piezas del plugin bastan.

## 23. Forma de los trabajos en segundo plano (T67)

**Decidido 2026-11-29: opción 1.**

1. **Una sola tool `local_job` con `action` = `start|status|cancel`.** Recomendada: un esquema más en el contexto en lugar de tres.
2. Tres tools, como dice la tarjeta.
3. Las «tasks» del protocolo MCP: soporte de los clientes sin comprobar.

## 24. Coalescencia (T75)

**Decidido 2026-11-29: opción 1.**

1. **Construirla si la medición de T74 encuentra 3 o más coincidencias reales en el log además de la de #476; si no, cerrar con la cifra.** Recomendada: no se construye lo que la medición no pide.
2. Construirla siempre.
3. Solo medir y dejarla en el Backlog.

## 25. Clasificador (T69)

**Decidido 2026-11-29: opción 1.**

1. **Cerrar la tarjeta como cubierta por el hook de prompt.** Recomendada: el hook ya clasifica por programa en seis categorías y en «no se delega»; la tarjeta pasa a «Hecho» en T40.
2. Una tool nueva de reglas que devuelve la tool y los argumentos.
3. Una tool que pregunta al modelo vía `local_classify`.

## 26. Comprobador de tipos (T70)

**Decidido 2026-11-29: opción 1, con el cambio descrito en ella.**

1. **Basedpyright por `uvx` (0,99, sin dependencia nueva): una pasada con arreglos de lo que salga y un job de CI que corre en cada PR sin bloquear (no entra en los checks requeridos del ruleset).** Recomendada, con un cambio de Yohan: la propuesta era una pasada única con informe y el CI a su decisión; él pidió además arreglar los hallazgos y el job no bloqueante.
2. ty en el CI sin bloquear (1,00, pero aún 0.0.x).
3. mypy en el grupo `dev` (0,74, la nota más baja).

## 27. Commits: qué se evalúa (T71)

**Decidido 2026-11-29: opción 1.**

1. **Inkling frente al 26B a ciegas, umbral de 2 invenciones de 30 como mucho y preferencia a ciegas; solo se cambia si gana el 26B.** Recomendada: la premisa de la tarjeta (Qwen redacta commits) ya no se cumple desde la 0.56.0.
2. Cerrar la tarjeta sin medir porque Qwen ya no redacta commits.
3. Un rol propio para commits.

## 28. Contenido del panel de Desktop (T63)

**Decidido 2026-11-29: opción 1.**

1. **Vista compacta de dashboard: estado, tool en curso con progreso, ahorro de la sesión, enlace al panel y botón de encendido.** Recomendada: cabe en lo que la API de mods permite si T63 lo confirma.
2. El panel web entero embebido, si la API lo permite.
3. Solo mejorar la banda actual.

## 29. Citas por defecto (T65)

**Decidido 2026-11-29: opción 1.**

1. **Encendidas, con tope de 8 y una variable para apagarlas.** Recomendada: el ahorro de verificar un dato se pierde si hay que pedirlo.
2. Solo con un parámetro `cite=true`.
3. Solo en `local_extract`.

## 30. Empujón al subagente (T76)

**Decidido 2026-11-29: opción 1.**

1. **Encendido por defecto, apagable y marcado en el log (`nudge`).** Recomendada: el recordatorio de `SubagentStart` solo no basta; la marca deja a P-4 filtrar la fila.
2. Apagado por defecto, para quien lo active.
3. Quedarse con el recordatorio de `SubagentStart`.

## 31. Transcript: cómo se activa (T68)

**Decidido 2026-11-29: opción 1.**

1. **Detección automática por la forma del JSONL.** Recomendada: no añade parámetros ni obliga a quien llama a saber el formato.
2. Un parámetro `kind="transcript"`.
3. Solo un script de `scripts/` para el relevo.

## 32. Prefiltro: cómo se emparejan campos y claves (T73)

**Decidido 2026-11-29: opción 1.**

1. **Primero el programa (palabras y raíces), después el modelo elige rutas del índice, y si no, troceo con aviso.** Recomendada: lo que el programa calcula no se le pide al modelo.
2. Solo el programa.
3. Solo el modelo sobre el índice de rutas.

## Cambio posterior del 2026-11-29: quién hace los envíos por GitHub

Los envíos fuera del repo que van por GitHub (PR a listas awesome, alta en el marketplace de Cline y en
el de plugins de Claude Code, y activar `.github/FUNDING.yml` cuando exista la cuenta de Sponsors) los
hace la sesión principal tras publicar la 0.57.0 (T82), no Yohan. En «Para Yohan» (T41) quedan solo el
alta de GitHub Sponsors y de Polar (datos bancarios, fiscales e identidad), publicar los posts de Show HN
y Reddit (textos listos en `docs/launch/`), la clave y el saldo de OpenRouter, el servidor con GPU, el
gasto de cuota en mediciones y el piloto de citas, y las pruebas en la Mac.

## Turno común: el tope es de espera añadida (2026-11-30)

La revisión T46 (H5) vio que los 30 s limitaban la ventana de adelantos y no la espera que sufre la
llamada adelantada. Yohan eligió «tope real de espera»: antes de dejar colarse a otra llamada se estima lo
que le queda (mediana reciente de su tool) y, si la espera añadida pasaría de 30 s, no se adelanta. Lo
implementa T92.

## Pausa del 2026-11-30 y arreglos del panel (T93, T94)

Yohan pidió pausar el plan tras T70 sin mezclar el PR (abierto y en verde) y seguir en otra sesión
empezando por el laboratorio de modelos (T77 preparado, corridas en T78). Antes de correr, decidir qué
candidatos: la propuesta es dejar fuera `code` (Inkling 2 Mini se midió el 2026-11-29) y probar
Gemma 4 E4B y Ministral 3 8B en `mechanical`, Qwen3.8 27B y Nemotron 3.5 Lightning en `long` y Gemma
4 12B en `vision` (provisional: 2 casos); unos 50 GiB y 2–3 h de GPU. **Aprobado por Yohan el
2026-11-30 a las 19:20 (UY), «Sí, el recorte tal cual»**: alias `gemma4-e4b-mech`, `ministral3-8b-mech`,
`qwen38-27b-long`, `nemotron35-lightning-long` y `gemma4-12b-vision` (44 GiB de descarga), con los
controles `gemma3-4b`, `gemma4-26b-a4b` y `qwen36-35b-a3b-vision`.

Tras definir los modelos, dos arreglos del panel que pidió: el modelo de `vision` aparece «sin rol»
(T93) y la fila de la cola de delegaciones se corta con nombres largos y varias tools (T94: ajuste
visual, más ancho útil y responsive, sin rediseño). Después, el resto del plan como estaba.

**T93, causa en vivo y decisión (2026-11-30):** el «sin rol» que veía Yohan era `qwen36-35b-a3b`, la
entrada de llama-swap que servía a `code` antes de Inkling 2 Mini (mismo GGUF que el modelo de `vision`,
sin mmproj) y que ya no usaba ningún rol; `qwen36-35b-a3b-vision` sí salía con su rol. Elección de
Yohan: «Quitar la entrada de la config» (se borró de `D:\Projects\llms\llama-swap\config.yaml`, respaldo
`config.yaml.pre-quitar-qwen36-20261130.bak`; se pierde la vuelta atrás rápida de `code`). En el producto
queda el arreglo de robustez del commit 98af293a: un rol que apunta a un alias de llama-swap ya no sale
«sin rol» ni duplica la fila.

## Otras decisiones de la jornada del 2026-11-30

- **SDD suelto `text-tools-common-cause`:** se mueve a `.sdd/reference/` como referencia (elección de
  Yohan, «Moverla a referencias»); cubre REQ-049 en T35.
- **`code` en el perfil de OpenRouter:** Inkling 2 Mini, por la medición del 2026-11-29 (10/11 frente a
  3/11 de Qwen); el laboratorio de T78 no repite `code` salvo que Yohan lo pida.
- **Turno común:** el tope de 30 s es de espera añadida, no de ventana (elección de Yohan, «Tope real de
  espera»); cerrado en T92 (H5 de `review-bloque-producto.md`).

## Quién juzga la hoja ciega de commits (T78, REQ-093)

**Decidido 2026-11-30 (Yohan): «un agente ciego».** La preferencia a ciegas de `benchmarks/commits-2026-11/` la
da un agente sin acceso a la carpeta de la clave, que solo lee una copia de la hoja; las invenciones las cuenta
el programa. El umbral de `criteria.md` no cambia.

## Adoptar Qwen3.8 27B en `long` (T78 → T95)

**Decidido 2026-11-30 (Yohan): «Sí, en la 0.57.0».** Qwen3.8 27B (`unsloth/Qwen3.8-27B-GGUF`, UD-IQ3_XXS) pasa a ser
el modelo por defecto de `long` en el catálogo del producto y en la config de llama-swap de esta PC; gemma4-26b-a4b
queda como respaldo de `long`. Cambio aparte con sus tests (T95), dentro de este PR. Veredicto en
`benchmarks/modelos-2026-11/verdict.md`.

## 2026-11-30 23:44 (hora de Uruguay): decisiones para cerrar sin interrupciones

- **Envíos de T82**: los hace la sesión principal con la cuenta de GitHub de Yohan, tras publicar la 0.57.0 (listas awesome, marketplace de Cline y de plugins de Claude Code). Show HN y Reddit los publica Yohan con los textos de `docs/launch/`.
- **FUNDING.yml, GitHub Sponsors y Polar**: fuera de esta versión; Yohan no tiene esas cuentas. Queda en «Para Yohan».
- **Panel de Desktop (REQ-081)**: sale con los tests del mod en verde; Yohan lo comprueba tras publicar (paso de dos minutos en «Para Yohan»).
- **Calidad de transcripts condensados (REQ-089)**: la puntúa un agente ciego, como la hoja de commits.
- **Modelos sin uso borrados** (~35,3 GB): los 4 candidatos perdedores del laboratorio, la carpeta vacía de Qwen3.8 en `lab` y el mmproj de Inkling.
- **Commits (REQ-093)**: Inkling 27 a 2 a ciegas; `local_commit_msg` sigue en `code`.
