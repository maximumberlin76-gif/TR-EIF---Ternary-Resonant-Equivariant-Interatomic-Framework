
"""Integration qualification of the executable TR-EIF hybrid computation.

Run the committed example as a standalone process and inspect its underlying
reference steps. Verify active-neutral routing, retained pending targets,
separate phase/ternary/mechanical clocks, the potential-energy boundary
ledger, deterministic JSON replay, and E(3) covariance of Cartesian results.
"""

from __future__ import annotations

import importlib.util
import json
from math import fsum, isfinite
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tr_eif.ternary import TernaryState


ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples/tr_eif_hybrid_execution.py"
EXAMPLE_ID = "tr-eif.hybrid-resonance-ternary-interatomic-md.v1"
MD_DT = 1.0e-4
PHASE_DT = 0.2
CHECKS = {
    "opposite_request_is_explicit",
    "active_neutral_entry",
    "pending_retained_after_entry",
    "neutral_hold_is_active_state_retention",
    "separate_neutral_exit",
    "no_direct_opposite_commits",
    "mechanical_clock",
    "resonance_clock",
    "ternary_event_clock",
    "energy_boundary_finite",
    "e3_energy_and_cartesian_covariance",
}


def _execute() -> tuple[dict[str, object], bytes]:
    """Capture a fresh invocation using the checked-out source tree."""
    assert EXAMPLE.is_file()
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(ROOT / "src"), environment.get("PYTHONPATH", ""))
        if part
    )
    process = subprocess.run(
        [sys.executable, str(EXAMPLE)],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        timeout=90,
        check=False,
    )
    assert process.returncode == 0, process.stderr.decode(
        "utf-8", errors="replace"
    )
    assert process.stderr == b""
    result = json.loads(process.stdout)
    assert isinstance(result, dict)
    return result, process.stdout


@pytest.fixture(scope="module")
def report() -> dict[str, object]:
    return _execute()[0]


