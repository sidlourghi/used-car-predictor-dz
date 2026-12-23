"""Every rule a dataset or a model must satisfy before a market opens.

These numbers were fixed before any market model was trained. Do not loosen one to
let a market through: a market that fails stays closed and says why.
"""
from __future__ import annotations

from datetime import date

# --- Dataset rules -----------------------------------------------------------
MIN_CLEAN_ROWS = 1_000            # the project's own bar for a usable dataset
MIN_LISTINGS_PER_MODEL = 10       # below this a car model is not offered at all
MIN_BRANDS = 10                   # brands with at least MIN_LISTINGS_PER_MODEL listings
MAX_TOP3_BRAND_SHARE = 0.65       # above this the sample is not "the market"
MIN_MILEAGE_COVERAGE = 0.80
# Realism: inside one car model, newer must cost more and higher mileage must cost
# less. Randomly generated tables fail this (one published "UAE" set scores 0.02).
MIN_PRICE_YEAR_CORR = 0.40
MAX_PRICE_KM_CORR = -0.10

# Freshness: asking prices age with inflation. World Bank CPI (FP.CPI.TOTL.ZG) decides
# which limit applies: any year >= 10% since the snapshot means the short one.
HIGH_INFLATION_PCT = 10.0
MAX_AGE_MONTHS = 36
MAX_AGE_MONTHS_HIGH_INFLATION = 12

# Licences whose terms this non-commercial, attributed student project can meet.
# NoDerivatives is out (cleaning is a derivative); "unknown"/"other" is out until read.
OWNER_PERMISSION = "LicenseRef-written-permission"     # written authorisation held by the project owner
ALLOWED_LICENCES = {
    OWNER_PERMISSION, "CC0-1.0", "PDDL-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "ODbL-1.0", "MIT", "Apache-2.0",
    "CC-BY-NC-4.0", "CC-BY-NC-SA-4.0",
}
NON_COMMERCIAL_LICENCES = {"CC-BY-NC-4.0", "CC-BY-NC-SA-4.0"}

# --- Model rules -------------------------------------------------------------
MIN_TEST_ROWS = 200
MIN_MAE_GAIN_VS_BASELINE = 0.15   # at least 15% lower MAE than "median price of that model"
MIN_R2_LOG = 0.75
MAX_MEDIAN_APE = 0.20
TARGET_COVERAGE = 0.80
COVERAGE_RANGE = (0.75, 0.85)     # PLAN.md week 3
MAX_ARTIFACT_MB = 40


def check(name: str, passed: bool, value: object, required: str) -> dict:
    """One line of a validation report."""
    return {"check": name, "passed": bool(passed), "value": value, "required": required}


def months_between(start: date, end: date) -> int:
    """Whole months from start to end."""
    return (end.year - start.year) * 12 + end.month - start.month - (end.day < start.day)


def max_age_months(inflation_by_year: dict[str, float], snapshot: date) -> int:
    """Freshness limit for a snapshot, given the country's annual CPI inflation."""
    since = [v for y, v in inflation_by_year.items() if v is not None and int(y) >= snapshot.year]
    if not since:   # figures for the snapshot year not published yet: use the latest one
        known = {int(y): v for y, v in inflation_by_year.items() if v is not None}
        since = [known[max(known)]] if known else [HIGH_INFLATION_PCT]  # unknown = strict
    return MAX_AGE_MONTHS_HIGH_INFLATION if max(since) >= HIGH_INFLATION_PCT else MAX_AGE_MONTHS


def is_fresh(snapshot: date, limit_months: int, today: date | None = None) -> bool:
    return months_between(snapshot, today or date.today()) < limit_months
