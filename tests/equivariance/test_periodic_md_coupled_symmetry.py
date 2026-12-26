"""Periodic coupled trajectories under E(3), atom permutations and lattice shifts."""

from itertools import permutations
from math import fsum

import pytest

from tr_eif.configuration import AtomicConfiguration
from tr_eif.energy import (
    CellStrainDifferentiation,
    ConservativeForceEvaluator,
    ConservativeStressEvaluator,
    CoordinateDifferentiation,
    LinearInvariantEnergyFunctional,
    ReferenceEnergyModel,
)
from tr_eif.equivariant import (
    E3Transformation,
    NodeFeatures,
    NodeFeatureVector,
    RadialMessageOperator,
    TernaryConditioning,
)
from tr_eif.md import MolecularDynamicsState, kinetic_energy
from tr_eif.md.coupled_execution import (
    CoupledMolecularDynamicsState,
    append_md_resonance_features,
    execute_coupled_md_step,
)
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
REQUESTS = (POS, ZERO, NEG, NEG, None, None, None, None, NEG, NEG, ZERO, POS)
CELL = ((8, 2, 0), (0, 9, 1), (0, 0, 10))
POINTS = ((0, 0, 0), (7, 0, 0), (1, 8, 13), (2, 2, 1))
VELOCITIES = ((0.11, -0.07, 0.04), (-0.035, 0.1, -0.04), (0.08, 0.02, -0.05), (-0.04, -0.03, 0.06))
NODES = tuple(NodeFeatures((v,), ((v, 1 - v, 2 + v),)) for v in (2, -3, 1, 2))
ORIGIN = (0, 0, 0)
IDENTITY = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
SHIFTS = ((1, -2, 1), (-2, 1, 0), (2, 0, -1), (-1, 1, 2))
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1, 0.5, -0.5)),
)
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
STRESS = ConservativeStressEvaluator(CellStrainDifferentiation(step=1e-5))


def _dot(a, b):
    return fsum(x * y for x, y in zip(a, b, strict=True))


def _permute(values, order):
    return tuple(values[i] for i in order)


def _trajectory(order, move, shifts):
    cell = tuple(move.transform_vector(v) for v in CELL)

    def position(i):
        p = move.transform_position(POINTS[i])
        return tuple(p[k] + _dot(shifts[i], c) for k, c in enumerate(zip(*cell, strict=True)))

    config = AtomicConfiguration(
        _permute(("A", "A", "B", "C"), order), tuple(position(i) for i in order), cell, (True,) * 3
    )
    velocities = tuple(move.transform_vector(VELOCITIES[i]) for i in order)
    md = MolecularDynamicsState(config, velocities, _permute((2, 2, 3, 5), order))
    resonance = ResonanceState(
        _permute((0.1, 0.2, 0.3, 0.4), order), _permute((-1, 1, -1.1, 1.1), order)
    )
    parameters = PhaseDynamicsParameters(
        _permute((0.3, 0.15, 0.25, 0.1), order), _permute((0.2, -0.1, 0.1, -0.2), order)
    )
    features = NodeFeatureVector(tuple(move.transform_node_features(NODES[i]) for i in order))
    initial = TernaryExecutionVector.from_retained_states((NEG,) * 4)
    state = CoupledMolecularDynamicsState(md, resonance, initial)
    frames = []
    events = 0
    for n, request in enumerate(REQUESTS, 1):
        # Release times follow the original atom IDs in both directions.
        target, releases = (POS, (2, 3, 3, 4)) if n < 9 else (NEG, (12, 11, 12, 11))
        options = {}
        if request is not None:
            events += 1
            guards = tuple(EXIT if n == releases[i] else HOLD for i in order)
            options = dict(
                ternary_event=True,
                projection=ResonanceProjection(1, -0.5),
                thresholds=TernaryTargetThresholds(-0.125, 0.125),
                guards=(ENTER,) * 4 if n in (1, 9) else guards,
            )
        step = execute_coupled_md_step(
            state,
            model=MODEL,
            force_evaluator=FORCE,
            base_features=features,
            cutoff=3.2,
            phase_parameters=parameters,
            phase_time_step=0.5,
            mechanical_time_step=1 / 256,
            **options,
        )
        current = step.current
        assert step.requested_target is request
        if request is not None:
            assert step.requested_targets == tuple(
                request if s.pending_target is None else s.pending_target
                for s in state.ternary_execution.states
            )
        assert current.ternary_execution.states == tuple(
            TernaryExecutionState(ZERO, target)
            if n < releases[i]
            else TernaryExecutionState(target)
            for i in order
        )
        assert current.ternary_event_count == events
        assert current.resonance_step_count == current.md_state.step == n
        assert current.resonance_time == n / 2 and current.md_state.time == n / 256
        graph = step.resonance_update.graph
        assert graph == step.mechanical_update.graph_before == step.mechanical_update.graph_after
        assert graph.edge_count == 8
        enriched = append_md_resonance_features(features, step.descriptor)
        phase = MODEL.evaluate(
            state.md_state.configuration, graph, enriched, state.ternary_execution
        )
        if request is None:
            assert phase.energy == step.energy_after_events
        stress = STRESS.evaluate(
            MODEL, current.md_state.configuration, graph, enriched, current.ternary_execution
        )
        energies = (
            step.energy_before_events,
            phase.energy,
            step.energy_after_events,
            step.energy_after_mechanics,
        )
        frames.append((step, energies, stress.tensor))
        state = current
    assert state.ternary_execution == initial
    return frames


