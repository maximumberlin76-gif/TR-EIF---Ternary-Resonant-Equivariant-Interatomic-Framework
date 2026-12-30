"""Check Smith et al. (2020) Table 2, Be-F distances and Figure 7(c,d)."""

import json
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tr_eif.flibe.charge import formal_charge_from_symbol
from tr_eif.flibe.composition import FLiBeComposition
from tr_eif.flibe.registered_pair_coefficients import load_flibe_registered_pair_parameters
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "data/reference"
DATA = REFERENCE / "flibe_smith_2020_be_f_network.json"
PAIRS = REFERENCE / "flibe_smith_2020_pim_pair_coefficients.json"

# Table 2 labels in publication order for all cells sampled at 1135 K.
LABELS = tuple(
    Decimal(x)
    for x in (
        "0 0.049 0.099 0.148 0.2 0.25 0.301 0.33 0.35 0.397 0.451 0.5 "
        "0.507 0.553 0.602 0.652 0.704 0.75 0.801 0.85 0.905 0.952 1"
    ).split()
)

# Table row -> (F, Be, Li, total ions).
COUNTS = {
    6: (305, 61, 183, 549),
    7: (311, 72, 167, 550),
    9: (316, 82, 152, 550),
    10: (320, 91, 138, 549),
    11: (325, 101, 123, 549),
    12: (330, 110, 110, 550),
    14: (334, 119, 96, 549),
}

