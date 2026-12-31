"""LiF-BeF2 tracer self-diffusion fits from Ohno (1984), Eq. (3) and Table 1."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation, localcontext
from pathlib import Path

from .composition import FLiBeComposition
from .reference_comparison import FLiBeEvidenceKind
from .species import FLiBeSpecies
from .units import FLiBeUnit, ParameterProvenance

DATASET_ID = "tr-eif.flibe.ohno-1984.self-diffusion.v1"
SOURCE_DOI = "10.1149/198402.0031PV"

# Ohno v1 at 79188a1. Compact JSON, sorted keys, fits sorted by table_row.
_CONTENT_SHA256 = "9d26dcf7de5402a96ba14c74ae3d61642e95e1c6738bbec8495fa41dff2c65c9"


@dataclass(frozen=True, slots=True)
class ArrheniusRelation:
    record_kind: str
    fit_method: str
    coefficient_provenance: ParameterProvenance
    evaluation_provenance: ParameterProvenance
    equation: str
    D_unit: str
    D0_unit: str
    E_unit: str
    R_unit: str
    T_unit: FLiBeUnit
    temperature_conversion: str
    temperature_domain: str
    extrapolation: bool
    E_uncertainty: str
    uncertainty_type: str | None
    D0_uncertainty: Decimal | None
    coefficient_covariance: Decimal | None


@dataclass(frozen=True, slots=True)
class FLiBeRegisteredSelfDiffusionRecord:
    """One Table 1 fit with its tracer, composition and reported interval."""

    dataset_id: str
    source_id: str
    authors: str
    title: str
    citation: str
    doi: str
    publication_url: str
    source_location: str
    selection: str
    source_file_sha256: str
    system: str
    physical_state_id: str
    pressure_pa: int | None
    composition_basis: str
    formula_unit_ratio: tuple[int, int]
    evidence_kind: FLiBeEvidenceKind
    observable_id: str
    measurement: str
    method_location: str
    isotope: str
    detection: str
    relation: ArrheniusRelation
    row_index: int
    table_row: int
    formula: str
    species: FLiBeSpecies
    D0_m2_s: Decimal
    E_kJ_mol: Decimal
    E_uncertainty_kJ_mol: Decimal
    temperature_min_c: int
    temperature_max_c: int

    @property
    def record_id(self) -> str:
        return f"{self.dataset_id}/{self.formula}/{self.species.value}"

    @property
    def composition(self) -> FLiBeComposition:
        """Normalize the LiF and BeF2 formula-unit counts in that order."""
        return FLiBeComposition(*self.formula_unit_ratio)

    @property
    def temperature_min_k(self) -> Decimal:
        with localcontext(Context(prec=28)):
            return self.temperature_min_c + Decimal("273.15")

    @property
    def temperature_max_k(self) -> Decimal:
        with localcontext(Context(prec=28)):
            return self.temperature_max_c + Decimal("273.15")


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}.")
        result[key] = value
    return result


def _source_decimal(token: str) -> Decimal:
    """Check the JSON fingerprint round trip and retain the source decimal."""
    try:
        value = Decimal(token)
    except InvalidOperation as error:
        raise ValueError("Invalid source decimal.") from error
    if not value.is_finite() or Decimal(str(float(value))) != value:
        raise ValueError(f"Invalid registered numeric value: {token}.")
    return value


def load_flibe_self_diffusion_source_records(
    path: str | Path,
) -> tuple[FLiBeRegisteredSelfDiffusionRecord, ...]:
    """Return fits in Table 1 order with zero-based row indices in the input file."""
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
        raise ValueError("Expected the Ohno 1984 self-diffusion dataset.")
    source = data.get("source")
    if not isinstance(source, dict) or source.get("doi") != SOURCE_DOI:
        raise ValueError("Expected the Ohno 1984 source DOI.")
    fits = data.get("fits")
    rows = fits.get("rows") if isinstance(fits, dict) else None
    if not isinstance(rows, list) or len(rows) != 4:
        raise ValueError("Expected four LiF-BeF2 fits.")
    indices = {}
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != 8 or type(row[0]) is not int:
            raise ValueError(f"Invalid fit at row index {i}.")
        if row[0] in indices:
            raise ValueError(f"Duplicate Table 1 row: {row[0]}.")
        indices[row[0]] = i
    rows.sort(key=lambda row: row[0])
    text = json.dumps(data, default=float, sort_keys=True, allow_nan=False, separators=(",", ":"))
    if hashlib.sha256(text.encode("ascii")).hexdigest() != _CONTENT_SHA256:
        raise ValueError("Self-diffusion data differ from Ohno v1.")

    domain = data["domain"]
    ratios = domain.pop("formula_unit_ratios")
    method = data["method"]
    params = data["relation"]
    for key in ("coefficient_provenance", "evaluation_provenance"):
        params[key] = ParameterProvenance(params[key])
    params["T_unit"] = FLiBeUnit(params["T_unit"])
    relation = ArrheniusRelation(**params)
    digest = hashlib.sha256(raw).hexdigest()
    records = []
    for number, formula, symbol, d0, energy, uncertainty, low, high in rows:
        ratio = ratios[formula]
        records.append(
            FLiBeRegisteredSelfDiffusionRecord(
                dataset_id=data["dataset_id"],
                **source,
                source_file_sha256=digest,
                **domain,
                formula_unit_ratio=(ratio["LiF"], ratio["BeF2"]),
                evidence_kind=FLiBeEvidenceKind(method["evidence_kind"]),
                observable_id=method["observable_id"],
                measurement=method["measurement"],
                method_location=method["source_location"],
                **method["tracers"][symbol],
                relation=relation,
                row_index=indices[number],
                table_row=number,
                formula=formula,
                species=FLiBeSpecies(symbol),
                D0_m2_s=d0,
                E_kJ_mol=energy,
                E_uncertainty_kJ_mol=uncertainty,
                temperature_min_c=low,
                temperature_max_c=high,
            )
        )
    return tuple(records)
