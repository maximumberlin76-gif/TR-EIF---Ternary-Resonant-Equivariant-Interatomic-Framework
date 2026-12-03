
"""Unit decision table for periodic images and directed cutoff graph geometry.

Test fractional-cell wrapping, mixed periodic axes, recorded image reconstruction,
and directed graph edges through independent Cartesian calculations. A skew-cell
counterexample records the distinction between fractional-component wrapping
and shortest Euclidean lattice-image selection.
"""

from __future__ import annotations

from itertools import product
from math import floor, inf, isfinite, nextafter

import pytest

from tr_eif.configuration import AtomicConfiguration
from tr_eif.geometry import (
    cartesian_to_fractional,
    fractional_to_cartesian,
    minimum_image,
    minimum_image_displacement,
    periodic_image_displacement,
)
from tr_eif.graph import (
    InteractionEdge,
    build_cutoff_graph,
    evaluate_edge_geometry,
)


ORTHOGONAL_CELL = (
    (4.0, 0.0, 0.0),
    (0.0, 8.0, 0.0),
    (0.0, 0.0, 16.0),
)
SKEW_CELL = (
    (4.0, 0.0, 0.0),
    (3.8, 1.0, 0.0),
    (0.0, 0.0, 4.0),
)
FRACTIONAL_COMPONENTS = (-1.25, -0.5, -0.125, 0.0, 0.5, 1.25)
PERIODIC_MODES = (
    (True, True, True),
    (True, False, True),
    (False, False, False),
)


def _cartesian(fractional, cell):
    """Independent row-vector lattice combination."""
    return tuple(
        sum(fractional[axis] * cell[axis][component] for axis in range(3))
        for component in range(3)
    )


def _square(vector):
    return sum(value * value for value in vector)


@pytest.mark.parametrize("cell", (ORTHOGONAL_CELL, SKEW_CELL))
@pytest.mark.parametrize("fractional", (
    (0.125, -0.375, 0.625),
    (-1.5, 2.25, -0.125),
    (0.0, 0.0, 0.0),
    (0.49, 0.49, 0.0),
))
def test_fractional_cartesian_round_trip_against_lattice_sum(cell, fractional):
    cartesian = _cartesian(fractional, cell)
    assert fractional_to_cartesian(fractional, cell) == pytest.approx(
        cartesian, rel=2e-14, abs=2e-14,
    )
    assert cartesian_to_fractional(cartesian, cell) == pytest.approx(
        fractional, rel=2e-14, abs=2e-14,
    )


@pytest.mark.parametrize("periodic", PERIODIC_MODES)
@pytest.mark.parametrize("fractional", tuple(product(FRACTIONAL_COMPONENTS, repeat=3)))
def test_componentwise_fractional_image_decision_table(fractional, periodic):
    """Every axis wraps independently only when its periodic flag is set."""
    source = (0.0, 0.0, 0.0)
    target = _cartesian(fractional, ORTHOGONAL_CELL)
    expected_image = tuple(
        -floor(value + 0.5) if enabled else 0
        for value, enabled in zip(fractional, periodic, strict=True)
    )
    expected_fractional = tuple(
        value + shift
        for value, shift in zip(fractional, expected_image, strict=True)
    )
    expected_cartesian = _cartesian(expected_fractional, ORTHOGONAL_CELL)

    vector, image = minimum_image(source, target, ORTHOGONAL_CELL, periodic)
    assert image == expected_image
    assert vector == pytest.approx(expected_cartesian, rel=1e-14, abs=1e-14)
    assert minimum_image_displacement(
        source, target, ORTHOGONAL_CELL, periodic,
    ) == pytest.approx(expected_cartesian, rel=1e-14, abs=1e-14)
    assert periodic_image_displacement(
        source, target, ORTHOGONAL_CELL, image,
    ) == pytest.approx(expected_cartesian, rel=1e-14, abs=1e-14)
    for component, enabled in zip(expected_fractional, periodic, strict=True):
        if enabled:
            assert -0.5 <= component < 0.5


