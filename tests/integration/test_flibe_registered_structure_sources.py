"""Integration checks for the registered Fayfar 2024 liquid FLiBe structure table."""

import json
import subprocess
import sys
from dataclasses import FrozenInstanceError, asdict, replace
from hashlib import sha256
from pathlib import Path

import pytest

from tr_eif.flibe.composition import stoichiometric_flibe_composition
from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.registered_structure_sources import (
    FLiBeRegisteredStructureRecord,
    FLiBeStructureSourceState,
)
from tr_eif.flibe.registered_structure_sources import load_flibe_structure_source_records as load
from tr_eif.flibe.species import FLiBeSpecies
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_fayfar_2024_local_structure.json"
RAW = SOURCE.read_bytes()
DATA = json.loads(RAW)

# Method, temperature (K), signed pressure (Pa), density (kg/m^3).
STATES = {
    "a700": ("AIMD", 973.15, -300_000_000, 1937.0),
    "a510": ("AIMD", 783.15, -500_000_000, 2031.4),
    "m700": ("NNMD", 973.15, None, 1937.0),
    "m510": ("NNMD", 783.15, None, 2031.4),
    "n700": ("neutron", 973.15, None, None),
    "n550": ("neutron", 823.15, None, None),
    "x510": ("xray", 783.15, None, None),
}
KINDS = {
    "neutron": FLiBeEvidenceKind.EXPERIMENTAL,
    "xray": FLiBeEvidenceKind.EXPERIMENTAL,
    "AIMD": FLiBeEvidenceKind.FIRST_PRINCIPLES,
    "NNMD": None,
}


@pytest.fixture(scope="module")
def records():
    return load(SOURCE)


def test_table_identity_and_missing_values(records):
    assert isinstance(records, tuple)
    assert len(records) == len({r.record_id for r in records}) == 21
    assert len({r.state for r in records}) == 7
    assert sum(r.coordination_number is None for r in records) == 11
    assert sum(r.state.pressure_pa is None for r in records) == 15
    assert load(str(SOURCE)) == records
    with pytest.raises(FrozenInstanceError):
        records[0].first_peak_angstrom = 0.0
    with pytest.raises(FrozenInstanceError):
        records[0].state.pressure_mpa = 0


@pytest.mark.parametrize("index", range(21))
def test_record_matches_source_row(records, index):
    r = records[index]
    pair, state_id, peak, u_peak, cn, u_cn = DATA["rows"][index]
    source = DATA["source"]
    obs = DATA["observables"]
    method = DATA["methods"][DATA["states"][state_id]["method"]]
    assert isinstance(r, FLiBeRegisteredStructureRecord)
    assert r.row_index == index
    assert r.dataset_id == DATA["dataset_id"]
    assert r.record_id == f"{r.dataset_id}/{pair}/{state_id}"
    assert r.source_id == source["source_id"]
    assert r.doi == "10.1103/PRXEnergy.3.013001"
    assert r.source_location == source["source_location"]
    assert r.source_file_sha256 == sha256(RAW).hexdigest()
    assert (r.pair, r.state.state_id) == (pair, state_id)
    assert r.center is FLiBeSpecies(pair.split("-")[1])
    assert r.neighbor is FLiBeSpecies.FLUORINE
    assert r.r_min_angstrom == {"F-Be": 2.35, "F-Li": 2.75, "F-F": None}[pair]
    assert (r.first_peak_angstrom, r.peak_uncertainty_angstrom) == (peak, u_peak)
    assert (r.coordination_number, r.coordination_uncertainty) == (cn, u_cn)
    assert r.normalization == obs["normalization"]
    assert r.uncertainty_definition == obs["uncertainty"]
    assert r.peak_definition == method.get("peak_fit", obs["first_peak_angstrom"])
    if cn is None:
        assert r.coordination_definition is None
    else:
        assert r.coordination_definition == method.get("coordination", obs["coordination_number"])


@pytest.mark.parametrize("state_id", tuple(STATES))
def test_state_units_and_method_metadata(records, state_id):
    states = [r.state for r in records if r.state.state_id == state_id]
    assert len(states) == 3 and states[0] == states[1] == states[2]
    state = states[0]
    name, kelvin, pascal, density = STATES[state_id]
    raw = DATA["states"][state_id]
    method = DATA["methods"][name]
    assert isinstance(state, FLiBeStructureSourceState)
    assert state.method_id == name
    assert state.evidence_kind is KINDS[name]
    assert state.provenance is ParameterProvenance.PRIMARY_SOURCE
    assert state.composition == stoichiometric_flibe_composition()
    assert state.composition_basis == DATA["domain"]["composition_basis"]
    assert state.physical_state_id == "liquid"
    assert state.temperature_c == raw["temperature_c"]
    assert state.temperature_k == pytest.approx(kelvin, abs=1e-12)
    assert state.pressure_mpa == raw["pressure_mpa"]
    assert state.pressure_pa == pascal
    assert state.cell_edge_angstrom == raw.get("cell_edge_angstrom")
    assert state.density_g_ml == raw.get("density_g_ml")
    assert state.density_kg_m3 == density
    if "atom_counts" in method:
        assert tuple(s.value for s, _ in state.atom_counts) == ("Li", "Be", "F")
        assert {s.value: n for s, n in state.atom_counts} == method["atom_counts"]
    else:
        assert state.atom_counts is None
    for field in (
        "instrument",
        "sample",
        "processing",
        "model",
        "sampling",
        "pressure_basis",
        "exposure_h_per_temperature",
        "approximate_exposure_min",
        "q_max_before_filtering_inverse_angstrom",
        "fourier_q_max_inverse_angstrom",
        "plane_wave_cutoff_ev",
        "electronic_convergence_ev",
    ):
        assert getattr(state, field) == method.get(field), field


