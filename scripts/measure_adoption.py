#!/usr/bin/env python3
"""Responde, sin cruzar nada a mano, si la regla de delegacion esta funcionando.

Las cuatro mediciones anteriores se hicieron leyendo dos logs por separado y atandolos a ojo, y
por eso la pregunta central —«de los avisos que se dieron, cuantos acabaron en delegacion»— no
tenia respuesta: los dos lados son procesos distintos que escriben en ficheros distintos. Desde
F1 cada aviso y cada bloqueo llevan un identificador que el evento de la tool recoge, asi que el
cruce lo hace el programa.

Cuando la pregunta es «cuantos sitios hay», que la conteste el programa: contar a ojo ya salio
mal una vez en este repo, catorce contra treinta y cuatro.

Las pruebas no cuentan: los eventos de hooks dentro de una ventana de prueba
(`LOG_DIR/test-windows.json`) y las filas del log de uso que la regla comun
(`attribution.test_reason`, con la ventana estampada) marca como prueba se quitan, y la salida dice
cuantas. `--include-tests` las deja.

El propio repo tampoco cuenta por defecto (`--exclude-self`): sus filas del log de uso
(`attribution.project_kind`) y sus eventos de hooks (`project_kind` del evento) se quitan, y la
salida dice cuantos en `excluded_self`. Un evento viejo sin `project_kind` se resuelve por su
sesion (`hook_common.project_of_session` sobre `--projects`); si no se encuentra, o se encuentra en
dos directorios, es `unknown` y se queda (`unknown_project`). `--include-self` lo deja todo: es la
cifra comparable con los cortes anteriores de la medicion.

Uso:
    uv run python scripts/measure_adoption.py                    # desde que arranco el experimento
    uv run python scripts/measure_adoption.py --since 2026-09-12 # una ventana concreta
    uv run python scripts/measure_adoption.py --json             # para pegarlo en una nota
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import measurement_boundaries

from local_delegate import attribution, config, cost, i18n, legacy_names, test_windows
from local_delegate.resources.hooks import hook_common

#: El hook que escribe cada evento, para buscar su huella en el conjunto de ESE script: el de
#: prompts no lleva `category` de lectura, el de shell lleva `shell` y el resto es el de `Read`.
HOOK_SCRIPTS = {
    "prompt": "suggest_delegate_prompt.py",
    "shell": "suggest_delegate_shell.py",
    "read": "suggest_delegate_read.py",
}

#: Reasons of an event that is not a read the rule could act on (see `measure`).
NOT_A_READ = frozenset({"no_file"})

#: The columns of `delegations_by_caller`, in the order of `attribution.caller_column`.
CALLER_COLUMNS = ("main", "subagent", "mod", "codex", "unknown")

#: A script is not a hook: the search of a session's transcript gets room for a cold disk, and
#: each session is searched once per run (`SessionProjects`).
SESSION_SEARCH_BUDGET_S = 10.0


class SessionProjects:
    """The project kind of a session, by `hook_common.project_of_session` over `projects`.

    One search per session and run: the index is built as the events ask for it. A session not
    found, or found in two directories, is `unknown`.
    """

    def __init__(self, projects: Path, log_dir: Path) -> None:
        self.projects = Path(projects)
        self.log_dir = Path(log_dir)
        self._kinds: dict[str, str] = {}

    def kind(self, session_id: object) -> str:
        if not isinstance(session_id, str) or not session_id:
            return "unknown"
        if session_id not in self._kinds:
            transcript = hook_common.project_of_session(
                session_id, root=self.projects, budget_s=SESSION_SEARCH_BUDGET_S
            )
            self._kinds[session_id] = (
                "unknown"
                if transcript is None
                else hook_common.project_kind_of(transcript.parent.name, directory=self.log_dir)
            )
        return self._kinds[session_id]


def event_project_kind(event: dict, sessions: SessionProjects) -> str:
    """`self`, `other` or `unknown` of a hook event: its own `project_kind` if it carries one,
    and otherwise (an event from before the field) the kind of its session."""
    kind = event.get("project_kind")
    if kind in attribution.PROJECT_KINDS:
        return kind
    return sessions.kind(event.get("session_id"))


def hook_telemetry() -> Path:
    dest = os.environ.get("LD_HOOK_TELEMETRY_LOG", "").strip()
    return Path(dest) if dest else Path.home() / ".claude" / "hooks" / "telemetry.jsonl"


def hook_telemetry_files(since: str | None) -> list[Path]:
    """The old single telemetry file plus the month files from `since` on (REQ-068, REQ-069)."""
    start = None
    if since:
        try:
            start = datetime.fromisoformat(since)
        except ValueError:
            start = None
        if start is not None and start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
    return config.hook_telemetry_files(hook_telemetry(), start)


def logs_dir() -> Path:
    """`config.LOG_DIR`: el mismo directorio que leen el panel y el daemon, y por tanto el mismo
    `test-windows.json` (test-windows-out-of-metrics, REQ-022). Lo usa tambien
    `measure_cooldown.py`."""
    return config.LOG_DIR


def usage_logs() -> list[Path]:
    return sorted(logs_dir().glob("usage-*.jsonl"))


def read(path: Path, since: str | None) -> list[dict]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        print(f"warning: cannot read {path}: {error}", file=sys.stderr)
        return []
    events = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue  # un trozo de una línea partida que es JSON válido sin ser un evento
        if since and str(event.get("ts", "")) < since:
            continue
        events.append(event)
    return events


def merged_usages(since: str | None) -> list[dict]:
    """Las filas del log de uso FUNDIDAS como las ve el panel (`cost.merge`): con el `banco` del
    relleno y el `test_window` estampado. Se funde el fichero entero y se filtra despues, porque la
    clave de una fila sin `tool_use_id` depende de su posicion en el fichero."""
    usages = []
    for path in usage_logs():
        # Filas viejas y nuevas al mismo formato (REQ-006): `bloqueo_id` se lee como `block_id`.
        rows = [legacy_names.normalize("usage", e) for e in read(path, None)]
        for e in cost.merge(rows, log_dir=logs_dir()):
            if since and str(e.get("ts", "")) < since:
                continue
            usages.append(e)
    return usages


def hook_script(event: dict) -> str:
    """El script de hook que escribio `event`."""
    if event.get("event") == "UserPromptSubmit":
        return HOOK_SCRIPTS["prompt"]
    if event.get("category") == "shell":
        return HOOK_SCRIPTS["shell"]
    return HOOK_SCRIPTS["read"]


def hook_side(event: dict, hashes: dict[str, set[str]]) -> str:
    """`before` o `after` por la huella del script que corrio (REQ-041). Nunca mira la fecha.

    Una maquina que se queda en una version anterior sigue escribiendo eventos con fecha nueva y
    huella vieja: esos son del tramo «antes», aunque se midan despues.
    """
    version = str(event.get("version") or "")
    in_set = version and version in hashes.get(hook_script(event), set())
    return measurement_boundaries.AFTER if in_set else measurement_boundaries.BEFORE


def by_side(
    reads: list[dict],
    usages: list[dict],
    delegated_ids: set[str],
    boundaries: dict | None = None,
    root: Path | None = None,
) -> dict:
    """Los recuentos que comparan politicas, partidos por tramo (plan D9)."""
    boundaries = measurement_boundaries.load() if boundaries is None else boundaries
    hashes = measurement_boundaries.hook_hashes_after(
        boundaries, root=measurement_boundaries.ROOT if root is None else root
    )
    sides = (measurement_boundaries.BEFORE, measurement_boundaries.AFTER)
    result = {side: Counter() for side in sides}
    for event in reads:
        counts = result[hook_side(event, hashes)]
        counts["reads"] += 1
        if event.get("suggested"):
            counts["offered"] += 1
            if event.get("blocked"):
                counts["blocks"] += 1
                if event.get("id") in delegated_ids:
                    counts["accepted"] += 1
    for row in usages:
        if str(row.get("tool", "")).startswith("local_"):
            result[measurement_boundaries.usage_side(row, boundaries)]["delegations"] += 1
    keys = ("reads", "offered", "blocks", "accepted", "delegations")
    return {side: {key: result[side][key] for key in keys} for side in sides}


#: The roads that offer through a hook (their offers are in the hook telemetry) and the roads that
#: only show up as delegations by caller (the log of use has no offer for them).
OFFER_ROADS = ("read", "shell", "prompt")
CALLER_ROADS = ("subagent", "mod", "codex")
NO_RESPONSE = "no_response"


def road_of(event: dict) -> str:
    """The road of a hook event: `prompt`, `shell` or `read` (the same rule as `hook_script`)."""
    if event.get("event") == "UserPromptSubmit":
        return "prompt"
    return "shell" if event.get("category") == "shell" else "read"


def by_road(hooks: list[dict], delegated_ids: set[str], by_caller: Counter) -> dict:
    """Offered, accepted and rejected per road (REQ-091).

    Accepted = an offer whose `id` shows up as the `block_id` of a delegation; rejected = the rest,
    with the event's `reason` as the reason_key when it has one and `no_response` when it has not.
    The roads that only exist as a caller (subagent, mod, Codex) have no offer in the telemetry:
    their offered, accepted and rejected are `None` and only `delegations` carries a figure.
    """
    table: dict[str, dict] = {}
    for road in OFFER_ROADS:
        offers = [e for e in hooks if e.get("suggested") and road_of(e) == road]
        accepted = [e for e in offers if e.get("id") in delegated_ids]
        reasons = Counter(
            e.get("reason") or NO_RESPONSE for e in offers if e.get("id") not in delegated_ids
        )
        table[road] = {
            "offered": len(offers),
            "accepted": len(accepted),
            "rejected": len(offers) - len(accepted),
            "rejected_by_reason": dict(reasons),
            "delegations": None,
        }
    for road in CALLER_ROADS:
        table[road] = {
            "offered": None,
            "accepted": None,
            "rejected": None,
            "rejected_by_reason": {},
            "delegations": by_caller[road],
        }
    return table


#: The modes of the subagent nudge (`attribution.NUDGE_MODES`), plus the rows that carry none.
NUDGE_UNMARKED = "unmarked"


def by_nudge(hooks: list[dict], delegations: list[dict]) -> dict:
    """The subagent delegation per mode of the nudge (T76, REQ-100).

    `started`: the decisions of the `Agent` hook (one per subagent about to start, from the hook
    telemetry); `delegations`: the `local_*` rows of subagents with that mode in the usage log
    (`unmarked` for a subagent row from before the nudge existed). Both are needed: the ratio of
    one to the other is what tells whether a mode makes subagents delegate more."""
    table = {
        mode: {"started": 0, "delegations": 0}
        for mode in (*attribution.NUDGE_MODES, NUDGE_UNMARKED)
    }
    for event in hooks:
        if event.get("event") == "subagent_nudge" and event.get("nudge") in attribution.NUDGE_MODES:
            table[event["nudge"]]["started"] += 1
    for row in delegations:
        if attribution.caller_column(row) == "subagent":
            mode = row.get("nudge")
            table[mode if mode in attribution.NUDGE_MODES else NUDGE_UNMARKED]["delegations"] += 1
    return table


def measure(
    since: str | None,
    include_tests: bool = False,
    boundaries: dict | None = None,
    *,
    include_self: bool = False,
    projects: Path | None = None,
) -> dict:
    # Claves y valores viejos (`motivo`, `bloqueo`, `camino`…) y nuevos dan lo mismo (REQ-006).
    hooks = [
        legacy_names.normalize("hook_telemetry", e)
        for path in hook_telemetry_files(since)
        for e in read(path, since)
    ]
    usages = merged_usages(since)
    outside = {"hooks": 0, "usage": 0}
    applied: list[dict] = []
    if not include_tests:
        windows = test_windows.load(logs_dir())
        applied = [w.to_json() for w in windows.windows]
        before = len(hooks)
        hooks = [e for e in hooks if windows.find(e.get("ts")) is None]
        outside["hooks"] = before - len(hooks)
        before = len(usages)
        usages = [e for e in usages if not attribution.test_reason(e)]
        outside["usage"] = before - len(usages)

    # The repo's own use, after the tests (usage-log-project-and-own-repo-exclusion, REQ-017).
    sessions = SessionProjects(
        projects if projects is not None else hook_common.projects_root(), logs_dir()
    )
    hook_kinds = {id(e): event_project_kind(e, sessions) for e in hooks}
    usage_kinds = [attribution.project_kind(e) for e in usages]
    excluded_self = {"hooks": 0, "usage": 0}
    if not include_self:
        before = len(hooks)
        hooks = [e for e in hooks if hook_kinds[id(e)] != "self"]
        excluded_self["hooks"] = before - len(hooks)
        excluded_self["usage"] = usage_kinds.count("self")
        usages = [e for e, kind in zip(usages, usage_kinds, strict=True) if kind != "self"]
        usage_kinds = [kind for kind in usage_kinds if kind != "self"]

    delegations = [e for e in usages if e.get("tool", "").startswith("local_")]
    by_caller = Counter(attribution.caller_column(e) for e in delegations)
    by_kind = Counter(attribution.project_kind(e) for e in delegations)
    nudges = by_nudge(hooks, delegations)
    kinds = ("self", "other", "unknown") if include_self else ("other", "unknown")

    # `no_file`: the hook could not size the file (it does not exist or cannot be read), so there
    # was nothing to delegate. The shell hook always wrote these lines and the read hook started
    # with the UTF-8 fix (#560): counted as reads, they would inflate the «after» denominator.
    # They stay visible apart, in `not_reads`.
    seen = [e for e in hooks if e.get("category") in {"read", "shell"}]
    reads = [e for e in seen if e.get("reason") not in NOT_A_READ]
    not_reads = dict(Counter(e["reason"] for e in seen if e.get("reason") in NOT_A_READ))
    offered = [e for e in reads if e.get("suggested")]
    blocks = [e for e in offered if e.get("blocked")]
    # What stays without a known project, among what the measurement counts: the reads and the
    # usage rows (the events that are not reads do not move any figure).
    unknown_project = {
        "hooks": sum(1 for e in reads if hook_kinds[id(e)] == "unknown"),
        "usage": usage_kinds.count("unknown"),
    }

    # «Aceptado» = el identificador del bloqueo aparece en un evento de tool. Sin esto, lo unico
    # medible era «hubo delegaciones», que no dice si las provoco el aviso.
    delegated_ids = {e["block_id"] for e in usages if e.get("block_id")}
    accepted = [b for b in blocks if b.get("id") in delegated_ids]

    # De las lecturas acotadas, cuantas eran de un fichero que en la misma sesion acabo leyendose
    # entero: el criterio escrito ANTES de mirar el dato (REQ-F1-8).
    whole_per_session: dict[tuple, set] = defaultdict(set)
    bands_per_session: dict[tuple, int] = Counter()
    for event in reads:
        key = (event.get("session_id", ""), event.get("path_sha", ""))
        if not key[1]:
            continue  # eventos viejos, sin huella: no se pueden agrupar
        if event.get("reason") == "bounded":
            bands_per_session[key] += 1
        else:
            whole_per_session[key].add(event.get("reason") or "suggested")

    bounded = [c for c, n in bands_per_session.items() if n]
    worth_delegating = [c for c in bounded if c in whole_per_session or bands_per_session[c] >= 3]

    return {
        "window_since": since or "(todo)",
        "sessions": len({e.get("session_id") for e in reads if e.get("session_id")}),
        "script_versions": sorted({e.get("version", "?") for e in reads}),
        "reads": len(reads),
        "by_reason": dict(
            Counter(
                e.get("reason") or ("(ofrecido)" if e.get("suggested") else "(sin motivo)")
                for e in reads
            )
        ),
        "by_path": dict(Counter(e.get("route", "read") for e in reads)),
        "not_reads": not_reads,
        "offered": len(offered),
        "blocks": len(blocks),
        "accepted": len(accepted),
        "acceptance_rate": round(len(accepted) / len(blocks), 3) if blocks else None,
        "total_delegations": len(delegations),
        "delegations_by_caller": {column: by_caller[column] for column in CALLER_COLUMNS},
        "delegations_by_nudge": nudges,
        "delegations_by_project_kind": {kind: by_kind[kind] for kind in kinds},
        "spontaneous_delegations": len(
            [e for e in usages if e.get("tool", "").startswith("local_") and not e.get("block_id")]
        ),
        "bounded_with_footprint": len(bounded),
        "bounded_worth_delegating": len(worth_delegating),
        "excluded_tests": outside,
        "test_windows": applied,
        "include_self": include_self,
        "excluded_self": excluded_self,
        "unknown_project": unknown_project,
        "by_side": by_side(reads, usages, delegated_ids, boundaries),
        "by_road": by_road(hooks, delegated_ids, by_caller),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=i18n.t("cli.script.measure_adoption.help._description")
    )
    # `--desde` es el nombre de antes: sigue valiendo, porque así está escrito el comando en la wiki
    # y en el `verification.md` de `delegacion-precisa-y-fiable`.
    parser.add_argument("--since", "--desde", help=i18n.t("cli.script.measure_adoption.help.since"))
    parser.add_argument(
        "--json", action="store_true", help=i18n.t("cli.script.measure_adoption.help.json")
    )
    parser.add_argument(
        "--include-tests",
        action="store_true",
        help=i18n.t("cli.script.measure_adoption.help.include_tests"),
    )
    own = parser.add_mutually_exclusive_group()
    own.add_argument(
        "--exclude-self",
        dest="include_self",
        action="store_false",
        help=i18n.t("cli.script.measure_adoption.help.exclude_self"),
    )
    own.add_argument(
        "--include-self",
        dest="include_self",
        action="store_true",
        help=i18n.t("cli.script.measure_adoption.help.include_self"),
    )
    parser.set_defaults(include_self=False)
    parser.add_argument(
        "--projects",
        type=Path,
        default=None,
        help=i18n.t("cli.script.measure_adoption.help.projects"),
    )
    args = parser.parse_args()

    result = measure(
        args.since,
        include_tests=args.include_tests,
        include_self=args.include_self,
        projects=args.projects,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    print(
        i18n.t(
            "cli.script.measure_adoption.window",
            since=result["window_since"],
            now=f"{datetime.now(UTC):%Y-%m-%d %H:%M}",
        )
    )
    print(
        i18n.t(
            "cli.script.measure_adoption.sessions",
            sessions=result["sessions"],
            versions=result["script_versions"],
        )
    )
    outside = result["excluded_tests"]
    if args.include_tests:
        print(i18n.t("cli.script.measure_adoption.tests_included"))
    else:
        print(
            i18n.t(
                "cli.script.measure_adoption.tests_excluded",
                hooks=outside["hooks"],
                usage=outside["usage"],
                windows=len(result["test_windows"]),
            )
        )
    own = result["excluded_self"]
    unknown = result["unknown_project"]
    if args.include_self:
        print(i18n.t("cli.script.measure_adoption.own_included"))
    else:
        print(
            i18n.t(
                "cli.script.measure_adoption.own_excluded", hooks=own["hooks"], usage=own["usage"]
            )
        )
    print(
        i18n.t(
            "cli.script.measure_adoption.unknown_project",
            hooks=unknown["hooks"],
            usage=unknown["usage"],
        )
    )
    print()
    print(i18n.t("cli.script.measure_adoption.reads", reads=result["reads"]))
    for reason, how_many in sorted(result["by_reason"].items(), key=lambda x: -x[1]):
        print(i18n.t("cli.script.measure_adoption.by_reason_row", reason=reason, how_many=how_many))
    print(i18n.t("cli.script.measure_adoption.by_path", by_path=result["by_path"]))
    if result["not_reads"]:
        print(i18n.t("cli.script.measure_adoption.not_reads", not_reads=result["not_reads"]))
    print()
    print(i18n.t("cli.script.measure_adoption.offered", offered=result["offered"]))
    print(i18n.t("cli.script.measure_adoption.blocks", blocks=result["blocks"]))
    print(
        i18n.t(
            "cli.script.measure_adoption.accepted",
            accepted=result["accepted"],
            acceptance_rate=result["acceptance_rate"],
        )
    )
    print()
    print(
        i18n.t(
            "cli.script.measure_adoption.total_delegations",
            total_delegations=result["total_delegations"],
        )
    )
    print(
        i18n.t(
            "cli.script.measure_adoption.spontaneous",
            spontaneous_delegations=result["spontaneous_delegations"],
        )
    )
    threads = result["delegations_by_caller"]
    print(i18n.t("cli.script.measure_adoption.by_thread", **threads))
    modes = ", ".join(
        f"{mode} {row['delegations']}/{row['started']}"
        for mode, row in result["delegations_by_nudge"].items()
    )
    print(i18n.t("cli.script.measure_adoption.by_nudge", modes=modes))
    print(
        i18n.t(
            "cli.script.measure_adoption.by_project", kinds=result["delegations_by_project_kind"]
        )
    )
    print()
    print(i18n.t("cli.script.measure_adoption.bounded_title"))
    print(
        i18n.t(
            "cli.script.measure_adoption.bounded_footprint",
            bounded_with_footprint=result["bounded_with_footprint"],
        )
    )
    print(
        i18n.t(
            "cli.script.measure_adoption.bounded_worth",
            bounded_worth_delegating=result["bounded_worth_delegating"],
        )
    )

    print()
    print(i18n.t("cli.script.measure_adoption.sides_title"))
    for side, counts in result["by_side"].items():
        print(
            i18n.t(
                "cli.script.measure_adoption.side_row",
                side=side,
                reads=counts["reads"],
                offered=counts["offered"],
                blocks=counts["blocks"],
                accepted=counts["accepted"],
                delegations=counts["delegations"],
            )
        )

    print()
    print(i18n.t("cli.script.measure_adoption.by_road.title"))
    for road, row in result["by_road"].items():
        label = i18n.t(f"cli.script.measure_adoption.by_road.name.{road}")
        if row["offered"] is None:
            print(
                i18n.t(
                    "cli.script.measure_adoption.by_road.caller_row",
                    road=label,
                    delegations=row["delegations"],
                )
            )
            continue
        print(
            i18n.t(
                "cli.script.measure_adoption.by_road.row",
                road=label,
                offered=row["offered"],
                accepted=row["accepted"],
                rejected=row["rejected"],
            )
        )
        for reason_key, how_many in sorted(row["rejected_by_reason"].items()):
            shown = (
                i18n.t("cli.script.measure_adoption.by_road.no_response")
                if reason_key == NO_RESPONSE
                else reason_key
            )
            print(
                i18n.t(
                    "cli.script.measure_adoption.by_road.reason_row",
                    reason=shown,
                    how_many=how_many,
                )
            )

    versions = result["script_versions"]
    if "?" in versions:
        print()
        print(i18n.t("cli.script.measure_adoption.warn_no_version"))
    if len([v for v in versions if v != "?"]) > 1:
        print()
        print(i18n.t("cli.script.measure_adoption.warn_multi_versions"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
