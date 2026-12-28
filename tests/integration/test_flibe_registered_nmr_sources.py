"""Integration checks for the Fu 2023 liquid FLiBe HT-NMR source loader."""

import json
import subprocess
import sys
from dataclasses import FrozenInstanceError, asdict, replace
from decimal import ROUND_HALF_UP, Decimal, Inexact, localcontext
from fractions import Fraction
from hashlib import sha256
from itertools import product
from pathlib import Path

import pytest

from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.registered_nmr_sources import FLiBeNMRSourceState, FLiBeRegisteredNMRRecord
from tr_eif.flibe.registered_nmr_sources import load_flibe_nmr_source_records as load
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_fu_2023_ht_nmr.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW, parse_float=Decimal)
TEXT = json.dumps(json.loads(RAW))
QUANTUM = {"19F": Decimal("0.001"), "9Be": Decimal("0.00001")}


@pytest.fixture(scope="module")
def records():
    return load(SOURCE)


def test_identity_and_immutability(records):
    assert isinstance(records, tuple)
    assert len(records) == len({r.record_id for r in records}) == 16
    assert {(r.state.state_id, r.nucleus) for r in records} == set(product(DATA["states"], QUANTUM))
    assert len({r.state for r in records}) == 8
    assert load(str(SOURCE)) == records
    with pytest.raises(FrozenInstanceError):
        records[0].nucleus = "7Li"
    with pytest.raises(FrozenInstanceError):
        records[0].state.pressure_pa = 0


@pytest.mark.parametrize("index", range(16))
def test_source_record(records, index):
    r = records[index]
    key, nucleus, shifts, weights, average = DATA["rows"][index]
    assert isinstance(r, FLiBeRegisteredNMRRecord)
    assert (r.row_index, r.state.state_id, r.nucleus) == (index, key, nucleus)
    assert r.dataset_id == DATA["dataset_id"]
    assert r.record_id == f"{r.dataset_id}/{key}/{nucleus}"
    assert r.source_file_sha256 == sha256(RAW).hexdigest()
    for field in ("source_id", "doi", "source_location", "supplement_url", "publication_license"):
        assert getattr(r, field) == DATA["source"][field]
    for field, value in DATA["nuclei"][nucleus].items():
        assert getattr(r, field) == value
    assert r.signal_order == (1, 2, 3, 4)
    assert r.component_shifts_ppm == tuple(shifts)
    assert r.component_integrals == tuple(weights)
    assert r.reported_average_ppm == average
    values = (r.frequency_mhz, r.reference_shift_ppm, r.reported_average_ppm)
    assert all(
        type(v) is Decimal for v in (*values, *r.component_shifts_ppm, *r.component_integrals)
    )
    assert r.tabulated_shift_uncertainty_ppm is None
    assert r.tabulated_integral_uncertainty is None
    assert r.integral_renormalization is r.interpolation is r.digitization is False


@pytest.mark.parametrize("key", tuple(DATA["states"]))
def test_state_and_acquisition(records, key):
    first, second = [r.state for r in records if r.state.state_id == key]
    assert isinstance(first, FLiBeNMRSourceState)
    assert first == second
    coord = DATA["states"][key]
    assert first.bef2_percent == coord["bef2_percent"]
    assert first.composition_basis == DATA["domain"]["composition_basis"]
    assert first.physical_state_id == "liquid"
    assert first.temperature_c == coord["temperature_c"]
    assert first.temperature_k == pytest.approx(coord["temperature_c"] + 273.15, abs=1e-12)
    assert first.pressure_pa is None
    assert first.evidence_kind is FLiBeEvidenceKind.EXPERIMENTAL
    assert first.provenance is ParameterProvenance.PRIMARY_SOURCE
    for field in (
        "method_id",
        "instrument",
        "probe",
        "temperature_reference",
        "recycle_delay_s",
        "spectral_fit",
    ):
        assert getattr(first, field) == DATA["method"][field]


@pytest.mark.parametrize("index", range(16))
def test_weighted_shift_in_reduced_decimal_precision(records, index):
    r = records[index]
    _, nucleus, shifts, weights, average = DATA["rows"][index]
    exact = sum(Fraction(s) * Fraction(w) for s, w in zip(shifts, weights, strict=True))
    with localcontext() as ctx:
        ctx.prec = 3
        ctx.traps[Inexact] = True
        result = r.weighted_shift_ppm
        assert ctx.prec == 3 and ctx.traps[Inexact]
    assert isinstance(result, Decimal)
    assert result == exact
    assert result.quantize(QUANTUM[nucleus], rounding=ROUND_HALF_UP) == average


