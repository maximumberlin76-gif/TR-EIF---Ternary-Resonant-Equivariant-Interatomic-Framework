"""Joint E(3) checks for periodic energy, polar forces and symmetric stress."""

from itertools import product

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
from tr_eif.graph import build_cutoff_graph
from tr_eif.ternary import TernaryExecutionState, TernaryExecutionVector, TernaryState

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
STATES = ((NEG, None), (ZERO, None), (ZERO, NEG), (ZERO, POS), (POS, None))
SCALE = {NEG: -2, ZERO: 0.5, POS: 3}
CONFIG = AtomicConfiguration(
    species=("A", "B", "C"),
    positions=((0, 0, 0), (7, 0, 0), (1, 8, 13)),
    cell=((8, 2, 0), (0, 9, 1), (0, 0, 10)),
    periodic=(True, True, True),
)
GRAPH = build_cutoff_graph(CONFIG, cutoff=4)
# Wrapped displacements in the original frame, one per reciprocal pair.
PAIRS = ((0, 1, (-1, -2, 0)), (0, 2, (1, -1, 2)), (1, 2, (2, 1, 2)))
FEATURES = NodeFeatureVector(
    (
        NodeFeatures((2,), ((1, 2, -3),)),
        NodeFeatures((-3,), ((-2, 1, 4),)),
        NodeFeatures((5,), ((3, -1, 2),)),
    )
)
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1,), bias=0.125),
)
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
STRESS = ConservativeStressEvaluator(CellStrainDifferentiation(step=1e-5))


def _reference(amplitude):
    """Use w(d) = 4 / (4 + d.d) and its analytic derivatives at volume 720."""
    energies = [a + 0.125 for a in amplitude]
    forces = [[0.0] * 3 for _ in range(3)]
    stress = [[0.0] * 3 for _ in range(3)]
    for i, j, d in PAIRS:
        q = 4 + sum(x * x for x in d)
        energies[i] += 4 * amplitude[j] / q
        energies[j] += 4 * amplitude[i] / q
        factor = -8 * (amplitude[i] + amplitude[j]) / q**2
        for k, x in enumerate(d):
            forces[i][k] += factor * x
            forces[j][k] -= factor * x
            for m, y in enumerate(d):
                stress[k][m] += factor * x * y / 720
    return energies, forces, stress


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


@pytest.mark.parametrize(
    "rows",
    (
        pytest.param(((9, 0, 0), (0, 9, 0), (0, 0, 9)), id="identity"),
        pytest.param(((1, 8, 4), (8, 1, -4), (-4, 4, -7)), id="rotation"),
        pytest.param(((7, -4, -4), (-4, 1, -8), (-4, -8, 1)), id="reflection"),
        pytest.param(((-9, 0, 0), (0, -9, 0), (0, 0, -9)), id="inversion"),
    ),
)
@pytest.mark.parametrize("shift", ((0, 0, 0), (4, -7, 3)), ids=("origin", "translated"))
@pytest.mark.parametrize("states", tuple(product(STATES, repeat=3)))
def test_periodic_observables_e3(rows, shift, states):
    q = tuple(tuple(x / 9 for x in row) for row in rows)
    move = E3Transformation(q, shift)
    config = AtomicConfiguration(
        species=CONFIG.species,
        positions=tuple(move.transform_position(p) for p in CONFIG.positions),
        cell=tuple(move.transform_vector(v) for v in CONFIG.cell),
        periodic=CONFIG.periodic,
    )
    assert config.positions[0] == shift
    graph = build_cutoff_graph(config, cutoff=4)
    assert graph == GRAPH
    assert graph.edge_count == 6

    execution = TernaryExecutionVector(tuple(TernaryExecutionState(*s) for s in states))
    args = (config, graph, move.transform_feature_vector(FEATURES), execution)
    result = MODEL.evaluate(*args)
    forces = FORCE.evaluate(MODEL, *args).forces
    stress = STRESS.evaluate(MODEL, *args)
    assert tuple((s.retained_state, s.pending_target) for s in execution.states) == states

    amplitudes = tuple(v * SCALE[s] for v, (s, _) in zip((2, -3, 5), states, strict=True))
    for i, (state, _) in enumerate(states):
        node = result.layer_result.conditioned_features.nodes[i]
        vector = FEATURES.nodes[i].vectors[0]
        expected = tuple(SCALE[state] * _dot(row, vector) for row in q)
        assert node.scalars == (amplitudes[i],)
        assert node.vectors[0] == pytest.approx(expected, abs=1e-12)

    atomic, reference_forces, tensor = _reference(amplitudes)
    assert result.energy.atomic_energies == pytest.approx(atomic, abs=1e-12)
    assert result.energy.total_energy == pytest.approx(sum(atomic), abs=1e-12)
    for actual, vector in zip(forces, reference_forces, strict=True):
        expected = tuple(_dot(row, vector) for row in q)
        assert actual == pytest.approx(expected, abs=5e-9)

    # Each entry of Q stress Q^T is a bilinear form on two rows of Q.
    assert stress.is_symmetric
    for i, row in enumerate(q):
        left = tuple(_dot(row, column) for column in zip(*tensor, strict=True))
        expected = tuple(_dot(left, other) for other in q)
        assert stress.tensor[i] == pytest.approx(expected, abs=2e-11)