@pytest.mark.parametrize("fractional", (
    (0.49, 0.49, 0.0),
    (-0.49, -0.49, 0.0),
    (0.8, -0.2, 0.25),
    (1.2, 0.5, -0.25),
))
def test_skew_cell_image_reconstruction_uses_recorded_integer_shifts(fractional):
    source = (0.0, 0.0, 0.0)
    target = _cartesian(fractional, SKEW_CELL)
    vector, image = minimum_image(source, target, SKEW_CELL, (True, True, False))
    expected_image = (-floor(fractional[0] + 0.5), -floor(fractional[1] + 0.5), 0)
    assert image == expected_image
    assert vector == pytest.approx(
        _cartesian(tuple(fractional[i] + image[i] for i in range(3)), SKEW_CELL),
        abs=2e-14,
    )
    assert periodic_image_displacement(source, target, SKEW_CELL, image) == pytest.approx(
        vector, abs=2e-14,
    )


def test_skew_fractional_wrapping_and_shortest_euclidean_image_are_distinct():
    """A skew lattice may have a shorter image outside componentwise wrapping."""
    source = (0.0, 0.0, 0.0)
    target = _cartesian((0.49, 0.49, 0.0), SKEW_CELL)
    wrapped, image = minimum_image(source, target, SKEW_CELL, (True, True, False))
    alternative = periodic_image_displacement(source, target, SKEW_CELL, (-1, 0, 0))
    assert image == (0, 0, 0)
    assert wrapped == pytest.approx(target, abs=2e-14)
    assert _square(alternative) < _square(wrapped)
    assert _square(alternative) == pytest.approx(0.178**2 + 0.49**2, abs=2e-14)


def test_exact_half_cell_tie_rule_is_deterministic_in_both_orientations():
    source, target = (0.0, 0.0, 0.0), (2.0, 0.0, 0.0)
    forward, image_forward = minimum_image(
        source, target, ORTHOGONAL_CELL, (True, False, False),
    )
    backward, image_backward = minimum_image(
        target, source, ORTHOGONAL_CELL, (True, False, False),
    )
    assert image_forward == (-1, 0, 0)
    assert image_backward == (0, 0, 0)
    assert forward == (-2.0, 0.0, 0.0)
    assert backward == (-2.0, 0.0, 0.0)
    assert _square(forward) == _square(backward)


@pytest.mark.parametrize("count", (1, 3, 7, 16, 32, 64))
def test_nonperiodic_cutoff_graph_matches_independent_neighbour_rule(count):
    configuration = AtomicConfiguration(
        species=("A",) * count,
        positions=tuple((1.1 * index, 0.0, 0.0) for index in range(count)),
    )
    graph = build_cutoff_graph(configuration, cutoff=1.2)
    expected = tuple(
        InteractionEdge(source, receiver)
        for source in range(count)
        for receiver in range(count)
        if abs(source - receiver) == 1
    )
    assert graph.node_count == count
    assert graph.edges == expected
    assert graph.edge_count == 2 * max(count - 1, 0)
    assert graph == build_cutoff_graph(configuration, cutoff=1.2)
    for edge in graph.edges:
        geometry = evaluate_edge_geometry(configuration, edge)
        assert geometry.distance == pytest.approx(1.1, abs=1e-13)
        assert _square(geometry.unit_direction) == pytest.approx(1.0, abs=2e-14)
        assert all(isfinite(x) for x in geometry.displacement)


