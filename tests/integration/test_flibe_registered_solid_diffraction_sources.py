"""Integration checks for the Gardner 2025 solid FLiBe diffraction loader."""

import json
import subprocess
import sys
from dataclasses import FrozenInstanceError, asdict, replace
from decimal import Decimal, Inexact, localcontext
from hashlib import sha256
from pathlib import Path

import pytest

from tr_eif.flibe.composition import stoichiometric_flibe_composition
from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.registered_solid_diffraction_sources import (
    FLiBeRegisteredSolidDiffractionRecord,
)
from tr_eif.flibe.registered_solid_diffraction_sources import (
    load_flibe_solid_diffraction_source_record as load,
)
from tr_eif.flibe.units import FLiBeUnit, ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_gardner_2025_solid_diffraction.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW, parse_float=Decimal)
TEXT = json.dumps(json.loads(RAW))


@pytest.fixture(scope="module")
def record():
    return load(SOURCE)


def test_source_and_domain(record):
    assert isinstance(record, FLiBeRegisteredSolidDiffractionRecord)
    assert record == load(str(SOURCE))
    assert record.dataset_id == DATA["dataset_id"]
    assert record.source_file_sha256 == sha256(RAW).hexdigest()
    for key, value in DATA["source"].items():
        assert getattr(record, key) == value
    domain = DATA["domain"]
    for key in ("material", "formula", "physical_state_id", "temperature_unit", "pressure_pa"):
        assert getattr(record, key) == domain[key]
    ratio = domain["reported_formula_unit_ratio"]
    assert record.reported_formula_unit_ratio == (ratio["LiF"], ratio["BeF2"])
    assert record.composition == stoichiometric_flibe_composition()
    assert record.pressure_pa is None


def test_diffraction_and_strain(record):
    assert tuple(m.method_id for m in record.methods) == ("ND", "XRD")
    for method in record.methods:
        expected = DATA["methods"][method.method_id]
        assert asdict(method) == {"method_id": method.method_id, **expected}
        assert method.evidence_kind is FLiBeEvidenceKind.EXPERIMENTAL
        assert method.provenance is ParameterProvenance.PRIMARY_SOURCE
    assert asdict(record.unit_cell_model) == DATA["unit_cell_model"]
    assert asdict(record.anisotropy) == DATA["anisotropy"]
    assert record.anisotropy.provenance is ParameterProvenance.PRIMARY_SOURCE
    strain = DATA["thermal_strain"]
    assert asdict(record.thermal_strain) == {
        **strain,
        "method_ids": tuple(strain["method_ids"]),
        "quantities": tuple(strain["quantities"]),
    }


def test_density_basis(record):
    expected = DATA["solid_density_calculation"].copy()
    expected.update(expected.pop("assumptions"))
    expected["molar_volume_method_ids"] = tuple(expected["molar_volume_method_ids"])
    calc = record.solid_density_calculation
    assert asdict(calc) == expected
    assert calc.provenance is ParameterProvenance.DERIVED
    assert isinstance(calc.bef2_mole_fraction, Decimal)
    assert isinstance(calc.mixture_molar_mass_g_mol, Decimal)
    assert calc.bef2_mole_fraction == Decimal("0.3333")


def test_density_relation(record):
    fit = record.density_relation
    assert asdict(fit) == DATA["density_relation"]
    assert fit.value_unit is FLiBeUnit.KILOGRAM_PER_CUBIC_METER
    assert fit.coefficient_provenance is ParameterProvenance.PRIMARY_SOURCE
    assert fit.evaluation_provenance is ParameterProvenance.DERIVED
    assert fit.temperature_min_c is None
    assert fit.coefficient_covariance is None
    assert record.thermal_strain.reference_temperature_c == 20
    for coefficient in (fit.intercept, fit.slope):
        assert isinstance(coefficient.value, Decimal)
        assert isinstance(coefficient.uncertainty, Decimal)


def test_upper_limit_density_and_decimal_context():
    with localcontext() as ctx:
        ctx.prec = 3
        ctx.traps[Inexact] = True
        fit = load(SOURCE).density_relation
        assert fit.temperature_max_c == 459
        density = fit.density_at_upper_limit_kg_m3
        assert isinstance(density, Decimal)
        assert density == Decimal("2129.215")
        assert replace(fit, temperature_max_c=400).density_at_upper_limit_kg_m3 == 2136
        assert ctx.prec == 3 and ctx.traps[Inexact]


