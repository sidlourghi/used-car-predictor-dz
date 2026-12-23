"""Shared fixtures. Every listing made here is SYNTHETIC and only used to test the code."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.markets import pipeline, registry, service, training
from src.markets.sources import Source, _frame, algeria_source

TODAY = "2026-12-01"
BRANDS = [f"brand{i:02d}" for i in range(12)]


def synthetic_raw(n: int = 1_500, seed: int = 0) -> pd.DataFrame:
    """Invented cars whose price falls with age and mileage, in the column layout of src/clean.py."""
    rng = np.random.default_rng(seed)
    brand, version = rng.integers(0, 12, n), rng.integers(0, 2, n)
    year = rng.integers(2010, 2026, n)
    km = np.clip(rng.normal(14_000, 4_000, n) * (2026 - year) + rng.integers(200, 5_000, n), 150, None).round()
    price = (1_500_000 + 250_000 * brand + 400_000 * version) * 0.92 ** (2026 - year) * (1 - km / 1_200_000) * rng.lognormal(0, 0.06, n)
    return pd.DataFrame({
        "brand": [BRANDS[b] for b in brand], "model": [f"model {b}{'ab'[v]}" for b, v in zip(brand, version)], "year": year,
        "mileage": [f"{int(k):,} km".replace(",", " ") for k in km], "fuel": rng.choice(["Essence", "Diesel", "بنزين"], n),
        "gearbox": rng.choice(["Manuelle", "Automatique"], n), "engine": rng.choice(["1.2", "1.6"], n),
        "price": [f"{p / 10_000:.0f} millions" for p in price], "wilaya": rng.choice(["Alger", "Oran", "Sétif"], n), "listing_date": "2026-11-15"})


def synthetic_british() -> Source:
    """A made-up market in miles and pounds, to test unit and currency handling."""
    def adapter(raw: pd.DataFrame) -> pd.DataFrame:
        table = algeria_source("2026-11-15", "SYNTHETIC", "synthetic test data").adapter(raw)
        return _frame(raw, brand=table["brand"], model=table["model"], year=table["year"], mileage_km=table["mileage_km"], fuel=table["fuel"],
                      gearbox=table["gearbox"], power_hp=70 + 10 * raw["brand"].str[-2:].astype(int), price=(table["price"] / 180).round(), raw_model=raw["model"])
    base = algeria_source("2026-11-15", "SYNTHETIC", "synthetic test data")
    return Source(**{**base.__dict__, "id": "gb_synthetic", "country": "GB", "currency": "GBP", "adapter": adapter, "price_bounds": (100, 100_000), "region_kind": None})


@pytest.fixture(scope="session")
def built_markets(tmp_path_factory) -> Path:
    """Ingest and train two synthetic markets once: DZ (dinars, km, wilaya) and GB (pounds, miles)."""
    root = tmp_path_factory.mktemp("markets")
    with pytest.MonkeyPatch.context() as mp:
        point_at(mp, root)
        fast = training.candidates
        mp.setattr(training, "candidates", lambda columns, threads=4: {k: v for k, v in fast(columns, threads).items() if k in ("ridge", "hist_gb")})
        for source in (algeria_source("2026-11-15", "SYNTHETIC", "synthetic test data"), synthetic_british()):
            path = root / f"{source.country}.csv"
            synthetic_raw().to_csv(path, index=False)
            entry = pipeline.ingest(source, path)
            registry.add_dataset(entry)
            artifact = root / "models" / f"{source.country}.joblib"
            labels = json.loads((root / entry["report"]).read_text(encoding="utf-8"))["labels"]
            report = training.train(entry, pipeline.load_clean(entry), labels, f"{entry['id']}-m1", "2026-12-01T00:00:00+00:00", artifact, 2)
            (root / f"{source.country}.json").write_text(json.dumps(report), encoding="utf-8")
            registry.add_model({"id": report["model_id"], **{k: report[k] for k in ("country", "currency", "dataset_id", "dataset_version", "algorithm",
                                "trained_at", "fields", "features", "metrics", "interval", "essentials", "validation")}, "clean_sha256": entry["clean_sha256"],
                                "test_rows": report["rows"]["test"], "artifact": registry.rel(artifact), "artifact_sha256": registry.sha256(artifact),
                                "report": f"{source.country}.json"})
            registry.activate(report["model_id"])
    return root


def point_at(mp: pytest.MonkeyPatch, root: Path) -> None:
    """Make the market code read and write under `root` instead of the repository."""
    for module in (registry, pipeline):
        mp.setattr(module, "ROOT", root)
    mp.setattr(registry, "REGISTRY_PATH", root / "data" / "markets" / "registry.json")
    mp.setattr(pipeline, "MARKETS_DIR", root / "data" / "markets")
    service._parsed.cache_clear()
    service._load.cache_clear()


@pytest.fixture
def markets(built_markets, tmp_path, monkeypatch) -> Path:
    """A private copy of the two synthetic markets, so a test may break things."""
    root = tmp_path / "copy"
    shutil.copytree(built_markets, root)
    point_at(monkeypatch, root)
    yield root
    service._parsed.cache_clear()
    service._load.cache_clear()


@pytest.fixture
def edit_registry(markets):
    """edit_registry(lambda reg: ...) changes the copied registry on disk."""
    def edit(change) -> None:
        data = registry.load()
        change(data)
        registry.save(data)
        service._parsed.cache_clear()
    return edit
