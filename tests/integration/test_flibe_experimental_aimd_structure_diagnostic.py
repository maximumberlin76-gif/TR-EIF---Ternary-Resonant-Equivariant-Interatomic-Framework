"""Verify the Fayfar 2024 experimental and AIMD structure diagnostic against Table I."""

import json
import os
import runpy
import subprocess
import sys
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "benchmarks/flibe/experimental_aimd_structure_diagnostic.py"
SOURCE = ROOT / "data/reference/flibe_fayfar_2024_local_structure.json"

# Table I: experimental peak, uncertainty, AIMD peak, uncertainty, AIMD minus experiment (Å).
PEAKS = {
    (510, "F-Be"): (1.51, 0.01, 1.552, 0.001, 0.042),
    (510, "F-F"): (2.47, 0.01, 2.576, 0.004, 0.106),
    (510, "F-Li"): (1.92, 0.02, 1.854, 0.002, -0.066),
    (700, "F-Be"): (1.53, 0.01, 1.548, 0.001, 0.018),
    (700, "F-F"): (2.53, 0.01, 2.585, 0.005, 0.055),
    (700, "F-Li"): (1.95, 0.02, 1.850, 0.002, -0.100),
}


@pytest.fixture(scope="module")
def compare():
    return runpy.run_path(str(SCRIPT))["run_comparison"]


@pytest.fixture(scope="module")
def report(compare):
    return compare()


@pytest.fixture(scope="module")
def source():
    return json.loads(SOURCE.read_bytes())


def _observations(report):
    for row in report["comparisons"]:
        yield row["experimental"]
        yield row["aimd"]
    yield from report["experimental_without_aimd"]
    yield from report["nnmd"]


def test_source_and_diagnostic_scope(report, source):
    assert report["comparison_id"] == "tr-eif.flibe.fayfar-2024.experimental-aimd-structure.v1"
    assert report["status"] == "DIAGNOSTIC_ONLY"
    assert report["selection"] == "EXACT_PAIR_AND_TEMPERATURE"
    assert report["source"] == {
        "dataset_id": source["dataset_id"],
        "source_id": source["source"]["source_id"],
        "doi": "10.1103/PRXEnergy.3.013001",
        "source_location": source["source"]["source_location"],
        "source_file_sha256": sha256(SOURCE.read_bytes()).hexdigest(),
        "normalization": source["observables"]["normalization"],
        "uncertainty_definition": source["observables"]["uncertainty"],
    }
    assert report["counts"] == {
        "source_records": 21,
        "peak_differences": 6,
        "coordination_differences": 1,
        "pressure_matches": 0,
        "unresolved_pressures": 6,
        "experimental_without_aimd": 3,
        "nnmd": 6,
    }


def test_exact_selection_and_separate_nnmd_records(report, source):
    assert [(r["temperature_c"], r["pair"]) for r in report["comparisons"]] == list(PEAKS)
    pairs = set(source["pairs"])
    unpaired = report["experimental_without_aimd"]
    assert {(r["state_id"], r["pair"]) for r in unpaired} == {("n550", p) for p in pairs}
    assert {(r["state_id"], r["pair"]) for r in report["nnmd"]} == {
        (sid, p) for sid in ("m510", "m700") for p in pairs
    }
    records = list(_observations(report))
    assert len(records) == len({r["record_id"] for r in records}) == 21
    assert {r["row_index"] for r in records} == set(range(21))
    assert report["states"].keys() == source["states"].keys()


@pytest.mark.parametrize("temperature,pair", list(PEAKS))
def test_paired_peaks_and_coordination(report, temperature, pair):
    row = next(
        r for r in report["comparisons"] if (r["temperature_c"], r["pair"]) == (temperature, pair)
    )
    exp, aimd = row["experimental"], row["aimd"]
    assert exp["state_id"] == {510: "x510", 700: "n700"}[temperature]
    assert aimd["state_id"] == f"a{temperature}"
    assert exp["pair"] == aimd["pair"] == pair
    assert (row["center"], row["neighbor"]) == (pair.split("-")[1], "F")
    assert row["temperature_k"] == {510: 783.15, 700: 973.15}[temperature]
    assert row["experimental_pressure_pa"] is None
    assert row["aimd_pressure_pa"] == {510: -500_000_000, 700: -300_000_000}[temperature]
    assert row["pressure_match"] is None
    assert row["peak_definition_match"] is False
    peak, u_peak, simulated, u_simulated, delta = PEAKS[temperature, pair]
    assert (exp["first_peak_angstrom"], exp["peak_uncertainty_angstrom"]) == (peak, u_peak)
    assert (aimd["first_peak_angstrom"], aimd["peak_uncertainty_angstrom"]) == (
        simulated,
        u_simulated,
    )
    difference = row["aimd_minus_experimental_first_peak_angstrom"]
    assert difference == delta
    assert Decimal(str(difference)) == Decimal(str(simulated)) - Decimal(str(peak))
    cn = row["aimd_minus_experimental_coordination_number"]
    if (temperature, pair) == (700, "F-Be"):
        assert (exp["coordination_number"], exp["coordination_uncertainty"]) == (3.67, 0.15)
        assert (aimd["coordination_number"], aimd["coordination_uncertainty"]) == (3.99, 0.05)
        assert cn == 0.32
        assert row["coordination_definition_match"] is False
    else:
        assert cn is None
        assert row["coordination_definition_match"] is None


