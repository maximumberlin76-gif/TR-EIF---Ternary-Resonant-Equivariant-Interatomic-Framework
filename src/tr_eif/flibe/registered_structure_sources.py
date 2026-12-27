"""Typed liquid FLiBe data from Fayfar et al., PRX Energy 3, 013001 (2024), Table I."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import isfinite
from pathlib import Path

from .composition import FLiBeComposition
from .configuration import SpeciesCounts
from .reference_comparison import FLiBeEvidenceKind
from .species import FLIBE_SPECIES, FLiBeSpecies
from .units import ParameterProvenance

DATASET_ID = "tr-eif.flibe.fayfar-2024.local-structure.v1"
SOURCE_DOI = "10.1103/PRXEnergy.3.013001"

# Registered v1 JSON at e5aff2d. Metadata includes every field except rows.
# The row fingerprint uses (pair, state_id) order. The file fingerprint uses raw bytes.
_METADATA_SHA256 = "ca95af49f8a9cbb725795cc1a92fecafacf32496c766bdbf92095727f7657f7e"
_ROWS_SHA256 = "962fc4a13dd4eeaa6d59cb03240ca2c6d2f8709c6aa53cd031793415c415f282"


@dataclass(frozen=True, slots=True)
class FLiBeStructureSourceState:
    """One experimental or simulated state with the reported pressure sign."""

    state_id: str
    method_id: str
    evidence_kind: FLiBeEvidenceKind | None
    provenance: ParameterProvenance
    composition: FLiBeComposition
    composition_basis: str
    physical_state_id: str
    temperature_c: int
    pressure_mpa: int | None
    cell_edge_angstrom: float | None
    density_g_ml: float | None
    atom_counts: SpeciesCounts | None
    instrument: str | None
    sample: str | None
    exposure_h_per_temperature: float | None
    approximate_exposure_min: int | None
    q_max_before_filtering_inverse_angstrom: int | None
    fourier_q_max_inverse_angstrom: int | None
    processing: str | None
    model: str | None
    plane_wave_cutoff_ev: int | None
    electronic_convergence_ev: float | None
    sampling: str | None
    pressure_basis: str | None

    @property
    def temperature_k(self) -> float:
        return self.temperature_c + 273.15

    @property
    def pressure_pa(self) -> float | None:
        return None if self.pressure_mpa is None else self.pressure_mpa * 1e6

    @property
    def density_kg_m3(self) -> float | None:
        return None if self.density_g_ml is None else self.density_g_ml * 1000.0


@dataclass(frozen=True, slots=True)
class FLiBeRegisteredStructureRecord:
    """One fitted peak and its optional coordination result in source units."""

    dataset_id: str
    source_id: str
    doi: str
    source_location: str
    source_file_sha256: str
    row_index: int
    state: FLiBeStructureSourceState
    pair: str
    center: FLiBeSpecies
    neighbor: FLiBeSpecies
    r_min_angstrom: float | None
    first_peak_angstrom: float
    peak_uncertainty_angstrom: float
    coordination_number: float | None
    coordination_uncertainty: float | None
    peak_definition: str
    coordination_definition: str | None
    normalization: str
    uncertainty_definition: str

    @property
    def record_id(self) -> str:
        """Stable table identity independent of the file's row order."""
        return f"{self.dataset_id}/{self.pair}/{self.state.state_id}"


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}.")
        result[key] = value
    return result


def _source_float(token: str) -> float:
    """Reject nonfinite values and decimal changes hidden by float rounding."""
    number = float(token)
    try:
        exact = Decimal(token)
    except InvalidOperation as error:
        raise ValueError("Invalid source decimal.") from error
    if not isfinite(number) or Decimal(str(number)) != exact:
        raise ValueError(f"Invalid registered numeric value: {token}.")
    return number


