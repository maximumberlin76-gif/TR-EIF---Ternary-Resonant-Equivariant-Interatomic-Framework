"""LiF-BeF2 network data from Smith et al. (2020), Table 2 and Figures 6-7."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

from .composition import FLiBeComposition
from .configuration import SpeciesCounts
from .reference_comparison import FLiBeEvidenceKind
from .species import FLiBeSpecies
from .units import ParameterProvenance

DATASET_ID = "tr-eif.flibe.smith-2020.be-f-network.v1"
SOURCE_DOI = "10.1016/j.molliq.2019.112165"

# Smith v1 at ed93021. Compact JSON, sorted keys, both tables sorted by table_row.
_CONTENT_SHA256 = "5f55b8af3940105b9ac174cd166b470eea6094cb2ed2a46df1b4cfdce539a3e1"


@dataclass(frozen=True, slots=True)
class RelatedSource:
    source_id: str
    doi: str
    source_location: str
    role: str


@dataclass(frozen=True, slots=True)
class EquilibrationStage:
    ensemble: str
    duration_ps: int
    target_pressure_pa: int | None = None


@dataclass(frozen=True, slots=True)
class NetworkMethod:
    method_id: str
    evidence_kind: FLiBeEvidenceKind | None
    model: str
    pair_parameter_dataset_id: str
    source_location: str
    time_step_fs: Decimal
    equilibration: tuple[EquilibrationStage, ...]
    production_duration_as_reported: str
    production_duration_ns_per_cell: Decimal | None


@dataclass(frozen=True, slots=True)
class LocalStructure:
    source_location: str
    table_row: int
    provenance: ParameterProvenance
    unit: str
    be_be_rdf_peak_position: Decimal
    be_f_distance: Decimal
    reported_uncertainty: Decimal | None
    shell_rule: str
    link_rule: str
    be_f_first_minimum_angstrom: Decimal | None


@dataclass(frozen=True, slots=True)
class ClusterRule:
    species: FLiBeSpecies
    operator: str
    atom_count: int


@dataclass(frozen=True, slots=True)
class Digitization:
    page_size_px: tuple[int, int]
    pixel_origin: str
    marker: str
    panel_F: str
    panel_Be: str
    x_px_at_0_and_1_F: tuple[Decimal, Decimal]
    x_px_at_0_and_1_Be: tuple[Decimal, Decimal]
    y_px_at_0_and_1: tuple[Decimal, Decimal]
    selection: str
    x_match_tolerance_px: int
    fraction_formula: str
    fraction_change_per_pixel: str
    rounding: str
    decimal_places: int
    interpolation_between_compositions: bool


@dataclass(frozen=True, slots=True)
class PolymerDefinition:
    source_location: str
    provenance: ParameterProvenance
    observable_id: str
    unit: str
    cluster_rule: ClusterRule
    normalization: tuple[tuple[FLiBeSpecies, str], ...]
    reported_uncertainty: Decimal | None
    digitization: Digitization
    columns: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PolymerMarker:
    x_px: int
    y_px: int
    fraction: Decimal


@dataclass(frozen=True, slots=True)
class NetworkPoint:
    """One Table 2 cell and its markers in Figure 7(c,d)."""

    table_row: int
    x_bef2_label: Decimal
    f_count: int
    be_count: int
    li_count: int
    total_ions: int
    fluorine: PolymerMarker
    beryllium: PolymerMarker

    @property
    def exact_x_bef2(self) -> Fraction:
        return Fraction(self.be_count, self.li_count + self.be_count)

    @property
    def composition(self) -> FLiBeComposition:
        return FLiBeComposition(self.li_count, self.be_count)

    @property
    def species_counts(self) -> SpeciesCounts:
        return (
            (FLiBeSpecies.LITHIUM, self.li_count),
            (FLiBeSpecies.BERYLLIUM, self.be_count),
            (FLiBeSpecies.FLUORINE, self.f_count),
        )


@dataclass(frozen=True, slots=True)
class FLiBeRegisteredBeFNetworkRecord:
    """Source metadata, simulation conditions and points in Table 2 order."""

    dataset_id: str
    source_id: str
    authors: str
    citation: str
    doi: str
    publication_url: str
    pdf_url: str
    publication_license: str
    license_url: str
    transcription: str
    source_file_sha256: str
    related_source: RelatedSource
    system: str
    physical_state_id: str
    temperature_k: int
    pressure_pa: int | None
    axis: str
    axis_unit: str
    composition_basis: str
    composition_labels: str
    method: NetworkMethod
    cell_source_location: str
    cell_provenance: ParameterProvenance
    row_numbering: str
    cell_columns: tuple[str, ...]
    local_structure: LocalStructure
    polymer_fractions: PolymerDefinition
    points: tuple[NetworkPoint, ...]


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}.")
        result[key] = value
    return result


def _source_decimal(token: str) -> Decimal:
    """Preserve decimal values through the JSON fingerprint round trip."""
    try:
        value = Decimal(token)
    except InvalidOperation as error:
        raise ValueError("Invalid source decimal.") from error
    if not value.is_finite() or Decimal(str(float(value))) != value:
        raise ValueError(f"Invalid registered numeric value: {token}.")
    return value


def _index(data: dict, name: str, width: int) -> dict[int, list]:
    section = data.get(name)
    rows = section.get("rows") if isinstance(section, dict) else None
    if not isinstance(rows, list) or len(rows) != 7:
        raise ValueError(f"Expected seven rows in {name}.")
    indexed = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != width or type(row[0]) is not int:
            raise ValueError(f"Invalid row in {name}.")
        if row[0] in indexed:
            raise ValueError(f"Duplicate table row {row[0]} in {name}.")
        indexed[row[0]] = row
    rows.sort(key=lambda row: row[0])
    return indexed


def load_flibe_be_f_network_source_record(path: str | Path) -> FLiBeRegisteredBeFNetworkRecord:
    """Verify Smith v1 and join the two tables by their one-based source row."""
    if not isinstance(path, (str, Path)):
        raise TypeError("path must be a string or pathlib.Path.")
    raw = Path(path).read_bytes()
    data = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_float=_source_decimal,
        parse_constant=_source_decimal,
    )
    if not isinstance(data, dict) or data.get("dataset_id") != DATASET_ID:
        raise ValueError("Expected the Smith 2020 Be-F network dataset.")
    source = data.get("source")
    if not isinstance(source, dict) or source.get("doi") != SOURCE_DOI:
        raise ValueError("Expected the Smith 2020 source DOI.")
    cells = _index(data, "cells", 6)
    markers = _index(data, "polymer_fractions", 7)
    if cells.keys() != markers.keys():
        raise ValueError("Cell and polymer fraction row identifiers differ.")
    text = json.dumps(data, default=float, sort_keys=True, allow_nan=False, separators=(",", ":"))
    if hashlib.sha256(text.encode("ascii")).hexdigest() != _CONTENT_SHA256:
        raise ValueError("Be-F network data differ from Smith v1.")

    points = []
    for row in sorted(cells):
        _, fx, fy, bx, by, f, be = markers[row]
        points.append(
            NetworkPoint(*cells[row], PolymerMarker(fx, fy, f), PolymerMarker(bx, by, be))
        )

    method = data["method"]
    method["equilibration"] = tuple(EquilibrationStage(**s) for s in method["equilibration"])
    local = data["local_structure"]
    local["provenance"] = ParameterProvenance(local["provenance"])
    table = data["cells"]
    polymer = data["polymer_fractions"]
    polymer.pop("rows")
    polymer["columns"] = tuple(polymer["columns"])
    polymer["provenance"] = ParameterProvenance(polymer["provenance"])
    rule = polymer["cluster_rule"]
    rule["species"] = FLiBeSpecies(rule["species"])
    polymer["cluster_rule"] = ClusterRule(**rule)
    polymer["normalization"] = tuple(
        (FLiBeSpecies(s), polymer["normalization"][s]) for s in ("F", "Be")
    )
    axes = polymer["digitization"]
    for key in ("page_size_px", "x_px_at_0_and_1_F", "x_px_at_0_and_1_Be", "y_px_at_0_and_1"):
        axes[key] = tuple(axes[key])
    polymer["digitization"] = Digitization(**axes)

    return FLiBeRegisteredBeFNetworkRecord(
        dataset_id=data["dataset_id"],
        **source,
        source_file_sha256=hashlib.sha256(raw).hexdigest(),
        related_source=RelatedSource(**data["related_source"]),
        **data["domain"],
        method=NetworkMethod(**method),
        cell_source_location=table["source_location"],
        cell_provenance=ParameterProvenance(table["provenance"]),
        row_numbering=table["row_numbering"],
        cell_columns=tuple(table["columns"]),
        local_structure=LocalStructure(**local),
        polymer_fractions=PolymerDefinition(**polymer),
        points=tuple(points),
    )
