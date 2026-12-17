"""Periodic radial messages under retained ternary conditioning."""

from itertools import permutations, product

import pytest

from tr_eif.configuration import AtomicConfiguration
from tr_eif.equivariant import (
    NodeFeatures,
    NodeFeatureVector,
    RadialMessageOperator,
    TernaryConditioning,
    conditioned_equivariant_layer_step,
)
from tr_eif.graph import InteractionEdge, InteractionGraph
from tr_eif.ternary import (
    TernaryExecutionGuard,
    TernaryExecutionState,
    TernaryExecutionVector,
    TernaryState,
    execute_ternary_step,
)

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
SCALES = TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3)
# Each input has amplitude 20 in its own feature basis.
CASES = (
    pytest.param(TernaryExecutionState(NEG), -40, id="negative"),
    pytest.param(TernaryExecutionState(ZERO), 10, id="neutral"),
    pytest.param(TernaryExecutionState(ZERO, NEG), 10, id="pending-negative"),
    pytest.param(TernaryExecutionState(ZERO, POS), 10, id="pending-positive"),
    pytest.param(TernaryExecutionState(POS), 60, id="positive"),
)
EDGES = (
    InteractionEdge(0, 1),
    InteractionEdge(1, 0, (1, 0, 0)),
    InteractionEdge(0, 1, (-1, 0, 0)),
)


@pytest.mark.parametrize("axes", tuple(permutations(range(3))))
@pytest.mark.parametrize("signs", tuple(product((-1, 1), repeat=3)))
@pytest.mark.parametrize("left,a", CASES)
@pytest.mark.parametrize("right,b", CASES)
def test_periodic_messages_by_retained_state(axes, signs, left, a, right, b):
    def orient(v):
        return tuple(signs[i] * v[axes[i]] for i in range(3))

    def channels(x, y):
        return NodeFeatures(
            scalars=(x - 2 * y, 3 * x + y),
            vectors=(orient((x + y, 2 * x - 3 * y, -x + 4 * y)),),
        )

    origin = (7, -5, 11)
    delta = orient((2, 1, -2))
    config = AtomicConfiguration(
        species=("A", "B"),
        positions=(origin, tuple(origin[i] + delta[i] for i in range(3))),
        cell=(orient((6, 3, -6)), orient((0, 8, 0)), orient((0, 0, 9))),
        periodic=(True, False, False),
    )
    inputs = NodeFeatureVector((channels(20, 0), channels(0, 20)))
    execution = TernaryExecutionVector((left, right))

    def run(edges):
        return conditioned_equivariant_layer_step(
            config,
            InteractionGraph(2, edges),
            inputs,
            execution,
            SCALES,
            RadialMessageOperator(distance_scale=3),
        )

    result = run(EDGES)
    assert result == run(EDGES[::-1])
    assert result.input_features == inputs
    assert result.conditioned_features.nodes == (channels(a, 0), channels(0, b))
    layer = result.layer_result
    assert layer.previous == result.conditioned_features

    # Direct distance 3 gives weight 1/2. Both image distances are 6, giving 1/5.
    expected = (
        (1, 0, channels(0, b / 5)),
        (0, 1, channels(a / 5, 0)),
        (0, 1, channels(a / 2, 0)),
    )
    assert tuple((m.source, m.receiver, m.as_node_features()) for m in layer.messages) == expected
    incoming = a / 5 + a / 2
    assert layer.aggregated.nodes == (channels(0, b / 5), channels(incoming, 0))
    assert result.current.nodes == (channels(a, b / 5), channels(incoming, b))


@pytest.mark.parametrize("start,target,scale", ((NEG, POS, 3), (POS, NEG, -2)))
def test_pending_polarity_reaches_receiver_only_after_exit(start, target, scale):
    config = AtomicConfiguration(
        species=("A", "B"),
        positions=((0, 0, 0), (2, 0, 0)),
        cell=((6, 0, 0), (0, 8, 0), (0, 0, 9)),
        periodic=(True, False, False),
    )
    graph = InteractionGraph(2, (InteractionEdge(0, 1, (-1, 0, 0)),))
    inputs = NodeFeatureVector((NodeFeatures((20,)), NodeFeatures((0,))))

    def received(state):
        execution = TernaryExecutionVector((state, TernaryExecutionState(ZERO)))
        result = conditioned_equivariant_layer_step(
            config, graph, inputs, execution, SCALES, RadialMessageOperator(distance_scale=2)
        )
        return result.current.nodes[1].scalars

    first = execute_ternary_step(TernaryExecutionState(start), target)
    held = execute_ternary_step(first.current, guard=TernaryExecutionGuard.hold())
    exit_step = execute_ternary_step(held.current, guard=TernaryExecutionGuard.neutral_exit_only())
    assert first.committed and not held.committed and exit_step.committed
    assert first.current == held.current == TernaryExecutionState(ZERO, target)
    assert exit_step.current == TernaryExecutionState(target)
    assert received(first.current) == received(held.current) == (2.0,)
    assert received(exit_step.current) == (4.0 * scale,)
