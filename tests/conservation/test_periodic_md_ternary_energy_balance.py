"""Periodic MD energy balance across guarded ternary round trips."""

from itertools import product
from math import fsum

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
from tr_eif.md import MolecularDynamicsState, kinetic_energy
from tr_eif.md.coupled_execution import CoupledMolecularDynamicsState, execute_coupled_md_step
from tr_eif.resonance import ResonanceState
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
RESONANCE = ResonanceState(phases=(0, 0), frequencies=(-0.5, 0.5))
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1, 0.5, -0.5)),
)
FEATURES = NodeFeatureVector((NodeFeatures((2,)), NodeFeatures((-3,))))
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))


def _reference(md, retained):
    # Phase order 1 and frequency spread 1/2 add 1/4 to each base scalar.
    scale = {NEG: -2, ZERO: 0.5, POS: 3}
    amplitude = 2.25 * scale[retained[0]] - 2.75 * scale[retained[1]]
    a, b = md.configuration.positions
    d = tuple(b[k] - a[k] - CELL[0][k] for k in range(3))
    denominator = 4 + fsum(x * x for x in d)
    potential = amplitude * (1 + 4 / denominator)
    force = tuple(-8 * amplitude * x / denominator**2 for x in d)
    return potential, (force, tuple(-x for x in force))


def _schedule(start, holds):
    opposite = TernaryState(-start)
    for source, target in ((start, opposite), (opposite, start)):
        yield target, (ENTER, ENTER), (ZERO, ZERO), (target, target)
        # Reverse the external request while each pending destination stays binding.
        for k in range(1, max(holds) + 2):
            guards = tuple(EXIT if k == n + 1 else HOLD for n in holds)
            retained = tuple(ZERO if k <= n else target for n in holds)
            pending = tuple(target if k <= n else None for n in holds)
            yield source, guards, retained, pending


def _advance(state, request, guards):
    def run(current, **options):
        return execute_coupled_md_step(
            current,
            model=MODEL,
            force_evaluator=FORCE,
            base_features=FEATURES,
            cutoff=3.2,
            **options,
        )

    options = dict(
        ternary_event=True,
        projection=ResonanceProjection(request, 0),
        thresholds=TernaryTargetThresholds(-0.5, 0.5),
        guards=guards,
    )
    step = run(state, **options, mechanical_time_step=DT)
    event = run(state, **options)
    motion = run(event.current, mechanical_time_step=DT)
    assert event.current.md_state == state.md_state
    assert event.ternary_update == step.ternary_update
    assert event.energy_before_events == step.energy_before_events
    assert event.energy_after_events == motion.energy_before_events == step.energy_after_events
    assert motion.energy_after_mechanics == step.energy_after_mechanics
    assert motion.mechanical_update == step.mechanical_update
    assert motion.current == step.current
    return step


@pytest.mark.parametrize("start", (NEG, POS))
@pytest.mark.parametrize("holds", tuple(product((1, 2, 4), repeat=2)))
def test_periodic_md_ternary_energy_balance(start, holds):
    initial = TernaryExecutionVector.from_retained_states((start, start))
    state = CoupledMolecularDynamicsState(INITIAL, RESONANCE, initial)
    baseline = kinetic_energy(INITIAL).total_kinetic_energy + _reference(INITIAL, (start, start))[0]
    jumps, drifts = [], []

    for i, (request, guards, retained, pending) in enumerate(_schedule(start, holds), 1):
        step = _advance(state, request, guards)
        execution = step.current.ternary_execution
        old = state.ternary_execution
        assert step.requested_target is request
        assert step.requested_targets == tuple(
            request if s.pending_target is None else s.pending_target for s in old.states
        )
        assert execution.retained_states == retained
        assert tuple(s.pending_target for s in execution.states) == pending
        for j, node in enumerate(step.ternary_update.execution.node_steps):
            if guards[j] == HOLD:
                assert node.route is None and node.current == node.previous
            else:
                assert node.route.transition.source is old.retained_states[j]
                assert node.route.transition.target is retained[j]
                assert node.route.pending_target is pending[j]
        assert step.current.ternary_event_count == i
        assert step.current.resonance_state == RESONANCE
        assert step.current.resonance_step_count == step.current.resonance_time == 0

        before, after = state.md_state, step.current.md_state
        assert after.step == i and after.time == i * DT
        assert after.configuration.positions != before.configuration.positions
        u0, _ = _reference(before, old.retained_states)
        u1, f1 = _reference(before, retained)
        u2, f2 = _reference(after, retained)
        assert step.energy_before_events.total_energy == pytest.approx(u0, abs=2e-12)
        assert step.energy_after_events.total_energy == pytest.approx(u1, abs=2e-12)
        assert step.energy_after_mechanics.total_energy == pytest.approx(u2, abs=2e-12)
        assert step.event_potential_energy_change == pytest.approx(u1 - u0, abs=2e-12)
        assert step.mechanical_potential_energy_change == pytest.approx(u2 - u1, abs=2e-12)
        if guards == (HOLD, HOLD):
            assert step.event_potential_energy_change == 0
        motion = step.mechanical_update
        assert motion.graph_before == motion.graph_after
        assert {(e.source, e.receiver, e.image) for e in motion.graph_before.edges} == {
            (0, 1, (-1, 0, 0)),
            (1, 0, (1, 0, 0)),
        }
        for atom in range(2):
            assert motion.forces_before.forces[atom] == pytest.approx(f1[atom], abs=2e-9)
            assert motion.forces_after.forces[atom] == pytest.approx(f2[atom], abs=2e-9)

        k0 = kinetic_energy(before).total_kinetic_energy
        k1 = kinetic_energy(after).total_kinetic_energy
        jumps.append(u1 - u0)
        drifts.append(k1 - k0 + step.mechanical_potential_energy_change)
        residual = k1 + step.energy_after_mechanics.total_energy - baseline - fsum(jumps)
        assert residual == pytest.approx(fsum(drifts), abs=2e-11)
        assert abs(drifts[-1]) <= 2e-7
        assert abs(residual) <= 5e-7
        state = step.current

    assert state.ternary_execution == initial
