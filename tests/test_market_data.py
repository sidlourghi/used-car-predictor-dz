"""Normalisation, adapters, cleaning, provenance and the dataset half of the gate."""
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from scripts.make_fake_data import CARS
from src.markets import countries, normalize as nz, pipeline, policy
from src.markets.sources import SOURCES, algeria_source, refuse_synthetic
from tests.conftest import synthetic_raw

one = lambda func, value: func(pd.Series([value])).iloc[0]      # noqa: E731


@pytest.mark.parametrize("raw, code", [
    ("Petrol", "petrol"), ("Essence", "petrol"), ("Benzyna", "petrol"), ("Super E10 95", "petrol"), ("Benzin", "petrol"),
    ("Diesel, E10-geeignet", "diesel"), ("Dizel", "diesel"), ("Gasóleo Diésel", "diesel"), ("Elektro/Benzin", "hybrid"), ("Hybryda", "hybrid"),
    ("Petrol Plug-in Hybrid", "plugin_hybrid"), ("Elettrica", "electric"), ("Strom", "electric"), ("Sähkö", "electric"),
    ("Benzyna+LPG", "lpg"), ("Gas licuado (GLP)", "lpg"), ("Metano", "cng"), ("Erdgas", "cng"), ("Wodór", "hydrogen")])
def test_fuel_words_of_many_countries(raw, code):
    assert one(nz.fuel, raw) == code


@pytest.mark.parametrize("raw, code", [
    ("Handgeschakeld", "manual"), ("Schaltgetriebe", "manual"), ("Boîte manuelle", "manual"), ("Düz", "manual"), ("Manualna", "manual"),
    ("Automaat", "automatic"), ("Halbautomatik", "automatic"), ("Otomatik", "automatic"), ("Constantly Variable Transmission", "automatic")])
def test_gearbox_words(raw, code):
    assert one(nz.gearbox, raw) == code


@pytest.mark.parametrize("raw, code", [
    ("SUV/Geländewagen/Pickup", "suv"), ("EstateCar", "wagon"), ("Kleinwagen", "hatchback"), ("Kabriolet", "convertible"), ("Kastenwagen", "van"),
    ("Monovolume", "minivan"), ("Limousine", "sedan"), ("Ute", "pickup")])
def test_body_words(raw, code):
    assert one(nz.body_type, raw) == code


@pytest.mark.parametrize("func", [nz.fuel, nz.gearbox, nz.body_type])
@pytest.mark.parametrize("raw", ["Autres", "???", "", None, np.nan])
def test_unknown_words_stay_unknown(func, raw):
    assert pd.isna(one(func, raw))


@pytest.mark.parametrize("raw, value", [("1,234,567 EGP", 1_234_567), ("120 000 km", 120_000), ("2.0L", 2.0), ("n/a", None)])
def test_numbers(raw, value):
    result = one(nz.number, raw)
    assert pd.isna(result) if value is None else result == value


def test_units():
    assert nz.miles_to_km(100) == pytest.approx(160.9344)
    assert one(nz.engine_cc, "1.6") == 1600 and one(nz.engine_cc, "1598 cm3") == 1598 and pd.isna(one(nz.engine_cc, "99999"))
    assert one(nz.number_range_midpoint, "20 000 - 24 999") == 22_499.5


def test_korean_text_survives_normalisation():
    assert nz.norm_text("그랜저") == "그랜저"


# --- Provenance ------------------------------------------------------------------------------

PERSONAL = ("phone", "tel", "email", "seller_name", "dealer", "vin", "plate", "description", "additioninfo", "url", "image", "photo", "address")


@pytest.mark.parametrize("source", SOURCES.values(), ids=SOURCES.keys())
def test_every_source_is_documented_and_legal(source):
    assert source.licence in policy.ALLOWED_LICENCES
    assert source.landing_url.startswith("https://") and source.publisher and source.upstream and source.title
    assert date.fromisoformat(source.snapshot_date) <= date.today() and source.snapshot_date.startswith(source.version[:4])
    assert countries.get(source.country) and countries.currency_info(source.currency)
    assert not [c for c in source.columns if any(word in c.lower() for word in PERSONAL)], "personal data must not be read"


def test_no_market_mixes_countries_or_currencies():
    for source in SOURCES.values():
        local = countries.get(source.country)["currency"]
        assert source.currency == local or source.country == "RS", source.id       # Serbian ads really are priced in euros


def test_same_file_gives_separate_countries():
    raw = pd.DataFrame({"seller_country": ["IT", "DE", "IT"], "source_site": ["autoscout", "autoscout", "mobile.de"]})
    assert len(SOURCES["it_automarketapi_2026_10"].row_filter(raw)) == 1
    assert len(SOURCES["de_automarketapi_2026_10"].row_filter(raw)) == 1


# --- Cleaning --------------------------------------------------------------------------------

