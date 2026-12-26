"""Compose E(3), atom permutations and lattice translations with guarded exits."""

from itertools import permutations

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
from tr_eif.graph import build_cutoff_graph, evaluate_edge_geometry
from tr_eif.ternary import (
    TernaryExecutionGuard,
    TernaryExecutionState,
    TernaryExecutionVector,
    TernaryState,
    execute_ternary_vector_step,
)

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
STAGED = ((ZERO, POS), (ZERO, NEG), (NEG, None), (POS, None))
TARGETS = (POS, NEG, ZERO, ZERO)
HOLD = TernaryExecutionGuard.hold()
EXIT = TernaryExecutionGuard.neutral_exit_only()
BASE = AtomicConfiguration(
    species=("A", "A", "B", "C"),
    positions=((0, 0, 0), (7, 0, 0), (1, 8, 13), (2, 2, 1)),
    cell=((8, 2, 0), (0, 9, 1), (0, 0, 10)),
    periodic=(True, True, True),
)
GRAPH = build_cutoff_graph(BASE, cutoff=3.2)
EDGES = {(e.source, e.receiver): e for e in GRAPH.edges}
FEATURES = NodeFeatureVector(tuple(NodeFeatures((v,), ((v, 1 - v, 2 + v),)) for v in (2, -3, 5, 7)))
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1,), bias=0.125),
)
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
STRESS = ConservativeStressEvaluator(CellStrainDifferentiation(step=1e-5))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def _observe(config, graph, features, execution):
    args = (config, graph, features, execution)
    result = MODEL.evaluate(*args)
    forces = FORCE.evaluate(MODEL, *args).forces
    stress = STRESS.evaluate(MODEL, *args).tensor
    return result, forces, stress


@pytest.fixture(scope="module", params=((), (0,), (1,), (0, 1)))
def reference(request):
    released = request.param
    expected = tuple((TARGETS[i], None) if i in released else STAGED[i] for i in range(4))
    retained = TernaryExecutionVector.from_retained_states(tuple(s for s, _ in expected))
    return released, expected, _observe(BASE, GRAPH, FEATURES, retained)


@pytest.mark.parametrize("order", tuple(permutations(range(4))))
@pytest.mark.parametrize(
    "shifts",
    (
        ((0, 0, 0), (1, 0, 0), (0, -1, 1), (1, -1, 0)),
        ((1, -2, 1), (-2, 1, 0), (2, 0, -1), (-1, 1, 2)),
    ),
)
@pytest.mark.parametrize(
    "rows",
    (
        pytest.param(((1, 8, 4), (8, 1, -4), (-4, 4, -7)), id="rotation"),
        pytest.param(((7, -4, -4), (-4, 1, -8), (-4, -8, 1)), id="reflection"),
    ),
)
def test_composed_periodic_symmetries(order, shifts, rows, reference):
    """order[new] gives the original atom ID. Shifts and guards follow that ID."""
    released, expected, (ref, ref_forces, ref_stress) = reference
    q = tuple(tuple(x / 9 for x in row) for row in rows)
    offset = (4, -7, 3)
    move = E3Transformation(q, offset)
    cell = tuple(move.transform_vector(v) for v in BASE.cell)

    def position(i):
        p = move.transform_position(BASE.positions[i])
        target = tuple(_dot(q[k], BASE.positions[i]) + offset[k] for k in range(3))
        assert p == pytest.approx(target, abs=2e-12)
        return tuple(
            p[k] + _dot(shifts[i], column) for k, column in enumerate(zip(*cell, strict=True))
        )

    config = AtomicConfiguration(
        tuple(BASE.species[i] for i in order),
        tuple(position(i) for i in order),
        cell,
        BASE.periodic,
    )
    graph = build_cutoff_graph(config, cutoff=3.2)
    assert graph.edge_count == len(EDGES) == 8
    assert {(order[e.source], order[e.receiver]) for e in graph.edges} == set(EDGES)
    for edge in graph.edges:
        i, j = order[edge.source], order[edge.receiver]
        old = EDGES[i, j]
        assert edge.image == tuple(old.image[k] + shifts[i][k] - shifts[j][k] for k in range(3))
        d = evaluate_edge_geometry(BASE, old).displacement
        actual = evaluate_edge_geometry(config, edge).displacement
        assert actual == pytest.approx(tuple(_dot(row, d) for row in q), abs=2e-12)

    staged = TernaryExecutionVector(tuple(TernaryExecutionState(*STAGED[i]) for i in order))
    targets = tuple(TARGETS[i] for i in order)
    guards = tuple(EXIT if i in released else HOLD for i in order)
    step = execute_ternary_vector_step(staged, targets, guards)
    assert tuple(s.committed for s in step.node_steps) == tuple(i in released for i in order)
    execution = step.current
    scheduled = tuple(expected[i] for i in order)
    assert tuple((s.retained_state, s.pending_target) for s in execution.states) == scheduled

    features = NodeFeatureVector(
        tuple(move.transform_node_features(FEATURES.nodes[i]) for i in order)
    )
    result, forces, stress = _observe(config, graph, features, execution)
    assert tuple((s.retained_state, s.pending_target) for s in execution.states) == scheduled
    assert result.energy.total_energy == pytest.approx(ref.energy.total_energy, abs=2e-12)
    assert len(forces) == result.energy.atom_count == 4
    for new, old in enumerate(order):
        scale = {NEG: -2, ZERO: 0.5, POS: 3}[expected[old][0]]
        conditioned = result.layer_result.conditioned_features.nodes[new]
        assert conditioned.scalars == (scale * FEATURES.nodes[old].scalars[0],)
        node = result.layer_result.current.nodes[new]
        base = ref.layer_result.current.nodes[old]
        assert node.scalars == pytest.approx(base.scalars, abs=2e-12)
        vector = tuple(_dot(row, base.vectors[0]) for row in q)
        assert node.vectors[0] == pytest.approx(vector, abs=2e-12)
        assert result.energy.atomic_energies[new] == pytest.approx(
            ref.energy.atomic_energies[old], abs=2e-12
        )
        force = tuple(_dot(row, ref_forces[old]) for row in q)
        assert forces[new] == pytest.approx(force, abs=5e-9)

    # Stress transforms as Q sigma Q^T without any atom-index permutation.
    for i, row in enumerate(q):
        left = tuple(_dot(row, column) for column in zip(*ref_stress, strict=True))
        assert stress[i] == pytest.approx(tuple(_dot(left, other) for other in q), abs=3e-11)
