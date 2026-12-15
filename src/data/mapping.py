"""Rename a raw CSV's columns to the standard schema, without guessing.

Only renames (e.g. "kilometers" -> "mileage_km"). Parsing values (units,
currencies, combined fields) is dataset-specific and lives under
src/data/sources/.
"""
from __future__ import annotations

import pandas as pd

from src.data.schema import COLUMN_ALIASES, STANDARD_COLUMNS

# A column holding a combined "Brand Model ..." string (e.g. CarDekho's `name`)
# isn't a plain rename — it must be split. Callers map a raw column to this
# pseudo-target explicitly (never guessed) when they know it's combined.
COMBINED_NAME_TARGET = "brand_model_combined"


def auto_map_columns(raw_columns: list[str]) -> tuple[dict[str, str], list[str]]:
    """Match raw column names to standard ones.

    Returns (mapping, unmapped) where `mapping` is {raw_name: standard_name}
    for confident matches, and `unmapped` lists raw columns that matched no
    standard column or alias. Never guesses between two equally-plausible
    targets — such cases are left unmapped so the caller can report them.
    """
    lookup: dict[str, str] = {}
    for standard, aliases in COLUMN_ALIASES.items():
        lookup[standard] = standard
        for alias in aliases:
            lookup[alias] = standard
    for standard in STANDARD_COLUMNS:
        lookup.setdefault(standard, standard)

    mapping: dict[str, str] = {}
    unmapped: list[str] = []
    for col in raw_columns:
        key = col.strip().lower()
        if key in lookup:
            mapping[col] = lookup[key]
        else:
            unmapped.append(col)
    return mapping, unmapped


def split_combined_name(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Split a "Brand Model ..." combined column into (brand, model).

    Shared by the CarDekho adapter and the generic upload path — the same
    "first word is the brand" rule, written once.
    """
    parts = series.astype(str).str.strip().str.split(n=1, expand=True)
    brand = parts[0].str.lower()
    model = parts.get(1, pd.Series(index=series.index, dtype=object)).fillna("").str.lower()
    return brand, model


def apply_column_mapping(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    """Apply a confirmed {raw_column: standard_column} mapping.

    A target of COMBINED_NAME_TARGET splits that one raw column into
    `brand` + `model` instead of a plain rename. Raw columns not mentioned
    in `mapping` are dropped — only confirmed, non-ambiguous mappings reach
    this function (see auto_map_columns).
    """
    out = pd.DataFrame(index=df.index)
    for raw_col, target in mapping.items():
        if raw_col not in df.columns:
            continue
        if target == COMBINED_NAME_TARGET:
            out["brand"], out["model"] = split_combined_name(df[raw_col])
        else:
            out[target] = df[raw_col]
    return out
