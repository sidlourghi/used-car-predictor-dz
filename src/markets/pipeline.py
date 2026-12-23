"""Original file -> raw extract -> clean table -> quality report -> registry.

data/markets/<CC>/<dataset id>/
    raw.parquet    whitelisted columns only, values exactly as published, plus source_row
    clean.parquet  standard columns; source_row links every row back to raw.parquet
    report.json    what was dropped, what could not be parsed, and the quality checks
"""
from __future__ import annotations

import json
import shutil
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from src.markets import policy, registry
from src.markets.sources import Source

ROOT = Path(__file__).resolve().parents[2]
MARKETS_DIR = ROOT / "data" / "markets"
INFLATION_PATH = ROOT / "data" / "reference" / "inflation.json"
MAX_TRAINING_ROWS = 100_000     # seeded sample above this; keeps training in minutes and models small
SEED = 42

STANDARD = ["source_row", "brand", "model", "trim", "year", "mileage_km", "fuel", "gearbox", "engine_cc", "power_hp",
            "body_type", "region", "listing_date", "price"]
SAME_CAR = ["brand", "model", "trim", "year", "mileage_km", "fuel", "engine_cc", "power_hp"]
SAME_AD = ["brand", "model", "trim", "year", "mileage_km", "fuel", "gearbox", "engine_cc", "power_hp", "region", "price"]


# --- 1. Download and extract -----------------------------------------------------------------

def cached_path(source: Source, cache: Path) -> Path:
    """Where the original file lives inside a download folder. Markets that share a file share the path."""
    spec = source.download
    if spec["kind"] == "kaggle":
        return cache / spec["ref"].replace("/", "__") / spec["file"]
    parts = [p for p in spec["url"].removesuffix("/content").split("/") if p]
    return cache / "__".join(parts[3:5]) / parts[-1]


def fetch(source: Source, cache: Path) -> Path:
    """Download the original file into `cache` unless it is already there. No login, no key."""
    spec, target = source.download, cached_path(source, cache)
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://www.kaggle.com/api/v1/datasets/download/{spec['ref']}" if spec["kind"] == "kaggle" else spec["url"]
    part = target.with_name(target.name + ".part")
    with requests.get(url, stream=True, timeout=(10, 120)) as r:
        r.raise_for_status()
        with part.open("wb") as fh:
            for block in r.iter_content(1 << 20):
                fh.write(block)
    if spec["kind"] == "kaggle":
        with zipfile.ZipFile(part) as archive, archive.open(spec["file"]) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        part.unlink()
    else:
        part.rename(target)
    return target


def extract(source: Source, original: Path) -> pd.DataFrame:
    """Read only the whitelisted columns and remember each row's position in the original file."""
    if original.suffix == ".parquet":
        raw = pd.read_parquet(original, columns=source.columns)
    else:
        raw = pd.read_csv(original, usecols=source.columns, low_memory=False, encoding="utf-8-sig")
    raw.insert(0, "source_row", np.arange(len(raw)))
    return source.row_filter(raw) if source.row_filter else raw


# --- 2. Clean --------------------------------------------------------------------------------

