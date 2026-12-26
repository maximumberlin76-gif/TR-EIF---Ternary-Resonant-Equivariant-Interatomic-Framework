"""Refine Euler and velocity-Verlet independently on a fixed periodic event schedule.

Each interval advances the phase clock by 1/2, samples any scheduled request,
then advances the mechanical clock by 1/16 at fixed descriptor and retention.
Compare all twelve endpoints on the same pair of periodic images.
"""

from itertools import pairwise, product
from math import cos, fsum, isfinite, log2, remainder, sin, tau

import pytest

from tr_eif.configuration import AtomicConfiguration
from tr_eif.energy import (
    ConservativeForceEvaluator,
    CoordinateDifferentiation,
    LinearInvariantEnergyFunctional,
    ReferenceEnergyModel,
)
from tr_eif.equivariant import (
    NodeFeatures,
    NodeFeatureVector,
    RadialMessageOperator,
    TernaryConditioning,
)
from tr_eif.md import MolecularDynamicsState
from tr_eif.md.coupled_execution import CoupledMolecularDynamicsState, execute_coupled_md_step
from tr_eif.resonance import PhaseDynamicsParameters, ResonanceState
from tr_eif.ternary import (
    ResonanceProjection,
    TernaryExecutionGuard,
    TernaryExecutionState,
    TernaryExecutionVector,
    TernaryState,
    TernaryTargetThresholds,
)

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
ENTER = TernaryExecutionGuard.neutral_entry_only()
HOLD = TernaryExecutionGuard.hold()
EXIT = TernaryExecutionGuard.neutral_exit_only()
PHASE = (8, 16, 32, 64)
MECHANICS = (1, 2, 4, 8)
CELL = ((8, 2, 0), (0, 9, 1), (0, 0, 10))
CONFIG = AtomicConfiguration(("A", "B"), ((0, 0, 0), (7, 0, 0)), CELL, (True,) * 3)
INITIAL = MolecularDynamicsState(CONFIG, ((0.11, -0.07, 0.04), (-0.035, 0.1, -0.04)), (2, 3))
PARAMETERS = PhaseDynamicsParameters(coupling=(0.3, 0.15), phase_lag=(0.2, -0.1))
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1, 0.5, -0.5)),
)
FEATURES = NodeFeatureVector((NodeFeatures((2,)), NodeFeatures((-3,))))
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
IMAGES = {(0, 1, (-1, 0, 0)), (1, 0, (1, 0, 0))}
LIMITS = dict(phase=0.01, order=0.01, position=0.002, velocity=0.003, force=0.005, potential=0.05)


def _schedule(start):
    other = TernaryState(-start)
    a, b = TernaryExecutionState(start), TernaryExecutionState(other)
    to_a, to_b = TernaryExecutionState(ZERO, start), TernaryExecutionState(ZERO, other)
    # Each row fixes the projected request, guards and expected state of each atom.
    return {
        3: (other, (ENTER, ENTER), (to_b, to_b)),
        4: (other, (HOLD, HOLD), (to_b, to_b)),
        5: (start, (EXIT, HOLD), (b, to_b)),
        6: (start, (HOLD, EXIT), (b, b)),
        7: (start, (ENTER, ENTER), (to_a, to_a)),
        8: (start, (HOLD, HOLD), (to_a, to_a)),
        9: (ZERO, (HOLD, HOLD), (to_a, to_a)),
        10: (other, (HOLD, EXIT), (to_a, a)),
        11: (ZERO, (EXIT, HOLD), (a, a)),
    }


def _run(state, **options):
    return execute_coupled_md_step(
        state, model=MODEL, force_evaluator=FORCE, base_features=FEATURES, cutoff=3.2, **options
    )


def _trajectory(start, p, m):
    initial = TernaryExecutionVector.from_retained_states((start, start))
    state = CoupledMolecularDynamicsState(INITIAL, ResonanceState((0, 0), (-1, 1)), initial)
    schedule = _schedule(start)
    events = 0
    frames = []
    for n in range(1, 13):
        for _ in range(p):
            phase = _run(state, phase_parameters=PARAMETERS, phase_time_step=0.5 / p)
            assert phase.current.ternary_execution == state.ternary_execution
            state = phase.current
        graph = phase.resonance_update.graph
        assert {(e.source, e.receiver, e.image) for e in graph.edges} == IMAGES
        order = phase.descriptor.phase_order
        assert state.resonance_time == n / 2 and state.md_state.time == (n - 1) / 16
        if n in schedule:
            request, guards, expected = schedule[n]
            assert abs(abs(order - 0.5) - 0.12) > 0.01
            event = _run(
                state,
                ternary_event=True,
                projection=ResonanceProjection(start, -0.5 * start),
                thresholds=TernaryTargetThresholds(-0.12, 0.12),
                guards=guards,
            )
            assert event.requested_target is request
            assert event.requested_targets == tuple(
                request if s.pending_target is None else s.pending_target
                for s in state.ternary_execution.states
            )
            assert event.current.ternary_execution.states == expected
            assert event.ternary_update.held_count == guards.count(HOLD)
            state = event.current
            events += 1
        for _ in range(m):
            step = _run(state, mechanical_time_step=1 / (16 * m))
            assert step.current.ternary_execution == state.ternary_execution
            assert step.current.resonance_state == state.resonance_state
            motion = step.mechanical_update
            assert motion.graph_before == motion.graph_after == graph
            state = step.current
        md = state.md_state
        assert state.resonance_step_count == n * p
        assert md.step == n * m and md.time == n / 16
        assert state.ternary_event_count == events
        frames.append(
            dict(
                phase=state.resonance_state.phases,
                order=(order,),
                position=sum(md.configuration.positions, ()),
                velocity=sum(md.velocities, ()),
                force=sum(motion.forces_after.forces, ()),
                potential=(step.energy_after_mechanics.total_energy,),
            )
        )
    assert state.ternary_execution == initial
    return frames


