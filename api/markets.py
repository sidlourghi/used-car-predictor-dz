"""Country markets over HTTP. Read docs/api-internationalization.md for examples.

These endpoints only add to the API: /health, /options, /predict, /model-info and /datasets
keep their original behaviour (see api/main.py).
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from api.logging_db import log_prediction
from src.markets import countries, service

router = APIRouter(tags=["markets"])


class MarketCar(BaseModel):
    """One car. Which fields a market needs is listed in GET /markets/{country}/options."""
    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    brand: str = Field(..., max_length=80, examples=["fiat"])
    model: str = Field(..., max_length=120, examples=["panda"])
    year: int = Field(..., examples=[2019])
    mileage: float = Field(..., ge=0, allow_inf_nan=False, description="in the market's own unit (km, or miles for GB and US)")
    fuel: str | None = Field(None, max_length=40)
    gearbox: str | None = Field(None, max_length=40)
    body_type: str | None = Field(None, max_length=40)
    trim: str | None = Field(None, max_length=120)
    region: str | None = Field(None, max_length=120)
    power_hp: float | None = Field(None, allow_inf_nan=False)
    engine_cc: float | None = Field(None, allow_inf_nan=False)
    currency: str | None = Field(None, max_length=3, description="optional safety check: refused if it is not the market's currency")


def _guard(call, *args, **kwargs):
    """Turn the service's refusals into HTTP errors with a code the frontend can translate."""
    try:
        return call(*args, **kwargs)
    except countries.UnknownCountry as exc:
        raise HTTPException(404, {"code": "unknown_country", "message": str(exc)}) from None
    except service.MarketError as exc:
        raise HTTPException(exc.http_status, exc.detail) from None


@router.get("/countries")
def list_countries() -> dict:
    """Every ISO 3166-1 country with names in six languages, currency and prediction status."""
    return {"countries": service.country_list()}


@router.get("/markets")
def list_markets() -> dict:
    """Markets with a dataset, a model, or a researched reason for having none."""
    return {"statuses": service.STATUSES, "markets": service.market_list()}


@router.get("/markets/{country_code}")
def get_market(country_code: str) -> dict:
    return _guard(service.market_detail, country_code)


@router.get("/markets/{country_code}/options")
def get_options(country_code: str) -> dict:
    return _guard(service.options, country_code)


@router.get("/markets/{country_code}/model-info")
def get_model_info(country_code: str) -> dict:
    return _guard(service.model_info, country_code)


@router.post("/markets/{country_code}/predict")
def predict(country_code: str, car: MarketCar) -> dict:
    answer = _guard(service.predict, country_code, car.model_dump(exclude={"currency"}), car.currency)
    return {**answer["result"], "logged": log_prediction(answer["result"], answer["features"])}
