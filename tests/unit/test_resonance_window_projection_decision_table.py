
"""Unit qualification of resonance geometry and explicit ternary target mapping.

Enumerate three-dimensional window interiors, faces, edges, corners and exterior
points. Preserve exact geometric boundaries, continuous descriptor arithmetic,
explicit scalar thresholds and the separation between window classification and
balanced-ternary execution targets.
"""

from __future__ import annotations

from itertools import product
from math import cos, inf, nextafter, pi, sin, sqrt

import pytest

from tr_eif.resonance import (
    ResonanceRegion,
    ResonanceSpace,
    ResonanceState,
    ResonanceWindow,
    classify_resonance_region,
    resonance_coordinate,
    resonance_descriptor,
)
from tr_eif.ternary import (
    ResonanceProjection,
    TernaryState,
    TernaryTargetThresholds,
    ternary_target_from_descriptor,
    ternary_target_from_resonance_state,
    ternary_target_from_scalar,
)


WINDOW = ResonanceWindow(
    space=ResonanceSpace(dimension=3),
    lower=(-1.0, 0.0, 2.0),
    upper=(1.0, 2.0, 4.0),
)
GRID = (
    (-1.125, -1.0, 0.0, 1.0, 1.125),
    (-0.125, 0.0, 1.0, 2.0, 2.125),
    (1.875, 2.0, 3.0, 4.0, 4.125),
)
THRESHOLDS = TernaryTargetThresholds(negative=-0.25, positive=0.25)


@pytest.mark.parametrize("indices", tuple(product(range(5), repeat=3)))
def test_window_all_faces_edges_corners_and_exterior(indices):
    """The geometric decision table follows exact closed-window semantics."""
    coordinate = tuple(GRID[axis][index] for axis, index in enumerate(indices))
    exterior = any(index in (0, 4) for index in indices)
    boundary = not exterior and any(index in (1, 3) for index in indices)
    expected = (
        ResonanceRegion.OUTSIDE if exterior else
        ResonanceRegion.BOUNDARY if boundary else ResonanceRegion.INSIDE
    )

    assert classify_resonance_region(coordinate, WINDOW) is expected
    assert WINDOW.contains(coordinate) is not exterior
    assert WINDOW.is_boundary(coordinate) is boundary
    assert WINDOW.is_interior(coordinate) is (
        expected is ResonanceRegion.INSIDE
    )


@pytest.mark.parametrize("coordinate,expected", (
    ((nextafter(-0.25, -inf),), ResonanceRegion.OUTSIDE),
    ((-0.25,), ResonanceRegion.BOUNDARY),
    ((nextafter(-0.25, inf),), ResonanceRegion.INSIDE),
    ((nextafter(0.75, -inf),), ResonanceRegion.INSIDE),
    ((0.75,), ResonanceRegion.BOUNDARY),
    ((nextafter(0.75, inf),), ResonanceRegion.OUTSIDE),
))
def test_window_one_ulp_boundary_neighbours(coordinate, expected):
    window = ResonanceWindow(
        space=ResonanceSpace(dimension=1), lower=(-0.25,), upper=(0.75,),
    )
    assert classify_resonance_region(coordinate, window) is expected


@pytest.mark.parametrize("value,expected", (
    (nextafter(-0.25, -inf), TernaryState.NEGATIVE),
    (-0.25, TernaryState.NEUTRAL),
    (nextafter(-0.25, inf), TernaryState.NEUTRAL),
    (nextafter(0.25, -inf), TernaryState.NEUTRAL),
    (0.25, TernaryState.NEUTRAL),
    (nextafter(0.25, inf), TernaryState.POSITIVE),
))
def test_ternary_threshold_exact_neighbours(value, expected):
    """Equality to either target threshold requests active neutral."""
    assert ternary_target_from_scalar(value, THRESHOLDS) is expected


def test_window_region_and_target_are_independent_classifications():
    """One boundary coordinate can produce different requested polarities."""
    window = ResonanceWindow(
        space=ResonanceSpace(2), lower=(0.0, 0.0), upper=(1.0, 1.0),
    )
    descriptor = resonance_descriptor(ResonanceState(
        phases=(0.0, 0.0, 0.0, 0.0),
        frequencies=(-1.0, -1.0, 1.0, 1.0),
    ))
    assert classify_resonance_region(descriptor.as_coordinate(), window) is (
        ResonanceRegion.BOUNDARY
    )

    positive = ResonanceProjection(
        phase_order_weight=1.0, frequency_spread_weight=-0.1,
    )
    negative = ResonanceProjection(
        phase_order_weight=-1.0, frequency_spread_weight=0.1,
    )

    assert ternary_target_from_descriptor(descriptor, positive, THRESHOLDS) is (
        TernaryState.POSITIVE
    )
    assert ternary_target_from_descriptor(descriptor, negative, THRESHOLDS) is (
        TernaryState.NEGATIVE
    )
    assert ResonanceRegion.BOUNDARY is not TernaryState.NEUTRAL


