"""Write one row to the Supabase `predictions` table. Used by /predict and by the markets.

The service role key is read from the environment and never leaves the server. Row Level
Security stays on with no public policy, so visitors can neither read nor write this table.
"""
from __future__ import annotations

import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")


def insert(payload: dict) -> bool:
    """True if the row was stored. A logging problem never fails the visitor's request."""
    if not (SUPABASE_URL and SUPABASE_KEY):
        return False
    try:
        r = requests.post(f"{SUPABASE_URL}/rest/v1/predictions", json=payload, timeout=4,
                          headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}",
                                   "Content-Type": "application/json", "Prefer": "return=minimal"})
        return r.status_code in (200, 201, 204)
    except requests.RequestException:
        return False


def market_row(result: dict, features: dict) -> dict:
    """Columns of supabase/migrations/20261223_international_markets.sql."""
    return {"country_code": result["country"], "currency": result["currency"], "dataset_id": result["dataset_id"],
            "dataset_version": result["dataset_version"], "model_version": result["model_version"],
            "price": result["price"], "low": result["low"], "high": result["high"],
            "brand": features["brand"], "model": features["model"], "year": features["year"],
            "mileage_km": round(features["mileage_km"], 1), "fuel": features.get("fuel"), "gearbox": features.get("gearbox"),
            "engine_cc": features.get("engine_cc"),
            "features": {k: features[k] for k in ("power_hp", "body_type", "trim", "region") if k in features}}


def log_prediction(result: dict, features: dict) -> bool:
    return insert(market_row(result, features))
