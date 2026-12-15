"""FastAPI backend: serves predictions and logs them to Supabase.

Run locally:  uvicorn api.main:app --reload
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))
from src.data import registry  # noqa: E402
from src.features import build_features  # noqa: E402  (single source of feature logic)

load_dotenv(ROOT / ".env")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")   # server-side only, never in the frontend
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://127.0.0.1:5500,http://localhost:5500").split(",")

ARTIFACT = joblib.load(ROOT / "models" / "model.joblib")
# Older artifacts (trained before dataset versioning existed) carry no metadata —
# they were always Algeria/DZD, so that stays the default rather than "unknown".
COUNTRY = ARTIFACT.get("country") or "Algeria"
CURRENCY = ARTIFACT.get("currency") or "DZD"


def check_consistency(model_country: str, model_currency: str, dataset_id: str | None,
                       active_id: str | None, active_entry: dict | None) -> str | None:
    """The one hard safety check: the loaded model must match the registry's active
    dataset currency/country, so the API never serves e.g. INR numbers labelled DZD.
    Pure function (no module globals) so it can be unit-tested directly."""
    if active_entry is None:
        return None  # no registry entry (legacy setup) — nothing to compare against
    if active_entry["country"] != model_country or active_entry["currency"] != model_currency:
        return (f"models/model.joblib is trained on {dataset_id} ({model_country}/{model_currency}) "
                f"but the active dataset in the registry is '{active_id}' "
                f"({active_entry['country']}/{active_entry['currency']}). Re-run "
                f"scripts/activate_model.py with a matching candidate.")
    return None


_active_id, _active_entry = registry.get_active()
CONSISTENCY_ERROR = check_consistency(COUNTRY, CURRENCY, ARTIFACT.get("dataset_id"), _active_id, _active_entry)

app = FastAPI(title="Used-car price predictor", version=ARTIFACT["version"])
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["*"])

from api.datasets import router as datasets_router  # noqa: E402  (Add Dataset page's endpoints)
app.include_router(datasets_router)


# The oldest year actually seen in the active model's training data, minus a small margin —
# a hardcoded "1985" assumption (plausible for Algeria) would wrongly reject valid inputs
# for a different dataset (CarDekho includes cars back to 1983).
MIN_YEAR = int(ARTIFACT["options"]["year_range"][0]) - 2


class CarInput(BaseModel):
    brand: str = Field(..., examples=["renault"])
    model: str = Field(..., examples=["symbol"])
    year: int = Field(..., ge=MIN_YEAR, le=date.today().year + 1)
    mileage_km: float | None = Field(None, ge=0, le=900_000)
    fuel: str | None = Field(None, examples=["essence"])
    gearbox: str | None = Field(None, examples=["manuelle"])
    wilaya: str | None = Field(None, examples=["alger"])
    engine_cc: float | None = Field(None, ge=600, le=7000)


class Prediction(BaseModel):
    price: int
    low: int
    high: int
    currency: str
    country: str
    price_millions: float | None   # Algeria-only ("millions de centimes" convention); null otherwise
    model_version: str
    logged: bool


def round_price(x: float) -> int:
    """Round to a sensible display unit: nearest 10,000 for DZD (sellers quote in
    "millions de centimes"), nearest 1,000 otherwise."""
    step = 10_000 if CURRENCY == "DZD" else 1_000
    return int(round(x / step) * step)


def log_to_supabase(payload: dict) -> bool:
    """Insert one row into the `predictions` table. Never crash the request if logging fails."""
    if not (SUPABASE_URL and SUPABASE_KEY):
        return False
    try:
        r = requests.post(f"{SUPABASE_URL}/rest/v1/predictions", json=payload, timeout=4,
                          headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}",
                                   "Content-Type": "application/json", "Prefer": "return=minimal"})
        return r.status_code in (200, 201, 204)
    except requests.RequestException:
        return False


@app.get("/health")
def health() -> dict:
    status = "ok" if CONSISTENCY_ERROR is None else "error"
    return {"status": status, "model_version": ARTIFACT["version"],
            "country": COUNTRY, "currency": CURRENCY, "detail": CONSISTENCY_ERROR}


@app.get("/options")
def options() -> dict:
    return ARTIFACT["options"]


@app.get("/model-info")
def model_info() -> dict:
    """Active model's metadata: which dataset trained it, country/currency, and its metrics."""
    return {
        "version": ARTIFACT["version"], "trained_at": ARTIFACT.get("trained_at"),
        "dataset_id": ARTIFACT.get("dataset_id"), "country": COUNTRY, "currency": CURRENCY,
        "best_model": ARTIFACT.get("best_model"), "metrics": ARTIFACT.get("metrics"),
        "consistency_error": CONSISTENCY_ERROR,
    }


@app.get("/datasets")
def datasets() -> dict:
    """Read-only view of the dataset registry (see src/data/registry.py)."""
    return registry.load()


@app.post("/predict", response_model=Prediction)
def predict(car: CarInput) -> Prediction:
    if CONSISTENCY_ERROR:
        raise HTTPException(status_code=500, detail=CONSISTENCY_ERROR)
    row = {k: (v.strip().lower() if isinstance(v, str) else v) for k, v in car.model_dump().items()}
    X = build_features(pd.DataFrame([row]), reference_year=date.today().year)
    try:
        point = float(np.expm1(ARTIFACT["point"].predict(X)[0]))
        low = float(np.expm1(ARTIFACT["low"].predict(X)[0]))
        high = float(np.expm1(ARTIFACT["high"].predict(X)[0]))
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=500, detail=f"Prediction failed: {exc}") from exc

    low, high = min(low, high), max(low, high)
    point = min(max(point, low), high)          # keep the point estimate inside the range
    result = {"price": round_price(point), "low": round_price(low), "high": round_price(high)}
    logged = log_to_supabase({**row, **result, "currency": CURRENCY, "model_version": ARTIFACT["version"]})
    price_millions = result["price"] / 10_000 if CURRENCY == "DZD" else None
    return Prediction(**result, currency=CURRENCY, country=COUNTRY, price_millions=price_millions,
                      model_version=ARTIFACT["version"], logged=logged)
