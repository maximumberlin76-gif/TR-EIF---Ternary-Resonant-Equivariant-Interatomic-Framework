"""Independent lattice translations of atoms in a skew periodic cell."""

from functools import cache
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
    NodeFeatures,
    NodeFeatureVector,
    RadialMessageOperator,
    TernaryConditioning,
)
from tr_eif.graph import build_cutoff_graph, evaluate_edge_geometry
from tr_eif.ternary import TernaryExecutionState, TernaryExecutionVector, TernaryState

NEG, ZERO, POS = TernaryState.NEGATIVE, TernaryState.NEUTRAL, TernaryState.POSITIVE
RETAINED = (NEG, ZERO, ZERO, POS)
CELL = ((8, 2, -1), (0, 9, 2), (0, 0, 10))
POINTS = ((0, 0, 0), (2, -1, 1), (1, 2, 0), (-1, 1, 2))
ORIGIN = (0, 0, 0)
MODES = tuple(product((False, True), repeat=3))
SHIFTS = tuple(
    tuple((n, n, n) if i == atom else ORIGIN for i in range(4))
    for atom in range(4)
    for n in (1, -2)
) + (
    ((1, -2, 3), (-2, 3, 1), (3, 1, -2), (-1, -3, 2)),
    ((-3, 2, -1), (2, -1, -3), (1, 3, 2), (3, -2, 1)),
    ((2, -1, 3),) * 4,
)
FEATURES = NodeFeatureVector(tuple(NodeFeatures((v,), ((v, 1 - v, v + 2),)) for v in (2, -3, 5, 7)))
MODEL = ReferenceEnergyModel(
    RadialMessageOperator(distance_scale=2),
    TernaryConditioning(negative_scale=-2, neutral_scale=0.5, positive_scale=3),
    LinearInvariantEnergyFunctional(weights=(1,), bias=0.125),
)
FORCE = ConservativeForceEvaluator(CoordinateDifferentiation(step=1e-5))
STRESS = ConservativeStressEvaluator(CellStrainDifferentiation(step=1e-5))


def _system(periodic, shifts):
    positions = tuple(
        (x + 8 * u, y + 2 * u + 9 * v, z - u + 2 * v + 10 * w)
        for (x, y, z), (u, v, w) in zip(POINTS, shifts, strict=True)
    )
    config = AtomicConfiguration(("A", "B", "B", "C"), positions, CELL, periodic)
    return config, build_cutoff_graph(config, cutoff=3.2)


def _observe(config, graph, execution):
    args = (config, graph, FEATURES, execution)
    result = MODEL.evaluate(*args)
    forces = FORCE.evaluate(MODEL, *args).forces
    stress = STRESS.evaluate(MODEL, *args).tensor
    return result, forces, stress


@cache
def _reference(periodic):
    config, graph = _system(periodic, (ORIGIN,) * 4)
    assert graph.edge_count == 8
    assert all(e.image == ORIGIN for e in graph.edges)
    geometry = {(e.source, e.receiver): evaluate_edge_geometry(config, e) for e in graph.edges}
    execution = TernaryExecutionVector.from_retained_states(RETAINED)
    return geometry, _observe(config, graph, execution)


@pytest.mark.parametrize("periodic", tuple(mode for mode in MODES if any(mode)))
@pytest.mark.parametrize("offsets", SHIFTS)
@pytest.mark.parametrize("pending", tuple(product((None, NEG, POS), repeat=2)))
def test_independent_lattice_translations(periodic, offsets, pending):
    shifts = tuple(tuple(n if periodic[k] else 0 for k, n in enumerate(s)) for s in offsets)
    config, graph = _system(periodic, shifts)
    geometry, (ref, ref_forces, ref_stress) = _reference(periodic)
    assert {(e.source, e.receiver) for e in graph.edges} == set(geometry)
    assert graph.edge_count == len(geometry)
    for edge in graph.edges:
        i, j = edge.source, edge.receiver
        # The receiver image compensates the relative shift of the two atoms.
        assert edge.image == tuple(shifts[i][k] - shifts[j][k] for k in range(3))
        assert evaluate_edge_geometry(config, edge) == geometry[i, j]

    targets = (None, *pending, None)
    execution = TernaryExecutionVector(
        tuple(TernaryExecutionState(s, p) for s, p in zip(RETAINED, targets, strict=True))
    )
    result, forces, stress = _observe(config, graph, execution)
    assert execution.retained_states == RETAINED
    assert tuple(s.pending_target for s in execution.states) == targets
    assert result.layer_result.current == ref.layer_result.current
    assert result.energy.atomic_energies == pytest.approx(ref.energy.atomic_energies, abs=1e-12)
    assert result.energy.total_energy == pytest.approx(ref.energy.total_energy, abs=1e-12)
    for actual, expected in zip(forces, ref_forces, strict=True):
        assert actual == pytest.approx(expected, abs=5e-9)
    for actual, expected in zip(stress, ref_stress, strict=True):
        assert actual == pytest.approx(expected, abs=2e-11)


@pytest.mark.parametrize(
    "periodic,axis", tuple((p, k) for p in MODES for k in range(3) if not p[k])
)
def test_nonperiodic_translation_changes_neighbors(periodic, axis):
    shift = tuple(2 if k == axis else 0 for k in range(3))
    _, graph = _system(periodic, (shift, ORIGIN, ORIGIN, ORIGIN))
    geometry, _ = _reference(periodic)
    assert {(e.source, e.receiver) for e in graph.edges} == {
        (i, j) for i, j in geometry if i != 0 and j != 0
    }