@pytest.fixture(scope="module")
def example_module():
    """Load the committed example without running its command-line entry point."""
    spec = importlib.util.spec_from_file_location(
        "tr_eif_hybrid_example_for_test", EXAMPLE
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def paired_execution(example_module):
    initial, steps = example_module._execute()
    rotated_initial, rotated_steps = example_module._execute(
        example_module.TRANSFORMATION
    )
    return initial, steps, rotated_initial, rotated_steps


def test_executable_identity_and_invariant_inventory(report):
    assert report["example_id"] == EXAMPLE_ID
    assert report["status"] == "PASS"
    assert report["model"] == "ReferenceEnergyModel"
    assert report["geometry"] == "three-node-nonperiodic-analytic-fixture"
    assert report["operator_order"] == (
        "phase -> ternary request -> retained execution -> mechanics"
    )
    assert report["initial_retained_states"] == [-1, -1, -1]
    assert len(report["records"]) == 3
    assert set(report["checks"]) == CHECKS
    assert all(value is True for value in report["checks"].values())


def test_opposite_request_routes_through_held_active_neutral(report):
    records = report["records"]
    assert [item["requested_target"] for item in records] == [1, 1, 1]
    assert [item["retained_states"] for item in records] == [
        [0, 0, 0],
        [0, 0, 0],
        [1, 1, 1],
    ]
    assert [item["pending_targets"] for item in records] == [
        [1, 1, 1],
        [1, 1, 1],
        [None, None, None],
    ]
    assert [item["committed_ternary_legs"] for item in records] == [3, 0, 3]
    assert all(
        state in (-1, 0, 1)
        for item in records
        for state in item["retained_states"]
    )


def test_three_execution_clocks_remain_independent(report):
    records = report["records"]
    assert [row["interval"] for row in records] == [1, 2, 3]
    assert [row["mechanical_step"] for row in records] == [1, 2, 3]
    assert [row["ternary_event_count"] for row in records] == [1, 2, 3]
    assert [row["resonance_step_count"] for row in records] == [1, 1, 1]
    for index, row in enumerate(records, 1):
        assert row["mechanical_time"] == pytest.approx(
            index * MD_DT, abs=1e-14
        )
        assert row["resonance_time"] == pytest.approx(
            PHASE_DT, abs=1e-14
        )
        assert 0.0 <= row["phase_order"] <= 1.0
        assert row["frequency_spread"] >= 0.0
    assert [row["phase_order"] for row in records] == [
        records[0]["phase_order"]
    ] * 3
    assert [row["frequency_spread"] for row in records] == [
        records[0]["frequency_spread"]
    ] * 3


@pytest.mark.parametrize("index", (0, 1, 2))
def test_energy_ledger_reconstructs_both_boundaries(report, index):
    row = report["records"][index]
    before = row["energy_before_events"]
    after_events = row["energy_after_events"]
    after_mechanics = row["energy_after_mechanics"]
    assert all(isfinite(v) for v in (
        before, after_events, after_mechanics
    ))
    assert row["event_potential_energy_change"] == pytest.approx(
        after_events - before, rel=1e-11, abs=1e-11,
    )
    assert row["mechanical_potential_energy_change"] == pytest.approx(
        after_mechanics - after_events, rel=1e-11, abs=1e-11,
    )
    if index:
        assert before == pytest.approx(
            report["records"][index - 1]["energy_after_mechanics"],
            rel=1e-11,
            abs=1e-11,
        )
    if index == 1:
        assert row["event_potential_energy_change"] == pytest.approx(
            0.0, abs=1e-12
        )


def test_event_and_mechanical_energy_changes_telescope(report):
    records = report["records"]
    total_change = fsum(
        fsum((
            item["event_potential_energy_change"],
            item["mechanical_potential_energy_change"],
        ))
        for item in records
    )
    endpoint_change = (
        records[-1]["energy_after_mechanics"]
        - records[0]["energy_before_events"]
    )
    assert total_change == pytest.approx(
        endpoint_change, rel=1e-11, abs=1e-11
    )
    assert records[0]["event_potential_energy_change"] != 0.0
    assert records[2]["event_potential_energy_change"] != 0.0


def test_committed_route_legs_are_explicit(paired_execution):
    initial, steps, _, _ = paired_execution
    assert initial.ternary_execution.retained_states == (
        TernaryState.NEGATIVE,
    ) * 3
    expected_legs = (
        (TernaryState.NEGATIVE, TernaryState.NEUTRAL),
        None,
        (TernaryState.NEUTRAL, TernaryState.POSITIVE),
    )
    for step, expected in zip(steps, expected_legs, strict=True):
        assert step.ternary_update is not None
        observed = tuple(
            None if node.route is None else (
                node.route.transition.source,
                node.route.transition.target,
            )
            for node in step.ternary_update.execution.node_steps
        )
        assert observed == (expected,) * 3
        assert step.requested_targets == (TernaryState.POSITIVE,) * 3
        assert step.mechanical_update is not None
    assert (
        steps[1].current.ternary_execution
        == steps[0].current.ternary_execution
    )


def test_e3_energy_and_cartesian_covariance_at_each_step(
    paired_execution, example_module,
):
    original, steps, rotated_initial, rotated_steps = paired_execution
    transformation = example_module.TRANSFORMATION
    for p, q in zip(
        original.md_state.configuration.positions,
        rotated_initial.md_state.configuration.positions,
        strict=True,
    ):
        assert q == pytest.approx(
            transformation.transform_position(p), abs=1e-12
        )
    for normal, transformed in zip(steps, rotated_steps, strict=True):
        assert (
            normal.current.ternary_execution
            == transformed.current.ternary_execution
        )
        assert (
            normal.current.resonance_state
            == transformed.current.resonance_state
        )
        for field in (
            "energy_before_events",
            "energy_after_events",
            "energy_after_mechanics",
        ):
            assert getattr(
                transformed, field
            ).total_energy == pytest.approx(
                getattr(normal, field).total_energy,
                rel=1e-10,
                abs=1e-10,
            )
        for field in ("positions", "velocities"):
            a = (
                normal.current.md_state.configuration.positions
                if field == "positions"
                else normal.current.md_state.velocities
            )
            b = (
                transformed.current.md_state.configuration.positions
                if field == "positions"
                else transformed.current.md_state.velocities
            )
            apply = (
                transformation.transform_position
                if field == "positions"
                else transformation.transform_vector
            )
            for source, observed in zip(a, b, strict=True):
                assert observed == pytest.approx(
                    apply(source), rel=1e-8, abs=1e-8
                )
        for field in ("forces_before", "forces_after"):
            first = getattr(normal.mechanical_update, field)
            second = getattr(transformed.mechanical_update, field)
            for a, b in zip(first.forces, second.forces, strict=True):
                assert b == pytest.approx(
                    transformation.transform_vector(a), abs=1e-6
                )


def test_record_values_match_executed_states(report, paired_execution):
    _, steps, _, _ = paired_execution
    for row, step in zip(report["records"], steps, strict=True):
        assert row["retained_states"] == [
            int(state)
            for state in step.current.ternary_execution.retained_states
        ]
        assert row["pending_targets"] == [
            None if node.pending_target is None
            else int(node.pending_target)
            for node in step.current.ternary_execution.states
        ]
        assert row["mechanical_step"] == step.current.md_state.step
        assert row["resonance_step_count"] == (
            step.current.resonance_step_count
        )
        assert row["ternary_event_count"] == (
            step.current.ternary_event_count
        )
        assert row["energy_after_mechanics"] == pytest.approx(
            step.energy_after_mechanics.total_energy,
            rel=0,
            abs=1e-12,
        )


def test_exact_byte_replay_and_canonical_json():
    first, raw_first = _execute()
    second, raw_second = _execute()
    assert first == second
    assert raw_first == raw_second
    assert raw_first.decode("utf-8") == json.dumps(
        first, indent=2, sort_keys=True, allow_nan=False
    ) + "\n"