@pytest.mark.parametrize("index", range(21))
def test_observation_traceability(report, source, index):
    obs = next(r for r in _observations(report) if r["row_index"] == index)
    pair, sid, peak, u_peak, cn, u_cn = source["rows"][index]
    name = source["states"][sid]["method"]
    method = source["methods"][name]
    definitions = source["observables"]
    assert obs["record_id"] == f"{source['dataset_id']}/{pair}/{sid}"
    assert (obs["pair"], obs["state_id"], obs["method_id"]) == (pair, sid, name)
    assert (obs["first_peak_angstrom"], obs["peak_uncertainty_angstrom"]) == (peak, u_peak)
    assert (obs["coordination_number"], obs["coordination_uncertainty"]) == (cn, u_cn)
    assert obs["peak_definition"] == method.get("peak_fit", definitions["first_peak_angstrom"])
    expected = method.get("coordination", definitions["coordination_number"])
    assert obs["coordination_definition"] == (None if cn is None else expected)
    limit = source["pairs"][pair]["r_min_angstrom"] if name in ("AIMD", "NNMD") else None
    assert obs["integration_limit_angstrom"] == limit


@pytest.mark.parametrize("sid", ["a510", "a700", "m510", "m700", "n550", "n700", "x510"])
def test_reported_state_and_method(report, source, sid):
    state = report["states"][sid]
    raw = source["states"][sid]
    method = source["methods"][raw["method"]]
    assert state["state_id"] == sid
    assert state["method_id"] == raw["method"]
    assert state["provenance"] == "PRIMARY_SOURCE"
    assert state["physical_state_id"] == "liquid"
    assert state["composition"] == {"lif_fraction": 2 / 3, "bef2_fraction": 1 / 3}
    assert state["composition_basis"] == source["domain"]["composition_basis"]
    assert state["temperature_c"] == raw["temperature_c"]
    assert state["temperature_k"] == raw["temperature_c"] + 273.15
    assert state["pressure_mpa"] == raw["pressure_mpa"]
    assert state["pressure_pa"] == {"a510": -500_000_000, "a700": -300_000_000}.get(sid)
    assert state["cell_edge_angstrom"] == raw.get("cell_edge_angstrom")
    density = raw.get("density_g_ml")
    assert state["density_g_ml"] == density
    assert state["density_kg_m3"] == (None if density is None else density * 1000)
    fields = set().union(*source["methods"].values()) - {"peak_fit", "coordination"}
    for field in sorted(fields):
        assert state[field] == method.get(field), field


@pytest.mark.parametrize("shift", range(1, 21))
def test_row_rotation_preserves_results_and_updates_provenance(
    compare, report, source, tmp_path, shift
):
    rows = source["rows"]
    changed = {**source, "rows": rows[shift:] + rows[:shift]}
    path = tmp_path / SOURCE.name
    path.write_text(json.dumps(changed, sort_keys=True), encoding="utf-8")
    expected = deepcopy(report)
    expected["source"]["source_file_sha256"] = sha256(path.read_bytes()).hexdigest()
    for obs in _observations(expected):
        obs["row_index"] = (obs["row_index"] - shift) % len(rows)
    assert compare(path) == expected


@pytest.mark.parametrize("sid", ["a700", "x510", "n550", "m510"])
def test_reject_altered_input_in_each_group(compare, source, tmp_path, sid):
    changed = deepcopy(source)
    row = next(r for r in changed["rows"] if r[1] == sid)
    row[2] += 0.001
    path = tmp_path / SOURCE.name
    path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError):
        compare(path)


def test_cli_replays_complete_report(report, tmp_path):
    outputs = []
    for seed in ("1", "73"):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONHASHSEED": seed}
        outputs.append(
            subprocess.check_output([sys.executable, str(SCRIPT)], cwd=tmp_path, env=env)
        )
    assert outputs[0] == outputs[1]
    assert json.loads(outputs[0], parse_constant=pytest.fail) == report
