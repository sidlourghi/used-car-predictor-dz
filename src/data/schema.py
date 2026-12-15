"""The one standard schema every dataset gets mapped into.

Reuses the column names `src/clean.py` and `src/features.py` already use
(`brand`, `gearbox`, ...) instead of inventing a second vocabulary.
"""
from __future__ import annotations

# wilaya is intentionally not required: foreign reference datasets have no
# Algerian administrative division, and build_features() already treats a
# missing wilaya as "unknown".
REQUIRED_COLUMNS = ["brand", "model", "year", "mileage_km", "fuel", "gearbox", "engine_cc", "price"]
OPTIONAL_COLUMNS = ["wilaya", "listing_date"]
STANDARD_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

# Column name -> accepted aliases seen across sources (lowercased, exact match).
# This only renames columns; it never parses or converts values (that is
# dataset-specific work, see src/data/sources/).
COLUMN_ALIASES: dict[str, list[str]] = {
    "brand": ["make", "marque"],
    "model": ["car_model", "modele"],
    "mileage_km": ["kilometers", "km_driven", "odometer", "mileage_kms"],
    "gearbox": ["transmission", "boite"],
    "price": ["selling_price", "price_dzd", "asking_price"],
    "engine_cc": ["engine", "engine_size", "cylindree"],
    "wilaya": ["province", "location", "region"],
    "fuel": ["fuel_type", "carburant"],
    "year": ["manufacture_year", "annee"],
}

# (min, max) sanity bounds used by validate(). None means "no upper/lower bound".
VALID_RANGES: dict[str, tuple[float | None, float | None]] = {
    "year": (1970, 2027),
    "mileage_km": (0, 1_000_000),
    "engine_cc": (300, 8000),
    "price": (1, None),
}