def test_melting_image_bound(record):
    melt = record.melting_volume_change
    expected = DATA["melting_volume_change"]
    assert asdict(melt) == {
        **expected,
        "imaging_temperature_range_c": tuple(expected["imaging_temperature_range_c"]),
    }
    assert melt.initial_state_id == record.physical_state_id == "solid"
    assert melt.final_state_id == "liquid"
    assert melt.volume_expansion.operator == "<"


def test_immutable_record(record):
    assert isinstance(record.methods, tuple)
    with pytest.raises(FrozenInstanceError):
        record.pressure_pa = 0
    with pytest.raises(FrozenInstanceError):
        record.methods[0].name = "XRD"
    with pytest.raises(FrozenInstanceError):
        record.density_relation.slope.value = Decimal(0)
    with pytest.raises(FrozenInstanceError):
        record.melting_volume_change.volume_expansion.operator = "<="


def test_reformatted_source(record, tmp_path):
    reordered = json.loads(RAW, object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    path = tmp_path / SOURCE.name
    path.write_bytes(json.dumps(reordered, indent=3).replace("\n", "\r\n").encode())
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest != record.source_file_sha256
    assert load(path) == replace(record, source_file_sha256=digest)


def test_fresh_process_replay(record):
    script = """
import json
import sys
from dataclasses import asdict
from tr_eif.flibe import registered_solid_diffraction_sources as diffraction
record = diffraction.load_flibe_solid_diffraction_source_record(sys.argv[1])
print(json.dumps(asdict(record), default=str, sort_keys=True))
"""
    actual = subprocess.check_output(
        [sys.executable, "-c", script, str(SOURCE)], cwd=ROOT / "src", text=True
    )
    assert actual.strip() == json.dumps(asdict(record), default=str, sort_keys=True)


def _reject(tmp_path, payload):
    path = tmp_path / SOURCE.name
    path.write_bytes(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
    with pytest.raises(ValueError):
        load(path)


def _leaves(value, path=()):
    if isinstance(value, (dict, list)):
        items = value.items() if isinstance(value, dict) else enumerate(value)
        for key, child in items:
            yield from _leaves(child, (*path, key))
    else:
        yield path


@pytest.mark.parametrize("path", list(_leaves(DATA)), ids=lambda p: ".".join(map(str, p)))
def test_changed_source_value(tmp_path, path):
    data = json.loads(RAW)
    parent = data
    for key in path[:-1]:
        parent = parent[key]
    old = parent[path[-1]]
    if isinstance(old, str):
        new = old + "!"
    elif old is None:
        new = 0
    else:
        new = old + 1
    parent[path[-1]] = new
    _reject(tmp_path, data)


@pytest.mark.parametrize("key", tuple(DATA))
def test_missing_section(tmp_path, key):
    data = json.loads(RAW)
    del data[key]
    _reject(tmp_path, data)


def test_extra_field(tmp_path):
    data = json.loads(RAW)
    data["density_relation"]["temperature_min_k"] = 293.15
    _reject(tmp_path, data)


def test_reversed_imaging_range(tmp_path):
    data = json.loads(RAW)
    data["melting_volume_change"]["imaging_temperature_range_c"].reverse()
    _reject(tmp_path, data)


def test_boolean_formula_amount(tmp_path):
    data = json.loads(RAW)
    data["domain"]["reported_formula_unit_ratio"]["BeF2"] = True
    _reject(tmp_path, data)


@pytest.mark.parametrize("key", ["dataset_id", "atom_count", "value", "operator"])
def test_duplicate_json_key(tmp_path, key):
    marker = f'"{key}":'
    assert marker in TEXT
    _reject(tmp_path, TEXT.replace(marker, marker + "null," + marker, 1).encode())


@pytest.mark.parametrize(
    "token",
    [
        "NaN",
        "Infinity",
        "-Infinity",
        "1e4000",
        "1e-500",
        "1e9999999999999999999999",
        "-0.115000000000000000001",
        '"-0.115"',
        "null",
        "true",
    ],
)
def test_invalid_slope(tmp_path, token):
    marker = '"value": -0.115'
    assert marker in TEXT
    _reject(tmp_path, TEXT.replace(marker, f'"value": {token}', 1).encode())


@pytest.mark.parametrize("payload", [b"null", b"[]", b"{}", b'{"source":', b"\xff", RAW + b"{}"])
def test_invalid_document(tmp_path, payload):
    _reject(tmp_path, payload)


@pytest.mark.parametrize("value", [None, False, 4, {}, [], b"source.json"])
def test_invalid_path_type(value):
    with pytest.raises(TypeError):
        load(value)


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path / SOURCE.name)
