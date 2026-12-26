"""Periodic velocity-Verlet symmetry and conservation with fixed ternary states."""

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
from tr_eif.md import (
    MolecularDynamicsState,
    evaluate_trajectory_energy,
    run_velocity_verlet_trajectory,
)
from tr_eif.ternary import TernaryExecutionState, TernaryExecutionVector, TernaryState

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
RETAINED = (ZERO, ZERO, NEG, POS)
SPECIES = ("A", "A", "B", "C")
MASSES = (2, 2, 3, 5)
CELL = ((8, 2, 0), (0, 9, 1), (0, 0, 10))
POINTS = ((0, 0, 0), (7, 0, 0), (1, 8, 13), (2, 2, 1))
VELOCITIES = ((0.11, -0.07, 0.04), (-0.035, 0.1, -0.04), (0.08, 0.02, -0.05), (-0.04, -0.03, 0.06))
NODES = tuple(NodeFeatures((v,), ((v, 1 - v, 2 + v),)) for v in (2, -3, 1, 2))
DT, STEPS, CUTOFF = 1 / 256, 12, 3.2
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1,)),
)
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
STRESS = ConservativeStressEvaluator(CellStrainDifferentiation(step=1e-5))


def _dot(a, b):
    return fsum(x * y for x, y in zip(a, b, strict=True))


def _momentum(state):
    return tuple(_dot(state.masses, column) for column in zip(*state.velocities, strict=True))


def _run(initial, features, execution):
    snapshot = tuple((s.retained_state, s.pending_target) for s in execution.states)
    path = run_velocity_verlet_trajectory(
        initial, MODEL, FORCE, features, execution, CUTOFF, DT, STEPS
    )
    series = evaluate_trajectory_energy(path, MODEL, features, execution, CUTOFF)
    assert path.initial == initial and path.step_count == STEPS
    assert path.final.velocities != initial.velocities
    # Four reciprocal pairs with squared distances 5, 6, 9 and 9.
    potential = 3.5 - 2 / 9 - 4 / 10 + 14 / 13
    assert series.initial.potential.total_energy == pytest.approx(potential, abs=2e-12)

    graph = path.steps[0].graph_before
    force = path.steps[0].forces_before
    assert graph.edge_count == 8
    frames = []
    for n, (state, energy) in enumerate(zip(path.states, series.energies, strict=True)):
        if n:
            step = path.steps[n - 1]
            assert step.graph_before == step.graph_after == graph
            assert step.forces_before == force
            force = step.forces_after
        assert state.step == n and state.time == n * DT
        assert state.masses == initial.masses
        assert state.configuration.species == initial.configuration.species
        assert state.configuration.cell == initial.configuration.cell
        kinetic = _dot(state.masses, tuple(_dot(v, v) for v in state.velocities)) / 2
        total = kinetic + fsum(energy.potential.atomic_energies)
        assert energy.total_energy == pytest.approx(total, abs=2e-12)
        assert abs(total - series.initial.total_energy) <= 5e-7
        assert _momentum(state) == pytest.approx(_momentum(initial), abs=2e-10)
        tensor = STRESS.evaluate(MODEL, state.configuration, graph, features, execution).tensor
        assert tuple((s.retained_state, s.pending_target) for s in execution.states) == snapshot
        frames.append((state, energy, force.forces, tensor))
    return graph, tuple(frames)


@pytest.fixture(scope="module")
def reference():
    config = AtomicConfiguration(SPECIES, POINTS, CELL, (True,) * 3)
    initial = MolecularDynamicsState(config, VELOCITIES, MASSES)
    execution = TernaryExecutionVector.from_retained_states(RETAINED)
    return _run(initial, NodeFeatureVector(NODES), execution)


@pytest.mark.parametrize("order", tuple(permutations(range(4))))
@pytest.mark.parametrize("pending", ((NEG, POS), (POS, NEG)))
@pytest.mark.parametrize(
    "rows",
    (
        pytest.param(((1, 8, 4), (8, 1, -4), (-4, 4, -7)), id="rotation"),
        pytest.param(((7, -4, -4), (-4, 1, -8), (-4, -8, 1)), id="reflection"),
    ),
)
def test_periodic_md_symmetry(order, pending, rows, reference):
    ref_graph, ref_frames = reference
    q = tuple(tuple(x / 9 for x in row) for row in rows)
    move = E3Transformation(q, (4, -7, 3))
    cell = tuple(move.transform_vector(v) for v in CELL)
    shifts = ((1, -2, 1), (-2, 1, 0), (2, 0, -1), (-1, 1, 2))

    def position(i, point):
        p = move.transform_position(point)
        return tuple(p[k] + _dot(shifts[i], c) for k, c in enumerate(zip(*cell, strict=True)))

    config = AtomicConfiguration(
        tuple(SPECIES[i] for i in order),
        tuple(position(i, POINTS[i]) for i in order),
        cell,
        (True,) * 3,
    )
    initial = MolecularDynamicsState(
        config,
        tuple(move.transform_vector(VELOCITIES[i]) for i in order),
        tuple(MASSES[i] for i in order),
    )
    features = NodeFeatureVector(tuple(move.transform_node_features(NODES[i]) for i in order))
    targets = (*pending, None, None)
    execution = TernaryExecutionVector(
        tuple(TernaryExecutionState(RETAINED[i], targets[i]) for i in order)
    )
    graph, frames = _run(initial, features, execution)
    assert tuple(s.pending_target for s in execution.states) == tuple(targets[i] for i in order)
    images = {(e.source, e.receiver): e.image for e in ref_graph.edges}
    for edge in graph.edges:
        i, j = order[edge.source], order[edge.receiver]
        assert edge.image == tuple(images[i, j][k] + shifts[i][k] - shifts[j][k] for k in range(3))

    for frame, baseline in zip(frames, ref_frames, strict=True):
        state, energy, forces, stress = frame
        ref, ref_energy, ref_forces, ref_stress = baseline
        assert energy.total_energy == pytest.approx(ref_energy.total_energy, abs=5e-10)
        assert energy.kinetic.total_kinetic_energy == pytest.approx(
            ref_energy.kinetic.total_kinetic_energy, abs=5e-10
        )
        momentum = tuple(_dot(row, _momentum(ref)) for row in q)
        assert _momentum(state) == pytest.approx(momentum, abs=5e-10)
        for new, old in enumerate(order):
            # Apply the lattice shift before the rigid motion in the reference calculation.
            p = ref.configuration.positions[old]
            shifted = tuple(
                p[k] + _dot(shifts[old], c) for k, c in enumerate(zip(*CELL, strict=True))
            )
            point = tuple(_dot(q[k], shifted) + move.translation[k] for k in range(3))
            assert state.configuration.positions[new] == pytest.approx(point, abs=2e-9)
            velocity = tuple(_dot(row, ref.velocities[old]) for row in q)
            assert state.velocities[new] == pytest.approx(velocity, abs=2e-9)
            force = tuple(_dot(row, ref_forces[old]) for row in q)
            assert forces[new] == pytest.approx(force, abs=5e-9)
            assert energy.potential.atomic_energies[new] == pytest.approx(
                ref_energy.potential.atomic_energies[old], abs=5e-10
            )
        for i, row in enumerate(q):
            left = tuple(_dot(row, col) for col in zip(*ref_stress, strict=True))
            assert stress[i] == pytest.approx(tuple(_dot(left, r) for r in q), abs=3e-11)
