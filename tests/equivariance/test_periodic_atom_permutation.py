"""Atom permutation across periodic graphs and guarded neutral exits."""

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
    NodeFeatures,
    NodeFeatureVector,
    RadialMessageOperator,
    TernaryConditioning,
)
from tr_eif.graph import build_cutoff_graph
from tr_eif.ternary import (
    TernaryExecutionGuard,
    TernaryExecutionVector,
    TernaryState,
    execute_ternary_vector_step,
)

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
HOLD = TernaryExecutionGuard.hold()
ENTER = TernaryExecutionGuard.neutral_entry_only()
EXIT = TernaryExecutionGuard.neutral_exit_only()
INITIAL = (NEG, POS, ZERO, NEG, POS)
TARGETS = (POS, NEG, POS, ZERO, NEG)
STAGED = ((ZERO, POS), (ZERO, NEG), (ZERO, None), (NEG, None), (POS, None))
IDS = (0, 1, 2, 3, 4)
SPECIES = ("A", "A", "B", "B", "C")
POSITIONS = ((0, 0, 0), (7, 0, 0), (1, 8, 13), (2, 2, 1), (4, 2, 3))
SCALARS = (2, -3, 5, -7, 11)
NODES = tuple(NodeFeatures((v,), ((v, 1 - v, 2 + v),)) for v in SCALARS)
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1,), bias=0.125),
)
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
STRESS = ConservativeStressEvaluator(CellStrainDifferentiation(step=1e-5))


def _snapshot(execution):
    return tuple((s.retained_state, s.pending_target) for s in execution.states)


def _observe(order, execution):
    """Map new indices back to original atom IDs when comparing directed edges."""
    config = AtomicConfiguration(
        species=tuple(SPECIES[i] for i in order),
        positions=tuple(POSITIONS[i] for i in order),
        cell=((8, 2, 0), (0, 9, 1), (0, 0, 10)),
        periodic=(True, True, True),
    )
    graph = build_cutoff_graph(config, cutoff=3.2)
    edges = {(order[e.source], order[e.receiver], e.image) for e in graph.edges}
    assert len(edges) == graph.edge_count == 10
    features = NodeFeatureVector(tuple(NODES[i] for i in order))
    args = (config, graph, features, execution)
    result = MODEL.evaluate(*args)
    forces = FORCE.evaluate(MODEL, *args).forces
    stress = STRESS.evaluate(MODEL, *args).tensor
    return edges, result, forces, stress


@pytest.fixture(scope="module", params=((), (0,), (1,), (0, 1)))
def reference(request):
    """Evaluate the original order using only the independently expected retained states."""
    released = request.param
    expected = tuple((TARGETS[i], None) if i in released else STAGED[i] for i in IDS)
    retained = TernaryExecutionVector.from_retained_states(tuple(s for s, _ in expected))
    return released, expected, _observe(IDS, retained)


@pytest.mark.parametrize("order", tuple(permutations(IDS)))
def test_periodic_atom_permutation(order, reference):
    """order[new_index] gives the original identity of each atom."""
    released, expected, baseline = reference
    initial = TernaryExecutionVector.from_retained_states(tuple(INITIAL[i] for i in order))
    targets = tuple(TARGETS[i] for i in order)
    entry = tuple(ENTER if i in (0, 1) else HOLD for i in order)
    first = execute_ternary_vector_step(initial, targets, entry)
    assert first.committed_count == 2
    assert _snapshot(first.current) == tuple(STAGED[i] for i in order)

    guards = tuple(EXIT if i in released else HOLD for i in order)
    second = execute_ternary_vector_step(first.current, targets, guards)
    assert tuple(s.committed for s in second.node_steps) == tuple(i in released for i in order)
    scheduled = tuple(expected[i] for i in order)
    assert _snapshot(second.current) == scheduled

    ref_edges, ref, ref_forces, ref_stress = baseline
    edges, result, forces, stress = _observe(order, second.current)
    assert _snapshot(second.current) == scheduled
    assert edges == ref_edges
    assert result.energy.total_energy == pytest.approx(ref.energy.total_energy, abs=1e-12)
    for row, original in zip(stress, ref_stress, strict=True):
        assert row == pytest.approx(original, abs=2e-11)

    conditioned = result.layer_result.conditioned_features.nodes
    assert len(conditioned) == len(forces) == result.energy.atom_count == len(IDS)
    for new, old in enumerate(order):
        state, _ = expected[old]
        scale = {NEG: -2, ZERO: 0.5, POS: 3}[state]
        assert conditioned[new].scalars == (scale * SCALARS[old],)
        assert conditioned[new].vectors == ref.layer_result.conditioned_features.nodes[old].vectors
        assert result.energy.atomic_energies[new] == pytest.approx(
            ref.energy.atomic_energies[old], abs=1e-12
        )
        assert forces[new] == pytest.approx(ref_forces[old], abs=5e-9)