def test_periodic_cutoff_graph_uses_recorded_bidirectional_images():
    configuration = AtomicConfiguration(
        species=("A", "B", "C"),
        positions=((0.2, 0.0, 0.0), (3.9, 0.0, 0.0), (2.0, 0.0, 0.0)),
        cell=ORTHOGONAL_CELL,
        periodic=(True, False, False),
    )
    graph = build_cutoff_graph(configuration, cutoff=0.5)
    assert graph.edges == (
        InteractionEdge(0, 1, (-1, 0, 0)),
        InteractionEdge(1, 0, (1, 0, 0)),
    )
    first, second = (evaluate_edge_geometry(configuration, edge) for edge in graph.edges)
    assert first.displacement == pytest.approx((-0.3, 0.0, 0.0), abs=1e-14)
    assert second.displacement == pytest.approx((0.3, 0.0, 0.0), abs=1e-14)
    assert first.distance == pytest.approx(second.distance, abs=1e-14)
    assert first.unit_direction == pytest.approx((-1.0, 0.0, 0.0))
    assert second.unit_direction == pytest.approx((1.0, 0.0, 0.0))


@pytest.mark.parametrize("periodic,expected_count", (
    ((True, True, True), 2),
    ((True, False, True), 0),
    ((False, False, False), 0),
))
def test_cutoff_obeys_each_periodic_axis(periodic, expected_count):
    cell = ((4.0, 0.0, 0.0), (0.0, 4.0, 0.0), (0.0, 0.0, 4.0))
    configuration = AtomicConfiguration(
        species=("A", "B"),
        positions=((0.1, 0.1, 0.1), (3.9, 3.9, 3.9)),
        cell=cell,
        periodic=periodic,
    )
    graph = build_cutoff_graph(configuration, cutoff=0.6)
    assert graph.edge_count == expected_count
    if expected_count:
        assert graph.edges == (
            InteractionEdge(0, 1, (-1, -1, -1)),
            InteractionEdge(1, 0, (1, 1, 1)),
        )


def test_cutoff_exact_inclusion_and_one_ulp_exclusion():
    def graph_at(position):
        config = AtomicConfiguration(
            species=("A", "B"),
            positions=((0.0, 0.0, 0.0), (position, 0.0, 0.0)),
        )
        return build_cutoff_graph(config, cutoff=1.0)

    assert graph_at(1.0).edge_count == 2
    assert graph_at(nextafter(1.0, inf)).edge_count == 0
    assert graph_at(nextafter(1.0, -inf)).edge_count == 2


@pytest.mark.parametrize("cutoff,error", (
    (0.0, ValueError), (-1.0, ValueError),
    (float("nan"), ValueError), (inf, ValueError),
    (True, TypeError), ("0.5", TypeError),
))
def test_cutoff_builder_rejects_invalid_radius(cutoff, error):
    configuration = AtomicConfiguration(species=("A",), positions=((0.0, 0.0, 0.0),))
    with pytest.raises(error):
        build_cutoff_graph(configuration, cutoff)


@pytest.mark.parametrize("periodic,error", (
    ((True, False), ValueError),
    ((True, 1, False), TypeError),
    ((True, None, False), TypeError),
))
def test_image_wrapping_rejects_invalid_periodic_flags(periodic, error):
    with pytest.raises(error):
        minimum_image((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), ORTHOGONAL_CELL, periodic)


@pytest.mark.parametrize("image,error", (
    ((1, 0), ValueError),
    ((True, 0, 0), TypeError),
    ((0, 1.2, 0), TypeError),
))
def test_explicit_image_rejects_invalid_index(image, error):
    with pytest.raises(error):
        periodic_image_displacement(
            (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), ORTHOGONAL_CELL, image,
        )


def test_nonperiodic_edge_geometry_rejects_nonzero_image():
    configuration = AtomicConfiguration(
        species=("A", "B"), positions=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
    )
    with pytest.raises(ValueError, match="requires a simulation cell"):
        evaluate_edge_geometry(configuration, InteractionEdge(0, 1, (1, 0, 0)))


def test_mixed_periodic_edge_geometry_rejects_nonperiodic_image():
    configuration = AtomicConfiguration(
        species=("A", "B"), positions=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)),
        cell=ORTHOGONAL_CELL, periodic=(True, False, False),
    )
    with pytest.raises(ValueError, match="non-periodic axis"):
        evaluate_edge_geometry(configuration, InteractionEdge(0, 1, (0, 1, 0)))
