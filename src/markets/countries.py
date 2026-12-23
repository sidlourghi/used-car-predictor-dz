"""Read-only access to data/reference/countries.json (see scripts/build_country_metadata.py)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTRIES_PATH = ROOT / "data" / "reference" / "countries.json"
LANGUAGES = ("en", "ar", "fr", "es", "it", "de")


class UnknownCountry(LookupError):
    """Raised for anything that is not an ISO 3166-1 alpha-2 code."""


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(COUNTRIES_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _by_code() -> dict[str, dict]:
    return {c["code"]: c for c in _data()["countries"]}


def all_countries() -> list[dict]:
    return _data()["countries"]


def metadata() -> dict:
    return _data()["_meta"]


def get(code: str) -> dict:
    """Country record for an alpha-2 code (case-insensitive)."""
    country = _by_code().get(str(code).strip().upper())
    if country is None:
        raise UnknownCountry(f"'{code}' is not an ISO 3166-1 alpha-2 country code")
    return country


def currency_info(currency: str) -> dict:
    """{'symbol', 'minor_units', 'names'} for an ISO 4217 code in use somewhere."""
    try:
        return _data()["currencies"][currency]
    except KeyError:
        raise LookupError(f"'{currency}' is not a current ISO 4217 currency") from None
