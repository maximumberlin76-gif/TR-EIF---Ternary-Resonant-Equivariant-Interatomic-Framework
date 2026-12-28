"""Check the Gardner et al. (2025) solid FLiBe records and density relation."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from tr_eif.flibe.composition import FLiBeComposition
from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.units import FLiBeUnit, ParameterProvenance, density_parameter

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/reference/flibe_gardner_2025_solid_diffraction.json"
SOURCE_ID = "FLIBE-PRIMARY-GARDNER-2025-SOLID-DIFFRACTION"
DOI = "10.1107/S1600576725000548"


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


def test_registered_source(data):
    assert data["dataset_id"] == "tr-eif.flibe.gardner-2025.solid-diffraction.v1"
    source = data["source"]
    assert source["source_id"] == SOURCE_ID
    assert source["doi"] == DOI
    assert source["publication_url"] == f"https://doi.org/{DOI}"
    assert source["supplement_url"] == f"https://doi.org/{DOI}/vb5087sup1.zip"
    register = (ROOT / "docs/references/flibe_sources.md").read_text(encoding="utf-8")
    heading = f"### {SOURCE_ID}\n"
    assert register.count(heading) == 1
    entry = register.split(heading, 1)[1].split("\n### ", 1)[0]
    assert f"`{DOI}`" in entry
    authors = entry.strip().splitlines()[0].removesuffix(".")
    assert source["authors"] == authors.replace(", and ", " and ")
    assert source["source_location"] == "Abstract and captions to Figures 1, 5, 8 and 9."
    assert source["citation"] == "J. Appl. Cryst. 58 (2025), 435-446"


def test_solid_composition_and_unit_cell(data):
    domain = data["domain"]
    assert (domain["material"], domain["formula"]) == ("FLiBe", "Li2BeF4")
    assert domain["physical_state_id"] == "solid"
    assert domain["temperature_unit"] == "degC"
    assert domain["pressure_pa"] is None
    ratio = domain["reported_formula_unit_ratio"]
    assert ratio == {"LiF": 2, "BeF2": 1}
    composition = FLiBeComposition(ratio["LiF"], ratio["BeF2"])
    atoms = dict(composition.atomic_amounts(sum(ratio.values())))
    assert atoms == {"Li": 2, "Be": 1, "F": 4}
    cell = data["unit_cell_model"]
    assert cell["source_location"] == "Figure 1"
    assert type(cell["atom_count"]) is int
    assert cell["atom_count"] == 126
    assert divmod(cell["atom_count"], sum(atoms.values())) == (18, 0)


@pytest.mark.parametrize(
    ("key", "name"), [("ND", "Neutron diffraction"), ("XRD", "X-ray diffraction")]
)
def test_diffraction_methods(data, key, name):
    assert set(data["methods"]) == {"ND", "XRD"}
    method = data["methods"][key]
    assert method["name"] == name
    assert FLiBeEvidenceKind(method["evidence_kind"]) is FLiBeEvidenceKind.EXPERIMENTAL
    assert ParameterProvenance(method["provenance"]) is ParameterProvenance.PRIMARY_SOURCE


def test_thermal_strain(data):
    strain = data["thermal_strain"]
    assert strain["source_location"] == "Figure 5"
    assert isinstance(strain["method_ids"], list)
    assert sorted(strain["method_ids"]) == sorted(data["methods"])
    assert isinstance(strain["quantities"], list)
    assert sorted(strain["quantities"]) == ["a", "c", "unit_cell_volume"]
    assert strain["reference_temperature_c"] == 20
    assert strain["relative_change"] == "(f(T) - f(T0)) / f(T0)"
    assert strain["unit"] == "1"


def test_neutron_anisotropy(data):
    result = data["anisotropy"]
    assert result["source_location"] == "Abstract"
    assert result["method_id"] == "ND"
    assert ParameterProvenance(result["provenance"]) is ParameterProvenance.PRIMARY_SOURCE
    assert result["c_axis_expansion_excess_relative_to_a_percent"] == 54
    assert result["preferred_orientation"] == (
        "The a axes preferentially align with the propagation direction of the freezing front."
    )


def test_molar_volume_density_basis(data):
    calc = data["solid_density_calculation"]
    assert calc["source_location"] == "Figure 8"
    assert isinstance(calc["molar_volume_method_ids"], list)
    assert sorted(calc["molar_volume_method_ids"]) == sorted(data["methods"])
    assert ParameterProvenance(calc["provenance"]) is ParameterProvenance.DERIVED
    assert calc["relation"] == "density = molar_mass / molar_volume"
    basis = calc["assumptions"]
    assert basis["lithium_isotope_ratio_as_reported"] == "7Li/6Li > 99 (1)"
    assert basis["bef2_mole_fraction"] == Decimal("0.3333")
    assert basis["mixture_molar_mass_g_mol"] == Decimal("33.012")


def test_density_fit_domain(data):
    fit = data["density_relation"]
    assert fit["source_location"] == "Abstract"
    assert fit["observable_id"] == "mass_density"
    assert fit["record_kind"] == "REPORTED_LINEAR_FIT"
    assert fit["coefficient_provenance"] == ParameterProvenance.PRIMARY_SOURCE.value
    assert fit["evaluation_provenance"] == ParameterProvenance.DERIVED.value
    assert fit["temperature_min_label"] == "room temperature"
    assert fit["temperature_min_c"] is None
    assert fit["temperature_max_c"] == 459
    assert fit["coefficient_covariance"] is None
    assert fit["equation"] == "density_kg_m3 = intercept + slope * temperature_c"


@pytest.mark.parametrize(
    ("key", "notation", "unit"),
    [
        ("intercept", "2182(3)", "kg/m^3"),
        ("slope", "-0.115(2)", "kg/(m^3 degC)"),
    ],
)
def test_density_coefficient_and_uncertainty(data, key, notation, unit):
    coefficient = data["density_relation"][key]
    assert coefficient["source_notation"] == notation
    assert coefficient["unit"] == unit
    number, digits = notation[:-1].split("(")
    value = Decimal(number)
    assert coefficient["value"] == value
    assert coefficient["uncertainty"] == Decimal(digits).scaleb(value.as_tuple().exponent)


def test_derived_density_at_upper_limit(data):
    fit = data["density_relation"]
    rho = fit["intercept"]["value"] + fit["slope"]["value"] * fit["temperature_max_c"]
    assert rho == Decimal("2129.215")
    parameter = density_parameter(
        float(rho),
        ParameterProvenance(fit["evaluation_provenance"]),
        source=data["source"]["source_id"],
    )
    assert parameter.value == 2129.215
    assert parameter.unit is FLiBeUnit(fit["value_unit"])
    assert parameter.provenance is ParameterProvenance.DERIVED
    assert parameter.source == SOURCE_ID


def test_melting_volume_bound(data):
    record = data["melting_volume_change"]
    assert record["source_location"] == "Figure 9"
    assert record["record_kind"] == "REPORTED_IMAGE_ESTIMATE"
    assert record["initial_state_id"] == data["domain"]["physical_state_id"]
    assert record["final_state_id"] == "liquid"
    assert record["method"] == "Droplet imaging"
    assert record["substrate"] == "graphite"
    assert record["atmosphere"] == "argon"
    assert record["imaging_temperature_range_c"] == [370, 471]
    assert record["volume_expansion"] == {"operator": "<", "value": 5, "unit": "%"}
