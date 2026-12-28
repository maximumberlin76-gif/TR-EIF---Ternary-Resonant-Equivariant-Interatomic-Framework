"""Integration checks for the Gardner 2025 solid FLiBe diffraction diagnostic."""

import json
import os
import re
import runpy
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace
from decimal import ROUND_DOWN, Inexact, Rounded, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import pytest

from tr_eif.flibe import registered_solid_diffraction_sources as sources

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "benchmarks/flibe/experimental_solid_diffraction_diagnostic.py"
SOURCE = ROOT / "data/reference/flibe_gardner_2025_solid_diffraction.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW, parse_float=str)


@pytest.fixture(scope="module")
def compare():
    return runpy.run_path(str(SCRIPT))["run_comparison"]


@pytest.fixture(scope="module")
def report(compare):
    return compare()


@pytest.fixture(scope="module")
def record():
    return sources.load_flibe_solid_diffraction_source_record(SOURCE)


def _fixed(value):
    assert isinstance(value, str) and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value)
    return Fraction(value)


def test_source_and_domain(report):
    assert report["comparison_id"] == "tr-eif.flibe.gardner-2025.solid-diffraction-diagnostic.v1"
    assert report["source"] == {
        **DATA["source"],
        "dataset_id": DATA["dataset_id"],
        "source_file_sha256": sha256(RAW).hexdigest(),
    }
    assert report["domain"] == DATA["domain"]
    assert report["methods"] == [
        {"method_id": key, **DATA["methods"][key]} for key in ("ND", "XRD")
    ]
    assert report["derived"]["provenance"] == "DERIVED"


@pytest.mark.parametrize(
    "section", ["unit_cell_model", "thermal_strain", "anisotropy", "melting_volume_change"]
)
def test_registered_sections(report, section):
    assert report["registered"][section] == DATA[section]


def test_density_inputs(report):
    basis = DATA["solid_density_calculation"].copy()
    basis.update(basis.pop("assumptions"))
    assert report["registered"]["solid_density_calculation"] == basis
    fit = deepcopy(DATA["density_relation"])
    for key in ("intercept", "slope"):
        for field in ("value", "uncertainty"):
            fit[key][field] = str(fit[key][field])
    assert report["registered"]["density_relation"] == fit
    assert fit["temperature_min_c"] is None
    assert fit["coefficient_covariance"] is None
    assert report["registered"]["thermal_strain"]["reference_temperature_c"] == 20


def test_unit_cell_counts(report):
    cell = report["derived"]["unit_cell"]
    assert cell["atoms_per_formula_unit"] == {"Li": 2, "Be": 1, "F": 4}
    assert cell["formula_units_per_cell"] == 18
    assert cell["atoms_per_cell"] == {"Li": 36, "Be": 18, "F": 72}
    assert sum(cell["atoms_per_cell"].values()) == DATA["unit_cell_model"]["atom_count"]


def test_expansion_ratio_and_melting_bound(report):
    derived = report["derived"]
    excess = DATA["anisotropy"]["c_axis_expansion_excess_relative_to_a_percent"]
    assert _fixed(derived["c_to_a_thermal_expansion_ratio"]) == 1 + Fraction(excess, 100)
    bound = derived["melting_volume_expansion_fraction"]
    original = DATA["melting_volume_change"]["volume_expansion"]
    assert bound["operator"] == original["operator"] == "<"
    assert bound["unit"] == "1"
    assert _fixed(bound["value"]) == Fraction(original["value"], 100)


@pytest.mark.parametrize("key", ["intercept", "slope"])
def test_coefficient_reconstruction(report, key):
    result = report["derived"]["density_at_upper_limit"][key]
    source = DATA["density_relation"][key]
    assert result["source_notation"] == source["source_notation"]
    assert result["unit"] == source["unit"]
    for field in ("value", "uncertainty"):
        assert _fixed(result[field]) == Fraction(source[field])
        assert _fixed(result[f"{field}_minus_registered"]) == 0


