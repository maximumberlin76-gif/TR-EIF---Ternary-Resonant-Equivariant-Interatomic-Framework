"""Solid Li2BeF4 diffraction and melting records from Gardner et al. (2025)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation, localcontext
from pathlib import Path

from .composition import FLiBeComposition
from .reference_comparison import FLiBeEvidenceKind
from .units import FLiBeUnit, ParameterProvenance

DATASET_ID = "tr-eif.flibe.gardner-2025.solid-diffraction.v1"
SOURCE_DOI = "10.1107/S1600576725000548"

# Gardner v1 at 914d3eb, compact JSON with sorted object keys and source array order.
_CONTENT_SHA256 = "290e42396a3097263e547cf21c952a995ddb7c8a525515e6c84cf91eb41f059d"


@dataclass(frozen=True, slots=True)
class DiffractionMethod:
    method_id: str
    name: str
    evidence_kind: FLiBeEvidenceKind
    provenance: ParameterProvenance


@dataclass(frozen=True, slots=True)
class UnitCellModel:
    source_location: str
    atom_count: int


@dataclass(frozen=True, slots=True)
class ThermalStrain:
    source_location: str
    method_ids: tuple[str, ...]
    quantities: tuple[str, ...]
    reference_temperature_c: int
    relative_change: str
    unit: str


@dataclass(frozen=True, slots=True)
class Anisotropy:
    source_location: str
    method_id: str
    provenance: ParameterProvenance
    c_axis_expansion_excess_relative_to_a_percent: int
    preferred_orientation: str


@dataclass(frozen=True, slots=True)
class SolidDensityCalculation:
    """Molar-volume methods and mixture assumptions in Figure 8."""

    source_location: str
    molar_volume_method_ids: tuple[str, ...]
    provenance: ParameterProvenance
    relation: str
    lithium_isotope_ratio_as_reported: str
    bef2_mole_fraction: Decimal
    mixture_molar_mass_g_mol: Decimal


@dataclass(frozen=True, slots=True)
class DensityCoefficient:
    value: Decimal
    uncertainty: Decimal
    unit: str
    source_notation: str


@dataclass(frozen=True, slots=True)
class SolidDensityRelation:
    """Reported fit, temperature limits and provenance of evaluated densities."""

    source_location: str
    observable_id: str
    value_unit: FLiBeUnit
    record_kind: str
    coefficient_provenance: ParameterProvenance
    evaluation_provenance: ParameterProvenance
    temperature_min_label: str
    temperature_min_c: int | None
    temperature_max_c: int
    equation: str
    intercept: DensityCoefficient
    slope: DensityCoefficient
    coefficient_covariance: Decimal | None

    @property
    def density_at_upper_limit_kg_m3(self) -> Decimal:
        with localcontext(Context(prec=28)):
            return self.intercept.value + self.slope.value * self.temperature_max_c


@dataclass(frozen=True, slots=True)
class VolumeExpansionBound:
    operator: str
    value: int
    unit: str


@dataclass(frozen=True, slots=True)
class MeltingVolumeChange:
    """Image-based volume expansion bound and imaging conditions in Figure 9."""

    source_location: str
    record_kind: str
    initial_state_id: str
    final_state_id: str
    method: str
    substrate: str
    atmosphere: str
    imaging_temperature_range_c: tuple[int, int]
    volume_expansion: VolumeExpansionBound


@dataclass(frozen=True, slots=True)
class FLiBeRegisteredSolidDiffractionRecord:
    """One registered dataset with its original file fingerprint."""

    dataset_id: str
    source_id: str
    authors: str
    citation: str
    doi: str
    publication_url: str
    supplement_url: str
    source_location: str
    transcription: str
    source_file_sha256: str
    material: str
    formula: str
    physical_state_id: str
    reported_formula_unit_ratio: tuple[int, int]
    temperature_unit: str
    pressure_pa: int | None
    methods: tuple[DiffractionMethod, ...]
    unit_cell_model: UnitCellModel
    thermal_strain: ThermalStrain
    anisotropy: Anisotropy
    solid_density_calculation: SolidDensityCalculation
    density_relation: SolidDensityRelation
    melting_volume_change: MeltingVolumeChange

    @property
    def composition(self) -> FLiBeComposition:
        """Normalize the reported LiF and BeF2 amounts in that order."""
        return FLiBeComposition(*self.reported_formula_unit_ratio)


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}.")
        result[key] = value
    return result


def _source_decimal(token: str) -> Decimal:
    """Check that the JSON fingerprint preserves the source decimal value."""
    try:
        value = Decimal(token)
    except InvalidOperation as error:
        raise ValueError("Invalid source decimal.") from error
    if not value.is_finite() or Decimal(str(float(value))) != value:
        raise ValueError(f"Invalid registered numeric value: {token}.")
    return value


def _coefficient(item: dict) -> DensityCoefficient:
    return DensityCoefficient(
        value=Decimal(item["value"]),
        uncertainty=Decimal(item["uncertainty"]),
        unit=item["unit"],
        source_notation=item["source_notation"],
    )


def load_flibe_solid_diffraction_source_record(
    path: str | Path,
) -> FLiBeRegisteredSolidDiffractionRecord:
    """Read the Gardner v1 record and verify its registered content."""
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
        raise ValueError("Expected the Gardner 2025 solid diffraction dataset.")
    source = data.get("source")
    if not isinstance(source, dict) or source.get("doi") != SOURCE_DOI:
        raise ValueError("Expected the Gardner 2025 source DOI.")
    text = json.dumps(data, default=float, sort_keys=True, allow_nan=False, separators=(",", ":"))
    if hashlib.sha256(text.encode("ascii")).hexdigest() != _CONTENT_SHA256:
        raise ValueError("Solid diffraction data differ from Gardner v1.")

    domain = data["domain"]
    ratio = domain["reported_formula_unit_ratio"]
    domain["reported_formula_unit_ratio"] = (ratio["LiF"], ratio["BeF2"])
    methods = tuple(
        DiffractionMethod(
            method_id=key,
            name=item["name"],
            evidence_kind=FLiBeEvidenceKind(item["evidence_kind"]),
            provenance=ParameterProvenance(item["provenance"]),
        )
        for key, item in sorted(data["methods"].items())
    )
    strain = data["thermal_strain"]
    strain["method_ids"] = tuple(strain["method_ids"])
    strain["quantities"] = tuple(strain["quantities"])
    axes = data["anisotropy"]
    axes["provenance"] = ParameterProvenance(axes["provenance"])
    calc = data["solid_density_calculation"]
    calc["molar_volume_method_ids"] = tuple(calc["molar_volume_method_ids"])
    calc["provenance"] = ParameterProvenance(calc["provenance"])
    calc.update(calc.pop("assumptions"))
    fit = data["density_relation"]
    fit["value_unit"] = FLiBeUnit(fit["value_unit"])
    for key in ("coefficient_provenance", "evaluation_provenance"):
        fit[key] = ParameterProvenance(fit[key])
    for key in ("intercept", "slope"):
        fit[key] = _coefficient(fit[key])
    melt = data["melting_volume_change"]
    melt["imaging_temperature_range_c"] = tuple(melt["imaging_temperature_range_c"])
    melt["volume_expansion"] = VolumeExpansionBound(**melt["volume_expansion"])

    return FLiBeRegisteredSolidDiffractionRecord(
        dataset_id=data["dataset_id"],
        source_file_sha256=hashlib.sha256(raw).hexdigest(),
        **source,
        **domain,
        methods=methods,
        unit_cell_model=UnitCellModel(**data["unit_cell_model"]),
        thermal_strain=ThermalStrain(**strain),
        anisotropy=Anisotropy(**axes),
        solid_density_calculation=SolidDensityCalculation(**calc),
        density_relation=SolidDensityRelation(**fit),
        melting_volume_change=MeltingVolumeChange(**melt),
    )
