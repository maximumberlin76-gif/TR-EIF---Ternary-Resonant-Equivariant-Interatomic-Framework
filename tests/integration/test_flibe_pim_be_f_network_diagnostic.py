"""Integration checks for the Smith 2020 Be-F network diagnostic."""

import json
import os
import re
import runpy
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace
from decimal import ROUND_DOWN, Decimal, Inexact, Rounded, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import pytest

from tr_eif.flibe import registered_be_f_network_sources as sources

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "benchmarks/flibe/pim_be_f_network_diagnostic.py"
SOURCE = ROOT / "data/reference/flibe_smith_2020_be_f_network.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW, parse_float=str)
CELLS = {r[0]: r[1:] for r in DATA["cells"]["rows"]}
MARKERS = {r[0]: r[1:] for r in DATA["polymer_fractions"]["rows"]}

# Table 2 mole fractions in thousandths and Figure 7 axis coordinates in tenths of a pixel.
LABELS = tuple(
    map(
        int,
        (
            "0 49 99 148 200 250 301 330 350 397 451 500 "
            "507 553 602 652 704 750 801 850 905 952 1000"
        ).split(),
    )
)
AXES = {"F": (2264, 3184), "Be": (7025, 3185)}
TOL = Fraction(1, 2 * 10**28)


@pytest.fixture(scope="module")
def compare():
    return runpy.run_path(str(SCRIPT))["run_comparison"]


@pytest.fixture(scope="module")
def report(compare):
    return compare()


@pytest.fixture(scope="module")
def record():
    return sources.load_flibe_be_f_network_source_record(SOURCE)