@pytest.fixture(scope="module")
def reference():
    return _trajectory(range(4), E3Transformation(IDENTITY), (ORIGIN,) * 4)


@pytest.mark.parametrize("order", tuple(permutations(range(4))))
@pytest.mark.parametrize(
    "rows,offset,shifts",
    (
        pytest.param(IDENTITY, ORIGIN, (ORIGIN,) * 4, id="permutation"),
        pytest.param(IDENTITY, ORIGIN, SHIFTS, id="lattice"),
        pytest.param(((1, 8, 4), (8, 1, -4), (-4, 4, -7)), (4, -7, 3), SHIFTS, id="rotation"),
        pytest.param(((7, -4, -4), (-4, 1, -8), (-4, -8, 1)), (4, -7, 3), SHIFTS, id="reflection"),
    ),
)
def test_periodic_md_coupled_symmetry(order, rows, offset, shifts, reference):
    """order[new] identifies the original atom throughout the trajectory."""
    q = rows if rows == IDENTITY else tuple(tuple(x / 9 for x in row) for row in rows)
    frames = _trajectory(order, E3Transformation(q, offset), shifts)
    for frame, baseline in zip(frames, reference, strict=True):
        step, energies, stress = frame
        ref, expected, tensor = baseline
        a, b = step.current, ref.current
        assert a.resonance_state.frequencies == _permute(b.resonance_state.frequencies, order)
        assert a.resonance_state.phases == pytest.approx(
            _permute(b.resonance_state.phases, order), abs=2e-12
        )
        assert step.descriptor.as_coordinate() == pytest.approx(
            ref.descriptor.as_coordinate(), abs=2e-12
        )
        if ref.ternary_update is not None:
            assert step.requested_targets == _permute(ref.requested_targets, order)
            assert step.ternary_update.execution.node_steps == _permute(
                ref.ternary_update.execution.node_steps, order
            )
        else:
            assert step.ternary_update is None and step.requested_targets is None

        images = {(e.source, e.receiver): e.image for e in ref.resonance_update.graph.edges}
        for edge in step.resonance_update.graph.edges:
            i, j = order[edge.source], order[edge.receiver]
            assert edge.image == tuple(
                images[i, j][k] + shifts[i][k] - shifts[j][k] for k in range(3)
            )
        for actual, base in zip(energies, expected, strict=True):
            assert actual.total_energy == pytest.approx(base.total_energy, abs=5e-10)
            assert actual.atomic_energies == pytest.approx(
                _permute(base.atomic_energies, order), abs=5e-10
            )

        md, original = a.md_state, b.md_state
        assert md.masses == _permute(original.masses, order)
        assert md.configuration.species == _permute(original.configuration.species, order)
        assert kinetic_energy(md).total_kinetic_energy == pytest.approx(
            kinetic_energy(original).total_kinetic_energy, abs=5e-10
        )
        motion, ref_motion = step.mechanical_update, ref.mechanical_update
        for new, old in enumerate(order):
            p = original.configuration.positions[old]
            shifted = tuple(
                p[k] + _dot(shifts[old], c) for k, c in enumerate(zip(*CELL, strict=True))
            )
            point = tuple(_dot(q[k], shifted) + offset[k] for k in range(3))
            assert md.configuration.positions[new] == pytest.approx(point, abs=2e-9)
            for actual, base in (
                (md.velocities, original.velocities),
                (motion.forces_before.forces, ref_motion.forces_before.forces),
                (motion.forces_after.forces, ref_motion.forces_after.forces),
            ):
                vector = tuple(_dot(row, base[old]) for row in q)
                assert actual[new] == pytest.approx(vector, abs=5e-9)
        for i, row in enumerate(q):
            left = tuple(_dot(row, col) for col in zip(*tensor, strict=True))
            assert stress[i] == pytest.approx(tuple(_dot(left, r) for r in q), abs=3e-11)
