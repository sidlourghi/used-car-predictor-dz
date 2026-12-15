"""Generic validation for a dataset already in the standard schema.

Assumes values are already semantically parsed (numeric km, numeric price in
the dataset's own currency, etc). Unit/currency parsing is dataset-specific
and happens before this step (see src/data/sources/).
"""
from __future__ import annotations

import pandas as pd

from src.data.schema import OPTIONAL_COLUMNS, REQUIRED_COLUMNS, VALID_RANGES


def validate(df: pd.DataFrame, country: str, currency: str) -> tuple[pd.DataFrame, dict]:
    """Check required columns, ranges, duplicates and missing values.

    Returns (clean_df, report). Never silently drops more than the rows it
    reports as invalid — every dropped row is counted in `report["invalid_rows"]`.
    """
    report: dict = {
        "country": country,
        "currency": currency,
        "total_rows": len(df),
        "columns_detected": list(df.columns),
        "errors": [],
        "warnings": [],
    }

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        report["errors"].append(f"missing required columns: {missing_cols}")
        report["valid_rows"] = 0
        report["invalid_rows"] = len(df)
        return df.iloc[0:0], report

    for col in OPTIONAL_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA
            report["warnings"].append(f"optional column '{col}' absent, filled with NA")

    out = df.copy()
    for col in ("mileage_km", "engine_cc", "price", "year"):
        out[col] = pd.to_numeric(out[col], errors="coerce")

    report["missing_values"] = {c: int(out[c].isna().sum()) for c in REQUIRED_COLUMNS}

    valid = pd.Series(True, index=out.index)
    valid &= out["brand"].notna() & out["model"].notna()
    for col, (lo, hi) in VALID_RANGES.items():
        if lo is not None:
            valid &= out[col].isna() | (out[col] >= lo)
        if hi is not None:
            valid &= out[col].isna() | (out[col] <= hi)
    valid &= out["price"].notna() & out["year"].notna()

    n_invalid = int((~valid).sum())
    out = out[valid]

    n_dupes = int(out.duplicated().sum())
    out = out.drop_duplicates()

    report["duplicate_rows"] = n_dupes
    report["invalid_rows"] = n_invalid
    report["valid_rows"] = len(out)
    if n_invalid or n_dupes:
        report["warnings"].append(
            f"dropped {n_invalid} rows failing required/range checks and {n_dupes} exact duplicates"
        )
    return out.reset_index(drop=True), report