SOURCE = algeria_source("2026-11-15", "SYNTHETIC", "synthetic test data")


def cleaned(raw: pd.DataFrame, source=SOURCE) -> pd.DataFrame:
    raw = raw.reset_index(drop=True)
    raw.insert(0, "source_row", np.arange(len(raw)))
    return pipeline.clean(source, raw)[0]


def test_clean_rows_trace_back_to_the_raw_file():
    raw = synthetic_raw(400)
    table = cleaned(raw)
    row = table.iloc[7]
    assert raw.loc[row["source_row"], "brand"].lower() == row["brand"] and raw.loc[row["source_row"], "year"] == row["year"]


def test_raw_data_is_not_modified():
    raw = synthetic_raw(200)
    raw.insert(0, "source_row", np.arange(len(raw)))
    before = raw.copy(deep=True)
    pipeline.clean(SOURCE, raw)
    pd.testing.assert_frame_equal(raw, before)


def test_the_same_car_at_two_prices_is_kept_once():
    raw = synthetic_raw(400)
    raw.loc[0, "mileage"] = "87 431 km"
    twin = raw.iloc[[0]].assign(price="99 millions")
    assert len(cleaned(pd.concat([raw, twin]))) == len(cleaned(raw))


def test_round_mileage_does_not_count_as_the_same_car():
    raw = synthetic_raw(400)
    raw.loc[0, ["mileage", "price"]] = ["80 000 km", "120 millions"]
    twin = raw.iloc[[0]].assign(price="125 millions")
    assert len(cleaned(pd.concat([raw, twin]))) == len(cleaned(raw)) + 1


def test_new_cars_and_rare_models_are_dropped():
    raw = synthetic_raw(400)
    raw.loc[0, ["mileage", "year"]] = ["10 km", 2026]
    raw.loc[1, "model"] = "one of a kind"
    table = cleaned(raw)
    assert 0 not in set(table["source_row"]) and "one of a kind" not in set(table["model"])


# --- Dataset gate ----------------------------------------------------------------------------

def failed(source, table, today=date(2026, 12, 1)) -> set[str]:
    report = pipeline.quality(source, table, today)
    assert report["passed"] == (not [c for c in report["checks"] if not c["passed"]])
    return {c["check"] for c in report["checks"] if not c["passed"]}


@pytest.fixture(scope="module")
def table():
    return cleaned(synthetic_raw(1_500))


def test_good_table_passes(table):
    assert failed(SOURCE, table) == set()


def test_random_prices_are_caught(table):
    shuffled = table.assign(price=table["price"].sample(frac=1, random_state=1).to_numpy())
    assert {"price_rises_with_year", "price_falls_with_mileage"} <= failed(SOURCE, shuffled)


def test_too_few_rows_brands_or_mileage(table):
    assert "rows" in failed(SOURCE, table.head(900))
    assert {"brands", "top3_brand_share"} <= failed(SOURCE, table[table["brand"].isin(["brand01", "brand02"])])
    assert "mileage_coverage" in failed(SOURCE, table.assign(mileage_km=table["mileage_km"].where(table.index % 2 == 0)))


def test_licence_and_age(table):
    assert failed(replace(SOURCE, licence="CC-BY-NC-ND-4.0"), table) == {"licence"}
    assert failed(replace(SOURCE, licence="unknown"), table) == {"licence"}
    assert failed(SOURCE, table, today=date(2031, 1, 1)) == {"freshness_months"}


def test_high_inflation_shortens_the_shelf_life():
    calm, high = {"2024": 2.0, "2025": 2.1}, {"2024": 58.5, "2025": 34.9}
    assert policy.max_age_months(calm, date(2025, 3, 1)) == 36
    assert policy.max_age_months(high, date(2025, 3, 1)) == 12
    assert policy.max_age_months({}, date(2025, 3, 1)) == 12                    # unknown inflation: be strict


# --- Algeria ---------------------------------------------------------------------------------

def test_algerian_file_keeps_its_conventions(table):
    assert set(table["region"]) == {"alger", "oran", "setif"} and set(table["fuel"]) == {"petrol", "diesel"}
    assert table["price"].between(200_000, 10_000_000).all()                    # "250 millions" became dinars


def test_algeria_needs_a_written_permission():
    with pytest.raises(ValueError):
        algeria_source("2026-11-15", "Ouedkniss", "")


def test_the_synthetic_generator_cannot_open_algeria():
    generated = {(b, m) for b, m, *_ in CARS}
    with pytest.raises(ValueError, match="Synthetic"):
        refuse_synthetic(pd.DataFrame({"brand": ["Renault", "VW"], "model": ["Symbol", "Polo"]}), generated)
    refuse_synthetic(pd.DataFrame({"brand": ["Renault", "Fiat"], "model": ["Symbol", "500X"]}), generated)