def test_beryllium_reference_and_printed_integrals(records):
    r = next(r for r in records if (r.state.state_id, r.nucleus) == ("b15", "9Be"))
    assert r.reference_shift_ppm == Decimal("0")
    assert sum(r.component_integrals) == Decimal("0.9999")
    assert r.weighted_shift_ppm == Decimal("-1.685005")
    assert r.reported_average_ppm == Decimal("-1.68501")


def test_fresh_process_replay(records):
    script = """
import json
import sys
from dataclasses import asdict
from tr_eif.flibe.registered_nmr_sources import load_flibe_nmr_source_records
rows = load_flibe_nmr_source_records(sys.argv[1])
print(json.dumps([asdict(r) for r in rows], default=str, sort_keys=True))
"""
    actual = subprocess.check_output(
        [sys.executable, "-c", script, str(SOURCE)], cwd=ROOT / "src", text=True
    )
    assert actual.strip() == json.dumps([asdict(r) for r in records], default=str, sort_keys=True)


@pytest.mark.parametrize("offset", range(16))
def test_file_order_and_identity(records, tmp_path, offset):
    data = json.loads(RAW)
    rows = data["rows"]
    data["rows"] = rows[offset:] + rows[:offset]
    path = tmp_path / SOURCE.name
    path.write_text(json.dumps(data, sort_keys=True, indent=3) + "\n\n", encoding="utf-8")
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest != records[0].source_file_sha256
    expected = records[offset:] + records[:offset]
    actual = load(path)
    assert [r.record_id for r in actual] == [r.record_id for r in expected]
    assert actual == tuple(
        replace(r, row_index=i, source_file_sha256=digest) for i, r in enumerate(expected)
    )


def _reject(tmp_path, payload):
    path = tmp_path / SOURCE.name
    path.write_bytes(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
    with pytest.raises(ValueError):
        load(path)


def _cells(value, path=()):
    if isinstance(value, (list, dict)):
        items = value.items() if isinstance(value, dict) else enumerate(value)
        for key, child in items:
            yield from _cells(child, (*path, key))
    else:
        yield path


@pytest.mark.parametrize("path", list(_cells(DATA)), ids=lambda p: ".".join(map(str, p)))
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
    elif old is None:
        new = 0
    else:
        new = old + (1 if isinstance(old, int) else 0.000001)
    parent[path[-1]] = new
    _reject(tmp_path, data)


@pytest.mark.parametrize("other", [("b15", "19F"), ("b17", "9Be")])
def test_reassigned_spectrum(tmp_path, other):
    data = json.loads(RAW)
    rows = {tuple(row[:2]): row for row in data["rows"]}
    a, b = rows["b15", "9Be"], rows[other]
    a[2:], b[2:] = b[2:], a[2:]
    _reject(tmp_path, data)


@pytest.mark.parametrize("change", ["drop", "duplicate", "truncate", "state", "nucleus"])
def test_broken_rows(tmp_path, change):
    data = json.loads(RAW)
    rows = data["rows"]
    if change == "drop":
        rows.pop()
    elif change == "duplicate":
        rows[1] = rows[0]
    elif change == "truncate":
        rows[0].pop()
    else:
        rows[0][0 if change == "state" else 1] = []
    _reject(tmp_path, data)


@pytest.mark.parametrize(
    "token",
    [
        "NaN",
        "Infinity",
        "-Infinity",
        "1e400",
        "1e-600",
        "-192.420000000000000001",
        '"-192.42"',
        "null",
        "false",
        "1e9999999999999999999999",
    ],
)
def test_invalid_shift(tmp_path, token):
    assert "-192.42" in TEXT
    _reject(tmp_path, TEXT.replace("-192.42", token, 1).encode())


@pytest.mark.parametrize("key", ["rows", "temperature_c", "reference_shift_ppm"])
def test_duplicate_json_key(tmp_path, key):
    marker = f'"{key}":'
    assert marker in TEXT
    _reject(tmp_path, TEXT.replace(marker, marker + "null," + marker, 1).encode())


@pytest.mark.parametrize("payload", [b"[]", b"{}", b"null", b'{"rows":', b"\xff"])
def test_invalid_document(tmp_path, payload):
    _reject(tmp_path, payload)


@pytest.mark.parametrize("value", [None, 123, True, {}, [], b"source.json"])
def test_invalid_path_type(value):
    with pytest.raises(TypeError):
        load(value)


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path / SOURCE.name)