# Open square centers in panels 7c (F) and 7d (Be).
MARKERS = {
    6: (306, 792, 782, 788),
    7: (322, 773, 798, 762),
    9: (338, 736, 814, 720),
    10: (353, 685, 829, 667),
    11: (370, 631, 846, 611),
    12: (386, 585, 862, 576),
    14: (403, 562, 879, 557),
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


def _index(section, columns):
    assert section["columns"] == columns.split()
    rows = section["rows"]
    assert isinstance(rows, list) and len(rows) == len(COUNTS)
    indexed = {}
    for row in rows:
        assert len(row) == len(section["columns"])
        key = row[0]
        assert type(key) is int and key not in indexed
        indexed[key] = row[1:]
    assert indexed.keys() == COUNTS.keys()
    return indexed


@pytest.fixture(scope="module")
def cells(data):
    return _index(data["cells"], "table_row x_BeF2 F Be Li total_ions")


@pytest.fixture(scope="module")
def fractions(data):
    return _index(
        data["polymer_fractions"],
        "table_row F_x_px F_y_px Be_x_px Be_y_px F_fraction Be_fraction",
    )


def test_sources(data):
    assert data["dataset_id"] == "tr-eif.flibe.smith-2020.be-f-network.v1"
    source = data["source"]
    pairs = load_flibe_registered_pair_parameters(PAIRS)
    assert source["source_id"] == source["doi"] == pairs.source_doi
    assert source["doi"] == "10.1016/j.molliq.2019.112165"
    authors = pairs.source_authors
    assert source["authors"] == ", ".join(authors[:-1]) + " and " + authors[-1]
    assert source["citation"] == "Journal of Molecular Liquids 299 (2020) 112165"
    assert source["publication_url"] == f"https://doi.org/{pairs.source_doi}"
    assert source["publication_license"] == "CC BY 4.0"
    assert source["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    assert data["method"]["pair_parameter_dataset_id"] == pairs.dataset_id
    related = data["related_source"]
    assert related["source_id"] == "FLIBE-COMPUTATIONAL-SALANNE-2006-NETWORK"
    assert related["doi"] == "10.1021/jp061002u"
    register = (ROOT / "docs/references/flibe_sources.md").read_text(encoding="utf-8")
    heading = f"### {related['source_id']}\n"
    assert register.count(heading) == 1
    entry = register.split(heading)[1].split("\n---", 1)[0]
    assert f"`{related['doi']}`" in entry


def test_simulation_conditions(data):
    domain = data["domain"]
    assert (domain["system"], domain["physical_state_id"]) == ("LiF-BeF2", "liquid")
    assert (domain["axis"], domain["axis_unit"]) == ("x_BeF2", "1")
    assert domain["temperature_k"] == 1135
    assert domain["pressure_pa"] is None
    method = data["method"]
    assert method["method_id"] == "PIM_MD"
    assert method["evidence_kind"] is None
    assert method["time_step_fs"] == Decimal("0.5")
    assert method["equilibration"] == [
        {"ensemble": "NPT", "duration_ps": 1000, "target_pressure_pa": 0},
        {"ensemble": "NVT", "duration_ps": 200},
    ]
    assert type(method["equilibration"][0]["target_pressure_pa"]) is int
    assert method["production_duration_as_reported"] == "5 to 10-20 ns"
    assert method["production_duration_ns_per_cell"] is None


@pytest.mark.parametrize("row", list(COUNTS))
def test_cell(data, cells, row):
    assert data["cells"]["source_location"] == "Table 2, p. 3"
    assert data["cells"]["provenance"] == ParameterProvenance.PRIMARY_SOURCE.value
    label, f, be, li, total = cells[row]
    assert all(type(n) is int for n in (f, be, li, total))
    assert (f, be, li, total) == COUNTS[row]
    assert f + be + li == total
    assert label == LABELS[row - 1]
    assert abs(Fraction(be, li + be) - Fraction(label)) <= Fraction(1, 2000)
    counts = {"Li": li, "Be": be, "F": f}
    amounts = FLiBeComposition(li, be).atomic_amounts(li + be)
    assert dict(amounts) == pytest.approx(counts, rel=0, abs=1e-12)
    assert sum(n * formal_charge_from_symbol(s) for s, n in counts.items()) == 0


def test_local_structure(data, cells):
    local = data["local_structure"]
    assert local["source_location"] == "Section 4.1.3, pp. 6-7 and Figure 6, p. 8"
    assert local["table_row"] == 12
    assert cells[local["table_row"]][0] == Decimal("0.5")
    assert local["provenance"] == ParameterProvenance.PRIMARY_SOURCE.value
    assert local["unit"] == "angstrom"
    assert local["be_be_rdf_peak_position"] == Decimal("3.03")
    assert local["be_f_distance"] == Decimal("1.57")
    assert local["be_f_first_minimum_angstrom"] is None
    assert local["reported_uncertainty"] is None
    assert local["shell_rule"] == (
        "A fluorine ion belongs to the Be first shell at distances strictly below "
        "the first local minimum of the Be-F radial distribution function."
    )
    assert local["link_rule"] == (
        "Two Be centers are linked when their first shells share a fluorine ion."
    )


def test_polymer_definition(data):
    p = data["polymer_fractions"]
    assert p["source_location"] == "Section 4.1.3, p. 7 and Figure 7(c,d), p. 9"
    assert p["provenance"] == ParameterProvenance.DERIVED.value
    assert p["observable_id"] == "atom_fraction_in_polymer_clusters"
    assert p["unit"] == "1"
    assert p["cluster_rule"] == {"species": "Be", "operator": ">", "atom_count": 4}
    assert p["reported_uncertainty"] is None
    for s in ("F", "Be"):
        assert p["normalization"][s] == f"{s} atoms in polymer clusters divided by all {s} atoms."


def test_calibration(data):
    d = data["polymer_fractions"]["digitization"]
    assert d["page_size_px"] == [1191, 1588]
    assert (d["panel_F"], d["panel_Be"]) == ("7c", "7d")
    assert d["x_px_at_0_and_1_F"] == [Decimal("226.4"), Decimal("544.8")]
    assert d["x_px_at_0_and_1_Be"] == [Decimal("702.5"), Decimal("1021.0")]
    assert d["y_px_at_0_and_1"] == [Decimal("799.6"), Decimal("549.3")]
    assert type(d["x_match_tolerance_px"]) is int and d["x_match_tolerance_px"] == 1
    assert d["fraction_formula"] == "(799.6 - y_px) / (799.6 - 549.3)"
    assert d["fraction_change_per_pixel"] == "1 / (799.6 - 549.3)"
    assert (d["rounding"], d["decimal_places"]) == (ROUND_HALF_UP, 2)
    assert d["interpolation_between_compositions"] is False


@pytest.mark.parametrize("row", list(COUNTS))
@pytest.mark.parametrize(("species", "index"), [("F", 0), ("Be", 1)])
def test_marker_and_fraction(data, cells, fractions, row, species, index):
    d = data["polymer_fractions"]["digitization"]
    values = fractions[row]
    assert tuple(values[:4]) == MARKERS[row]
    x, y = values[2 * index : 2 * index + 2]
    assert type(x) is int and type(y) is int
    left, right = d[f"x_px_at_0_and_1_{species}"]
    matches = [
        i
        for i, label in enumerate(LABELS, start=1)
        if abs(x - (left + label * (right - left))) <= d["x_match_tolerance_px"]
    ]
    assert matches == [row]
    assert cells[row][0] == LABELS[row - 1]

    bottom, top = d["y_px_at_0_and_1"]
    assert top <= y <= bottom
    fraction = (bottom - y) / (bottom - top)
    quantum = Decimal(1).scaleb(-d["decimal_places"])
    assert values[4 + index] == fraction.quantize(quantum, rounding=d["rounding"])
