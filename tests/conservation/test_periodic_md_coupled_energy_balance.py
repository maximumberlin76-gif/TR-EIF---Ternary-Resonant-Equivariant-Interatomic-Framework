"""Resolve phase, ternary and mechanical energy changes in periodic MD."""

from math import cos, fsum, sin, tau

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
    TernaryExecutionVector,
    TernaryState,
    TernaryTargetThresholds,
)

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
ENTER = TernaryExecutionGuard.neutral_entry_only()
HOLD = TernaryExecutionGuard.hold()
EXIT = TernaryExecutionGuard.neutral_exit_only()
DT = 1 / 256
CELL = ((8, 2, 0), (0, 9, 1), (0, 0, 10))
CONFIG = AtomicConfiguration(("A", "B"), ((0, 0, 0), (7, 0, 0)), CELL, (True,) * 3)
INITIAL = MolecularDynamicsState(CONFIG, ((0.11, -0.07, 0.04), (-0.035, 0.1, -0.04)), (2, 3))
RESONANCE = ResonanceState(phases=(0, 0), frequencies=(-1, 1))
PARAMETERS = PhaseDynamicsParameters(coupling=(0.3, 0.15), phase_lag=(0.2, -0.1))
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1, 0.5, -0.5)),
)
FEATURES = NodeFeatureVector((NodeFeatures((2,)), NodeFeatures((-3,))))
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))


def _reference(md, order, retained):
    # Two reciprocal images, unit frequency spread and equal retained states.
    a, b = md.configuration.positions
    d = tuple(b[k] - a[k] - CELL[0][k] for k in range(3))
    denominator = 4 + fsum(x * x for x in d)
    scale = {NEG: -2, ZERO: 0.5, POS: 3}[retained]
    amplitude = scale * (order - 2)
    force = tuple(-8 * amplitude * x / denominator**2 for x in d)
    return amplitude * (1 + 4 / denominator), (force, tuple(-x for x in force))


def _kinetic(md):
    return fsum(
        mass * fsum(x * x for x in velocity) / 2
        for mass, velocity in zip(md.masses, md.velocities, strict=True)
    )


def _run(state, **options):
    return execute_coupled_md_step(
        state, model=MODEL, force_evaluator=FORCE, base_features=FEATURES, cutoff=3.2, **options
    )


def _advance(state, dt, projection, guard, move):
    phase = dict(phase_parameters=PARAMETERS, phase_time_step=dt)
    event = {}
    if guard is not None:
        event = dict(
            ternary_event=True,
            projection=projection,
            thresholds=TernaryTargetThresholds(-0.12, 0.12),
            guards=(guard, guard),
        )
    motion = dict(mechanical_time_step=DT) if move else {}
    step = _run(state, **phase, **event, **motion)

    # Expose the intermediate energy at fixed geometry and pre-event retention.
    p = _run(state, **phase) if event or move else step
    assert p.resonance_update == step.resonance_update
    assert p.descriptor == step.descriptor
    assert p.energy_before_events == step.energy_before_events
    current = p.current
    jump = 0.0
    if event:
        t = _run(current, **event)
        assert t.energy_before_events == p.energy_after_events
        assert t.ternary_update == step.ternary_update
        current = t.current
        jump = t.event_potential_energy_change
    assert current.md_state == state.md_state
    if move:
        m = _run(current, **motion)
        assert m.energy_before_events == step.energy_after_events
        assert m.mechanical_update == step.mechanical_update
        assert m.energy_after_mechanics == step.energy_after_mechanics
        current = m.current
    assert current == step.current
    return step, p.event_potential_energy_change, jump


