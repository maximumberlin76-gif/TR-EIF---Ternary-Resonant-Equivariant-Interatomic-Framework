"""Componentwise refinement of fixed-graph periodic forces and stress."""

from itertools import pairwise
from math import inf, log2, nan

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

STEPS = (1 / 16, 1 / 32, 1 / 64, 1 / 128)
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
    positions=((0, 1, 1), (5, 0, 3)),
    cell=((6, 1, -1), (0, 5, 1), (0, 0, 4)),
    periodic=(True, True, True),
)
FORWARD = InteractionEdge(0, 1, (-1, 0, 0))
REVERSE = InteractionEdge(1, 0, (1, 0, 0))
D = (-1, -2, 3)
VOLUME = 120


def _evaluate(edges, length, left, right, second=-3):
    model = ReferenceEnergyModel(
        RadialMessageOperator(distance_scale=length),
        TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
        LinearInvariantEnergyFunctional(weights=(1,)),
    )
    graph = InteractionGraph(2, edges)
    features = NodeFeatureVector((NodeFeatures((2,)), NodeFeatures((second,))))
    execution = TernaryExecutionVector((left, right))
    args = (model, CONFIG, graph, features, execution)
    snapshot = tuple((s.retained_state, s.pending_target) for s in execution.states)
    for h in STEPS:
        force = ConservativeForceEvaluator(CoordinateDifferentiation(h)).evaluate(*args)
        stress = ConservativeStressEvaluator(CellStrainDifferentiation(h)).evaluate(*args)
        assert tuple((s.retained_state, s.pending_target) for s in execution.states) == snapshot
        assert stress.is_symmetric
        assert len(force.forces) == 2
        yield force.forces, stress.tensor


def _check(values, numerator, q, g, b):
    """For E(h) = const + numerator / (q + 2*g*h + b*h**2), check both limits."""
    exact = -2 * numerator * g / q**2
    errors = []
    for h, value in zip(STEPS, values, strict=True):
        central = -2 * numerator * g / ((q + b * h**2) ** 2 - (2 * g * h) ** 2)
        assert value == pytest.approx(central, abs=3e-12)
        errors.append(abs(value - exact))
    for coarse, fine in pairwise(errors):
        assert 0 < fine < coarse
        assert 1.95 <= log2(coarse / fine) <= 2.05
    assert errors[-1] <= 5e-5 * abs(exact)


@pytest.mark.parametrize("edges", ((FORWARD,), (REVERSE,), (FORWARD, REVERSE)))
@pytest.mark.parametrize("length", (4, 5))
@pytest.mark.parametrize("left,a", STATES)
@pytest.mark.parametrize("right,b", STATES)
def test_periodic_derivative_refinement(edges, length, left, a, right, b):
    rows = tuple(_evaluate(edges, length, left, right))
    amplitude = sum(2 * a if edge.source == 0 else -3 * b for edge in edges)
    numerator = amplitude * length**2
    q = length**2 + 14
    for i, x in enumerate(D):
        for atom, sign in ((0, 1), (1, -1)):
            values = [forces[atom][i] for forces, _ in rows]
            _check(values, numerator, q, sign * x, 1)
        for j, y in enumerate(D):
            # A symmetric shear applies half the strain to each off-diagonal entry.
            quadratic = x * x if i == j else (x * x + y * y) / 4
            values = [VOLUME * tensor[i][j] for _, tensor in rows]
            _check(values, numerator, q, x * y, quadratic)


@pytest.mark.parametrize("first", (None, NEG, POS))
@pytest.mark.parametrize("second", (None, NEG, POS))
def test_neutral_reciprocal_cancellation(first, second):
    """Opposite scalar amplitudes cancel at every step with retained neutral."""
    left = TernaryExecutionState(ZERO, first)
    right = TernaryExecutionState(ZERO, second)
    for forces, tensor in _evaluate((FORWARD, REVERSE), 4, left, right, second=-2):
        for row in (*forces, *tensor):
            assert row == pytest.approx((0, 0, 0), abs=3e-12)


@pytest.mark.parametrize("policy", (CoordinateDifferentiation, CellStrainDifferentiation))
@pytest.mark.parametrize("step", (0, -1, nan, inf, -inf))
def test_invalid_step(policy, step):
    with pytest.raises(ValueError):
        policy(step)