def test_independent_continuous_descriptor_and_projection_arithmetic():
    state = ResonanceState(
        phases=(0.0, pi / 2.0, pi, 3.0 * pi / 2.0),
        frequencies=(-2.0, 0.0, 0.0, 2.0),
    )
    descriptor = resonance_descriptor(state)
    reference_order = sqrt(
        sum(cos(angle) for angle in state.phases) ** 2
        + sum(sin(angle) for angle in state.phases) ** 2
    ) / state.oscillator_count
    mean = sum(state.frequencies) / state.oscillator_count
    reference_spread = sqrt(sum(
        (frequency - mean) ** 2 for frequency in state.frequencies
    ) / state.oscillator_count)

    assert descriptor.phase_order == pytest.approx(reference_order, abs=1e-14)
    assert descriptor.frequency_spread == pytest.approx(
        reference_spread, rel=1e-14,
    )
    assert resonance_coordinate(state, ResonanceSpace(2)) == pytest.approx(
        (reference_order, reference_spread), abs=1e-14,
    )

    projection = ResonanceProjection(
        phase_order_weight=2.0, frequency_spread_weight=-0.5, bias=0.125,
    )
    expected_scalar = 2.0 * reference_order - 0.5 * reference_spread + 0.125
    assert projection.project(descriptor) == pytest.approx(
        expected_scalar, abs=1e-14,
    )
    target = ternary_target_from_scalar(expected_scalar, THRESHOLDS)
    assert ternary_target_from_descriptor(
        descriptor, projection, THRESHOLDS,
    ) is target
    assert ternary_target_from_resonance_state(
        state, projection, THRESHOLDS,
    ) is target


def test_global_phase_and_frequency_offsets_preserve_descriptor_differences():
    phases = (0.15, 0.8, 2.1, 4.0)
    frequencies = (-1.0, -0.2, 0.4, 1.2)
    original = ResonanceState(phases=phases, frequencies=frequencies)
    shifted = ResonanceState(
        phases=tuple(angle + 0.75 for angle in phases),
        frequencies=tuple(frequency + 3.0 for frequency in frequencies),
    )
    a = resonance_descriptor(original)
    b = resonance_descriptor(shifted)

    assert a.phase_order == pytest.approx(b.phase_order, abs=1e-13)
    assert a.frequency_spread == pytest.approx(b.frequency_spread, abs=1e-13)

    projection = ResonanceProjection(0.75, -0.25, bias=0.1)
    assert ternary_target_from_resonance_state(
        original, projection, THRESHOLDS,
    ) is ternary_target_from_resonance_state(
        shifted, projection, THRESHOLDS,
    )


@pytest.mark.parametrize("dimension,error", (
    (0, ValueError),
    (-1, ValueError),
    (True, TypeError),
    (1.5, TypeError),
    ("2", TypeError),
))
def test_space_rejects_invalid_dimension(dimension, error):
    with pytest.raises(error):
        ResonanceSpace(dimension)


@pytest.mark.parametrize("lower,upper,error", (
    ((0.0, 0.0), (0.0, 1.0), ValueError),
    ((0.0, 2.0), (1.0, 1.0), ValueError),
    ((0.0,), (1.0, 1.0), ValueError),
    ((0.0, 0.0), (inf, 1.0), ValueError),
))
def test_window_rejects_invalid_limits(lower, upper, error):
    with pytest.raises(error):
        ResonanceWindow(ResonanceSpace(2), lower, upper)


@pytest.mark.parametrize("coordinate,error", (
    ((0.0,), ValueError),
    ((0.0, 0.0, 0.0, 0.0), ValueError),
    ((0.0, float("nan"), 3.0), ValueError),
    ((0.0, inf, 3.0), ValueError),
))
def test_window_rejects_dimension_mismatch_and_nonfinite_coordinates(
    coordinate, error,
):
    with pytest.raises(error):
        classify_resonance_region(coordinate, WINDOW)


def test_window_classifier_requires_explicit_window_type():
    with pytest.raises(TypeError):
        classify_resonance_region((0.0, 1.0, 3.0), object())


@pytest.mark.parametrize("negative,positive,error", (
    (0.0, 0.0, ValueError),
    (1.0, -1.0, ValueError),
    (float("nan"), 1.0, ValueError),
    (0.0, inf, ValueError),
    (True, 1.0, TypeError),
    (-1.0, "1", TypeError),
))
def test_target_thresholds_reject_unordered_or_nonfinite_values(
    negative, positive, error,
):
    with pytest.raises(error):
        TernaryTargetThresholds(negative, positive)


@pytest.mark.parametrize("bad,error", (
    (float("nan"), ValueError),
    (inf, ValueError),
    (-inf, ValueError),
    (True, TypeError),
    ("0", TypeError),
))
def test_target_rejects_invalid_continuous_scalar(bad, error):
    with pytest.raises(error):
        ternary_target_from_scalar(bad, THRESHOLDS)


@pytest.mark.parametrize("weights,error", (
    ((0.0, 0.0, 0.0), ValueError),
    ((True, 1.0, 0.0), TypeError),
    ((1.0, float("nan"), 0.0), ValueError),
    ((1.0, 0.0, inf), ValueError),
))
def test_projection_rejects_degenerate_or_nonfinite_weights(weights, error):
    with pytest.raises(error):
        ResonanceProjection(*weights)
