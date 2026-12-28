"""Reproduce Fu et al. (2023) liquid FLiBe HT-NMR shifts from Tables S1-S6.

Each contribution is the fitted shift times the printed integral.
Differences use the unrounded sum minus the tabulated average.
Spectral decimals are fixed-point strings in the JSON report.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from pathlib import Path

from tr_eif.flibe.registered_nmr_sources import (
    FLiBeNMRSourceState,
    FLiBeRegisteredNMRRecord,
    load_flibe_nmr_source_records,
)

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_fu_2023_ht_nmr.json"
QUANTUM = {"19F": Decimal("0.001"), "9Be": Decimal("0.00001")}


def _decimal(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _state(state: FLiBeNMRSourceState) -> dict[str, object]:
    result = asdict(state)
    result["evidence_kind"] = state.evidence_kind.value
    result["provenance"] = state.provenance.value
    result["temperature_k"] = state.temperature_k
    return result


def _components(record: FLiBeRegisteredNMRRecord) -> list[dict[str, object]]:
    signals = zip(
        record.signal_order, record.component_shifts_ppm, record.component_integrals, strict=True
    )
    return [
        {
            "signal": signal,
            "shift_ppm": _decimal(shift),
            "integral": _decimal(weight),
            "contribution_ppm": _decimal(shift * weight),
        }
        for signal, shift, weight in signals
    ]


def _channel(records: list[FLiBeRegisteredNMRRecord]) -> dict[str, object]:
    first = records[0]
    quantum = QUANTUM[first.nucleus]
    spectra = []
    differences = []
    for r in records:
        weighted = r.weighted_shift_ppm
        difference = weighted - r.reported_average_ppm
        rounded = weighted.quantize(quantum, rounding=ROUND_HALF_UP)
        differences.append(difference)
        spectra.append(
            {
                "record_id": r.record_id,
                "row_index": r.row_index,
                "state_id": r.state.state_id,
                "nucleus": r.nucleus,
                "components": _components(r),
                "integral_sum": _decimal(sum(r.component_integrals)),
                "weighted_shift_ppm": _decimal(weighted),
                "reported_average_ppm": _decimal(r.reported_average_ppm),
                "weighted_minus_reported_ppm": _decimal(difference),
                "rounded_weighted_shift_ppm": _decimal(rounded),
                "rounded_matches_reported": rounded == r.reported_average_ppm,
                "tabulated_shift_uncertainty_ppm": _decimal(r.tabulated_shift_uncertainty_ppm),
                "tabulated_integral_uncertainty": _decimal(r.tabulated_integral_uncertainty),
            }
        )

    return {
        "frequency_mhz": _decimal(first.frequency_mhz),
        "shift_reference": first.shift_reference,
        "reference_shift_ppm": _decimal(first.reference_shift_ppm),
        "shift_table": first.shift_table,
        "integral_table": first.integral_table,
        "average_table": first.average_table,
        "rounding_quantum_ppm": _decimal(quantum),
        "spectrum_count": len(records),
        "rounded_match_count": sum(row["rounded_matches_reported"] for row in spectra),
        "mean_difference_ppm": _decimal(sum(differences) / len(records)),
        "mean_absolute_difference_ppm": _decimal(sum(map(abs, differences)) / len(records)),
        "max_absolute_difference_ppm": _decimal(max(map(abs, differences))),
        "spectra": spectra,
    }


def run_comparison(path: str | Path = SOURCE) -> dict[str, object]:
    """Group registered spectra by nucleus and order each series by BeF2 percentage."""
    records = load_flibe_nmr_source_records(path)
    first = records[0]
    states = {r.state.state_id: r.state for r in records}
    channels: dict[str, list[FLiBeRegisteredNMRRecord]] = {key: [] for key in QUANTUM}
    for record in sorted(records, key=lambda r: r.state.bef2_percent):
        channels[record.nucleus].append(record)

    with localcontext(Context(prec=28, rounding=ROUND_HALF_UP)):
        return {
            "comparison_id": "tr-eif.flibe.fu-2023.ht-nmr-shifts.v1",
            "source": {
                "dataset_id": first.dataset_id,
                "source_id": first.source_id,
                "doi": first.doi,
                "source_location": first.source_location,
                "supplement_url": first.supplement_url,
                "publication_license": first.publication_license,
                "source_file_sha256": first.source_file_sha256,
            },
            "processing": {
                "formula": "sum(shift_ppm * integral)",
                "difference_ppm": "weighted_shift_ppm - reported_average_ppm",
                "rounding": ROUND_HALF_UP,
                "integral_renormalization": first.integral_renormalization,
                "interpolation": first.interpolation,
                "digitization": first.digitization,
            },
            "counts": {
                "states": len(states),
                "spectra": len(records),
                "signals": sum(len(r.signal_order) for r in records),
                "nonunit_integral_sums": sum(sum(r.component_integrals) != 1 for r in records),
            },
            "states": {key: _state(states[key]) for key in sorted(states)},
            "nuclei": {key: _channel(group) for key, group in channels.items()},
        }


if __name__ == "__main__":
    print(json.dumps(run_comparison(), sort_keys=True, indent=2, allow_nan=False))
