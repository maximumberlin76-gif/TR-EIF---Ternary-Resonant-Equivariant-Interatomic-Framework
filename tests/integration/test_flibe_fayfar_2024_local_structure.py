"""Check the liquid FLiBe records against Fayfar et al., PRX Energy 3, 013001 (2024)."""

import json
from decimal import Decimal
from itertools import product
from pathlib import Path

import pytest

from tr_eif.flibe.composition import stoichiometric_flibe_composition
from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/reference/flibe_fayfar_2024_local_structure.json"
DOI = "10.1103/PRXEnergy.3.013001"

# Sec. II A-D: method, temperature (degC), signed pressure (MPa), edge (angstrom), density (g/mL).
STATES = {
    "a700": ("AIMD", 700, -300, "10.33", "1.937"),
    "m700": ("NNMD", 700, None, "20.66", "1.937"),
    "n700": ("neutron", 700, None, None, None),
    "n550": ("neutron", 550, None, None, None),
    "a510": ("AIMD", 510, -500, "10.17", "2.0314"),
    "m510": ("NNMD", 510, None, "20.33", "2.0314"),
    "x510": ("xray", 510, None, None, None),
}

# Table I, p. 013001-8. Each entry gives (first peak, coordination) in print notation.
PAIRS = ("F-Be", "F-Li", "F-F")
TABLE = {
    "a700": (("1.548(1)", "3.99(5)"), ("1.850(2)", "4.52(8)"), ("2.585(5)", None)),
    "m700": (("1.546(1)", "3.97(5)"), ("1.849(3)", "4.50(8)"), ("2.587(6)", None)),
    "n700": (("1.53(1)", "3.67(15)"), ("1.95(2)", None), ("2.53(1)", None)),
    "n550": (("1.53(1)", "3.73(15)"), ("1.92(2)", None), ("2.52(1)", None)),
    "a510": (("1.552(1)", "4.00(5)"), ("1.854(2)", "4.63(8)"), ("2.576(4)", None)),
    "m510": (("1.551(1)", "4.00(5)"), ("1.860(2)", "4.66(8)"), ("2.579(5)", None)),
    "x510": (("1.51(1)", None), ("1.92(2)", None), ("2.47(1)", None)),
}


def _unique_object(items):
    result = dict(items)
    assert len(result) == len(items), "Duplicate JSON key"
    return result


@pytest.fixture(scope="module")
def data():
    return json.loads(
        DATA.read_text(encoding="utf-8"),
        parse_float=Decimal,
        parse_constant=pytest.fail,
        object_pairs_hook=_unique_object,
    )


def _measurement(token):
    """Expand a last-digit uncertainty at the printed decimal precision."""
    if token is None:
        return None, None
    value, digits = token.removesuffix(")").split("(")
    places = len(value.split(".")[1])
    return Decimal(value), Decimal(digits).scaleb(-places)


def test_source_and_domain(data):
    assert data["dataset_id"] == "tr-eif.flibe.fayfar-2024.local-structure.v1"
    source = data["source"]
    assert source["source_id"] == "FLIBE-PRIMARY-FAYFAR-2024-TOTAL-SCATTERING"
    assert source["doi"] == DOI
    assert source["publication_url"] == f"https://doi.org/{DOI}"
    assert source["publication_license"] == "CC BY 4.0"
    assert "013001-8" in source["source_location"]
    domain = data["domain"]
    assert (domain["material"], domain["physical_state_id"]) == ("FLiBe", "liquid")
    assert (domain["axis"], domain["axis_unit"]) == ("temperature_c", "degC")
    ratio = domain["reported_formula_unit_ratio"]
    assert all(type(count) is int for count in ratio.values())
    assert ratio == {"LiF": 2, "BeF2": 1}


def test_method_identity_and_provenance(data):
    methods = data["methods"]
    assert set(methods) == {"neutron", "xray", "AIMD", "NNMD"}
    for method in methods.values():
        assert ParameterProvenance(method["provenance"]) is ParameterProvenance.PRIMARY_SOURCE
    for name in ("neutron", "xray"):
        assert FLiBeEvidenceKind(methods[name]["evidence_kind"]) is FLiBeEvidenceKind.EXPERIMENTAL
    assert methods["neutron"]["instrument"] == "SNS NOMAD"
    assert methods["neutron"]["q_max_before_filtering_inverse_angstrom"] == 50
    assert methods["xray"]["instrument"] == "NSLS-II 28-ID-1"
    assert methods["xray"]["fourier_q_max_inverse_angstrom"] == 20
    aimd = methods["AIMD"]
    assert FLiBeEvidenceKind(aimd["evidence_kind"]) is FLiBeEvidenceKind.FIRST_PRINCIPLES
    assert aimd["plane_wave_cutoff_ev"] == 600
    assert aimd["electronic_convergence_ev"] == Decimal("1e-5")
    assert methods["NNMD"]["evidence_kind"] is None
    assert "DeepPot-SE" in methods["NNMD"]["model"]


@pytest.mark.parametrize(("method", "formula_units"), [("AIMD", 13), ("NNMD", 104)])
def test_simulation_inventory(data, method, formula_units):
    counts = data["methods"][method]["atom_counts"]
    assert all(type(count) is int for count in counts.values())
    assert counts == {"Li": 2 * formula_units, "Be": formula_units, "F": 4 * formula_units}
    composition = stoichiometric_flibe_composition()
    assert dict(composition.atomic_amounts(3 * formula_units)) == counts


@pytest.mark.parametrize("state_id", STATES)
def test_state_coordinates(data, state_id):
    method, temperature, pressure, edge, density = STATES[state_id]
    expected = {"method": method, "temperature_c": temperature, "pressure_mpa": pressure}
    if edge is not None:
        expected.update(cell_edge_angstrom=Decimal(edge), density_g_ml=Decimal(density))
    assert data["states"][state_id] == expected


def test_coordination_centers_and_integration_limits(data):
    assert data["pairs"] == {
        "F-Be": {"center": "Be", "neighbor": "F", "r_min_angstrom": Decimal("2.35")},
        "F-Li": {"center": "Li", "neighbor": "F", "r_min_angstrom": Decimal("2.75")},
        "F-F": {"center": "F", "neighbor": "F", "r_min_angstrom": None},
    }


@pytest.fixture(scope="module")
def records(data):
    assert data["columns"] == [
        "pair",
        "state_id",
        "first_peak_angstrom",
        "peak_uncertainty_angstrom",
        "coordination_number",
        "coordination_uncertainty",
    ]
    assert data["states"].keys() == STATES.keys() == TABLE.keys()
    rows = data["rows"]
    indexed = {(pair, state): values for pair, state, *values in rows}
    assert len(indexed) == len(rows) == 21
    assert set(indexed) == set(product(PAIRS, STATES))
    return indexed


@pytest.mark.parametrize("state_id", TABLE)
@pytest.mark.parametrize("pair", PAIRS)
def test_published_peak_and_coordination(records, state_id, pair):
    peak, coordination = TABLE[state_id][PAIRS.index(pair)]
    expected = [*_measurement(peak), *_measurement(coordination)]
    assert records[pair, state_id] == expected