def test_fresh_process_replay(records):
    script = """
import json
import sys
from dataclasses import asdict
from tr_eif.flibe.registered_structure_sources import load_flibe_structure_source_records
rows = load_flibe_structure_source_records(sys.argv[1])
print(json.dumps([asdict(row) for row in rows], sort_keys=True))
"""
    actual = subprocess.check_output(
        [sys.executable, "-c", script, str(SOURCE)], cwd=ROOT / "src", text=True
    )
    assert actual.strip() == json.dumps([asdict(r) for r in records], sort_keys=True)


@pytest.mark.parametrize("reverse", [False, True])
def test_file_order_and_fingerprint_preserve_identity(records, tmp_path, reverse):
    data = json.loads(RAW)
    if reverse:
        data["rows"].reverse()
    path = tmp_path / SOURCE.name
    text = json.dumps(data, sort_keys=True, indent=3) if reverse else json.dumps(data)
    path.write_text(text, encoding="utf-8")
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest != records[0].source_file_sha256
    expected = records[::-1] if reverse else records
    assert load(path) == tuple(
        replace(r, row_index=i, source_file_sha256=digest) for i, r in enumerate(expected)
    )


def _reject(tmp_path, payload):
    path = tmp_path / SOURCE.name
    path.write_bytes(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
    with pytest.raises(ValueError):
        load(path)


def _leaf_paths(value, path=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _leaf_paths(child, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _leaf_paths(child, (*path, index))
    else:
        yield path


@pytest.mark.parametrize("path", list(_leaf_paths(DATA)), ids=lambda p: ".".join(map(str, p)))
def test_reject_each_changed_cell_and_metadata_value(tmp_path, path):
    data = json.loads(RAW)
    parent = data
    for key in path[:-1]:
        parent = parent[key]
    old = parent[path[-1]]
    if isinstance(old, str):
        new = old + "!"
    elif old is None:
        new = 0
    elif isinstance(old, int):
        new = True if old == 1 else -old
    else:
        new = old + 0.001
    parent[path[-1]] = new
    _reject(tmp_path, data)


@pytest.mark.parametrize("other", [("F-Be", "a510"), ("F-Li", "a700")])
def test_reject_measurements_reassigned_to_another_state_or_pair(tmp_path, other):
    data = json.loads(RAW)
    rows = {(row[0], row[1]): row for row in data["rows"]}
    first, second = rows["F-Be", "a700"], rows[other]
    assert first[2:] != second[2:]
    first[2:], second[2:] = second[2:], first[2:]
    _reject(tmp_path, data)


@pytest.mark.parametrize("index", range(21))
@pytest.mark.parametrize("change", ["drop", "duplicate", "truncate"])
def test_reject_broken_rows(tmp_path, index, change):
    data = json.loads(RAW)
    rows = data["rows"]
    if change == "drop":
        rows.pop(index)
    elif change == "duplicate":
        rows[index] = rows[index - 1]
    else:
        rows[index].pop()
    _reject(tmp_path, data)


@pytest.mark.parametrize(
    "token",
    [
        "NaN",
        "Infinity",
        "-Infinity",
        "1e400",
        "1e-600",
        "null",
        "false",
        "true",
        "1.548000000000000000000001",
        '"1.548"',
        "{}",
        "[]",
    ],
)
def test_reject_invalid_or_rounded_peak(tmp_path, token):
    text = json.dumps(DATA)
    assert "1.548" in text
    _reject(tmp_path, text.replace("1.548", token, 1).encode())


@pytest.mark.parametrize("payload", [b"[]", b"null", b"{}", b'{"missing":', b"\xff"])
def test_reject_invalid_document(tmp_path, payload):
    _reject(tmp_path, payload)


@pytest.mark.parametrize(
    ("key", "changed"),
    [
        ('"rows":', '"rows":[],"rows":'),
        ('"n550":', '"n550":null,"n550":'),
        ('"F-Be",', "[],"),
        ('"a700",', "{},"),
    ],
)
def test_reject_duplicate_keys_and_invalid_identifiers(tmp_path, key, changed):
    text = json.dumps(DATA)
    assert key in text
    _reject(tmp_path, text.replace(key, changed, 1).encode())


@pytest.mark.parametrize("value", [None, 123, True, {}, [], b"source.json"])
def test_invalid_path_type(value):
    with pytest.raises(TypeError):
        load(value)


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path / SOURCE.name)
