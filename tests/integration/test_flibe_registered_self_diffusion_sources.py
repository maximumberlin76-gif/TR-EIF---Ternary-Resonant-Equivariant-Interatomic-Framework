"""Integration tests for the Ohno (1984) LiF-BeF2 tracer self-diffusion loader."""

import json
import subprocess
import sys
from dataclasses import FrozenInstanceError, asdict, replace
from decimal import Decimal, Inexact, localcontext
from hashlib import sha256
from itertools import permutations
from pathlib import Path

import pytest

from tr_eif.flibe import registered_self_diffusion_sources as diffusion
from tr_eif.flibe.composition import FLiBeComposition
from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.species import FLiBeSpecies
from tr_eif.flibe.units import FLiBeUnit, ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_ohno_1984_self_diffusion.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW, parse_float=Decimal)
ROWS = DATA["fits"]["rows"]
TEXT = json.dumps(json.loads(RAW))
load = diffusion.load_flibe_self_diffusion_source_records


@pytest.fixture(scope="module")
def records():
    return load(SOURCE)


def test_source_and_domain(records):
    assert isinstance(records, tuple)
    assert records == load(str(SOURCE))
    assert [r.table_row for r in records] == [1, 2, 3, 4]
    assert len({r.record_id for r in records}) == 4
    for r in records:
        assert isinstance(r, diffusion.FLiBeRegisteredSelfDiffusionRecord)
        assert r.source_file_sha256 == sha256(RAW).hexdigest()
        assert r.dataset_id == DATA["dataset_id"]
        for key, value in DATA["source"].items():
            assert getattr(r, key) == value
        for key in ("system", "physical_state_id", "composition_basis"):
            assert getattr(r, key) == DATA["domain"][key]
        assert r.pressure_pa is None


@pytest.mark.parametrize("index", range(4))
def test_fit_binding(records, index):
    number, formula, symbol, d0, energy, uncertainty, low, high = ROWS[index]
    r = records[number - 1]
    assert (r.table_row, r.row_index) == (number, index)
    assert r.record_id == f"{DATA['dataset_id']}/{formula}/{symbol}"
    assert r.formula == formula
    assert r.species is FLiBeSpecies(symbol)
    ratio = DATA["domain"]["formula_unit_ratios"][formula]
    assert r.formula_unit_ratio == (ratio["LiF"], ratio["BeF2"])
    assert r.composition == FLiBeComposition(*r.formula_unit_ratio)

    method = DATA["method"]
    assert r.observable_id == method["observable_id"]
    assert r.measurement == method["measurement"]
    assert r.method_location == method["source_location"]
    assert r.isotope == {"Li": "6Li", "F": "18F"}[symbol]
    assert r.detection == method["tracers"][symbol]["detection"]
    coefficients = (r.D0_m2_s, r.E_kJ_mol, r.E_uncertainty_kJ_mol)
    assert all(isinstance(value, Decimal) for value in coefficients)
    assert coefficients == (d0, energy, uncertainty)
    assert (r.temperature_min_c, r.temperature_max_c) == (low, high)


def test_tracer_evidence_and_fit_provenance(records):
    for r in records:
        assert r.evidence_kind is FLiBeEvidenceKind.EXPERIMENTAL
        fit = r.relation
        assert isinstance(fit, diffusion.ArrheniusRelation)
        assert asdict(fit) == DATA["relation"]
        assert fit.record_kind == "REPORTED_ARRHENIUS_FIT"
        assert fit.coefficient_provenance is ParameterProvenance.PRIMARY_SOURCE
        assert fit.evaluation_provenance is ParameterProvenance.DERIVED
        assert fit.T_unit is FLiBeUnit.KELVIN
        assert fit.extrapolation is False
        assert fit.uncertainty_type is fit.D0_uncertainty is fit.coefficient_covariance is None


def test_kelvin_limits_in_restricted_decimal_context(records):
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = True
        reloaded = load(SOURCE)
        assert reloaded == records
        limits = [(r.temperature_min_k, r.temperature_max_k) for r in reloaded]
        assert limits == [
            (Decimal("743.15"), Decimal("913.15")),
            (Decimal("783.15"), Decimal("923.15")),
            (Decimal("713.15"), Decimal("833.15")),
            (Decimal("723.15"), Decimal("943.15")),
        ]
        assert ctx.prec == 2 and ctx.traps[Inexact]


def test_immutable_fit(records):
    with pytest.raises(FrozenInstanceError):
        records[0].D0_m2_s = Decimal(0)
    with pytest.raises(FrozenInstanceError):
        records[0].relation.extrapolation = True


@pytest.mark.parametrize("order", list(permutations((1, 2, 3, 4))), ids=str)
def test_table_order_and_file_identity(records, tmp_path, order):
    data = json.loads(RAW)
    rows = {row[0]: row for row in data["fits"]["rows"]}
    data["fits"]["rows"] = [rows[n] for n in order]
    path = tmp_path / SOURCE.name
    path.write_bytes(json.dumps(data, sort_keys=True, indent=3).replace("\n", "\r\n").encode())
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest != records[0].source_file_sha256
    assert load(path) == tuple(
        replace(r, row_index=order.index(r.table_row), source_file_sha256=digest) for r in records
    )


def test_fresh_process_replay(records):
    script = """
import json
import sys
from dataclasses import asdict
from tr_eif.flibe import registered_self_diffusion_sources as diffusion
records = diffusion.load_flibe_self_diffusion_source_records(sys.argv[1])
print(json.dumps([asdict(r) for r in records], default=str, sort_keys=True))
"""
    actual = subprocess.check_output(
        [sys.executable, "-c", script, str(SOURCE)], cwd=ROOT / "src", text=True
    )
    assert actual.strip() == json.dumps([asdict(r) for r in records], default=str, sort_keys=True)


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
    elif isinstance(old, bool):
        new = not old
    else:
        new = 0 if old is None else old + 1
    parent[path[-1]] = new
    _reject(tmp_path, data)


@pytest.mark.parametrize("section", tuple(DATA))
def test_missing_section(tmp_path, section):
    data = json.loads(RAW)
    del data[section]
    _reject(tmp_path, data)


@pytest.mark.parametrize("case", ["missing", "short", "duplicate", "bool", "float", "swapped"])
def test_invalid_fit_table(tmp_path, case):
    data = json.loads(RAW)
    rows = data["fits"]["rows"]
    if case == "missing":
        rows.pop()
    elif case == "short":
        rows[0].pop()
    elif case == "swapped":
        rows[0][3:6], rows[1][3:6] = rows[1][3:6], rows[0][3:6]
    else:
        rows[0][0] = {"duplicate": rows[1][0], "bool": True, "float": float(rows[0][0])}[case]
    _reject(tmp_path, data)


@pytest.mark.parametrize("key", ["dataset_id", "doi", "isotope", "extrapolation", "rows"])
def test_duplicate_json_key(tmp_path, key):
    tag = f'"{key}":'
    assert tag in TEXT
    _reject(tmp_path, TEXT.replace(tag, tag + "null," + tag, 1).encode())


@pytest.mark.parametrize(
    "token",
    [
        "NaN",
        "Infinity",
        "-Infinity",
        "1e500",
        "1e-500",
        "1e999999999999999999999",
        "32.500000000000000001",
    ],
)
def test_invalid_activation_energy(tmp_path, token):
    assert TEXT.count("32.5") == 1
    _reject(tmp_path, TEXT.replace("32.5", token).encode())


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
