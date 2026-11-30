"""Turno común con tope de equidad (T26, REQ-028).

Una llamada al modelo ya cargado puede adelantarse a otra que obligaría a cambiar de modelo, pero
a ninguna espera se le adelantan más de 2 veces ni se le adelanta nada pasados 30 s desde el
primer adelanto. Con el ajuste apagado el reparto es el de la 0.56.0.

T92, H5 (decisión del usuario del 2026-11-30): los 30 s son un tope REAL de espera añadida. Antes de
un adelanto se estima lo que va a durar (la mediana reciente de su tool) y, si la espera añadida
acumulada de la adelantada pasaría de 30 s, no hay adelanto; sin historia, tampoco.

Todo con reloj falso: el núcleo puro recibe `now` y la envoltura un `clock` inyectado, así que
ningún test duerme. El del endpoint usa la app real con la espera larga recortada a 0,2 s.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from pathlib import Path

import pytest

from local_delegate import config, turn
from local_delegate.turn import (
    Active,
    Decision,
    Grant,
    Overtake,
    PendingRequest,
    State,
    ToolDurations,
    Turn,
    Wait,
)

LOADED = "gemma4-26b-a4b"
OTHER = "qwen3.6-35b-a3b"
SMALL = "gemma3-4b"


def clashes_today(a: str, b: str) -> bool:
    """Todo en un grupo `swap`: dos modelos distintos chocan."""
    return a != b


def req(op_id: str, role: str, *alternatives: str) -> PendingRequest:
    return PendingRequest(op_id, frozenset({role, *alternatives}), role)


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


#: Lo que se estima que dura cualquier adelanto en los tests del núcleo: cabe dos veces en 30 s.
EST_S = 10.0


def _estimate(_request: PendingRequest) -> float:
    return EST_S


def _evaluate(state: State, now: float, overtake: Overtake | None, estimate=_estimate) -> Decision:
    return turn.evaluate(state, clashes_today, now, None, 600.0, overtake, estimate)


def _queue_ids(state: State) -> list[str]:
    return [w.id for w in state.queue]


def _blocked_state(*later: str, since: float = 0.0) -> State:
    """`a` tiene el turno con el modelo cargado; `b` espera otro modelo; detrás, `later`."""
    a = Active(Wait(req("a", LOADED), since), frozenset({LOADED}))
    queue = [Wait(req("b", OTHER), since)]
    queue += [Wait(req(op, LOADED), since) for op in later]
    return State((a,), tuple(queue))


# --- núcleo puro ------------------------------------------------------------------------------


def test_loaded_model_goes_ahead_of_a_model_switch():
    decision = _evaluate(_blocked_state("c"), 0.0, Overtake())

    assert [g.id for g in decision.grants] == ["c"]
    assert decision.grant_for("c").reserve == frozenset({LOADED})
    head = decision.state.queued("b")
    assert (head.overtaken, head.overtaken_since) == (1, 0.0)


def test_turned_off_keeps_the_0_56_0_order():
    decision = _evaluate(_blocked_state("c"), 0.0, None)

    assert decision.grants == ()
    assert _queue_ids(decision.state) == ["b", "c"]
    assert decision.state.queued("b").overtaken == 0


def test_at_most_two_overtakes_in_a_row():
    decision = _evaluate(_blocked_state("c", "d", "e"), 0.0, Overtake())

    assert [g.id for g in decision.grants] == ["c", "d"]
    assert _queue_ids(decision.state) == ["b", "e"]
    assert decision.state.queued("b").overtaken == 2


def test_no_overtake_after_30_s_since_the_first():
    first = _evaluate(_blocked_state("c"), 0.0, Overtake())
    later = Wait(req("d", LOADED), 29.0)
    state = State(first.state.actives, (*first.state.queue, later))

    assert _evaluate(state, 29.9, Overtake()).grant_for("d") is not None  # guarda: aún en plazo
    assert _evaluate(state, 30.0, Overtake()).grant_for("d") is None


def test_the_cap_comes_from_the_overtake_values():
    decision = _evaluate(_blocked_state("c", "d"), 0.0, Overtake(max_in_row=1))

    assert [g.id for g in decision.grants] == ["c"]


def test_nothing_loaded_means_no_overtake():
    """Una reserva aún sin elegir (varios modelos) no cuenta como modelo cargado."""
    a = Active(Wait(req("a", LOADED, SMALL), 0.0), frozenset({LOADED, SMALL}))
    state = State((a,), (Wait(req("b", OTHER), 0.0), Wait(req("c", LOADED), 0.0)))

    assert _evaluate(state, 0.0, Overtake()).grants == ()


def test_an_affinity_alternative_never_overtakes():
    """El modelo cargado como alternativo de afinidad (no directo) no se cuela (REQ-005)."""
    state = State(
        (Active(Wait(req("a", LOADED), 0.0), frozenset({LOADED})),),
        (Wait(req("b", OTHER), 0.0), Wait(req("t", SMALL, LOADED), 0.0)),
    )

    assert _evaluate(state, 0.0, Overtake()).grants == ()


def test_waits_that_lose_nothing_are_not_counted():
    """Una espera de delante compatible con el adelanto no suma (como en E-1)."""

    def clashes(a: str, b: str) -> bool:
        return OTHER in (a, b) and a != b  # el pequeño solo choca con OTHER

    a = Active(Wait(req("a", LOADED), 0.0), frozenset({LOADED}))
    queue = (Wait(req("b", OTHER), 0.0), Wait(req("s", SMALL), 0.0), Wait(req("c", LOADED), 0.0))
    decision = turn.evaluate(State((a,), queue), clashes, 0.0, None, 600.0, Overtake(), _estimate)

    assert [g.id for g in decision.grants] == ["c"]
    assert decision.state.queued("b").overtaken == 1
    assert decision.state.queued("s").overtaken == 0  # SMALL no choca con LOADED: no pierde nada


# --- T92, H5: tope real de espera añadida -------------------------------------------------------


def test_without_history_nobody_overtakes():
    """Sin estimación de lo que va a durar el adelanto, no hay adelanto."""
    decision = _evaluate(_blocked_state("c"), 0.0, Overtake(), estimate=lambda _r: None)

    assert decision.grants == ()
    assert decision.state.queued("b").overtaken == 0
    # Control: con estimación, el mismo estado sí deja pasar a `c`.
    assert _evaluate(_blocked_state("c"), 0.0, Overtake()).grant_for("c") is not None


def test_an_overtake_that_would_pass_30_s_of_added_wait_does_not_happen():
    """Con 20 s estimados cabe uno (20 ≤ 30) y no el segundo (40 > 30), aunque `max_in_row` deje
    dos; con 31 s no cabe ninguno."""
    decision = _evaluate(_blocked_state("c", "d"), 0.0, Overtake(), estimate=lambda _r: 20.0)

    assert [g.id for g in decision.grants] == ["c"]
    head = decision.state.queued("b")
    assert (head.overtaken, head.extra_s) == (1, 20.0)
    assert _evaluate(_blocked_state("c"), 0.0, Overtake(), estimate=lambda _r: 31.0).grants == ()


def test_the_estimate_is_the_recent_median_of_the_tool():
    durations = ToolDurations({"local_summarize": [5.0, 50.0, 8.0]}, window=3)
    summarize = PendingRequest("x", frozenset({LOADED}), LOADED, tool="local_summarize")
    extract = PendingRequest("y", frozenset({LOADED}), LOADED, tool="local_extract")

    assert durations.estimate(summarize) == 8.0
    assert durations.estimate(extract) is None  # otra tool: sin historia
    durations.record("local_summarize", 9.0)  # sale el 5.0: la ventana es de 3
    assert durations.estimate(summarize) == 9.0
    assert ToolDurations({"local_summarize": [5.0, 6.0]}).estimate(summarize) is None


def test_the_turn_learns_the_durations_from_its_own_releases():
    """`Turn` apunta lo que duró cada turno al soltarlo; con tres, ya estima y deja adelantar."""
    clock = FakeClock(0.0)
    t = Turn(clashes_today, clock=clock, overtake=Overtake())
    for n in range(3):
        t.enqueue(PendingRequest(f"w{n}", frozenset({LOADED}), LOADED, tool="local_summarize"))
        clock.advance(4.0)
        t.release_slot(f"w{n}")
    t.enqueue(req("a", LOADED))
    t.enqueue(req("b", OTHER))
    late = t.enqueue(PendingRequest("c", frozenset({LOADED}), LOADED, tool="local_summarize"))

    assert isinstance(late, Grant)
    assert t.snapshot().queued("b").extra_s == 4.0
    # Control: una tool sin historia no se adelanta.
    assert isinstance(
        t.enqueue(PendingRequest("d", frozenset({LOADED}), LOADED, tool="local_extract")), tuple
    )


# --- reparto de la 0.56.0 con el ajuste apagado -----------------------------------------------


def _evaluate_0_56(state, clashes, now, no_progress_since, turn_max_s):
    """`turn.evaluate` tal como estaba en la 0.56.0, copiado sin cambios: la referencia."""
    actives = list(state.actives)
    queue = list(state.queue)
    grants = []
    had_forced = False

    def do_grant(w, reserve, forced):
        actives.append(Active(w, reserve, forced, granted_at=now))
        queue.remove(w)
        grants.append(Grant(w.id, reserve, forced))

    change = True
    while change:
        change = False
        while queue:
            head = queue[0]
            reserve = turn.grantable(head.request, tuple(actives), clashes)
            if reserve:
                do_grant(head, reserve, False)
                change = True
                continue
            if not had_forced and turn.must_force(head, now, no_progress_since, turn_max_s):
                do_grant(head, frozenset({turn.forced_model(head.request)}), True)
                had_forced = True
                change = True
                continue
            break
        i = 1
        while i < len(queue):
            r = queue[i]
            reserve = turn._e1(r, queue[:i], turn.models(actives), clashes)
            if reserve:
                do_grant(r, reserve, False)
                change = True
            else:
                i += 1

    return Decision(State(tuple(actives), tuple(queue)), tuple(grants))


def _random_states(seed: int, n: int) -> Iterable[tuple[State, float, float | None]]:
    rng = random.Random(seed)
    models = (LOADED, OTHER, SMALL)
    for k in range(n):
        actives = []
        for j in range(rng.randint(0, 2)):
            reserve = frozenset(rng.sample(models, rng.randint(1, 2)))
            actives.append(Active(Wait(req(f"a{k}.{j}", min(reserve)), 0.0), reserve))
        queue = []
        for j in range(rng.randint(0, 5)):
            role = rng.choice(models)
            extra = rng.sample(models, rng.randint(0, 1))
            queue.append(Wait(req(f"q{k}.{j}", role, *extra), float(rng.randint(0, 900))))
        no_progress = rng.choice((None, 0.0, 500.0))
        yield State(tuple(actives), tuple(queue)), 1000.0, no_progress


def _clashes_resident(a: str, b: str) -> bool:
    return SMALL not in (a, b) and a != b


@pytest.mark.parametrize("clashes", [clashes_today, _clashes_resident])
def test_off_is_exactly_the_0_56_0_evaluate(clashes):
    for state, now, no_progress in _random_states(seed=26, n=400):
        new = turn.evaluate(state, clashes, now, no_progress, 600.0, None)
        old = _evaluate_0_56(state, clashes, now, no_progress, 600.0)
        assert new.grants == old.grants
        assert new.state == old.state


def test_overtake_changes_something_in_the_same_states():
    """Control positivo: con el turno común encendido, los mismos estados SÍ dan otro reparto."""
    differs = sum(
        turn.evaluate(s, clashes_today, now, np, 600.0, Overtake(), _estimate).grants
        != _evaluate_0_56(s, clashes_today, now, np, 600.0).grants
        for s, now, np in _random_states(seed=26, n=400)
    )
    assert differs > 0


# --- ajuste en la config ----------------------------------------------------------------------


def test_config_default_is_on_with_the_decided_cap(monkeypatch):
    monkeypatch.setattr(config, "TURN_OVERTAKE", True)
    monkeypatch.setattr(config, "TURN_OVERTAKE_MAX", 2)
    monkeypatch.setattr(config, "TURN_OVERTAKE_EXTRA_S", 30.0)

    assert Overtake.from_config() == Overtake(max_in_row=2, max_extra_s=30.0)


@pytest.mark.parametrize("flag, cap, extra_s", [(False, 2, 30.0), (True, 0, 30.0), (True, 2, 0.0)])
def test_config_switch_turns_it_off(monkeypatch, flag, cap, extra_s):
    monkeypatch.setattr(config, "TURN_OVERTAKE", flag)
    monkeypatch.setattr(config, "TURN_OVERTAKE_MAX", cap)
    monkeypatch.setattr(config, "TURN_OVERTAKE_EXTRA_S", extra_s)

    assert Overtake.from_config() is None


def test_config_reads_the_environment(monkeypatch):
    """Los nombres de las variables y sus valores de partida, leídos de verdad del módulo."""
    import importlib

    for name in (
        "LOCAL_DELEGATE_TURN_OVERTAKE",
        "LOCAL_DELEGATE_TURN_OVERTAKE_MAX",
        "LOCAL_DELEGATE_TURN_OVERTAKE_EXTRA_S",
    ):
        monkeypatch.delenv(name, raising=False)
    fresh = importlib.reload(config)
    try:
        assert (fresh.TURN_OVERTAKE, fresh.TURN_OVERTAKE_MAX, fresh.TURN_OVERTAKE_EXTRA_S) == (
            True,
            2,
            30.0,
        )
        monkeypatch.setenv("LOCAL_DELEGATE_TURN_OVERTAKE", "off")
        assert importlib.reload(config).TURN_OVERTAKE is False
    finally:
        monkeypatch.delenv("LOCAL_DELEGATE_TURN_OVERTAKE", raising=False)
        importlib.reload(config)


# --- envoltura: nadie espera sin fin ----------------------------------------------------------


def _simulate(
    overtake: Overtake | None,
    *,
    arrive_every: float,
    run_s: float,
    horizon: float,
    first_arrival: float = 0.0,
):
    """Un flujo sin fin de llamadas al modelo cargado y UNA que pide otro modelo.

    Cada llamada al cargado dura `run_s`; la primera del flujo llega en `first_arrival` y después
    una cada `arrive_every`. La historia de duraciones ya conoce `run_s` (T92, H5). Devuelve
    cuándo se concedió la que pide otro modelo (o `None` si no llegó en `horizon`) y cuántos
    adelantos llevaba al concederse. Sin adelantos se concedería en `run_s`: lo que pase de ahí es
    la espera añadida.
    """
    clock = FakeClock(0.0)
    t = Turn(
        clashes_today,
        clock=clock,
        overtake=overtake,
        durations=ToolDurations({None: [run_s] * 3}),
    )
    running: dict[str, float] = {}  # id -> fin
    t.enqueue(req("first", LOADED))
    running["first"] = run_s
    assert isinstance(t.enqueue(req("switch", OTHER)), tuple)  # guarda: queda en cola
    next_arrival, n = first_arrival, 0
    switch_granted_at: float | None = None
    overtaken = 0
    step = 0.5
    while clock.now <= horizon:
        for op, end in list(running.items()):
            if end <= clock.now:
                del running[op]
                t.release_slot(op)
        if clock.now >= next_arrival:
            n += 1
            t.enqueue(req(f"c{n}", LOADED))
            next_arrival += arrive_every
        for op in [a.id for a in t.snapshot().actives]:
            if op not in running and op != "switch":
                running[op] = clock.now + run_s
        if switch_granted_at is None:
            queued = t.snapshot().queued("switch")
            if queued is not None:
                overtaken = queued.overtaken
            elif t.snapshot().active("switch") is not None:
                switch_granted_at = clock.now
                break
        clock.advance(step)
        t.poll("switch")
    return switch_granted_at, overtaken


def test_nobody_waits_without_end_under_an_endless_stream():
    granted_at, overtaken = _simulate(Overtake(), arrive_every=4.0, run_s=10.0, horizon=600.0)

    assert granted_at is not None
    assert 1 <= overtaken <= 2  # guarda: hubo adelantos de verdad
    assert granted_at - 10.0 <= 30.0  # espera añadida sobre lo que ya corría


#: Flujos en los que el tope de antes (solo ventana) dejaba esperas añadidas de más de 30 s: el
#: primer adelanto llega tarde y los siguientes caben en la ventana aunque duren mucho.
LATE_STREAMS = [
    # (run_s, first_arrival, arrive_every)
    (40.0, 20.0, 5.0),
    (25.0, 15.0, 5.0),
    (60.0, 1.0, 28.0),
    (10.0, 5.0, 2.0),
    (8.0, 0.0, 1.0),
]


@pytest.mark.parametrize(("run_s", "first_arrival", "arrive_every"), LATE_STREAMS)
def test_the_added_wait_never_passes_30_s(run_s, first_arrival, arrive_every):
    """T92, H5: con cualquier flujo, la que pide otro modelo nunca espera más de 30 s añadidos."""
    granted_at, _ = _simulate(
        Overtake(max_in_row=5, max_extra_s=30.0),
        arrive_every=arrive_every,
        run_s=run_s,
        horizon=600.0,
        first_arrival=first_arrival,
    )

    assert granted_at is not None
    assert granted_at - run_s <= 30.0


def test_the_late_streams_did_pass_30_s_with_the_window_alone():
    """Control positivo: con un tope de espera que no corta (solo `max_in_row` y la ventana de
    30 s del primer adelanto, que era el tope antes de T92), esos mismos flujos SÍ pasan de 30 s
    añadidos en algún caso. Sin esto, el test de arriba no distinguiría."""

    class WindowOnly(Overtake):
        def allows(self, wait: Wait, now: float, estimate_s: float) -> bool:
            if wait.overtaken >= self.max_in_row:
                return False
            return wait.overtaken_since is None or now - wait.overtaken_since < self.max_extra_s

    added = []
    for run_s, first_arrival, arrive_every in LATE_STREAMS:
        granted_at, _ = _simulate(
            WindowOnly(max_in_row=5, max_extra_s=30.0),
            arrive_every=arrive_every,
            run_s=run_s,
            horizon=600.0,
            first_arrival=first_arrival,
        )
        added.append(granted_at - run_s)
    assert max(added) > 30.0, added


def test_without_the_cap_the_switch_would_wait_forever():
    """Control positivo: sin tope (adelantos ilimitados) el mismo flujo la deja cientos de segundos."""
    granted_at, overtaken = _simulate(
        Overtake(max_in_row=10**6, max_extra_s=1e9), arrive_every=4.0, run_s=10.0, horizon=300.0
    )

    assert granted_at is None
    assert overtaken > 2


def test_turned_off_the_stream_does_not_pass_the_switch():
    """Apagado: ninguna llamada posterior entra antes; la del cambio sale al acabar la primera."""
    granted_at, overtaken = _simulate(None, arrive_every=4.0, run_s=10.0, horizon=600.0)

    assert granted_at == 10.0
    assert overtaken == 0


def test_overtake_status_reports_the_count():
    clock = FakeClock()
    t = Turn(
        clashes_today,
        clock=clock,
        overtake=Overtake(),
        durations=ToolDurations({None: [EST_S] * 3}),
    )
    t.enqueue(req("a", LOADED))
    t.enqueue(req("b", OTHER))
    t.enqueue(req("c", LOADED))

    assert t.overtake_status("b") == {
        "enabled": True,
        "max_in_row": 2,
        "max_extra_s": 30.0,
        "overtaken": 1,
    }
    assert t.overtake_status("c") == {"enabled": True, "max_in_row": 2, "max_extra_s": 30.0}
    assert Turn(clashes_today).overtake_status("x") == {"enabled": False}


# --- endpoint `/api/turn/*` -------------------------------------------------------------------

TODAY = Path(__file__).parent / "fixtures" / "topology" / "today.yaml"
LONG = "gemma4-26b-a4b"
CODE = "qwen36-35b-a3b"
BACKEND_KEY = "the-backend-key-0123456789"


@pytest.fixture
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from local_delegate import daemon, server, turn_leases
    from local_delegate.web import turn_api

    copy = tmp_path / "llamaswap.yaml"
    copy.write_bytes(TODAY.read_bytes())
    monkeypatch.setenv("LLAMASWAP_CONFIG", str(copy))
    monkeypatch.setattr(config, "BASE_URL", "http://127.0.0.1:9292/v1")
    monkeypatch.setattr(config, "API_KEY", BACKEND_KEY)
    monkeypatch.setattr(config, "WEB_TOKEN", "")
    monkeypatch.setattr(config, "TURN_SERVER", True)
    monkeypatch.setattr(config, "TURN_LEASE_S", 30.0)
    monkeypatch.setattr(config, "TURN_MAX_LEASES", 16)
    monkeypatch.setattr(turn_leases, "MAX_HEARTBEAT_S", 0.2)
    # Con historia de duraciones (T92, H5): sin ella nadie se adelantaría.
    shared = Turn(
        lambda _a, _b: False, overtake=Overtake(), durations=ToolDurations({None: [5.0] * 3})
    )
    monkeypatch.setattr(server, "_turn", shared)
    monkeypatch.setattr(server._turn_version, "value", None)
    server._topology()  # la foto pone los choques reales en ESTE turno
    turn_leases.reset()
    try:
        with TestClient(
            daemon.build_app("127.0.0.1", 19393), base_url="http://127.0.0.1:19393"
        ) as c:
            yield c, shared
    finally:
        turn_leases.reset()
        turn_api.disable()


def test_endpoint_answer_carries_the_overtake_state(api):
    from local_delegate.web import auth

    c, shared = api
    headers = {"Authorization": f"Bearer {BACKEND_KEY}"}
    shared.enqueue(req("1:1", LONG))  # una local con el modelo cargado
    body = {"op": "op1", "host": "mac", "tool": "local_summarize", "model": CODE, "role": "code"}
    first = c.post(auth.TURN_ACQUIRE_PATH, json=body, headers=headers).json()
    assert first["status"] == "queued"  # guarda: la remota espera otro modelo
    assert first["overtake"] == {
        "enabled": True,
        "max_in_row": 2,
        "max_extra_s": 30.0,
        "overtaken": 0,
    }

    shared.enqueue(req("1:2", LONG))  # otra local del cargado se le adelanta
    beat = c.post(
        auth.TURN_HEARTBEAT_PATH,
        json={"lease": first["lease"], "in_backend": False},
        headers=headers,
    ).json()

    assert beat["status"] == "queued"
    assert beat["overtake"]["overtaken"] == 1
