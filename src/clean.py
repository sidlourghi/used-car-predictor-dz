"""Clean raw listings into a model-ready table.

Run:  python -m src.clean [input_csv] [output_csv]

Raw columns expected (strings are fine, they get parsed):
    brand, model, year, mileage, fuel, gearbox, engine, price, wilaya, listing_date
"""
from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "data" / "raw" / "listings_raw.csv"
CLEAN_PATH = ROOT / "data" / "processed" / "listings_clean.csv"

CENTIMES_PER_DZD = 100
MILLION_CENTIMES_DZD = 1_000_000 // CENTIMES_PER_DZD      # "1 million" = 10,000 DZD
MILLIARD_CENTIMES_DZD = 1_000_000_000 // CENTIMES_PER_DZD  # "1 milliard" = 10,000,000 DZD

# Sanity bounds — adjust after looking at your real data.
MIN_PRICE_DZD, MAX_PRICE_DZD = 150_000, 60_000_000
MIN_YEAR, MAX_YEAR = 1985, 2027
MAX_MILEAGE_KM = 900_000

FUEL_MAP = {
    "essence": "essence", "petrol": "essence", "gasoline": "essence", "بنزين": "essence",
    "diesel": "diesel", "gasoil": "diesel", "مازوت": "diesel", "ديزل": "diesel",
    "gpl": "gpl", "sirghaz": "gpl", "lpg": "gpl", "غاز": "gpl",
    "hybride": "hybride", "hybrid": "hybride", "هجين": "hybride",
    "electrique": "electrique", "electric": "electrique", "كهربائي": "electrique",
}
GEARBOX_MAP = {
    "manuelle": "manuelle", "manuel": "manuelle", "manual": "manuelle", "عادي": "manuelle", "يدوي": "manuelle",
    "automatique": "automatique", "auto": "automatique", "automatic": "automatique",
    "اوتوماتيك": "automatique", "أوتوماتيك": "automatique", "semi-automatique": "automatique",
}
BRAND_MAP = {  # spelling variants → canonical name; extend with what you see
    "vw": "volkswagen", "volks": "volkswagen", "mercedes-benz": "mercedes", "merc": "mercedes",
    "citroen": "citroen", "chevrolet": "chevrolet", "chevy": "chevrolet", "hundai": "hyundai",
}


def normalize_text(value: object) -> str | float:
    """Lowercase, strip accents (Latin only), collapse spaces. NaN stays NaN."""
    if pd.isna(value):
        return np.nan
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text or np.nan


def _to_number(text: str) -> float | None:
    """'2 500 000' / '2.500.000' / '2,5' / '185.5' → float."""
    text = text.replace(" ", " ").strip()
    if re.fullmatch(r"\d{1,3}([ .]\d{3})+", text):          # thousands separators
        return float(re.sub(r"[ .]", "", text))
    text = text.replace(" ", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def parse_price(value: object) -> float:
    """Parse an Algerian price string into DZD.

    Examples:
        "250 millions"       -> 2,500,000   (millions of centimes)
        "1 milliard 200"     -> 12,000,000  (1 milliard + 200 millions)
        "2 500 000 DA"       -> 2,500,000
        "185"                -> 1,850,000   (bare small number = millions of centimes)
        "négociable" / ""    -> NaN
    """
    if pd.isna(value):
        return np.nan
    if isinstance(value, (int, float)):
        text = str(value)
    else:
        text = normalize_text(value)
        if pd.isna(text):
            return np.nan

    milliard = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:milliards?|mds?|مليار)", text)
    million = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:millions?|m\b|mil\b|مليون)", text)
    if milliard:
        total = float(milliard.group(1).replace(",", ".")) * MILLIARD_CENTIMES_DZD
        rest = text[milliard.end():]
        extra = re.search(r"\d+", rest)          # "1 milliard 200" → + 200 millions
        if extra:
            total += float(extra.group()) * MILLION_CENTIMES_DZD
        return total
    if million:
        return float(million.group(1).replace(",", ".")) * MILLION_CENTIMES_DZD

    digits = re.search(r"\d[\d ., ]*", text)
    if not digits:
        return np.nan
    number = _to_number(digits.group().strip(" .,"))
    if number is None:
        return np.nan
    if number < 5_000:          # e.g. "185" → people mean 185 millions de centimes
        return number * MILLION_CENTIMES_DZD
    return number               # already in DZD


