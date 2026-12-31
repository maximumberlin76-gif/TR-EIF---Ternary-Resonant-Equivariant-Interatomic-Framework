"""Check the LiF-BeF2 self-diffusion fits in Ohno (1984), Eq. (3) and Table 1."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from tr_eif.flibe.composition import FLiBeComposition
from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.species import FLiBeSpecies
from tr_eif.flibe.units import FLiBeUnit, ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/reference/flibe_ohno_1984_self_diffusion.json"
DOI = "10.1149/198402.0031PV"

# Table 1, p. 34. D0 in m^2/s, E and its reported uncertainty in kJ/mol, limits in degC.
TABLE = {
    1: ("Li2BeF4", "Li", "9.27e-7", "32.5", "8.4", 470, 640),
    2: ("Li2BeF4", "F", "6.61e-1", "128.1", "14.2", 510, 650),
    3: ("LiBeF3", "Li", "1.12e-6", "38.7", "12.5", 440, 560),
    4: ("LiBeF3", "F", "3.16e0", "144.0", "16.3", 450, 670),
}


def _unique(items):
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
        object_pairs_hook=_unique,
    )


@pytest.fixture(scope="module")
def rows(data):
    fits = data["fits"]
    assert fits["columns"] == [
        "table_row",
        "formula",
        "species",
        "D0_m2_s",
        "E_kJ_mol",
        "E_uncertainty_kJ_mol",
        "temperature_min_c",
        "temperature_max_c",
    ]
    assert isinstance(fits["rows"], list)
    indexed = {}
    for row in fits["rows"]:
        assert isinstance(row, list) and len(row) == len(fits["columns"])
        number = row[0]
        assert type(number) is int and number not in indexed
        indexed[number] = row[1:]
    assert indexed.keys() == TABLE.keys()
    return indexed


def test_source(data):
    assert data["dataset_id"] == "tr-eif.flibe.ohno-1984.self-diffusion.v1"
    source = data["source"]
    assert source["source_id"] == source["doi"] == DOI
    assert source["publication_url"] == f"https://doi.org/{DOI}"
    assert source["authors"] == "Hideo Ohno"
    assert source["title"] == (
        "Characteristic Diffusion Phenomena of Fluorine in Molten LiF-BeF2 and NaF-BeF2 Systems"
    )
    assert (
        source["citation"] == "Proceedings of The Electrochemical Society, PV 1984-2 (1984), 31-43"
    )
    assert source["source_location"] == "Equation (3) and Table 1, p. 34"
    assert source["selection"] == "LiF-BeF2 mixtures, data rows 1-4 in publication order."


def test_liquid_domain(data):
    domain = data["domain"]
    assert domain["system"] == "LiF-BeF2"
    assert domain["physical_state_id"] == "liquid"
    assert domain["pressure_pa"] is None
    assert domain["composition_basis"] == "Formula-unit ratios from the reported compounds"
    assert set(domain["formula_unit_ratios"]) == {"Li2BeF4", "LiBeF3"}


@pytest.mark.parametrize(("formula", "li", "be", "f"), [("Li2BeF4", 2, 1, 4), ("LiBeF3", 1, 1, 3)])
def test_composition(data, formula, li, be, f):
    ratio = data["domain"]["formula_unit_ratios"][formula]
    assert all(type(count) is int for count in ratio.values())
    assert ratio == {"LiF": li, "BeF2": be}
    composition = FLiBeComposition(ratio["LiF"], ratio["BeF2"])
    assert dict(composition.atomic_amounts(li + be)) == {"Li": li, "Be": be, "F": f}


def test_tracer_method(data):
    method = data["method"]
    assert method["observable_id"] == "self_diffusion_coefficient"
    assert method["evidence_kind"] == FLiBeEvidenceKind.EXPERIMENTAL.value
    assert method["measurement"] == "Capillary reservoir tracer diffusion"
    assert method["source_location"] == "Experimental procedure, pp. 32-33, and Figures 2-3, p. 35"
    assert method["tracers"] == {
        FLiBeSpecies.LITHIUM.value: {"isotope": "6Li", "detection": "Ion micro mass analysis"},
        FLiBeSpecies.FLUORINE.value: {"isotope": "18F", "detection": "Gamma ray spectrometry"},
    }


def test_fit_provenance(data):
    relation = data["relation"]
    assert relation["record_kind"] == "REPORTED_ARRHENIUS_FIT"
    assert relation["fit_method"] == "Least squares"
    assert relation["coefficient_provenance"] == ParameterProvenance.PRIMARY_SOURCE.value
    assert relation["evaluation_provenance"] == ParameterProvenance.DERIVED.value
    assert relation["E_uncertainty"] == "Reported plus-minus value in kJ/mol"
    assert relation["uncertainty_type"] is None
    assert relation["D0_uncertainty"] is None
    assert relation["coefficient_covariance"] is None


def test_equation_and_units(data):
    relation = data["relation"]
    assert relation["equation"] == "D = D0 * exp(-E / (R * T))"
    assert relation["D_unit"] == relation["D0_unit"] == "m^2/s"
    assert relation["E_unit"] == "kJ/mol"
    assert relation["R_unit"] == "kJ/(mol*K)"
    assert relation["T_unit"] == FLiBeUnit.KELVIN.value
    assert relation["temperature_conversion"] == "T = temperature_c + 273.15"
    assert (
        relation["temperature_domain"] == "Observed range for each compound and species in Table 1"
    )
    assert relation["extrapolation"] is False


@pytest.mark.parametrize("number", list(TABLE))
def test_table_row(rows, number):
    formula, species, d0, energy, uncertainty, low, high = rows[number]
    compound, symbol, prefactor, e, u, start, stop = TABLE[number]
    assert (formula, species) == (compound, symbol)
    assert (d0, energy, uncertainty) == (Decimal(prefactor), Decimal(e), Decimal(u))
    assert type(low) is int and type(high) is int
    assert (low, high) == (start, stop)


@pytest.mark.parametrize(
    ("formula", "lower_k", "upper_k"),
    [("Li2BeF4", "783.15", "913.15"), ("LiBeF3", "723.15", "833.15")],
)
def test_shared_li_f_interval(data, rows, formula, lower_k, upper_k):
    selected = [row for row in rows.values() if row[0] == formula]
    assert len(selected) == 2
    assert {row[1] for row in selected} == set(data["method"]["tracers"])
    offset = Decimal("273.15")
    assert max(row[-2] for row in selected) + offset == Decimal(lower_k)
    assert min(row[-1] for row in selected) + offset == Decimal(upper_k)
