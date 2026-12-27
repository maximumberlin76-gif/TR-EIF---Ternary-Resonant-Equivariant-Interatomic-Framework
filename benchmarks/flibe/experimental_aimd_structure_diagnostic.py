"""Fayfar 2024 Table I: experimental and AIMD liquid FLiBe structure.

Pair fitted first peaks by atom pair and exact reported temperature.
Differences use AIMD minus experiment. Each method retains its observable
definition, reported uncertainties and pressure information. Definition
flags compare the reported text. An unknown pressure match is JSON null.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from tr_eif.flibe.reference_comparison import FLiBeEvidenceKind
from tr_eif.flibe.registered_structure_sources import (
    FLiBeRegisteredStructureRecord,
    FLiBeStructureSourceState,
    load_flibe_structure_source_records,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_fayfar_2024_local_structure.json"


def _difference(aimd: float, experimental: float) -> float:
    """Subtract reported decimal values before converting the result to float."""
    return float(Fraction(str(aimd)) - Fraction(str(experimental)))


def _state(state: FLiBeStructureSourceState) -> dict[str, object]:
    result = asdict(state)
    kind = state.evidence_kind
    result["evidence_kind"] = None if kind is None else kind.value
    result["provenance"] = state.provenance.value
    result["temperature_k"] = state.temperature_k
    result["pressure_pa"] = state.pressure_pa
    result["density_kg_m3"] = state.density_kg_m3
    if state.atom_counts is not None:
        result["atom_counts"] = {s.value: n for s, n in state.atom_counts}
    return result


def _observation(record: FLiBeRegisteredStructureRecord) -> dict[str, object]:
    return {
        "record_id": record.record_id,
        "row_index": record.row_index,
        "state_id": record.state.state_id,
        "method_id": record.state.method_id,
        "pair": record.pair,
        "first_peak_angstrom": record.first_peak_angstrom,
        "peak_uncertainty_angstrom": record.peak_uncertainty_angstrom,
        "peak_definition": record.peak_definition,
        "coordination_number": record.coordination_number,
        "coordination_uncertainty": record.coordination_uncertainty,
        "coordination_definition": record.coordination_definition,
        "integration_limit_angstrom": (
            record.r_min_angstrom if record.state.method_id in ("AIMD", "NNMD") else None
        ),
    }


def _compare(
    experimental: FLiBeRegisteredStructureRecord,
    aimd: FLiBeRegisteredStructureRecord,
) -> dict[str, object]:
    exp, sim = experimental.state, aimd.state
    if (
        experimental.pair != aimd.pair
        or experimental.center is not aimd.center
        or experimental.neighbor is not aimd.neighbor
        or exp.temperature_c != sim.temperature_c
        or exp.composition != sim.composition
        or exp.physical_state_id != sim.physical_state_id
        or experimental.normalization != aimd.normalization
    ):
        raise ValueError("Inconsistent structural comparison coordinates.")

    pressure_match = None
    if exp.pressure_pa is not None and sim.pressure_pa is not None:
        pressure_match = exp.pressure_pa == sim.pressure_pa

    cn_difference = None
    cn_definition_match = None
    if experimental.coordination_number is not None and aimd.coordination_number is not None:
        cn_difference = _difference(aimd.coordination_number, experimental.coordination_number)
        cn_definition_match = experimental.coordination_definition == aimd.coordination_definition

    return {
        "pair": experimental.pair,
        "center": experimental.center.value,
        "neighbor": experimental.neighbor.value,
        "temperature_c": exp.temperature_c,
        "temperature_k": exp.temperature_k,
        "experimental": _observation(experimental),
        "aimd": _observation(aimd),
        "experimental_pressure_pa": exp.pressure_pa,
        "aimd_pressure_pa": sim.pressure_pa,
        "pressure_match": pressure_match,
        "peak_definition_match": experimental.peak_definition == aimd.peak_definition,
        "coordination_definition_match": cn_definition_match,
        "aimd_minus_experimental_first_peak_angstrom": _difference(
            aimd.first_peak_angstrom, experimental.first_peak_angstrom
        ),
        "aimd_minus_experimental_coordination_number": cn_difference,
    }


def run_comparison(path: str | Path = SOURCE) -> dict[str, object]:
    """Build a reproducible diagnostic from the complete registered v1 table."""
    records = load_flibe_structure_source_records(path)
    first = records[0]
    states = {r.state.state_id: r.state for r in records}
    experimental: dict[tuple[int, str], FLiBeRegisteredStructureRecord] = {}
    aimd: dict[tuple[int, str], FLiBeRegisteredStructureRecord] = {}
    nnmd = []

    for record in records:
        state = record.state
        kind = state.evidence_kind
        if kind is FLiBeEvidenceKind.EXPERIMENTAL and state.method_id in ("neutron", "xray"):
            index = experimental
        elif kind is FLiBeEvidenceKind.FIRST_PRINCIPLES and state.method_id == "AIMD":
            index = aimd
        elif kind is None and state.method_id == "NNMD":
            nnmd.append(record)
            continue
        else:
            raise ValueError(f"Unexpected evidence class for {record.record_id}.")
        key = (state.temperature_c, record.pair)
        if key in index:
            raise ValueError(f"Ambiguous source selection for {key}.")
        index[key] = record

    shared = sorted(experimental.keys() & aimd.keys())
    rows = [_compare(experimental[key], aimd[key]) for key in shared]
    unpaired = [_observation(experimental[k]) for k in sorted(experimental.keys() - aimd.keys())]
    coordination_count = sum(
        row["aimd_minus_experimental_coordination_number"] is not None for row in rows
    )
    coverage = (len(rows), coordination_count, len(unpaired), len(nnmd))
    if aimd.keys() - experimental.keys() or coverage != (6, 1, 3, 6):
        raise ValueError("Unexpected Fayfar Table I comparison coverage.")

    return {
        "comparison_id": "tr-eif.flibe.fayfar-2024.experimental-aimd-structure.v1",
        "status": "DIAGNOSTIC_ONLY",
        "selection": "EXACT_PAIR_AND_TEMPERATURE",
        "source": {
            "dataset_id": first.dataset_id,
            "source_id": first.source_id,
            "doi": first.doi,
            "source_location": first.source_location,
            "source_file_sha256": first.source_file_sha256,
            "normalization": first.normalization,
            "uncertainty_definition": first.uncertainty_definition,
        },
        "states": {key: _state(states[key]) for key in sorted(states)},
        "counts": {
            "source_records": len(records),
            "peak_differences": len(rows),
            "coordination_differences": coordination_count,
            "pressure_matches": sum(row["pressure_match"] is True for row in rows),
            "unresolved_pressures": sum(row["pressure_match"] is None for row in rows),
            "experimental_without_aimd": len(unpaired),
            "nnmd": len(nnmd),
        },
        "comparisons": rows,
        "experimental_without_aimd": unpaired,
        "nnmd": [_observation(r) for r in sorted(nnmd, key=lambda r: r.record_id)],
    }


if __name__ == "__main__":
    print(json.dumps(run_comparison(), sort_keys=True, indent=2, allow_nan=False))
