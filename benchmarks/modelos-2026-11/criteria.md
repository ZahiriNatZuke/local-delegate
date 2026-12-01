# Criterio y umbral del laboratorio de modelos por rol (T77, REQ-101), escritos ANTES de cualquier corrida

Fecha de escritura: 2026-11-30. Este fichero y `rules.json` (las mismas cifras en forma de máquina) no se
cambian después de la primera corrida; si hay que cambiarlos, se anota por qué en una sección nueva al final
y la evaluación del rol afectado se repite desde cero.

## Pregunta

Para cada rol (`mechanical`, `long`, `code`, `vision`): ¿hay un modelo nuevo que **gane con datos** al que
está hoy en producción (`gemma3-4b`, `gemma4-26b-a4b`, `inkling2-mini`, `qwen36-35b-a3b-vision`)? **El
catálogo por defecto solo cambia por un candidato que gane según lo de abajo.** Si no gana, el modelo
actual se queda: el cambio exige pruebas, quedarse no (carga asimétrica de la prueba).

## Qué se corre

- Corpus: los casos del rol en `cases.json`, tomados del corpus congelado `benchmarks/catalogo-2026-09/`
  (textos de este repo público; el SHA-256 de cada fuente se verifica antes de correr). Sin datos privados.
- Camino de producción: cada caso pasa por la tool real (`server.local_summarize`, `local_extract`,
  `local_commit_msg`, etc.) en un proceso hijo con `LOCAL_DELEGATE_MODEL_<ROL>` fijado al candidato, sin
  respaldo ni enfriamiento y con un log de uso desechable (`run_candidate.py`).
- Repeticiones: 3 corridas por caso de calidad y 1 por caso `techo` (`rules.json`, `runs`). La primera
  llamada de cada tanda es en frío: se registra pero no cuenta para la latencia.
- El control (modelo actual del rol) se corre **con el mismo script, el mismo corpus y el mismo día** que
  cada candidato. Un candidato no se compara con cifras de otra jornada.
- Recursos: pico de VRAM y de RAM del host con `local-delegate benchmark --probe-process llama-server.exe` sobre
  los casos del rol, **con el navegador abierto** (la PC es compartida). Son los datos del filtro G1.

## Filtros (todos obligatorios; si falla uno, el candidato queda fuera aunque la calidad sea mejor)

- **G1 Recursos** (cifras en GiB, 2^30 bytes, como las del `benchmark`): pico de VRAM dedicada <= 14,3 GB (reserva de 2 GB para el resto de la PC, P-14) y pico de
  RAM del host (`host_private_bytes_peak`, privada menos VRAM) <= 12 GB (la PC tiene 32 GB y es compartida).
- **G2 Fiabilidad**: como mucho 1 llamada con error en todo el rol, y los casos `techo` (solo `long` y `code`)
  deben responder bien: un rol tiene que aguantar su techo de contexto.
- **G3 Idioma**: como mucho 1 respuesta en inglés en los casos que esperan español (`expect_lang: es`),
  medido con `scripts/detect_language.py`. Inkling ya mezclaba inglés al resumir: no se repite el problema.
- **G4 Latencia**: mediana (sin la llamada en frío) no mayor que el factor del rol por la del control:
  `mechanical` 1,5x, `long` 1,5x, `code` 1,2x (el coste de ~38 s de Inkling ya se aceptó y no sube),
  `vision` 1,5x. Más rápido que el control siempre pasa.

## Calidad

Solo de las respuestas que pasaron los filtros. `qa` es la media de `score.quality` (del puntuador de
`benchmark.score_output`, el mismo de la jornada del catálogo) sobre los casos con puntuación automática del
rol; una respuesta truncada sin calidad cuenta 0. `forbidden` es el número de términos prohibidos (invención
detectable) en toda la tanda.

1. Suelo absoluto: `qa_candidato >= 0,75`. No se sustituye un modelo malo por otro malo.
2. No peor que el control: `qa_candidato >= qa_control` y `forbidden_candidato <= forbidden_control`.
3. Con **ventaja real**, una de estas (sin ventaja no hay cambio: un empate técnico es del control):
   - (a) `qa_candidato >= qa_control + 0,05`, o
   - (b) la preferencia a ciegas (solo roles con casos `human`, es decir `long` y `code`) le da ventaja, o
   - (c) `qa_candidato >= qa_control` y es claramente más ligero: mediana de latencia <= 0,75x la del control
     **o** pico de VRAM al menos 2 GB menor.

### Preferencia a ciega (roles `long` y `code`)

Los casos `human` de esos roles no tienen puntuación automática fiable (resúmenes, mensajes de commit,
explicaciones). Se arma una hoja con un par por (caso, corrida) con el candidato y el control sin nombres,
el lado repartido en permutación equilibrada (`verdict.py sheet`); la persona contesta `A`, `B` o `=`. Con
`k` pares decididos (sin contar `=`), `k >= 6`:

- **Ventaja** (b): victorias del candidato `>= ceil(2k/3)` y mayores que sus derrotas.
- **Veto**: si las derrotas del candidato superan a sus victorias, el candidato pierde aunque cumpla (1) a (3).
- Con menos de 6 pares decididos la hoja es inconcluyente: no da ventaja ni veto, y el candidato solo puede
  ganar por (a) o (c).

## Resultado

**Gana el candidato** si y solo si cumple G1 a G4, la calidad 1 y 2, la ventaja (a), (b) o (c) y no tiene veto.
**En cualquier otro caso el modelo actual se queda**, incluido: falta de datos de recursos (sin medida no
pasa G1), preferencia dividida o empate técnico. Si hay varios candidatos que ganan en un rol, entra el de
mayor `qa`; con el mismo `qa`, el más rápido.

## Límites conocidos (se leen antes del veredicto)

- Corpus pequeño por rol (5 casos de `mechanical`, 5 de `long`, 5 de `code`, 2 de `vision`) y de una sola
  imagen en `vision`: el veredicto de `vision` es **provisional**; un candidato de `vision` que gane se
  confirma con más imágenes antes de cambiar el catálogo.
- Las estimaciones de VRAM y RAM de `candidates.json` son previsiones; G1 se decide con la medida real.
- `-ncmoe` de los candidatos MoE es un punto de partida: se ajusta con `llama-bench` y llama-server real
  (no con llama-bench solo, que da >= 1 GB de más) antes de medir.
- Una licencia `other` en `candidates.json` se revisa antes de adoptar el modelo, aunque gane.

## Qué NO decide

Preferencias de estilo fuera de la hoja ciega, el tamaño en disco y el tiempo de descarga: se registran, no
entran en el veredicto.

## Veredicto

Se escribe en `verdict.md` de esta carpeta tras T78, con por rol: control, candidatos corridos, cifras de G1
a G4, `qa`, `forbidden`, pares ciegos (victorias, derrotas, empates), y la frase «gana <modelo>» o «se queda
<modelo actual>». Si un candidato gana, el cambio del catálogo por defecto (`config.py`, `MODEL_DEFAULTS` y la
config de llama-swap) lo hace un cambio aparte con sus tests.
