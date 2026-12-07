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
from src.features import build_features  # noqa: E402  (single source of feature logic)

load_dotenv(ROOT / ".env")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")   # server-side only, never in the frontend
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://127.0.0.1:5500,http://localhost:5500").split(",")

ARTIFACT = joblib.load(ROOT / "models" / "model.joblib")

app = FastAPI(title="Used-car price predictor (Algeria)", version=ARTIFACT["version"])
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["*"])


class CarInput(BaseModel):
    brand: str = Field(..., examples=["renault"])
    model: str = Field(..., examples=["symbol"])
    year: int = Field(..., ge=1985, le=date.today().year + 1)
    mileage_km: float | None = Field(None, ge=0, le=900_000)
    fuel: str | None = Field(None, examples=["essence"])
    gearbox: str | None = Field(None, examples=["manuelle"])
    wilaya: str | None = Field(None, examples=["alger"])
    engine_cc: float | None = Field(None, ge=600, le=7000)


class Prediction(BaseModel):
    price_dzd: int
    low_dzd: int
    high_dzd: int
    price_millions: float
    model_version: str
    logged: bool


def round_dzd(x: float) -> int:
    """Round to the nearest 10,000 DZD (= 1 million centimes), the way sellers quote prices."""
    return int(round(x / 10_000) * 10_000)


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
    return {"status": "ok", "model_version": ARTIFACT["version"]}


@app.get("/options")
def options() -> dict:
    return ARTIFACT["options"]


@app.post("/predict", response_model=Prediction)
def predict(car: CarInput) -> Prediction:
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
    result = {"price_dzd": round_dzd(point), "low_dzd": round_dzd(low), "high_dzd": round_dzd(high)}
    logged = log_to_supabase({**row, **result, "model_version": ARTIFACT["version"]})
    return Prediction(**result, price_millions=result["price_dzd"] / 10_000,
                      model_version=ARTIFACT["version"], logged=logged)
