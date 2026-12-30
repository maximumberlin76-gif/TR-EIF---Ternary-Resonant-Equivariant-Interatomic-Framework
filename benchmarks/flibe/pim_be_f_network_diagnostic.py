"""Reconstruct Smith (2020) Be-F network fractions from Figure 7(c,d).

Horizontal positions use the printed Table 2 labels. Cell compositions use
integer counts. The JSON report writes decimals as fixed-point strings.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from decimal import Context, Decimal, localcontext
from enum import Enum
from pathlib import Path

from tr_eif.flibe.charge import formal_charge
from tr_eif.flibe.registered_be_f_network_sources import (
    Digitization,
    NetworkPoint,
    PolymerMarker,
    load_flibe_be_f_network_source_record,
)
from tr_eif.flibe.units import ParameterProvenance

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/reference/flibe_smith_2020_be_f_network.json"

# Table 2, one-based row order for the 1135 K series.
LABELS = tuple(
    Decimal(x)
    for x in (
        "0 0.049 0.099 0.148 0.2 0.25 0.301 0.33 0.35 0.397 0.451 0.5 "
        "0.507 0.553 0.602 0.652 0.704 0.75 0.801 0.85 0.905 0.952 1"
    ).split()
)


def _json_value(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value


def _marker(
    point: NetworkPoint,
    marker: PolymerMarker,
    axis: tuple[Decimal, Decimal],
    d: Digitization,
) -> dict:
    left, right = axis
    bottom, top = d.y_px_at_0_and_1
    if left >= right or top >= bottom:
        raise ValueError("Invalid Figure 7 axis calibration.")
    expected_x = left + point.x_bef2_label * (right - left)
    matches = [
        row
        for row, label in enumerate(LABELS, 1)
        if abs(marker.x_px - (left + label * (right - left))) <= d.x_match_tolerance_px
    ]
    fraction = (bottom - marker.y_px) / (bottom - top)
    quantum = Decimal(1).scaleb(-d.decimal_places)
    rounded = fraction.quantize(quantum, rounding=d.rounding)
    return {
        "x_px": marker.x_px,
        "y_px": marker.y_px,
        "expected_x_px": expected_x,
        "x_minus_expected_px": marker.x_px - expected_x,
        "matching_table_rows": matches,
        "unique_row_match": matches == [point.table_row],
        "registered_fraction": marker.fraction,
        "fraction_from_y": fraction,
        "from_y_minus_registered": fraction - marker.fraction,
        "rounded_fraction": rounded,
        "rounded_match": rounded == marker.fraction,
    }


def _cell(point: NetworkPoint, d: Digitization) -> dict:
    row = point.table_row
    if not 1 <= row <= len(LABELS) or point.x_bef2_label != LABELS[row - 1]:
        raise ValueError(f"Unexpected Table 2 composition at row {row}.")
    counts = point.species_counts
    ratio = point.exact_x_bef2
    x = Decimal(ratio.numerator) / ratio.denominator
    return {
        "table_row": row,
        "species_counts": {species.value: n for species, n in counts},
        "total_ions": point.total_ions,
        "count_sum_minus_total": sum(n for _, n in counts) - point.total_ions,
        "net_formal_charge_e": sum(n * formal_charge(s) for s, n in counts),
        "x_bef2_label": point.x_bef2_label,
        "exact_x_bef2": str(ratio),
        "x_bef2_from_counts": x,
        "counts_minus_label": x - point.x_bef2_label,
        "F": _marker(point, point.fluorine, d.x_px_at_0_and_1_F, d),
        "Be": _marker(point, point.beryllium, d.x_px_at_0_and_1_Be, d),
    }


def run_comparison(path: str | Path = SOURCE) -> dict[str, object]:
    """Compare the registered fractions with the calibrated marker coordinates."""
    record = load_flibe_be_f_network_source_record(path)
    polymer = record.polymer_fractions
    definition = asdict(polymer)
    definition["normalization"] = {s.value: text for s, text in polymer.normalization}
    d = polymer.digitization

    with localcontext(Context(prec=28, rounding=d.rounding)):
        cells = [_cell(point, d) for point in record.points]
        markers = [cell[s] for cell in cells for s in ("F", "Be")]
        report = {
            "comparison_id": "tr-eif.flibe.smith-2020.be-f-network-diagnostic.v1",
            "source": {
                "dataset_id": record.dataset_id,
                "source_id": record.source_id,
                "doi": record.doi,
                "authors": record.authors,
                "citation": record.citation,
                "publication_url": record.publication_url,
                "pdf_url": record.pdf_url,
                "publication_license": record.publication_license,
                "license_url": record.license_url,
                "transcription": record.transcription,
                "source_file_sha256": record.source_file_sha256,
            },
            "related_source": asdict(record.related_source),
            "domain": {
                "system": record.system,
                "physical_state_id": record.physical_state_id,
                "temperature_k": record.temperature_k,
                "pressure_pa": record.pressure_pa,
                "axis": record.axis,
                "axis_unit": record.axis_unit,
                "composition_basis": record.composition_basis,
                "composition_labels": record.composition_labels,
            },
            "method": asdict(record.method),
            "cell_table": {
                "source_location": record.cell_source_location,
                "provenance": record.cell_provenance,
                "row_numbering": record.row_numbering,
                "columns": record.cell_columns,
                "matching_labels": LABELS,
            },
            "local_structure": asdict(record.local_structure),
            "polymer_fractions": definition,
            "derived": {
                "provenance": ParameterProvenance.DERIVED,
                "cells": cells,
                "cell_count": len(cells),
                "neutral_cells": sum(c["net_formal_charge_e"] == 0 for c in cells),
                "ion_count_matches": sum(c["count_sum_minus_total"] == 0 for c in cells),
                "marker_count": len(markers),
                "unique_row_matches": sum(m["unique_row_match"] for m in markers),
                "rounded_matches": sum(m["rounded_match"] for m in markers),
                "max_abs_x_residual_px": max(abs(m["x_minus_expected_px"]) for m in markers),
                "max_abs_fraction_residual": max(
                    abs(m["from_y_minus_registered"]) for m in markers
                ),
            },
        }
    return _json_value(report)


if __name__ == "__main__":
    print(json.dumps(run_comparison(), sort_keys=True, indent=2, allow_nan=False))