def clean(source: Source, raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Apply the adapter, then the filters every market shares. Returns (clean table, report)."""
    steps: list[dict] = [{"step": "rows in the raw extract", "rows": len(raw)}]
    df = source.adapter(raw)
    steps.append({"step": "used cars, local currency", "rows": len(df)})

    unparsed = {}
    for column, raw_column in _raw_names(source).items():
        given = raw.loc[df.index, raw_column].astype(str).str.strip().replace({"": np.nan, "nan": np.nan, "None": np.nan, "-": np.nan})
        missed = given[given.notna() & df[column].isna()]
        if len(missed):
            unparsed[column] = {"rows": int(len(missed)), "top_values": missed.value_counts().head(5).to_dict()}

    df = df.dropna(subset=["brand", "model", "year", "price"])
    steps.append({"step": "has brand, model, year and price", "rows": len(df)})

    snapshot_year = int(source.snapshot_date[:4])
    low, high = source.price_bounds
    df = df[df["year"].between(snapshot_year - 35, snapshot_year + 1) & df["price"].between(low, high)]
    df = df[df["mileage_km"].isna() | df["mileage_km"].between(0, 900_000)].copy()
    steps.append({"step": "plausible year, price and mileage", "rows": len(df)})

    df = df[~((df["mileage_km"] < 100) & (df["year"] >= snapshot_year - 1))].copy()
    steps.append({"step": "brand-new cars removed (under 100 km)", "rows": len(df)})

    # A few hundred km on a car more than two years old means "not filled in".
    df.loc[(df["mileage_km"] < 500) & (df["year"] < snapshot_year - 2), "mileage_km"] = np.nan
    df["power_hp"] = df["power_hp"].astype(float).where(df["power_hp"].astype(float).between(30, 1_500))

    df = df.drop_duplicates(subset=SAME_AD)      # reposts, and the same car on two sites
    steps.append({"step": "identical ads removed", "rows": len(df)})
    if not source.mileage_is_range:
        # 87,431 km twice on the same model and year is one car advertised at two prices. Left in,
        # one copy could land in training and the other in the test set. Round figures prove nothing.
        exact = (df["mileage_km"] > 1_000) & (df["mileage_km"] % 500 != 0)
        df = df[~(exact & df.duplicated(SAME_CAR, keep="last"))]
        steps.append({"step": "same car at another price removed", "rows": len(df)})
    rows_before_cap = len(df)
    if len(df) > MAX_TRAINING_ROWS:
        df = df.sample(MAX_TRAINING_ROWS, random_state=SEED)
        steps.append({"step": f"random sample of {MAX_TRAINING_ROWS:,} (seed {SEED})", "rows": len(df)})

    counts = df.groupby(["brand", "model"])["price"].transform("size")
    df = df[counts >= policy.MIN_LISTINGS_PER_MODEL].copy()
    steps.append({"step": f"car models with at least {policy.MIN_LISTINGS_PER_MODEL} ads", "rows": len(df)})

    for column, minimum in (("region", 50), ("trim", policy.MIN_LISTINGS_PER_MODEL)):
        keys = [column] if column == "region" else ["brand", "model", column]
        if df[column].notna().any():
            size = df.groupby(keys)["price"].transform("size")
            df[column] = df[column].where(df[column].isna() | (size >= minimum), "other")

    df["listing_date"] = pd.to_datetime(df["listing_date"], errors="coerce", utc=True).dt.tz_localize(None)
    df["listing_date"] = df["listing_date"].fillna(pd.Timestamp(source.snapshot_date)).dt.date.astype(str)
    df["year"] = df["year"].astype(int)

    labels = {name: _labels(df, name) for name in ("model", "region", "trim") if f"raw_{name}" in df}
    report = {"steps": steps, "rows_before_cap": rows_before_cap, "unparsed_values": unparsed, "labels": labels}
    return df[STANDARD].sort_values("source_row").reset_index(drop=True), report


def _raw_names(source: Source) -> dict[str, str]:
    """Which raw column feeds fuel / gearbox / body_type, for the unparsed-values report."""
    known = {"fuel": ("fuel", "fuel_raw", "fuel_type", "yakit_tipi", "carburant", "Fuel", "FuelType", "Fuel Type", "Fuel type:", "bb_raw"),
             "gearbox": ("transmission", "transmission_raw", "vites_tipi", "boite", "gearbox", "Gear", "Transmission", "transmisi_raw"),
             "body_type": ("body_type", "body_type_raw", "kasa_tipi", "car_body", "car_type", "Body Type", "BodyType")}
    return {col: next(n for n in names if n in source.columns) for col, names in known.items()
            if any(n in source.columns for n in names)}


def _labels(df: pd.DataFrame, column: str) -> dict[str, str]:
    """canonical value -> the spelling sellers use most ('3 series' -> '3 Series')."""
    raw = df[f"raw_{column}"].astype(str).str.strip()
    best = raw.groupby(df[column]).agg(lambda s: s.value_counts().index[0])
    return {k: v for k, v in best.items() if k != "other" and v != k}


# --- 3. Quality ------------------------------------------------------------------------------

def within_model_correlation(df: pd.DataFrame, column: str) -> float:
    """Median Spearman correlation of log price with `column` inside each well-covered car model."""
    values = []
    for _, group in df.dropna(subset=[column]).groupby(["brand", "model"]):
        if len(group) >= 30 and group[column].nunique() > 3:
            values.append(group["price"].corr(group[column], method="spearman"))
    return float(np.nanmedian(values)) if values else float("nan")


def inflation(country: str) -> dict:
    if not INFLATION_PATH.exists():
        return {}
    return json.loads(INFLATION_PATH.read_text(encoding="utf-8"))["annual_pct"].get(country, {})


def quality(source: Source, df: pd.DataFrame, today: date | None = None) -> dict:
    """The dataset half of the gate. Every rule lives in policy.py."""
    shares = df["brand"].value_counts(normalize=True)
    limit = policy.max_age_months(inflation(source.country), date.fromisoformat(source.snapshot_date))
    age = policy.months_between(date.fromisoformat(source.snapshot_date), today or date.today())
    year_corr, km_corr = within_model_correlation(df, "year"), within_model_correlation(df, "mileage_km")
    coverage = float(df["mileage_km"].notna().mean()) if len(df) else 0.0
    n_brands = int(df["brand"].nunique())
    top3 = float(shares.head(3).sum()) if len(df) else 1.0
    checks = [
        policy.check("licence", source.licence in policy.ALLOWED_LICENCES, source.licence, "a reviewed licence that allows derivatives"),
        policy.check("rows", len(df) >= policy.MIN_CLEAN_ROWS, len(df), f">= {policy.MIN_CLEAN_ROWS}"),
        policy.check("brands", n_brands >= policy.MIN_BRANDS, n_brands, f">= {policy.MIN_BRANDS}"),
        policy.check("top3_brand_share", top3 <= policy.MAX_TOP3_BRAND_SHARE, round(top3, 3), f"<= {policy.MAX_TOP3_BRAND_SHARE}"),
        policy.check("mileage_coverage", coverage >= policy.MIN_MILEAGE_COVERAGE, round(coverage, 3), f">= {policy.MIN_MILEAGE_COVERAGE}"),
        policy.check("price_rises_with_year", year_corr >= policy.MIN_PRICE_YEAR_CORR, _num(year_corr), f">= {policy.MIN_PRICE_YEAR_CORR}"),
        policy.check("price_falls_with_mileage", km_corr <= policy.MAX_PRICE_KM_CORR, _num(km_corr), f"<= {policy.MAX_PRICE_KM_CORR}"),
        policy.check("freshness_months", age < limit, age, f"< {limit}"),
    ]
    return {"passed": all(c["passed"] for c in checks), "max_age_months": limit, "checks": checks}


def _num(value: float) -> float | None:
    return None if np.isnan(value) else round(value, 3)


# --- 4. All together -------------------------------------------------------------------------

def ingest(source: Source, original: Path) -> dict:
    """Run steps 1-3 for one source, write its files and return its registry entry.

    The caller registers the entry, so several sources can be processed in parallel
    without two processes writing registry.json at once.
    """
    checksum = registry.sha256(original)
    earlier = registry.load()["datasets"].get(source.id)
    if earlier and earlier["original_sha256"] != checksum:
        raise ValueError(f"{source.id}: the publisher changed the file. Give the new file a new id and version in sources.py.")
    raw = extract(source, original)
    folder = MARKETS_DIR / source.country / source.id
    folder.mkdir(parents=True, exist_ok=True)
    raw.to_parquet(folder / "raw.parquet", index=False)
    table, report = clean(source, raw)
    report["quality"] = quality(source, table)
    report["price_quantiles"] = {str(q): float(table["price"].quantile(q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)} if len(table) else {}
    report["missing_share"] = {c: round(float(v), 3) for c, v in table.isna().mean().items() if v > 0}
    report["top_brands"] = {k: round(float(v), 3) for k, v in table["brand"].value_counts(normalize=True).head(10).items()}
    table.to_parquet(folder / "clean.parquet", index=False)
    (folder / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, allow_nan=False), encoding="utf-8")

    entry = {
        "id": source.id, "country": source.country, "version": source.version, "title": source.title,
        "publisher": source.publisher, "landing_url": source.landing_url, "licence": source.licence,
        "licence_note": source.licence_note, "non_commercial": source.licence in policy.NON_COMMERCIAL_LICENCES,
        "upstream": source.upstream, "upstream_terms": "not independently cleared",
        "original_sha256": checksum, "snapshot_date": source.snapshot_date, "snapshot_basis": source.snapshot_basis,
        "currency": source.currency, "region_kind": source.region_kind, "limitations": source.limitations,
        "raw_rows": len(raw), "clean_rows": len(table), "year_range": [int(table["year"].min()), int(table["year"].max())] if len(table) else None,
        "report": registry.rel(folder / "report.json"), "clean": registry.rel(folder / "clean.parquet"),
        "clean_sha256": registry.sha256(folder / "clean.parquet"),
        "quality": report["quality"], "added_at": registry.now(),
    }
    return entry


def load_clean(dataset: dict) -> pd.DataFrame:
    return pd.read_parquet(ROOT / dataset["clean"])