def test_upper_limit_density(report):
    result = report["derived"]["density_at_upper_limit"]
    temperature = DATA["density_relation"]["temperature_max_c"]
    assert result["provenance"] == "DERIVED"
    assert result["temperature_c"] == temperature == 459
    assert _fixed(result["temperature_k"]) == temperature + Fraction(27315, 100)
    term = Fraction(-115, 1000) * temperature
    assert _fixed(result["slope_times_temperature_kg_m3"]) == term
    assert _fixed(result["from_notation_kg_m3"]) == 2182 + term
    assert _fixed(result["from_loader_kg_m3"]) == 2182 + term
    assert _fixed(result["notation_minus_loader_kg_m3"]) == 0


def _with_record(monkeypatch, record):
    monkeypatch.setattr(sources, "load_flibe_solid_diffraction_source_record", lambda path: record)
    return runpy.run_path(str(SCRIPT))["run_comparison"]()


@pytest.mark.parametrize("temperature", [459, 400])
def test_signed_differences(monkeypatch, record, temperature):
    """Vary the printed notation while keeping the numeric coefficients fixed."""
    fit = record.density_relation
    changed = replace(
        fit,
        temperature_max_c=temperature,
        intercept=replace(fit.intercept, source_notation="2183(4)"),
        slope=replace(fit.slope, source_notation="-0.117(1)"),
    )
    report = _with_record(monkeypatch, replace(record, density_relation=changed))
    result = report["derived"]["density_at_upper_limit"]
    assert _fixed(result["intercept"]["value_minus_registered"]) == 1
    assert _fixed(result["intercept"]["uncertainty_minus_registered"]) == 1
    assert _fixed(result["slope"]["value_minus_registered"]) == Fraction(-2, 1000)
    assert _fixed(result["slope"]["uncertainty_minus_registered"]) == Fraction(-1, 1000)
    printed = 2183 - Fraction(117 * temperature, 1000)
    loaded = 2182 - Fraction(115 * temperature, 1000)
    assert result["temperature_c"] == temperature
    assert _fixed(result["from_notation_kg_m3"]) == printed
    assert _fixed(result["from_loader_kg_m3"]) == loaded
    assert _fixed(result["notation_minus_loader_kg_m3"]) == printed - loaded


@pytest.mark.parametrize("case", ["cell", "notation", "unit"])
def test_inconsistent_record(monkeypatch, record, case):
    if case == "cell":
        record = replace(record, unit_cell_model=replace(record.unit_cell_model, atom_count=127))
    elif case == "notation":
        fit = record.density_relation
        slope = replace(fit.slope, source_notation="-0.115(2)x")
        record = replace(record, density_relation=replace(fit, slope=slope))
    else:
        melt = record.melting_volume_change
        bound = replace(melt.volume_expansion, unit="1")
        record = replace(record, melting_volume_change=replace(melt, volume_expansion=bound))
    with pytest.raises(ValueError):
        _with_record(monkeypatch, record)


def test_decimal_context_isolation(compare, report):
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = ROUND_DOWN
        ctx.traps[Inexact] = ctx.traps[Rounded] = True
        assert compare(str(SOURCE)) == report
        assert ctx.prec == 2 and ctx.rounding == ROUND_DOWN
        assert ctx.traps[Inexact] and ctx.traps[Rounded]


def test_reformatted_source(compare, report, tmp_path):
    data = json.loads(RAW, object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    path = tmp_path / SOURCE.name
    path.write_bytes(json.dumps(data, indent=3).replace("\n", "\r\n").encode())
    expected = deepcopy(report)
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest != expected["source"]["source_file_sha256"]
    expected["source"]["source_file_sha256"] = digest
    assert compare(path) == expected


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("domain.physical_state_id", "liquid"),
        ("unit_cell_model.atom_count", 125),
        ("thermal_strain.reference_temperature_c", 25),
        ("density_relation.temperature_min_c", 20),
        ("density_relation.slope.value", 0.115),
        ("melting_volume_change.volume_expansion.operator", "<="),
    ],
)
def test_changed_source(compare, tmp_path, field, value):
    data = json.loads(RAW)
    parent = data
    *keys, key = field.split(".")
    for name in keys:
        parent = parent[name]
    assert parent[key] != value
    parent[key] = value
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