def _digest(value: object) -> str:
    text = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _state(state_id: str, data: dict) -> FLiBeStructureSourceState:
    state = data["states"][state_id]
    method = data["methods"][state["method"]]
    kind = method["evidence_kind"]
    ratio = data["domain"]["reported_formula_unit_ratio"]
    counts = method.get("atom_counts")
    return FLiBeStructureSourceState(
        state_id=state_id,
        method_id=state["method"],
        evidence_kind=None if kind is None else FLiBeEvidenceKind(kind),
        provenance=ParameterProvenance(method["provenance"]),
        composition=FLiBeComposition(ratio["LiF"], ratio["BeF2"]),
        composition_basis=data["domain"]["composition_basis"],
        physical_state_id=data["domain"]["physical_state_id"],
        temperature_c=state["temperature_c"],
        pressure_mpa=state["pressure_mpa"],
        cell_edge_angstrom=state.get("cell_edge_angstrom"),
        density_g_ml=state.get("density_g_ml"),
        atom_counts=None if counts is None else tuple((s, counts[s.value]) for s in FLIBE_SPECIES),
        instrument=method.get("instrument"),
        sample=method.get("sample"),
        exposure_h_per_temperature=method.get("exposure_h_per_temperature"),
        approximate_exposure_min=method.get("approximate_exposure_min"),
        q_max_before_filtering_inverse_angstrom=method.get(
            "q_max_before_filtering_inverse_angstrom"
        ),
        fourier_q_max_inverse_angstrom=method.get("fourier_q_max_inverse_angstrom"),
        processing=method.get("processing"),
        model=method.get("model"),
        plane_wave_cutoff_ev=method.get("plane_wave_cutoff_ev"),
        electronic_convergence_ev=method.get("electronic_convergence_ev"),
        sampling=method.get("sampling"),
        pressure_basis=method.get("pressure_basis"),
    )


def load_flibe_structure_source_records(
    path: str | Path,
) -> tuple[FLiBeRegisteredStructureRecord, ...]:
    """Load the registered Fayfar table in file order after verifying its contents.

    The seven states retain their source methods. NNMD has no comparison
    evidence kind. Missing pressures and unreported coordination remain None.
    """
    if not isinstance(path, (str, Path)):
        raise TypeError("path must be a string or pathlib.Path.")
    raw = Path(path).read_bytes()
    data = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_float=_source_float,
        parse_constant=_source_float,
    )
    if not isinstance(data, dict) or data.get("dataset_id") != DATASET_ID:
        raise ValueError("Expected the registered Fayfar local structure dataset.")
    source = data.get("source")
    if not isinstance(source, dict) or source.get("doi") != SOURCE_DOI:
        raise ValueError("Expected the Fayfar 2024 source DOI.")
    rows = data.pop("rows", None)
    if _digest(data) != _METADATA_SHA256:
        raise ValueError("Source, method, state or column metadata differ from Fayfar v1.")
    if not isinstance(rows, list) or len(rows) != 21:
        raise ValueError("Table I requires 21 pair and state records.")

    seen: set[tuple[str, str]] = set()
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(data["columns"]):
            raise ValueError(f"Invalid structure row {i}.")
        pair, state_id = row[:2]
        if not isinstance(pair, str) or pair not in data["pairs"]:
            raise ValueError(f"Unknown pair at row {i}.")
        if not isinstance(state_id, str) or state_id not in data["states"]:
            raise ValueError(f"Unknown state at row {i}.")
        if (pair, state_id) in seen:
            raise ValueError(f"Duplicate record for {pair}/{state_id}.")
        seen.add((pair, state_id))
    if _digest(sorted(rows, key=lambda row: row[:2])) != _ROWS_SHA256:
        raise ValueError("Values, uncertainties or missing entries differ from Table I.")

    digest = hashlib.sha256(raw).hexdigest()
    states = {key: _state(key, data) for key in data["states"]}
    definitions = data["observables"]
    records = []
    for i, (pair, state_id, peak, u_peak, cn, u_cn) in enumerate(rows):
        state = states[state_id]
        method = data["methods"][state.method_id]
        species = data["pairs"][pair]
        records.append(
            FLiBeRegisteredStructureRecord(
                dataset_id=data["dataset_id"],
                source_id=source["source_id"],
                doi=source["doi"],
                source_location=source["source_location"],
                source_file_sha256=digest,
                row_index=i,
                state=state,
                pair=pair,
                center=FLiBeSpecies(species["center"]),
                neighbor=FLiBeSpecies(species["neighbor"]),
                r_min_angstrom=species["r_min_angstrom"],
                first_peak_angstrom=peak,
                peak_uncertainty_angstrom=u_peak,
                coordination_number=cn,
                coordination_uncertainty=u_cn,
                peak_definition=method.get("peak_fit", definitions["first_peak_angstrom"]),
                coordination_definition=(
                    None
                    if cn is None
                    else method.get("coordination", definitions["coordination_number"])
                ),
                normalization=definitions["normalization"],
                uncertainty_definition=definitions["uncertainty"],
            )
        )
    return tuple(records)
