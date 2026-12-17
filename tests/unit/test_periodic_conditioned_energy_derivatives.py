"""Analytic energy, force and stress checks for fixed periodic graphs."""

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
    NodeFeatures,
    NodeFeatureVector,
    RadialMessageOperator,
    TernaryConditioning,
)
from tr_eif.graph import InteractionEdge, InteractionGraph
from tr_eif.ternary import TernaryExecutionState, TernaryExecutionVector, TernaryState

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
STATES = (
    pytest.param(TernaryExecutionState(NEG), -2, id="negative"),
    pytest.param(TernaryExecutionState(ZERO), 0.5, id="neutral"),
    pytest.param(TernaryExecutionState(ZERO, NEG), 0.5, id="pending-negative"),
    pytest.param(TernaryExecutionState(ZERO, POS), 0.5, id="pending-positive"),
    pytest.param(TernaryExecutionState(POS), 3, id="positive"),
)
CONFIG = AtomicConfiguration(
    species=("A", "B"),
    positions=((1, -2, 3), (3, -1, 1)),
    cell=((6, 2, -1), (0, 5, 1), (0, 0, 4)),
    periodic=(True, True, True),
)
VOLUME = 6 * 5 * 4
FEATURES = NodeFeatureVector(
    (
        NodeFeatures((3, 2), ((1, -2, 4),)),
        NodeFeatures((-1, 2), ((-3, 1, 2),)),
    )
)
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
STRESS = ConservativeStressEvaluator(CellStrainDifferentiation(step=1e-5))

# Each explicit image has an independently specified Cartesian displacement.
DIRECT = (InteractionEdge(0, 1), (2, 1, -2))
IMAGE = (InteractionEdge(0, 1, (-1, 0, 0)), (-4, -1, -1))
REVERSE = (InteractionEdge(1, 0, (1, 0, 0)), (4, 1, 1))
MIXED = (InteractionEdge(0, 1, (-1, 1, -1)), (-4, 4, -4))
SELF = (InteractionEdge(1, 1, (1, 0, 0)), (6, 2, -1))
GRAPHS = (
    pytest.param((DIRECT,), id="direct"),
    pytest.param((IMAGE,), id="image"),
    pytest.param((REVERSE,), id="reverse"),
    pytest.param((MIXED,), id="three-axis-image"),
    pytest.param((SELF,), id="self-image"),
    pytest.param((IMAGE, REVERSE), id="reciprocal"),
    pytest.param((DIRECT, IMAGE, MIXED), id="multiple-images"),
    pytest.param((SELF, REVERSE, MIXED, DIRECT, IMAGE), id="combined"),
)


def _analytic(edges, amplitudes, length):
    """Differentiate each radial contribution with respect to squared distance."""
    energies = [value + 0.125 for value in amplitudes]
    forces = [[0.0] * 3 for _ in range(2)]
    stress = [[0.0] * 3 for _ in range(3)]
    for edge, d in edges:
        source, receiver = edge.source, edge.receiver
        numerator = amplitudes[source] * length**2
        denominator = length**2 + sum(x * x for x in d)
        energies[receiver] += numerator / denominator
        # Gradient with respect to d equals factor times d.
        factor = -2 * numerator / denominator**2
        for i in range(3):
            forces[source][i] += factor * d[i]
            forces[receiver][i] -= factor * d[i]
            for j in range(3):
                stress[i][j] += factor * d[i] * d[j] / VOLUME
    return energies, forces, stress


@pytest.mark.parametrize("edges", GRAPHS)
@pytest.mark.parametrize("length", (1.5, 3.0))
@pytest.mark.parametrize("left,a", STATES)
@pytest.mark.parametrize("right,b", STATES)
def test_periodic_energy_force_and_stress(edges, length, left, a, right, b):
    model = ReferenceEnergyModel(
        RadialMessageOperator(distance_scale=length),
        TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
        LinearInvariantEnergyFunctional(weights=(2, -1), bias=0.125),
    )
    graph = InteractionGraph(2, tuple(edge for edge, _ in edges))
    args = (CONFIG, graph, FEATURES, TernaryExecutionVector((left, right)))
    energy = model.evaluate(*args).energy
    forces = FORCE.evaluate(model, *args).forces
    stress = STRESS.evaluate(model, *args)

    # Scalar projections before conditioning are 2*3 - 2 and 2*(-1) - 2.
    atomic, expected_forces, expected_stress = _analytic(edges, (4 * a, -4 * b), length)
    assert energy.atomic_energies == pytest.approx(atomic, abs=2e-13)
    assert energy.total_energy == pytest.approx(sum(atomic), abs=2e-13)
    assert len(forces) == 2
    for actual, expected in zip(forces, expected_forces, strict=True):
        assert actual == pytest.approx(expected, abs=2e-9)
    for i in range(3):
        assert abs(forces[0][i] + forces[1][i]) < 2e-9
        assert stress.tensor[i] == pytest.approx(expected_stress[i], abs=3e-11)
    assert stress.is_symmetric
