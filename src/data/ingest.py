"""Generic ingestion for a dataset that isn't one of the hand-written adapters
under src/data/sources/ — used by the "Add Dataset" page and, for testing,
`scripts/add_dataset.py --source generic`.

Handles only what's truly generic: renaming columns per a confirmed mapping,
and converting a mileage unit (km/miles) to km. Anything needing real parsing
(currency text, embedded units like "23.4 kmpl") still needs a dedicated
adapter like src/data/sources/cardekho.py — this function does not guess.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.data import registry
from src.data.mapping import apply_column_mapping
from src.data.validate import validate

ROOT = Path(__file__).resolve().parents[2]
MILES_TO_KM = 1.60934


def ingest_generic(raw_path: Path, column_mapping: dict[str, str], country: str, currency: str,
                    mileage_unit: str = "km") -> tuple[pd.DataFrame, dict]:
    """Map columns, convert units, then run the same generic validation as every other source."""
    raw = pd.read_csv(raw_path)
    mapped = apply_column_mapping(raw, column_mapping)

    if mileage_unit == "miles" and "mileage_km" in mapped:
        mapped["mileage_km"] = pd.to_numeric(mapped["mileage_km"], errors="coerce") * MILES_TO_KM

    for col in ("brand", "model", "fuel", "gearbox"):
        if col in mapped:
            mapped[col] = mapped[col].map(lambda v: str(v).strip().lower() if pd.notna(v) else v)

    clean_df, report = validate(mapped, country=country, currency=currency)
    report["mileage_unit"] = mileage_unit
    return clean_df, report


def finalize_dataset(dataset_id: str, *, source: str, country: str, currency: str,
                      clean_df: pd.DataFrame, report: dict, raw_path: Path, out_path: Path,
                      extra: dict | None = None) -> dict:
    """Write the cleaned CSV + validation report to disk and register the dataset
    as a candidate. Shared by scripts/add_dataset.py and the "Add Dataset" API —
    one place that writes a dataset version, so the two never drift apart.

    Returns {"ok": False, "report": report} without writing anything if the
    report contains errors (e.g. missing required columns).
    """
    if report.get("errors"):
        return {"ok": False, "report": report}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(out_path, index=False)
    report_path = out_path.with_name(out_path.stem + "_validation_report.json")
    report_path.write_text(json.dumps(report, indent=2))

    registry.add_dataset(
        dataset_id, source=source, country=country, currency=currency,
        raw_path=raw_path.relative_to(ROOT).as_posix(), processed_path=out_path.relative_to(ROOT).as_posix(),
        report_path=report_path.relative_to(ROOT).as_posix(), n_rows=len(clean_df), extra=extra,
    )
    return {"ok": True, "report": report, "report_path": report_path, "out_path": out_path}
