"""Integration checks for the Smith 2020 LiF-BeF2 network source loader."""

import json
import subprocess
import sys
from dataclasses import FrozenInstanceError, asdict, replace
from decimal import Decimal, Inexact, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import pytest

from tr_eif.flibe import registered_be_f_network_sources as network
from tr_eif.flibe.composition import FLiBeComposition
from tr_eif.flibe.species import FLiBeSpecies
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_smith_2020_be_f_network.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW, parse_float=Decimal)
TEXT = json.dumps(json.loads(RAW))
CELLS = {row[0]: row[1:] for row in DATA["cells"]["rows"]}
MARKERS = {row[0]: row[1:] for row in DATA["polymer_fractions"]["rows"]}
load = network.load_flibe_be_f_network_source_record


@pytest.fixture(scope="module")
def record():
    return load(SOURCE)


def test_source_and_domain(record):
    assert isinstance(record, network.FLiBeRegisteredBeFNetworkRecord)
    assert record == load(str(SOURCE))
    assert record.source_file_sha256 == sha256(RAW).hexdigest()
    assert record.dataset_id == DATA["dataset_id"]
    for key, value in (DATA["source"] | DATA["domain"]).items():
        assert getattr(record, key) == value
    assert asdict(record.related_source) == DATA["related_source"]
    table = DATA["cells"]
    assert record.cell_source_location == table["source_location"]
    assert record.cell_provenance is ParameterProvenance.PRIMARY_SOURCE
    assert record.cell_columns == tuple(table["columns"])
    assert record.row_numbering == table["row_numbering"]
    assert [p.table_row for p in record.points] == sorted(CELLS) == sorted(MARKERS)


def test_method_and_pressure(record):
    method = record.method
    expected = DATA["method"].copy()
    npt, nvt = expected.pop("equilibration")
    assert asdict(method) == {
        **expected,
        "equilibration": (npt, {**nvt, "target_pressure_pa": None}),
    }
    assert method.method_id == "PIM_MD"
    assert method.evidence_kind is None
    assert isinstance(method.time_step_fs, Decimal)
    assert record.pressure_pa is None
    assert method.equilibration[0].target_pressure_pa == 0
    assert method.equilibration[1].target_pressure_pa is None
    assert method.production_duration_ns_per_cell is None


@pytest.mark.parametrize("row", sorted(CELLS))
def test_cell_and_markers(record, row):
    point = next(p for p in record.points if p.table_row == row)
    label, f, be, li, total = CELLS[row]
    assert isinstance(point.x_bef2_label, Decimal)
    assert point.x_bef2_label == label
    assert point.exact_x_bef2 == Fraction(be, li + be)
    assert point.composition == FLiBeComposition(li, be)
    assert point.total_ions == total == f + be + li
    assert point.species_counts == (
        (FLiBeSpecies.LITHIUM, li),
        (FLiBeSpecies.BERYLLIUM, be),
        (FLiBeSpecies.FLUORINE, f),
    )
    fx, fy, bx, by, ff, bf = MARKERS[row]
    assert point.fluorine == network.PolymerMarker(fx, fy, ff)
    assert point.beryllium == network.PolymerMarker(bx, by, bf)
    for marker in (point.fluorine, point.beryllium):
        assert isinstance(marker.fraction, Decimal)
        assert type(marker.x_px) is int and type(marker.y_px) is int


def test_local_structure(record):
    local = record.local_structure
    assert asdict(local) == DATA["local_structure"]
    assert local.provenance is ParameterProvenance.PRIMARY_SOURCE
    assert local.be_f_first_minimum_angstrom is None
    assert local.reported_uncertainty is None
    point = next(p for p in record.points if p.table_row == local.table_row)
    assert point.exact_x_bef2 == Fraction(1, 2)


def test_polymer_definition(record):
    polymer = record.polymer_fractions
    assert polymer.provenance is ParameterProvenance.DERIVED
    assert polymer.cluster_rule.species is FLiBeSpecies.BERYLLIUM
    assert polymer.digitization.interpolation_between_compositions is False
    expected = DATA["polymer_fractions"].copy()
    expected.pop("rows")
    expected["columns"] = tuple(expected["columns"])
    expected["normalization"] = tuple((s, expected["normalization"][s]) for s in ("F", "Be"))
    expected["digitization"] = {
        key: tuple(value) if isinstance(value, list) else value
        for key, value in expected["digitization"].items()
    }
    assert asdict(polymer) == expected


def test_decimal_context_and_composition(record):
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = True
        other = load(SOURCE)
        point = next(p for p in other.points if p.table_row == 7)
        assert point.x_bef2_label == Decimal("0.301")
        assert point.exact_x_bef2 == Fraction(72, 239)
        assert other == record
        assert ctx.prec == 2 and ctx.traps[Inexact]


def test_immutable_record(record):
    assert isinstance(record.points, tuple)
    assert isinstance(record.method.equilibration, tuple)
    with pytest.raises(FrozenInstanceError):
        record.pressure_pa = 0
    with pytest.raises(FrozenInstanceError):
        record.points[0].fluorine.fraction = Decimal(0)
    with pytest.raises(FrozenInstanceError):
        record.polymer_fractions.cluster_rule.operator = ">="


def test_reordered_tables_and_file_digest(record, tmp_path):
    data = json.loads(RAW, object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    data["cells"]["rows"].reverse()
    rows = data["polymer_fractions"]["rows"]
    rows.append(rows.pop(0))
    path = tmp_path / SOURCE.name
    path.write_bytes(json.dumps(data, indent=3).replace("\n", "\r\n").encode())
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest != record.source_file_sha256
    assert load(path) == replace(record, source_file_sha256=digest)


def test_fresh_process_replay(record):
    script = """
import json
import sys
from dataclasses import asdict
from tr_eif.flibe import registered_be_f_network_sources as network
record = network.load_flibe_be_f_network_source_record(sys.argv[1])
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
def test_changed_value(tmp_path, path):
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


@pytest.mark.parametrize("section", ["cells", "polymer_fractions"])
@pytest.mark.parametrize("case", ["missing", "short", "duplicate", "mismatch", "bool", "float"])
def test_invalid_table(tmp_path, section, case):
    data = json.loads(RAW)
    rows = data[section]["rows"]
    if case == "missing":
        rows.pop()
    elif case == "short":
        rows[0].pop()
    else:
        rows[0][0] = {"duplicate": rows[1][0], "mismatch": 8, "bool": True, "float": 6.0}[case]
    _reject(tmp_path, data)


@pytest.mark.parametrize("key", ["dataset_id", "rows", "operator", "duration_ps", "rounding"])
def test_duplicate_key(tmp_path, key):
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
        "3.030000000000000000001",
        '"3.03"',
        "null",
        "true",
    ],
)
def test_invalid_peak(tmp_path, token):
    tag = '"be_be_rdf_peak_position": '
    assert tag + "3.03" in TEXT
    _reject(tmp_path, TEXT.replace(tag + "3.03", tag + token, 1).encode())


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
