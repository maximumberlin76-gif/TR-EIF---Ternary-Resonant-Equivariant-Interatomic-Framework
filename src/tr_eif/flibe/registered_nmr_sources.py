"""Liquid FLiBe HT-NMR spectra from Fu et al. (2023), p. 19447 and Tables S1-S6."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation, localcontext
from pathlib import Path

from .reference_comparison import FLiBeEvidenceKind
from .units import ParameterProvenance

DATASET_ID = "tr-eif.flibe.fu-2023.ht-nmr.v1"
SOURCE_DOI = "10.1039/D3CP01096A"

# Fu v1 at 28a6450. Metadata excludes rows. Rows are sorted by state ID and nucleus.
_METADATA_SHA256 = "8ab3b39e4a20b332fc7161e4665176438e98694eb90ef7b6549cfd6eabffcbc0"
_ROWS_SHA256 = "2951883a2f32d84750ab6ce1d38fcb1343a776ccabe7412550b227e340a6c2ef"


@dataclass(frozen=True, slots=True)
class FLiBeNMRSourceState:
    """Experimental coordinates and acquisition settings shared by both nuclei."""

    state_id: str
    bef2_percent: int
    composition_basis: str
    physical_state_id: str
    temperature_c: int
    pressure_pa: int | None
    method_id: str
    evidence_kind: FLiBeEvidenceKind
    provenance: ParameterProvenance
    instrument: str
    probe: str
    temperature_reference: str
    recycle_delay_s: int
    spectral_fit: str

    @property
    def temperature_k(self) -> float:
        return self.temperature_c + 273.15


@dataclass(frozen=True, slots=True)
class FLiBeRegisteredNMRRecord:
    """One spectrum with its calibration, source tables and four fitted signals."""

    dataset_id: str
    source_id: str
    doi: str
    source_location: str
    supplement_url: str
    publication_license: str
    source_file_sha256: str
    row_index: int
    state: FLiBeNMRSourceState
    nucleus: str
    frequency_mhz: Decimal
    shift_reference: str
    reference_shift_ppm: Decimal
    shift_table: str
    integral_table: str
    average_table: str
    signal_order: tuple[int, ...]
    component_shifts_ppm: tuple[Decimal, ...]
    component_integrals: tuple[Decimal, ...]
    reported_average_ppm: Decimal
    tabulated_shift_uncertainty_ppm: Decimal | None
    tabulated_integral_uncertainty: Decimal | None
    integral_renormalization: bool
    interpolation: bool
    digitization: bool

    @property
    def record_id(self) -> str:
        return f"{self.dataset_id}/{self.state.state_id}/{self.nucleus}"

    @property
    def weighted_shift_ppm(self) -> Decimal:
        """Sum the products of the printed shifts and integrals in signal order."""
        pairs = zip(self.component_shifts_ppm, self.component_integrals, strict=True)
        with localcontext(Context(prec=28)):
            return sum((shift * weight for shift, weight in pairs), Decimal(0))


def _unique_object(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}.")
        result[key] = value
    return result


def _source_decimal(token: str) -> Decimal:
    """Keep the decimal value and check its round trip through the JSON fingerprint."""
    try:
        value = Decimal(token)
    except InvalidOperation as error:
        raise ValueError("Invalid source decimal.") from error
    if not value.is_finite() or Decimal(str(float(value))) != value:
        raise ValueError(f"Invalid registered numeric value: {token}.")
    return value


def _digest(value: object) -> str:
    text = json.dumps(value, default=float, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def load_flibe_nmr_source_records(path: str | Path) -> tuple[FLiBeRegisteredNMRRecord, ...]:
    """Read the registered Fu spectra in file order with zero-based row indices."""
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
        raise ValueError("Expected the Fu 2023 HT-NMR dataset.")
    source = data.get("source")
    if not isinstance(source, dict) or source.get("doi") != SOURCE_DOI:
        raise ValueError("Expected the Fu 2023 source DOI.")
    rows = data.pop("rows", None)
    if _digest(data) != _METADATA_SHA256:
        raise ValueError("HT-NMR metadata differ from Fu v1.")
    if not isinstance(rows, list) or len(rows) != len(data["states"]) * len(data["nuclei"]):
        raise ValueError("Expected one spectrum per state and nucleus.")

    seen: set[tuple[str, str]] = set()
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(data["columns"]):
            raise ValueError(f"Invalid spectrum at row {i}.")
        state_id, nucleus = row[:2]
        if not isinstance(state_id, str) or state_id not in data["states"]:
            raise ValueError(f"Unknown state at row {i}.")
        if not isinstance(nucleus, str) or nucleus not in data["nuclei"]:
            raise ValueError(f"Unknown nucleus at row {i}.")
        if (state_id, nucleus) in seen:
            raise ValueError(f"Duplicate spectrum for {state_id}/{nucleus}.")
        seen.add((state_id, nucleus))
    if _digest(sorted(rows, key=lambda row: row[:2])) != _ROWS_SHA256:
        raise ValueError("Spectra differ from Fu Tables S1-S6.")

    domain = data["domain"]
    method = data["method"]
    obs = data["observables"]
    states = {
        key: FLiBeNMRSourceState(
            state_id=key,
            bef2_percent=state["bef2_percent"],
            composition_basis=domain["composition_basis"],
            physical_state_id=domain["physical_state_id"],
            temperature_c=state["temperature_c"],
            pressure_pa=domain["pressure_pa"],
            method_id=method["method_id"],
            evidence_kind=FLiBeEvidenceKind(method["evidence_kind"]),
            provenance=ParameterProvenance(method["provenance"]),
            instrument=method["instrument"],
            probe=method["probe"],
            temperature_reference=method["temperature_reference"],
            recycle_delay_s=method["recycle_delay_s"],
            spectral_fit=method["spectral_fit"],
        )
        for key, state in data["states"].items()
    }
    digest = hashlib.sha256(raw).hexdigest()
    records = []
    for i, (state_id, nucleus, shifts, integrals, average) in enumerate(rows):
        channel = data["nuclei"][nucleus]
        records.append(
            FLiBeRegisteredNMRRecord(
                dataset_id=data["dataset_id"],
                source_id=source["source_id"],
                doi=source["doi"],
                source_location=source["source_location"],
                supplement_url=source["supplement_url"],
                publication_license=source["publication_license"],
                source_file_sha256=digest,
                row_index=i,
                state=states[state_id],
                nucleus=nucleus,
                frequency_mhz=channel["frequency_mhz"],
                shift_reference=channel["shift_reference"],
                reference_shift_ppm=Decimal(channel["reference_shift_ppm"]),
                shift_table=channel["shift_table"],
                integral_table=channel["integral_table"],
                average_table=channel["average_table"],
                signal_order=tuple(method["signal_order"]),
                component_shifts_ppm=tuple(shifts),
                component_integrals=tuple(integrals),
                reported_average_ppm=average,
                tabulated_shift_uncertainty_ppm=obs["tabulated_shift_uncertainty_ppm"],
                tabulated_integral_uncertainty=obs["tabulated_integral_uncertainty"],
                integral_renormalization=obs["integral_renormalization"],
                interpolation=obs["interpolation"],
                digitization=obs["digitization"],
            )
        )
    return tuple(records)
