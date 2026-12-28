"""Check the Fu 2023 FLiBe HT-NMR diagnostic against Tables S1-S6."""

import json
import os
import re
import runpy
import subprocess
import sys
from copy import deepcopy
from decimal import ROUND_DOWN, Inexact, Rounded, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "benchmarks/flibe/experimental_nmr_shift_diagnostic.py"
SOURCE = ROOT / "data/reference/flibe_fu_2023_ht_nmr.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW, parse_float=Fraction)
STATES = sorted(DATA["states"], key=lambda key: DATA["states"][key]["bef2_percent"])
DIGITS = {"19F": 3, "9Be": 5}


@pytest.fixture(scope="module")
def compare():
    return runpy.run_path(str(SCRIPT))["run_comparison"]


@pytest.fixture(scope="module")
def report(compare):
    return compare()


def _fixed(value):
    assert isinstance(value, str) and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value)
    return Fraction(value)


def _weighted(shifts, integrals):
    return sum(s * w for s, w in zip(shifts, integrals, strict=True))


def _spectrum(report, state, nucleus):
    return report["nuclei"][nucleus]["spectra"][STATES.index(state)]


def test_source_and_processing(report):
    assert report["comparison_id"] == "tr-eif.flibe.fu-2023.ht-nmr-shifts.v1"
    source = report["source"]
    assert source["dataset_id"] == DATA["dataset_id"]
    assert source["source_file_sha256"] == sha256(RAW).hexdigest()
    for key in ("source_id", "doi", "source_location", "supplement_url", "publication_license"):
        assert source[key] == DATA["source"][key]
    assert report["states"].keys() == DATA["states"].keys()
    assert report["nuclei"].keys() == DIGITS.keys()
    assert report["counts"] == {
        "states": 8,
        "spectra": 16,
        "signals": 64,
        "nonunit_integral_sums": 6,
    }
    processing = report["processing"]
    assert processing["formula"] == "sum(shift_ppm * integral)"
    assert processing["difference_ppm"] == "weighted_shift_ppm - reported_average_ppm"
    assert processing["rounding"] == "ROUND_HALF_UP"
    for key in ("integral_renormalization", "interpolation", "digitization"):
        assert processing[key] is DATA["observables"][key] is False


@pytest.mark.parametrize("key", STATES)
def test_state_coordinates_and_method(report, key):
    state = report["states"][key]
    coords = DATA["states"][key]
    assert state["state_id"] == key
    assert state["bef2_percent"] == coords["bef2_percent"]
    assert state["temperature_c"] == coords["temperature_c"]
    assert state["temperature_k"] == coords["temperature_c"] + 273.15
    assert state["pressure_pa"] is None
    for field in ("physical_state_id", "composition_basis"):
        assert state[field] == DATA["domain"][field]
    for field, value in DATA["method"].items():
        if field != "signal_order":
            assert state[field] == value


@pytest.mark.parametrize("nucleus", tuple(DIGITS))
def test_calibration_and_difference_statistics(report, nucleus):
    group = report["nuclei"][nucleus]
    for field, value in DATA["nuclei"][nucleus].items():
        actual = group[field]
        assert (actual if isinstance(value, str) else _fixed(actual)) == value
    assert _fixed(group["rounding_quantum_ppm"]) == Fraction(1, 10 ** DIGITS[nucleus])
    assert [r["state_id"] for r in group["spectra"]] == STATES
    differences = [
        _weighted(shifts, weights) - average
        for _, name, shifts, weights, average in DATA["rows"]
        if name == nucleus
    ]
    n = len(differences)
    assert group["spectrum_count"] == group["rounded_match_count"] == n == 8
    assert _fixed(group["mean_difference_ppm"]) == sum(differences) / n
    assert _fixed(group["mean_absolute_difference_ppm"]) == sum(map(abs, differences)) / n
    assert _fixed(group["max_absolute_difference_ppm"]) == max(map(abs, differences))


@pytest.mark.parametrize("index", range(16))
@pytest.mark.parametrize("signal", range(4))
def test_signal_contribution(report, index, signal):
    state, nucleus, shifts, weights, _ = DATA["rows"][index]
    component = _spectrum(report, state, nucleus)["components"][signal]
    assert component["signal"] == DATA["method"]["signal_order"][signal]
    assert _fixed(component["shift_ppm"]) == shifts[signal]
    assert _fixed(component["integral"]) == weights[signal]
    assert _fixed(component["contribution_ppm"]) == shifts[signal] * weights[signal]


@pytest.mark.parametrize("index", range(16))
def test_unrounded_and_tabulated_shifts(report, index):
    state, nucleus, shifts, weights, average = DATA["rows"][index]
    row = _spectrum(report, state, nucleus)
    assert row["record_id"] == f"{DATA['dataset_id']}/{state}/{nucleus}"
    assert (row["row_index"], row["state_id"], row["nucleus"]) == (index, state, nucleus)
    assert len(row["components"]) == 4
    assert row["tabulated_shift_uncertainty_ppm"] is None
    assert row["tabulated_integral_uncertainty"] is None
    assert _fixed(row["integral_sum"]) == sum(weights)
    total = _weighted(shifts, weights)
    assert _fixed(row["weighted_shift_ppm"]) == total
    assert _fixed(row["reported_average_ppm"]) == average
    assert _fixed(row["weighted_minus_reported_ppm"]) == total - average

    # Round the magnitude in integer units of the last table digit.
    scale = 10 ** DIGITS[nucleus]
    units = int(abs(total) * scale + Fraction(1, 2))
    rounded = Fraction(-units if total < 0 else units, scale)
    value = row["rounded_weighted_shift_ppm"]
    assert _fixed(value) == rounded == average
    assert len(value.partition(".")[2]) == DIGITS[nucleus]
    assert row["rounded_matches_reported"] is True


def test_decimal_context_isolation(compare, report):
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = ROUND_DOWN
        ctx.traps[Inexact] = ctx.traps[Rounded] = True
        assert compare(str(SOURCE)) == report
        assert ctx.prec == 2 and ctx.rounding == ROUND_DOWN
        assert ctx.traps[Inexact] and ctx.traps[Rounded]


@pytest.mark.parametrize("offset", range(16))
def test_row_order_and_file_identity(compare, report, tmp_path, offset):
    data = json.loads(RAW)
    rows = data["rows"]
    data["rows"] = rows[offset:] + rows[:offset]
    path = tmp_path / SOURCE.name
    path.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    expected = deepcopy(report)
    expected["source"]["source_file_sha256"] = sha256(path.read_bytes()).hexdigest()
    for group in expected["nuclei"].values():
        for row in group["spectra"]:
            row["row_index"] = (row["row_index"] - offset) % len(rows)
    assert compare(path) == expected


@pytest.mark.parametrize("nucleus", tuple(DIGITS))
@pytest.mark.parametrize("column", [2, 3, 4], ids=["shift", "integral", "average"])
def test_changed_spectrum(compare, tmp_path, nucleus, column):
    data = json.loads(RAW)
    row = next(r for r in data["rows"] if r[1] == nucleus)
    if column == 4:
        row[column] += 0.000001
    else:
        row[column][0] += 0.000001
    path = tmp_path / SOURCE.name
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        compare(path)


def test_cli_replay(report, tmp_path):
    outputs = []
    for seed in ("1", "73"):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONHASHSEED": seed}
        outputs.append(
            subprocess.check_output([sys.executable, str(SCRIPT)], cwd=tmp_path, env=env)
        )
    assert outputs[0] == outputs[1]
    assert json.loads(outputs[0], parse_constant=pytest.fail) == report
