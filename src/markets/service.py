"""What the API says about a market, and how it prices a car.

A market's status is computed from the registry and the files on every request. It is never
stored, so nobody can switch a market on by editing a field.
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits      # installed with scikit-learn

from src.features import build_market_features, market_feature_names
from src.markets import countries, policy, registry
from src.markets.currency import dzd_to_million_centimes, round_price
from src.markets.normalize import KM_PER_MILE
from src.markets.pipeline import inflation
from src.markets.training import optional_fields, predict as run_model, usual_values

RESEARCH_PATH = registry.ROOT / "data" / "markets" / "research.json"
STATUSES = ("available", "temporarily_unavailable", "validation_required", "model_training", "dataset_processing",
            "access_required", "dataset_needed")
CHOICES = ("fuel", "gearbox", "body_type")
NUMBERS = ("power_hp", "engine_cc")
INPUT_FIELDS = ("fuel", "gearbox", "body_type", "region", "trim", "power_hp", "engine_cc")


class MarketError(Exception):
    """A refusal the visitor can be told about. `code` is translated by the frontend."""

    def __init__(self, code: str, message: str, field: str | None = None, http_status: int = 422, **extra) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.detail = {"code": code, "message": message, **({"field": field} if field else {}), **extra}


# --- Reading state ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _parsed(path: Path, _mtime_ns: int) -> dict:
    return registry.load()


def _registry() -> dict:
    """The registry, re-read only when the file changes."""
    path = registry.REGISTRY_PATH
    return _parsed(path, path.stat().st_mtime_ns) if path.exists() else registry.load()


@lru_cache(maxsize=1)
def _research() -> dict:
    return json.loads(RESEARCH_PATH.read_text(encoding="utf-8")) if RESEARCH_PATH.exists() else {"country_status": {}, "candidates": []}


def _expiry(dataset: dict) -> date:
    """First day the dataset counts as too old for its country's inflation."""
    snapshot = date.fromisoformat(dataset["snapshot_date"])
    months = snapshot.year * 12 + snapshot.month - 1 + policy.max_age_months(inflation(dataset["country"]), snapshot)
    return date(months // 12, months % 12 + 1, min(snapshot.day, 28))


def _failed(checks: list[dict]) -> list[dict]:
    return [{"code": c["check"], "value": c["value"], "required": c["required"]} for c in checks if not c["passed"]]


def status(code: str, today: date | None = None) -> dict:
    """{"status", "reasons"} for any ISO country. Only "available" markets may be priced."""
    reg = _registry()
    market = reg["markets"].get(code)
    datasets = [d for d in reg["datasets"].values() if d["country"] == code]
    if market and market["active_model"]:
        problems = registry.activation_problems(reg, market["active_model"])
        if problems:
            return {"status": "temporarily_unavailable", "reasons": [{"code": p["code"]} for p in problems]}
        dataset = reg["datasets"][market["active_dataset"]]
        if (today or date.today()) >= _expiry(dataset):
            return {"status": "temporarily_unavailable", "reasons": [{"code": "dataset_expired", "value": dataset["snapshot_date"]}]}
        return {"status": "available", "reasons": []}
    if datasets:
        latest = max(datasets, key=lambda d: (d["snapshot_date"], d["added_at"]))
        if not latest["quality"]["passed"]:
            return {"status": "validation_required", "reasons": _failed(latest["quality"]["checks"])}
        models = [m for m in reg["models"].values() if m["dataset_id"] == latest["id"]]
        if not models:
            return {"status": "model_training", "reasons": [{"code": "no_model"}]}
        newest = max(models, key=lambda m: m["trained_at"])
        if not newest["validation"]["passed"]:
            return {"status": "validation_required", "reasons": _failed(newest["validation"]["checks"])}
        return {"status": "temporarily_unavailable", "reasons": [{"code": "not_activated"}]}
    noted = _research()["country_status"].get(code)
    if noted:
        return {"status": noted["status"], "reasons": [{"code": noted["reason"]}]}
    seen = sorted({c["reason"] for c in _research()["candidates"] if c["country"] == code})
    return {"status": "dataset_needed", "reasons": [{"code": r} for r in seen] or [{"code": "no_dataset"}]}


# --- Public views (whitelists: file paths and checksums stay on the server) ------------------

def public_dataset(d: dict) -> dict:
    keys = ("id", "version", "title", "publisher", "landing_url", "licence", "licence_note", "non_commercial", "upstream",
            "upstream_terms", "snapshot_date", "snapshot_basis", "currency", "region_kind", "limitations", "raw_rows", "clean_rows",
            "year_range", "quality")
    return {k: d[k] for k in keys} | {"valid_until": _expiry(d).isoformat()}


def public_model(m: dict) -> dict:
    keys = ("id", "algorithm", "trained_at", "dataset_id", "dataset_version", "currency", "fields", "metrics", "interval", "essentials", "test_rows",
            "validation")
    return {k: m[k] for k in keys}


def country_list() -> list[dict]:
    """All ISO 3166-1 countries with currency and prediction status."""
    return [{**c, "symbol": countries.currency_info(c["currency"])["symbol"] if c["currency"] else None, "status": status(c["code"])["status"]}
            for c in countries.all_countries()]


def market_list() -> list[dict]:
    """Countries where something is known: a dataset, a model, or a researched reason for having none."""
    known = set(_registry()["markets"]) | {d["country"] for d in _registry()["datasets"].values()}
    known |= set(_research()["country_status"]) | {c["country"] for c in _research()["candidates"]}
    rows = [_summary(code) for code in known]
    return sorted(rows, key=lambda r: (STATUSES.index(r["status"]), r["code"]))


def _summary(code: str) -> dict:
    country, reg = countries.get(code), _registry()
    row = {"code": code, "names": country["names"], "currency": country["currency"], "distance_unit": country["distance_unit"], **status(code)}
    market = reg["markets"].get(code)
    if market and market["active_model"]:
        model, dataset = reg["models"][market["active_model"]], reg["datasets"][market["active_dataset"]]
        row |= {"currency": model["currency"], "as_of": dataset["snapshot_date"][:7], "listings": dataset["clean_rows"],
                "median_error_pct": model["metrics"]["median_ape_pct"], "coverage": model["interval"]["coverage_test"]}
    return row


def market_detail(code: str) -> dict:
    code, reg = countries.get(code)["code"], _registry()
    market = reg["markets"].get(code) or {"active_model": None, "active_dataset": None}
    return {**_summary(code),
            "active_dataset": market["active_dataset"], "active_model": market["active_model"],
            "datasets": [public_dataset(d) for d in reg["datasets"].values() if d["country"] == code],
            "examined": [{k: c[k] for k in ("title", "url", "source", "records", "currency", "dates", "licence", "download", "reason", "note")}
                         for c in _research()["candidates"] if c["country"] == code]}


def model_info(code: str) -> dict:
    """The live model, or the latest one that was refused, with its full validation report."""
    code, reg = countries.get(code)["code"], _registry()
    models = [m for m in reg["models"].values() if m["country"] == code]
    if not models:
        raise MarketError("no_model", f"No model has been trained for {code}.", http_status=404, status=status(code)["status"])
    active = (reg["markets"].get(code) or {}).get("active_model")
    model = reg["models"][active] if active else max(models, key=lambda m: m["trained_at"])
    path = registry.ROOT / model["report"]
    report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    extra = {k: report[k] for k in ("rows", "comparison", "error_distribution_pct", "segments") if k in report}
    return {"country": code, "active": bool(active), **public_model(model), **extra}


# --- Loading a model -------------------------------------------------------------------------

def require_available(code: str) -> tuple[dict, dict]:
    """(model entry, dataset entry) of an open market, or a MarketError that says why it is closed."""
    code = countries.get(code)["code"]
    state = status(code)
    if state["status"] != "available":
        raise MarketError("market_unavailable", f"Predictions are not available for {code}: {state['status']}.", http_status=409, **state)
    reg = _registry()
    market = reg["markets"][code]
    return reg["models"][market["active_model"]], reg["datasets"][market["active_dataset"]]


def bundle_problems(bundle: dict, model: dict) -> list[str]:
    """Does the file really contain the model the registry describes?"""
    wrong = [k for k in ("country", "currency", "dataset_id", "dataset_version", "fields", "features") if bundle.get(k) != model[k]]
    if bundle.get("model_id") != model["id"]:
        wrong.append("model_id")
    if bundle.get("features") != market_feature_names(bundle.get("fields") or []):
        wrong.append("feature_schema")       # src/features.py changed since training
    if "essentials_offset" not in bundle:
        wrong.append("essentials_offset")    # no tested range for visitors who leave optional fields empty
    if bundle.get("sklearn") != sklearn.__version__:
        wrong.append("sklearn_version")      # pickles are not portable between versions
    return wrong


@lru_cache(maxsize=8)          # a few megabytes each; the least used one is dropped
def _load(path: Path, _sha256: str) -> dict:
    bundle = joblib.load(path)
    if "n_jobs" in bundle["point"]["model"].get_params():
        bundle["point"]["model"].set_params(n_jobs=1)      # one car at a time: starting threads costs more than it saves
    return bundle


def load_bundle(model: dict) -> dict:
    bundle = _load(registry.ROOT / model["artifact"], model["artifact_sha256"])
    problems = bundle_problems(bundle, model)
    if problems:
        raise MarketError("model_mismatch", f"The model file does not match its registration: {', '.join(problems)}.", http_status=503)
    return bundle


# --- Form and prediction ---------------------------------------------------------------------

def _unit(code: str) -> str:
    return countries.get(code)["distance_unit"]


def _max_mileage(bundle: dict, unit: str) -> int:
    km = bundle["options"]["mileage_max_km"]
    return km if unit == "km" else int(km / KM_PER_MILE // 1_000 * 1_000)


def options(code: str) -> dict:
    """Everything the frontend needs to draw this market's form. Only fields the model really uses."""
    model, dataset = require_available(code)
    bundle = load_bundle(model)
    opts, unit = bundle["options"], _unit(code)
    fields = [{"name": "brand", "type": "choice", "required": True}, {"name": "model", "type": "choice", "required": True}]
    if "trim" in bundle["fields"]:
        fields.append({"name": "trim", "type": "choice", "required": False})
    fields += [{"name": "year", "type": "number", "required": True, "min": opts["year_min"], "max": opts["year_max"]},
               {"name": "mileage", "type": "number", "required": True, "min": 0, "max": _max_mileage(bundle, unit), "unit": unit}]
    fields += [{"name": f, "type": "choice", "required": f in ("fuel", "gearbox"), "options": opts[f]} for f in CHOICES if f in bundle["fields"]]
    fields += [{"name": f, "type": "number", "required": False, **opts[f], "unit": f.split("_")[1]} for f in NUMBERS if f in bundle["fields"]]
    if "region" in bundle["fields"]:
        fields.append({"name": "region", "type": "choice", "required": False, "kind": dataset["region_kind"],
                       "options": [{**r, "label": r["label"].title() if r["label"].islower() else r["label"]} for r in opts["region"]]})
    return {"country": model["country"], "currency": model["currency"], "as_of": dataset["snapshot_date"][:7], "fields": fields,
            "brands": opts["brands"]}


def _clean_input(bundle: dict, dataset: dict, unit: str, car: dict) -> dict:
    """Validate one car against the market's own data. Returns canonical values, mileage in km."""
    opts = bundle["options"]
    text = {k: str(car[k]).strip().lower() for k in ("brand", "model", "trim", "region", *CHOICES) if car.get(k) not in (None, "")}
    for f in INPUT_FIELDS:
        if car.get(f) not in (None, "") and f not in bundle["fields"]:
            raise MarketError("field_not_supported", f"'{f}' is not used in this market.", f)
    for f in ("brand", "model", "year", "mileage", *[f for f in ("fuel", "gearbox") if f in bundle["fields"]]):
        if car.get(f) in (None, ""):
            raise MarketError("field_required", f"'{f}' is required.", f)
    brand = next((b for b in opts["brands"] if b["code"] == text["brand"]), None)
    if brand is None:
        raise MarketError("unknown_brand", "This brand has too few ads in this market.", "brand")
    model = next((m for m in brand["models"] if m["code"] == text["model"]), None)
    if model is None:
        raise MarketError("unknown_model", "This car model has too few ads in this market.", "model")
    allowed = {"trim": [t["code"] for t in model.get("trims", [])], "region": [r["code"] for r in opts.get("region", [])],
               **{f: opts.get(f, []) for f in CHOICES}}
    for f, values in allowed.items():
        if f in text:
            known = {str(v).lower(): v for v in values}          # US states are stored as "Alabama"
            if text[f] not in known:
                raise MarketError("unknown_option", f"'{car[f]}' is not a known {f} in this market.", f)
            text[f] = known[text[f]]
    limits = {"year": (opts["year_min"], opts["year_max"]), "mileage": (0, _max_mileage(bundle, unit)),
              **{f: (opts[f]["min"], opts[f]["max"]) for f in NUMBERS if f in bundle["fields"]}}
    for f, (low, high) in limits.items():
        if car.get(f) is not None and not low <= car[f] <= high:
            raise MarketError("out_of_range", f"'{f}' must be between {low} and {high}.", f, min=low, max=high)
    return {**text, "year": int(car["year"]), "mileage_km": car["mileage"] * (KM_PER_MILE if unit == "mi" else 1),
            **{f: car[f] for f in NUMBERS if car.get(f) is not None}, "listing_date": dataset["snapshot_date"], "_listings": model["listings"]}


def predict(code: str, car: dict, currency: str | None = None) -> dict:
    """Price one car with the live model of `code`. The server alone decides the model and the currency."""
    model, dataset = require_available(code)
    if currency and currency.upper() != model["currency"]:
        raise MarketError("currency_mismatch", f"Prices for {model['country']} are in {model['currency']}, not {currency}.", "currency",
                          expected=model["currency"])
    bundle, unit = load_bundle(model), _unit(code)
    row = _clean_input(bundle, dataset, unit, car)
    listings = row.pop("_listings")

    # Fields left empty take the usual value for this car, and the answer says so.
    # Such a car has its own tested range and typical error.
    filled = {f: v for f, v in usual_values(bundle["typical"], row["brand"], row["model"], row.get("fuel")).items() if f not in row}
    complete = all(f in row for f in optional_fields(bundle["fields"]))
    assumed = {f: v for f, v in filled.items() if v != "other"}      # "other" = a rare trim; nothing to tell
    frame = pd.DataFrame([{f: np.nan for f in INPUT_FIELDS} | row | filled])
    X = build_market_features(frame, bundle["fields"], bundle["reference_year"])
    with threadpool_limits(limits=1):
        price, low, high = (round_price(float(v[0])) for v in run_model(bundle, X, bundle["offset" if complete else "essentials_offset"]))
    if not low <= price <= high:
        raise MarketError("prediction_failed", "The model returned an inconsistent range.", http_status=500)
    result = {"country": model["country"], "currency": model["currency"], "price": price, "low": low, "high": high,
              "interval_level": model["interval"]["target"], "as_of": dataset["snapshot_date"][:7], "listings": listings,
              "assumed": {f: round(v) if isinstance(v, float) else v for f, v in assumed.items()},
              "complete": complete,
              "median_error_pct": (model["metrics"] if complete else model["essentials"])["median_ape_pct"], "model_version": model["id"], "dataset_id": dataset["id"],
              "dataset_version": dataset["version"]}
    if model["currency"] == "DZD":
        result["price_million_centimes"] = dzd_to_million_centimes(price)
    return {"result": result, "features": {k: v for k, v in row.items() if k != "listing_date"}}