def _fixed(value):
    assert isinstance(value, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", value)
    return Fraction(value)


def _cell(report, row):
    return next(c for c in report["derived"]["cells"] if c["table_row"] == row)


def test_source_and_method(report):
    assert report["comparison_id"] == "tr-eif.flibe.smith-2020.be-f-network-diagnostic.v1"
    assert report["source"] == {
        **DATA["source"],
        "dataset_id": DATA["dataset_id"],
        "source_file_sha256": sha256(RAW).hexdigest(),
    }
    for key in ("related_source", "domain", "local_structure"):
        assert report[key] == DATA[key]
    method = deepcopy(DATA["method"])
    method["equilibration"][1]["target_pressure_pa"] = None
    assert report["method"] == method
    assert report["method"]["evidence_kind"] is None
    assert report["domain"]["pressure_pa"] is None
    assert report["method"]["equilibration"][0]["target_pressure_pa"] == 0


def test_table_and_definition(report):
    table = report["cell_table"].copy()
    labels = table.pop("matching_labels")
    assert [_fixed(x) * 1000 for x in labels] == list(LABELS)
    assert table == {k: v for k, v in DATA["cells"].items() if k != "rows"}
    assert report["polymer_fractions"] == {
        k: v for k, v in DATA["polymer_fractions"].items() if k != "rows"
    }
    assert [c["table_row"] for c in report["derived"]["cells"]] == sorted(CELLS)
    assert _cell(report, report["local_structure"]["table_row"])["exact_x_bef2"] == "1/2"


@pytest.mark.parametrize("row", sorted(CELLS))
def test_composition_and_charge(report, row):
    c = _cell(report, row)
    label, f, be, li, total = CELLS[row]
    exact = Fraction(be, li + be)
    assert c["species_counts"] == {"Li": li, "Be": be, "F": f}
    assert c["total_ions"] == total
    assert c["count_sum_minus_total"] == li + be + f - total == 0
    assert c["net_formal_charge_e"] == li + 2 * be - f == 0
    assert c["x_bef2_label"] == label
    assert c["exact_x_bef2"] == str(exact)
    assert abs(_fixed(c["x_bef2_from_counts"]) - exact) <= TOL
    assert abs(_fixed(c["counts_minus_label"]) - (exact - Fraction(label))) <= TOL


@pytest.mark.parametrize("row", sorted(MARKERS))
@pytest.mark.parametrize(("species", "i"), [("F", 0), ("Be", 1)])
def test_marker_reconstruction(report, row, species, i):
    m = _cell(report, row)[species]
    values = MARKERS[row]
    x, y = values[2 * i : 2 * i + 2]
    assert (m["x_px"], m["y_px"]) == (x, y)
    origin, width = AXES[species]
    positions = [origin * 1000 + width * label for label in LABELS]
    expected = Fraction(positions[row - 1], 10000)
    matches = [j for j, p in enumerate(positions, 1) if abs(10000 * x - p) <= 10000]
    assert _fixed(m["expected_x_px"]) == expected
    assert _fixed(m["x_minus_expected_px"]) == x - expected
    assert m["matching_table_rows"] == matches == [row]
    assert m["unique_row_match"] is True

    fraction = Fraction(7996 - 10 * y, 2503)
    registered = Fraction(values[4 + i])
    hundredths = (100 * fraction + Fraction(1, 2)) // 1
    assert _fixed(m["registered_fraction"]) == registered
    assert abs(_fixed(m["fraction_from_y"]) - fraction) <= TOL
    assert abs(_fixed(m["from_y_minus_registered"]) - (fraction - registered)) <= TOL
    assert _fixed(m["rounded_fraction"]) == Fraction(hundredths, 100) == registered
    assert m["rounded_match"] is True


def test_summary(report):
    d = report["derived"]
    assert d["provenance"] == "DERIVED"
    assert d["cell_count"] == d["neutral_cells"] == d["ion_count_matches"] == 7
    assert d["marker_count"] == d["unique_row_matches"] == d["rounded_matches"] == 14
    assert _fixed(d["max_abs_x_residual_px"]) == Fraction(328, 625)
    assert abs(_fixed(d["max_abs_fraction_residual"]) - Fraction(41, 10012)) <= TOL


def _run(monkeypatch, record):
    monkeypatch.setattr(sources, "load_flibe_be_f_network_source_record", lambda path: record)
    return runpy.run_path(str(SCRIPT))["run_comparison"]()


def _change(record, row, **fields):
    points = tuple(replace(p, **fields) if p.table_row == row else p for p in record.points)
    return replace(record, points=points)


@pytest.mark.parametrize(("field", "species"), [("fluorine", "F"), ("beryllium", "Be")])
def test_neighboring_composition(monkeypatch, record, field, species):
    point = next(p for p in record.points if p.table_row == 12)
    marker = getattr(point, field)
    moved = replace(marker, x_px=marker.x_px + 2)
    result = _run(monkeypatch, _change(record, 12, **{field: moved}))
    m = _cell(result, 12)[species]
    assert m["matching_table_rows"] == [13]
    assert m["unique_row_match"] is False
    assert result["derived"]["unique_row_matches"] == 13
    assert result["derived"]["rounded_matches"] == 14


@pytest.mark.parametrize(("offset", "match"), [(1, True), (2, False)])
def test_pixel_tolerance(monkeypatch, record, offset, match):
    marker = record.points[0].fluorine
    moved = replace(marker, x_px=marker.x_px + offset)
    result = _run(monkeypatch, _change(record, 6, fluorine=moved))
    assert _cell(result, 6)["F"]["unique_row_match"] is match


def test_half_up_tie(monkeypatch, record):
    polymer = record.polymer_fractions
    axes = replace(polymer.digitization, y_px_at_0_and_1=(Decimal(800), Decimal(600)))
    changed = replace(record, polymer_fractions=replace(polymer, digitization=axes))
    marker = replace(record.points[0].fluorine, y_px=791)
    result = _run(monkeypatch, _change(changed, 6, fluorine=marker))
    m = _cell(result, 6)["F"]
    assert _fixed(m["fraction_from_y"]) == Fraction(45, 1000)
    assert m["rounded_fraction"] == "0.05"
    assert m["rounded_match"] is False


def test_charge_and_inventory_residuals(monkeypatch, record):
    point = record.points[0]
    result = _run(monkeypatch, _change(record, 6, f_count=point.f_count + 1))
    assert _cell(result, 6)["net_formal_charge_e"] == -1
    assert _cell(result, 6)["count_sum_minus_total"] == 1
    assert result["derived"]["neutral_cells"] == result["derived"]["ion_count_matches"] == 6


@pytest.mark.parametrize("case", ["label", "horizontal", "vertical"])
def test_invalid_calibration_or_label(monkeypatch, record, case):
    if case == "label":
        changed = _change(record, 6, x_bef2_label=Decimal("0.251"))
    else:
        polymer = record.polymer_fractions
        key = "x_px_at_0_and_1_F" if case == "horizontal" else "y_px_at_0_and_1"
        axes = replace(polymer.digitization, **{key: (Decimal(1), Decimal(1))})
        changed = replace(record, polymer_fractions=replace(polymer, digitization=axes))
    with pytest.raises(ValueError):
        _run(monkeypatch, changed)


def test_decimal_context(compare, report):
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = ROUND_DOWN
        ctx.traps[Inexact] = ctx.traps[Rounded] = True
        assert compare(str(SOURCE)) == report
        assert ctx.prec == 2 and ctx.rounding == ROUND_DOWN
        assert ctx.traps[Inexact] and ctx.traps[Rounded]


def test_reordered_source(compare, report, tmp_path):
    data = json.loads(RAW, object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    data["cells"]["rows"].reverse()
    rows = data["polymer_fractions"]["rows"]
    rows.append(rows.pop(0))
    path = tmp_path / SOURCE.name
    path.write_text(json.dumps(data, indent=3), encoding="utf-8")
    expected = deepcopy(report)
    expected["source"]["source_file_sha256"] = sha256(path.read_bytes()).hexdigest()
    assert compare(path) == expected
    rows[0][-1] = 0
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
