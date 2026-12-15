"""CarDekho (India) raw CSV -> standard schema.

CarDekho-specific gotchas handled here, not in the generic validator:
- `name` is "Brand Model ..." combined; split into brand/model.
- `mileage` is fuel efficiency in km/l, NOT an odometer reading. We use
  `km_driven` for mileage_km instead and drop `mileage` entirely.
- `engine` is a string like "1248 CC"; extract the number.
- No `wilaya` (not an Algerian market) and no `listing_date`.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.data.mapping import split_combined_name

COUNTRY = "India"
CURRENCY = "INR"


def load_raw(raw_path: Path) -> pd.DataFrame:
    """Load car_details_v3.csv and return it in the standard schema (unvalidated)."""
    df = pd.read_csv(raw_path)
    brand, model = split_combined_name(df["name"])

    out = pd.DataFrame({
        "brand": brand,
        "model": model,
        "year": pd.to_numeric(df["year"], errors="coerce"),
        "mileage_km": pd.to_numeric(df["km_driven"], errors="coerce"),
        "fuel": df["fuel"].astype(str).str.lower(),
        "gearbox": df["transmission"].astype(str).str.lower(),
        "engine_cc": df["engine"].astype(str).str.extract(r"(\d+)")[0].astype(float),
        "price": pd.to_numeric(df["selling_price"], errors="coerce"),
    })
    out["wilaya"] = pd.NA
    out["listing_date"] = pd.NA
    return out