def _rk4(y, rhs, duration, count):
    h = duration / count
    for _ in range(count):
        k1 = rhs(y)
        k2 = rhs(tuple(x + h * k / 2 for x, k in zip(y, k1, strict=True)))
        k3 = rhs(tuple(x + h * k / 2 for x, k in zip(y, k2, strict=True)))
        k4 = rhs(tuple(x + h * k for x, k in zip(y, k3, strict=True)))
        y = tuple(
            x + h * (a + 2 * b + 2 * c + d) / 6
            for x, a, b, c, d in zip(y, k1, k2, k3, k4, strict=True)
        )
    return y


def _phase_rhs(y):
    a, b = y
    return -1 + 0.3 * sin(b - a - 0.2), 1 + 0.15 * sin(a - b + 0.1)


def _pair(y, amplitude):
    d = tuple(y[k + 3] - y[k] - CELL[0][k] for k in range(3))
    denominator = 4 + fsum(x * x for x in d)
    f = tuple(-8 * amplitude * x / denominator**2 for x in d)
    return f + tuple(-x for x in f), amplitude * (1 + 4 / denominator)


def _reference(start, factor=1):
    """Integrate each smooth interval independently with analytic pair forces."""
    angles = (0, 0)
    y = sum(CONFIG.positions, ()) + sum(INITIAL.velocities, ())
    scale = {NEG: -2, ZERO: 0.5, POS: 3}
    states = (TernaryExecutionState(start),) * 2
    schedule = _schedule(start)
    frames = []
    for n in range(1, 13):
        angles = _rk4(angles, _phase_rhs, 0.5, 64 * factor)
        order = abs(cos((angles[0] - angles[1]) / 2))
        if n in schedule:
            scalar = start * (order - 0.5)
            request = POS if scalar > 0.12 else NEG if scalar < -0.12 else ZERO
            assert request is schedule[n][0]
            states = schedule[n][2]
        offset = (order - 1) / 2
        a, b = (scale[s.retained_state] for s in states)
        amplitude = a * (2 + offset) + b * (-3 + offset)

        def rhs(z, weight=amplitude):
            force, _ = _pair(z, weight)
            return z[6:] + tuple(f / (2 if i < 3 else 3) for i, f in enumerate(force))

        y = _rk4(y, rhs, 1 / 16, 16 * factor)
        force, potential = _pair(y, amplitude)
        frames.append(
            dict(
                phase=angles,
                order=(order,),
                position=y[:6],
                velocity=y[6:],
                force=force,
                potential=(potential,),
            )
        )
    return frames


def _error(left, right, field):
    errors = tuple(
        abs(remainder(x - y, tau) if field == "phase" else x - y)
        for a, b in zip(left, right, strict=True)
        for x, y in zip(a[field], b[field], strict=True)
    )
    assert all(map(isfinite, errors))
    return max(errors)


@pytest.fixture(scope="module", params=(NEG, POS))
def grid(request):
    start = request.param
    return start, {(p, m): _trajectory(start, p, m) for p, m in product(PHASE, MECHANICS)}


def _check_order(paths, field, expected):
    differences = [_error(a, b, field) for a, b in pairwise(paths)]
    for coarse, fine in pairwise(differences):
        assert 0 < fine < coarse, (field, differences)
        assert abs(log2(coarse / fine) - expected) <= 0.25, (field, differences)


@pytest.mark.parametrize("m", MECHANICS)
def test_phase_refinement(grid, m):
    _, runs = grid
    paths = [runs[p, m] for p in PHASE]
    for field in LIMITS:
        _check_order(paths, field, 1)


@pytest.mark.parametrize("p", PHASE)
def test_mechanical_refinement(grid, p):
    _, runs = grid
    paths = [runs[p, m] for m in MECHANICS]
    for field in ("phase", "order"):
        assert all(_error(paths[0], path, field) == 0 for path in paths[1:])
    for field in ("position", "velocity", "force", "potential"):
        _check_order(paths, field, 2)


def test_finest_grid_against_rk4(grid):
    start, runs = grid
    reference = _reference(start)
    refined = _reference(start, factor=2)
    for field, limit in LIMITS.items():
        assert _error(reference, refined, field) <= 1e-6 * limit, field
        assert _error(runs[PHASE[-1], MECHANICS[-1]], reference, field) <= limit, field
