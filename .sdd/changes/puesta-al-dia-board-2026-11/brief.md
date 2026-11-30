# Brief: Puesta al día: board, issues y versión nueva en un solo PR

## Problem

TBD

## Desired outcome

TBD

## In scope

- TBD

## Out of scope

- TBD

## Constraints and risks

- Record known technical, security, compatibility, and delivery constraints.

## Open questions

- Resolve questions that materially change the specification before implementation.

## Log

<!-- L1 is the original request, verbatim. Redact secrets and personal data (for example an e-mail
address becomes <email redacted>) before recording. Add one short entry per session: where the work
stopped and what remains. -->

- L1 2026-11-30 Original request, verbatim:

  > La idea aquí es que llevamos un montón de días sin tomar las tareas que tenemos en el board. Yo creo que tenemos más de una semana de atraso con respecto a eso. Y deben haber unos cuantos issues abiertos ahora mismo. Y no sé si sean PR de versiones o issues de Analyze, texto de code QL, que revisa el tema de implementación, seguridad, ese tema. La idea sería ponernos al día con las tareas pendientes, solucionar todos los issues que tengan pendientes, todos los PR, y al finalizar se saca una versión nueva. Y la idea sería trabajarlo todo, pero en un solo PR. En el PR ir comiteando, haciendo referencia a la tarea que se solventó o al issue que se solventó, pero todo en uno mismo. Con todas las verificaciones, después termina cada tarea. Al final se mezcla y se saca la versión nueva. Analiza todo lo que está pendiente, todo el volumen de trabajo, armamos un plan SDD, sé que va a ser complejo, denso y largo, pero no importa, la idea es que después que tengamos todo definido y aprobado, te doy todo lo aprobado para que lo trabajes sin parar hasta que completes el objetivo de limpiar todos los pendientes y sacar la versión nueva. La PC ahora mismo está libre, entonces vas a tener siempre con las reglas de chequear los recursos disponibles, la posibilidad de trabajar en paralelo todo lo que se pueda.
  >
  > Alcance decidido por el usuario: entran todas las tarjetas de difusión y producto; entra todo el bloque de nube y setup; lo que depende de la Mac o de una fecha se prepara y queda abierto.
  > Regla añadida: ningún agente con más esfuerzo que la sesión principal (Opus 5.5 medio); modelo y esfuerzo por tarea.
- L2 2026-11-30 Jornada larga: integradas por cherry-pick las tareas de código del plan (deuda, nube,
  producto y funciones del Backlog), cerradas las revisiones de bloque (T45, T46) con T91 y T92, y
  T70 (basedpyright, 262 → 15). Pausa pedida por Yohan con el PR #742 abierto y sin mezclar. Se
  retoma por T78 empezando por el laboratorio de modelos (T77 preparado; recorte de candidatos
  pendiente de su visto bueno, ver `evidence/decisiones.md`), luego T93 y T94 (panel, REQ-102 y
  REQ-103) y el resto del plan. Los pendientes de la prueba en vivo están en
  `evidence/pendientes-integracion.md`.
