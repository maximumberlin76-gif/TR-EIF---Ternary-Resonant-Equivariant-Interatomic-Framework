"""Check Fu et al. (2023) liquid FLiBe HT-NMR data, p. 19447 and Tables S1-S6."""

import json
from decimal import ROUND_HALF_UP, Decimal
from itertools import product
from pathlib import Path

import pytest

from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/reference/flibe_fu_2023_ht_nmr.json"
DOI = "10.1039/D3CP01096A"

# BeF2 concentration (%) and temperature (degC), p. 19447.
TEMPERATURE_C = {15: 810, 17: 795, 22: 750, 25: 680, 27: 654, 32: 554, 35: 506, 37: 499}

# Tables S1-S3 (19F) and S4-S6 (9Be): shifts in ppm, integrals, average in ppm.
SPECTRA = {
    "19F": {
        15: ("-192.42 -195.37 -197.28 -201.01", "0.0879 0.5549 0.2595 0.0977", "-196.157"),
        17: ("-192.3 -194.47 -196.46 -202.12", "0.1198 0.5085 0.2797 0.092", "-195.47"),
        22: ("-191.5 -194.49 -196.55 -204.07", "0.1296 0.6435 0.192 0.0349", "-194.832"),
        25: ("-191.53 -193.38 -194.67 -196.21", "0.0907 0.2966 0.3207 0.292", "-194.452"),
        27: ("-190.53 -192.45 -193.83 -196.17", "0.082 0.0874 0.6736 0.157", "-193.806"),
        32: ("-190.09 -192.66 -193.65 -195.82", "0.0674 0.128 0.7132 0.0915", "-193.501"),
        35: ("-191.09 -193.74 -195.46 -196.62", "0.0595 0.855 0.0577 0.0277", "-193.742"),
        37: ("-191.06 -192.3 -193.42 -195.14", "0.1208 0.1769 0.5271 0.1751", "-193.219"),
    },
    "9Be": {
        15: ("0.9 -1.97 -3.81 -4.85", "0.2394 0.5495 0.1975 0.0135", "-1.68501"),
        17: ("1.03 -1.9 -3.51 -4.44", "0.2173 0.6403 0.0869 0.0555", "-1.54419"),
        22: ("1.16 -1.91 -3.73 -4.6", "0.2087 0.6634 0.073 0.0549", "-1.54983"),
        25: ("1.42 -1.57 -3.02 -4.25", "0.1272 0.6757 0.1019 0.0952", "-1.59256"),
        27: ("0.04 -1.85 -3.24 -4.63", "0.2049 0.5922 0.0958 0.1071", "-1.89364"),
        32: ("0.3 -0.99 -1.91 -3.81", "0.0499 0.0553 0.6593 0.2355", "-2.1963"),
        35: ("0.66 -1.13 -2.09 -3.93", "0.0431 0.0435 0.7488 0.1645", "-2.23219"),
        37: ("-0.25 -1.31 -2.16 -4.09", "0.0526 0.0649 0.5399 0.3425", "-2.66518"),
    },
}
CASES = list(product(TEMPERATURE_C, SPECTRA))


def _unique_object(items):
    result = {}
    for key, value in items:
        assert key not in result, f"Duplicate JSON key: {key}"
        result[key] = value
    return result


@pytest.fixture(scope="module")
def data():
    return json.loads(
        DATA.read_text(encoding="utf-8"),
        parse_float=Decimal,
        parse_constant=pytest.fail,
        object_pairs_hook=_unique_object,
    )


def test_source_and_domain(data):
    assert data["dataset_id"] == "tr-eif.flibe.fu-2023.ht-nmr.v1"
    source = data["source"]
    assert source["source_id"] == "FLIBE-PRIMARY-FU-2023-NMR"
    assert source["doi"] == DOI
    assert source["publication_url"] == f"https://doi.org/{DOI}"
    assert source["publication_license"] == "CC BY-NC 3.0"
    assert source["supplement_url"].endswith("/d3cp01096a1.pdf")
    assert "19447" in source["source_location"]
    assert "S1-S6" in source["source_location"]
    domain = data["domain"]
    assert (domain["material"], domain["physical_state_id"]) == ("LiF-BeF2", "liquid")
    assert (domain["composition_axis"], domain["composition_unit"]) == ("bef2_percent", "%")
    assert domain["temperature_unit"] == "degC"
    assert domain["pressure_pa"] is None


