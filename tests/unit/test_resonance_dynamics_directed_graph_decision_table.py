
"""Unit qualification of directed Kuramoto-Sakaguchi resonance dynamics.

Reconstruct receiving-node coupling and phase lag independently of the
implementation, over graphs with 1 to 64 oscillators. Check Euler arithmetic,
periodic phase wrapping, global phase-shift symmetry, isolated oscillators,
separate directed edges, parameter domains, and deterministic replay.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from math import inf, isfinite, pi, sin

import pytest

from tr_eif.graph import InteractionEdge, InteractionGraph
from tr_eif.resonance import (
    PhaseDynamicsParameters,
    ResonanceState,
    euler_step,
    phase_derivatives,
    resonance_descriptor,
)


TWO_PI = 2.0 * pi
COUNTS = (1, 3, 7, 16, 32, 64)


def _system(count: int):
    """Use a deterministic directed graph and unequal receiver parameters."""
    state = ResonanceState(
        phases=tuple(0.13 + 0.071 * (i % 17) for i in range(count)),
        frequencies=tuple(-0.2 + 0.031 * (i % 13) for i in range(count)),
    )
    parameters = PhaseDynamicsParameters(
        coupling=tuple(0.12 + 0.017 * (i % 9) for i in range(count)),
        phase_lag=tuple(0.04 + 0.019 * (i % 7) for i in range(count)),
    )
    edges = tuple(
        InteractionEdge(source=i, receiver=(i + step) % count)
        for i in range(count)
        for step in (1, 2)
    ) if count > 2 else ()
    return state, parameters, InteractionGraph(count, edges)


def _reference_derivatives(state, parameters, graph):
    """Reference expression evaluated per receiver and its incoming edges."""
    return tuple(
        state.frequencies[receiver] + sum(
            parameters.coupling[receiver] * sin(
                state.phases[edge.source]
                - state.phases[receiver]
                - parameters.phase_lag[receiver]
            )
            for edge in graph.incoming_edges(receiver)
        )
        for receiver in range(state.oscillator_count)
    )


@pytest.mark.parametrize("count", COUNTS)
def test_directed_derivatives_match_independent_receiver_formula(count):
    state, parameters, graph = _system(count)
    expected = _reference_derivatives(state, parameters, graph)
    observed = phase_derivatives(state, parameters, graph)
    assert len(observed) == state.oscillator_count == count
    assert observed == pytest.approx(expected, rel=2e-13, abs=2e-13)
    assert all(isfinite(value) for value in observed)
    assert graph.node_count == count


@pytest.mark.parametrize("count", (3, 7, 16, 64))
@pytest.mark.parametrize("time_step", (0.001, 0.07))
def test_euler_matches_independent_unwrapped_derivative(count, time_step):
    state, parameters, graph = _system(count)
    derivative = _reference_derivatives(state, parameters, graph)
    expected = tuple(
        (phase + time_step * value) % TWO_PI
        for phase, value in zip(state.phases, derivative, strict=True)
    )
    observed = euler_step(state, parameters, graph, time_step)
    assert observed.phases == pytest.approx(expected, rel=2e-13, abs=2e-13)
    assert observed.frequencies == state.frequencies
    assert state == _system(count)[0]
    assert all(0.0 <= angle < TWO_PI for angle in observed.phases)


@pytest.mark.parametrize("count", (3, 7, 64))
@pytest.mark.parametrize("shift", (0.3, 1.1, TWO_PI))
def test_global_phase_shift_preserves_dynamics(count, shift):
    """Common phase translation leaves relative-phase derivatives unchanged."""
    state, parameters, graph = _system(count)
    translated = ResonanceState(
        phases=tuple(phase + shift for phase in state.phases),
        frequencies=state.frequencies,
    )
    assert phase_derivatives(translated, parameters, graph) == pytest.approx(
        phase_derivatives(state, parameters, graph), abs=3e-13,
    )
    original_next = euler_step(state, parameters, graph, 0.015)
    translated_next = euler_step(translated, parameters, graph, 0.015)
    for first, second in zip(original_next.phases, translated_next.phases, strict=True):
        circular_error = (second - first - shift + pi) % TWO_PI - pi
        assert circular_error == pytest.approx(0.0, abs=3e-12)
    assert resonance_descriptor(translated).phase_order == pytest.approx(
        resonance_descriptor(state).phase_order, abs=3e-13,
    )


def test_directed_edge_updates_only_its_receiver():
    state = ResonanceState(phases=(0.1, 0.8, 1.9), frequencies=(0.2, -0.1, 0.04))
    parameters = PhaseDynamicsParameters(
        coupling=(0.18, 0.35, 0.62), phase_lag=(0.12, 0.20, 0.34),
    )
    forward = InteractionGraph(3, (InteractionEdge(0, 2),))
    reverse = InteractionGraph(3, (InteractionEdge(2, 0),))
    a = phase_derivatives(state, parameters, forward)
    b = phase_derivatives(state, parameters, reverse)
    assert a[0] == state.frequencies[0]
    assert a[1] == state.frequencies[1]
    assert a[2] == pytest.approx(
        state.frequencies[2] + parameters.coupling[2] * sin(
            state.phases[0] - state.phases[2] - parameters.phase_lag[2]
        )
    )
    assert b[0] == pytest.approx(
        state.frequencies[0] + parameters.coupling[0] * sin(
            state.phases[2] - state.phases[0] - parameters.phase_lag[0]
        )
    )
    assert b[1:] == state.frequencies[1:]
    assert a != b


def test_multiple_incoming_edges_add_without_degree_normalization():
    state = ResonanceState(
        phases=(0.0, 0.0, 0.0, 0.0, 1.0), frequencies=(0.0,) * 5,
    )
    parameters = PhaseDynamicsParameters(
        coupling=(0.0, 0.0, 0.0, 0.0, 0.25),
        phase_lag=(0.0, 0.0, 0.0, 0.0, 0.2),
    )
    graph = InteractionGraph(5, tuple(InteractionEdge(i, 4) for i in range(4)))
    derivative = phase_derivatives(state, parameters, graph)
    assert derivative[:4] == state.frequencies[:4]
    assert derivative[4] == pytest.approx(4 * 0.25 * sin(-1.0 - 0.2))
    assert graph.edge_count == 4


def test_distinct_image_edges_are_counted_as_separate_directed_edges():
    state = ResonanceState(phases=(0.1, 1.2), frequencies=(0.0, 0.2))
    parameters = PhaseDynamicsParameters(
        coupling=(0.0, 0.35), phase_lag=(0.0, 0.15),
    )
    graph = InteractionGraph(2, (
        InteractionEdge(0, 1, image=(0, 0, 0)),
        InteractionEdge(0, 1, image=(1, 0, 0)),
    ))
    assert graph.edge_count == 2
    assert phase_derivatives(state, parameters, graph) == pytest.approx((
        0.0,
        0.2 + 2 * 0.35 * sin(0.1 - 1.2 - 0.15),
    ), abs=1e-14)


@pytest.mark.parametrize("count", COUNTS)
def test_zero_coupling_or_empty_graph_reduces_to_free_oscillators(count):
    state, parameters, graph = _system(count)
    zeros = PhaseDynamicsParameters(
        coupling=(0.0,) * count, phase_lag=parameters.phase_lag,
    )
    empty = InteractionGraph(count, ())
    assert phase_derivatives(state, zeros, graph) == state.frequencies
    assert phase_derivatives(state, parameters, empty) == state.frequencies
    for one in (zeros, parameters):
        used_graph = graph if one is zeros else empty
        step = euler_step(state, one, used_graph, 0.25)
        assert step.phases == pytest.approx(tuple(
            (angle + 0.25 * frequency) % TWO_PI
            for angle, frequency in zip(state.phases, state.frequencies, strict=True)
        ), abs=1e-14)
        assert step.frequencies == state.frequencies


@pytest.mark.parametrize("count", (3, 7, 64))
def test_repeated_integration_is_deterministic_without_frequency_mutation(count):
    state, parameters, graph = _system(count)

    def run():
        current = state
        for _ in range(20):
            current = euler_step(current, parameters, graph, 0.01)
            assert current.frequencies == state.frequencies
            assert all(0.0 <= phase < TWO_PI for phase in current.phases)
        return current

    assert run() == run()
    assert state.frequencies == _system(count)[0].frequencies


@pytest.mark.parametrize("bad,error", (
    (0.0, ValueError), (-0.001, ValueError),
    (float("nan"), ValueError), (inf, ValueError), (-inf, ValueError),
    (True, TypeError), (False, TypeError), ("0.01", TypeError),
    (None, TypeError),
))
def test_euler_rejects_invalid_time_steps(bad, error):
    state, parameters, graph = _system(3)
    with pytest.raises(error):
        euler_step(state, parameters, graph, bad)


@pytest.mark.parametrize("coupling,lag,error", (
    ((-0.1, 0.2), (0.0, 0.1), ValueError),
    ((0.1,), (0.0, 0.1), ValueError),
    ((), (), ValueError),
    ((float("nan"),), (0.0,), ValueError),
    ((0.1,), (inf,), ValueError),
))
def test_parameters_reject_invalid_domains(coupling, lag, error):
    with pytest.raises(error):
        PhaseDynamicsParameters(coupling=coupling, phase_lag=lag)


def test_graph_and_parameter_cardinality_require_exact_match():
    state, parameters, graph = _system(3)
    with pytest.raises(ValueError, match="oscillator_count"):
        phase_derivatives(state, PhaseDynamicsParameters((0.2,) * 4, (0.0,) * 4), graph)
    with pytest.raises(ValueError, match="node count"):
        phase_derivatives(state, parameters, InteractionGraph(4, ()))
    with pytest.raises(ValueError, match="node count"):
        euler_step(state, parameters, InteractionGraph(4, ()), 0.01)


@pytest.mark.parametrize("field", ("state", "parameters", "graph"))
def test_dynamics_and_integrator_reject_untyped_objects(field):
    state, parameters, graph = _system(3)
    args = dict(state=state, parameters=parameters, graph=graph)
    args[field] = None
    with pytest.raises(TypeError):
        phase_derivatives(**args)
    with pytest.raises(TypeError):
        euler_step(**args, time_step=0.01)


def test_oscillator_parameters_are_immutable():
    _, parameters, _ = _system(3)
    with pytest.raises(FrozenInstanceError):
        parameters.phase_lag = (0.0, 0.0, 0.0)
