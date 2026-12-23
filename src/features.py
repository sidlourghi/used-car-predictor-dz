"""Feature engineering shared by training and the API (single source of truth)."""
from __future__ import annotations

import numpy as np
import pandas as pd

CATEGORICAL = ["brand", "brand_model", "fuel", "gearbox", "wilaya"]
NUMERIC = ["age", "log_km", "km_per_year", "engine_cc", "km_missing"]
FEATURES = CATEGORICAL + NUMERIC

DEFAULT_REFERENCE_YEAR = 2026


def build_features(df: pd.DataFrame, reference_year: int | None = None) -> pd.DataFrame:
    """Turn clean columns into model features.

    reference_year: year used to compute age when listing_date is missing
    (at prediction time this is "today").
    """
    out = pd.DataFrame(index=df.index)
    ref = reference_year or DEFAULT_REFERENCE_YEAR
    if "listing_date" in df:
        listing_year = pd.to_datetime(df["listing_date"], errors="coerce").dt.year.fillna(ref)
    else:
        listing_year = pd.Series(ref, index=df.index)

    out["age"] = (listing_year - df["year"]).clip(lower=0)
    km = pd.to_numeric(df.get("mileage_km"), errors="coerce")
    out["km_missing"] = km.isna().astype(int)
    out["log_km"] = np.log1p(km)
    out["km_per_year"] = km / out["age"].clip(lower=1)
    out["engine_cc"] = pd.to_numeric(df.get("engine_cc"), errors="coerce")

    for col in ["brand", "fuel", "gearbox", "wilaya"]:
        out[col] = df.get(col, pd.Series(np.nan, index=df.index)).fillna("unknown").astype(str)
    out["brand_model"] = out["brand"] + " " + df["model"].fillna("unknown").astype(str)
    return out[FEATURES]


# --- Country markets (src/markets) ------------------------------------------------------------
# Every market has different columns, so its feature list is built from the fields its data has.
MARKET_BASE = ["brand", "brand_model", "age", "log_km", "km_per_year", "km_missing"]
MARKET_OPTIONAL = {"fuel": "fuel", "gearbox": "gearbox", "body_type": "body_type", "region": "region",
                   "engine_cc": "engine_cc", "power_hp": "power_hp", "trim": "brand_model_trim"}


def market_feature_names(fields: list[str]) -> list[str]:
    return MARKET_BASE + [MARKET_OPTIONAL[f] for f in fields]


def build_market_features(df: pd.DataFrame, fields: list[str], reference_year: int) -> pd.DataFrame:
    """build_features() plus the optional columns of one market (`fields`)."""
    out = build_features(df, reference_year)
    for col in ("body_type", "region"):
        if col in fields:
            out[col] = df[col].fillna("unknown").astype(str)
    if "power_hp" in fields:
        out["power_hp"] = pd.to_numeric(df["power_hp"], errors="coerce")
    if "trim" in fields:
        out["brand_model_trim"] = out["brand_model"] + " " + df["trim"].fillna("unknown").astype(str)
    return out[market_feature_names(fields)]