def test_measurement_and_processing(data):
    method = data["method"]
    assert FLiBeEvidenceKind(method["evidence_kind"]) is FLiBeEvidenceKind.EXPERIMENTAL
    assert ParameterProvenance(method["provenance"]) is ParameterProvenance.PRIMARY_SOURCE
    assert method["method_id"] == "HT-NMR"
    assert method["instrument"] == "Bruker AVANCE NEO 400 WB"
    assert method["probe"] == "7.0 mm double-resonance laser-heating probe"
    assert method["temperature_reference"] == "External KBr standard"
    assert method["recycle_delay_s"] == 2
    assert method["spectral_fit"] == "Dmfit"
    assert all(type(i) is int for i in method["signal_order"])
    assert method["signal_order"] == [1, 2, 3, 4]
    obs = data["observables"]
    assert obs["integral_renormalization"] is False
    assert obs["interpolation"] is False
    assert obs["digitization"] is False
    assert obs["tabulated_shift_uncertainty_ppm"] is None
    assert obs["tabulated_integral_uncertainty"] is None
    assert obs["average_formula"] == (
        "sum(component_shifts_ppm[i] * component_integrals[i] for i in range(4))"
    )


@pytest.mark.parametrize(
    ("nucleus", "mhz", "standard", "ppm", "tables"),
    [
        ("19F", "376.61", "C2H4O2F3N", "-74.5", ("S1", "S2", "S3")),
        ("9Be", "56.24", "solid BeF2", "0", ("S4", "S5", "S6")),
    ],
)
def test_nucleus_calibration(data, nucleus, mhz, standard, ppm, tables):
    channel = data["nuclei"][nucleus]
    assert channel["frequency_mhz"] == Decimal(mhz)
    assert channel["shift_reference"] == standard
    assert type(channel["reference_shift_ppm"]) in (int, Decimal)
    assert channel["reference_shift_ppm"] == Decimal(ppm)
    assert (channel["shift_table"], channel["integral_table"], channel["average_table"]) == tables


@pytest.mark.parametrize("percent", tuple(TEMPERATURE_C))
def test_experimental_coordinates(data, percent):
    state = data["states"][f"b{percent}"]
    assert state == {"bef2_percent": percent, "temperature_c": TEMPERATURE_C[percent]}


@pytest.fixture(scope="module")
def records(data):
    assert data["columns"] == [
        "state_id",
        "nucleus",
        "component_shifts_ppm",
        "component_integrals",
        "reported_average_ppm",
    ]
    assert set(data["states"]) == {f"b{x}" for x in TEMPERATURE_C}
    assert data["nuclei"].keys() == SPECTRA.keys()
    indexed = {}
    for state, nucleus, shifts, integrals, average in data["rows"]:
        key = (state, nucleus)
        assert key not in indexed, f"Duplicate spectrum: {key}"
        assert len(shifts) == len(integrals) == 4
        assert all(type(v) is Decimal and v.is_finite() for v in [*shifts, *integrals, average])
        indexed[key] = shifts, integrals, average
    assert set(indexed) == set(product(data["states"], SPECTRA))
    return indexed


@pytest.mark.parametrize(("percent", "nucleus"), CASES)
def test_tabulated_spectrum(records, percent, nucleus):
    shifts, integrals, average = records[f"b{percent}", nucleus]
    positions, weights, reported = SPECTRA[nucleus][percent]
    assert shifts == [Decimal(x) for x in positions.split()]
    assert integrals == [Decimal(x) for x in weights.split()]
    assert average == Decimal(reported)


@pytest.mark.parametrize(("percent", "nucleus"), CASES)
def test_weighted_shift(records, percent, nucleus):
    shifts, integrals, average = records[f"b{percent}", nucleus]
    # Tables S3 and S6 use the sum of products with the printed integrals.
    total = sum(s * w for s, w in zip(shifts, integrals, strict=True))
    quantum = Decimal("0.001") if nucleus == "19F" else Decimal("0.00001")
    assert total.quantize(quantum, rounding=ROUND_HALF_UP) == average