@pytest.mark.parametrize("start", (NEG, POS))
@pytest.mark.parametrize("substeps", (1, 2, 4))
@pytest.mark.parametrize("stride", (1, 2, 3))
def test_periodic_md_coupled_energy_balance(start, substeps, stride):
    other = TernaryState(-start)
    projection = ResonanceProjection(start, -0.5 * start)
    # Half-unit phase intervals mapped to guard, projected request, retention and pending.
    events = {
        3: (ENTER, other, ZERO, other),
        4: (HOLD, other, ZERO, other),
        5: (EXIT, start, other, None),
        6: (ENTER, start, ZERO, start),
        9: (HOLD, ZERO, ZERO, start),
        10: (EXIT, other, start, None),
        11: (ENTER, ZERO, ZERO, None),
        12: (EXIT, start, start, None),
    }
    schedule = {k * substeps: row for k, row in events.items()}
    period = stride * substeps
    initial = TernaryExecutionVector.from_retained_states((start, start))
    state = CoupledMolecularDynamicsState(INITIAL, RESONANCE, initial)
    baseline = _kinetic(INITIAL) + _reference(INITIAL, 1, start)[0]
    phase_changes, ternary_changes, drifts = [], [], []
    dt = 0.5 / substeps
    a = b = 0.0
    order, retained, pending = 1.0, start, None
    event_count = 0

    for tick in range(1, 12 * substeps + 1):
        move = tick % period == 0
        guard, request, new, target = schedule.get(tick, (None, None, retained, pending))
        step, phase_delta, ternary_delta = _advance(state, dt, projection, guard, move)
        current = step.current

        # Independent two-oscillator Euler update with unwrapped angles.
        a, b = a + dt * (-1 + 0.3 * sin(b - a - 0.2)), b + dt * (1 + 0.15 * sin(a - b + 0.1))
        new_order = abs(cos((a - b) / 2))
        assert current.resonance_state.phases == pytest.approx((a % tau, b % tau), abs=2e-12)
        assert current.resonance_state.frequencies == (-1, 1)
        assert step.descriptor.phase_order == pytest.approx(new_order, abs=2e-12)
        assert step.descriptor.frequency_spread == 1
        assert step.requested_target is request
        if guard is not None:
            event_count += 1
            effective = request if pending is None else pending
            assert step.requested_targets == (effective,) * 2
            assert step.ternary_update.committed_count == (0 if guard == HOLD else 2)
        else:
            assert step.ternary_update is None and step.requested_targets is None
        assert current.ternary_execution.retained_states == (new, new)
        assert tuple(s.pending_target for s in current.ternary_execution.states) == (target, target)
        assert current.ternary_event_count == event_count
        assert current.resonance_step_count == tick and current.resonance_time == tick * dt

        before, after = state.md_state, current.md_state
        assert after.step == tick // period and after.time == after.step * DT
        assert (step.mechanical_update is not None) == move
        u0, _ = _reference(before, order, retained)
        up, _ = _reference(before, new_order, retained)
        ut, ft = _reference(before, new_order, new)
        um, fm = _reference(after, new_order, new)
        if move:
            motion = step.mechanical_update
            assert after.configuration.positions != before.configuration.positions
            assert step.resonance_update.graph == motion.graph_before == motion.graph_after
            for j in range(2):
                assert motion.forces_before.forces[j] == pytest.approx(ft[j], abs=2e-9)
                assert motion.forces_after.forces[j] == pytest.approx(fm[j], abs=2e-9)
        else:
            assert after == before
        assert step.energy_before_events.total_energy == pytest.approx(u0, abs=2e-12)
        assert step.energy_after_events.total_energy == pytest.approx(ut, abs=2e-12)
        assert step.energy_after_mechanics.total_energy == pytest.approx(um, abs=2e-12)
        assert phase_delta == pytest.approx(up - u0, abs=2e-12)
        assert ternary_delta == pytest.approx(ut - up, abs=2e-12)
        assert step.event_potential_energy_change == pytest.approx(
            phase_delta + ternary_delta, abs=2e-12
        )
        assert step.mechanical_potential_energy_change == pytest.approx(um - ut, abs=2e-12)
        if guard == HOLD:
            assert ternary_delta == 0 and abs(phase_delta) > 1e-6

        phase_changes.append(phase_delta)
        ternary_changes.append(ternary_delta)
        drifts.append(_kinetic(after) - _kinetic(before) + step.mechanical_potential_energy_change)
        residual = _kinetic(after) + um - baseline - fsum(phase_changes) - fsum(ternary_changes)
        assert residual == pytest.approx(fsum(drifts), abs=2e-11)
        assert abs(drifts[-1]) <= 2e-7
        assert abs(residual) <= 5e-7
        state, order, retained, pending = current, new_order, new, target

    assert state.ternary_execution == initial