def parse_mileage(value: object) -> float:
    """'120 000 km' / '120k' / '120.000' / '120000' → 120000.0"""
    if pd.isna(value):
        return np.nan
    text = normalize_text(value)
    if pd.isna(text):
        return np.nan
    match = re.search(r"(\d[\d .,]*)\s*(k\b|mille)?", text)
    if not match:
        return np.nan
    number = _to_number(match.group(1).strip(" .,"))
    if number is None:
        return np.nan
    if match.group(2):           # "120k"
        number *= 1_000
    return number


def parse_engine_cc(value: object) -> float:
    """'1.5' / '1.5 dci' / '1500' / '1500 cc' → cc (1500)."""
    if pd.isna(value):
        return np.nan
    match = re.search(r"\d+(?:[.,]\d+)?", str(value))
    if not match:
        return np.nan
    number = float(match.group().replace(",", "."))
    if number < 10:              # litres → cc
        number *= 1_000
    return number if 600 <= number <= 7_000 else np.nan


def map_category(series: pd.Series, mapping: dict[str, str]) -> pd.Series:
    """Normalize text then map known variants; unknown values become NaN."""
    norm = series.map(normalize_text)
    return norm.map(lambda v: next((canon for key, canon in mapping.items()
                                    if isinstance(v, str) and key in v), np.nan))


def clean(raw: pd.DataFrame, verbose: bool = True) -> pd.DataFrame:
    """Full cleaning pipeline. Prints how many rows each step removes."""
    log: list[tuple[str, int]] = [("raw rows", len(raw))]
    df = pd.DataFrame()
    df["brand"] = raw["brand"].map(normalize_text).replace(BRAND_MAP)
    df["model"] = raw["model"].map(normalize_text)
    df["year"] = pd.to_numeric(raw["year"], errors="coerce")
    df["mileage_km"] = raw["mileage"].map(parse_mileage)
    df["fuel"] = map_category(raw["fuel"], FUEL_MAP)
    df["gearbox"] = map_category(raw["gearbox"], GEARBOX_MAP)
    df["engine_cc"] = raw["engine"].map(parse_engine_cc) if "engine" in raw else np.nan
    df["wilaya"] = raw["wilaya"].map(normalize_text)
    df["listing_date"] = pd.to_datetime(raw.get("listing_date"), errors="coerce")
    df["price_dzd"] = raw["price"].map(parse_price)

    df = df.dropna(subset=["brand", "model", "year", "price_dzd"])
    log.append(("after dropping missing brand/model/year/price", len(df)))

    df = df[df["year"].between(MIN_YEAR, MAX_YEAR)]
    df = df[df["price_dzd"].between(MIN_PRICE_DZD, MAX_PRICE_DZD)]
    df = df[df["mileage_km"].isna() | df["mileage_km"].between(0, MAX_MILEAGE_KM)]
    log.append(("after sanity bounds", len(df)))

    # 0 km on an old car is almost always "not filled in", not a new car.
    old_zero = (df["mileage_km"] == 0) & (df["year"] < MAX_YEAR - 2)
    df.loc[old_zero, "mileage_km"] = np.nan

    df = df.drop_duplicates(subset=["brand", "model", "year", "mileage_km", "price_dzd", "wilaya"])
    log.append(("after removing duplicates (reposts)", len(df)))

    # Per-model outliers on log price (IQR rule), only for models with enough listings.
    df["_logp"] = np.log1p(df["price_dzd"])
    grp = df.groupby(["brand", "model"])["_logp"]
    q1, q3, n = grp.transform(lambda s: s.quantile(0.25)), grp.transform(lambda s: s.quantile(0.75)), grp.transform("size")
    iqr = q3 - q1
    outlier = (n >= 10) & ((df["_logp"] < q1 - 2 * iqr) | (df["_logp"] > q3 + 2 * iqr))
    df = df[~outlier].drop(columns="_logp")
    log.append(("after per-model outlier removal", len(df)))

    df["year"] = df["year"].astype(int)
    if verbose:
        print("Cleaning report")
        for step, count in log:
            print(f"  {step:<48} {count:>7,}")
    return df.reset_index(drop=True)


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else RAW_PATH
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else CLEAN_PATH
    raw = pd.read_csv(src, dtype=str)
    out = clean(raw)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(dst, index=False)
    print(f"Saved {len(out):,} rows → {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
