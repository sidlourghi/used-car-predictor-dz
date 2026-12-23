"""Country and currency reference data, and price rounding."""
import re
from pathlib import Path

import pytest

from src.markets import countries
from src.markets.currency import dzd_to_million_centimes, round_price

FLAGS = Path(__file__).resolve().parents[1] / "frontend" / "assets" / "flags"


def test_every_iso_country_once():
    rows = countries.all_countries()
    assert len(rows) == 249
    assert len({c["code"] for c in rows}) == len({c["alpha3"] for c in rows}) == len({c["numeric"] for c in rows}) == 249
    assert all(re.fullmatch(r"[A-Z]{2}", c["code"]) for c in rows)


def test_every_country_has_a_name_in_every_language_and_a_flag():
    for c in countries.all_countries():
        assert all(c["names"][lang].strip() for lang in countries.LANGUAGES), c["code"]
        assert (FLAGS / f"{c['code'].lower()}.svg").exists(), c["code"]


@pytest.mark.parametrize("code, currency", [
    ("DZ", "DZD"), ("FR", "EUR"), ("IT", "EUR"), ("GB", "GBP"), ("US", "USD"), ("CH", "CHF"), ("PL", "PLN"), ("TR", "TRY"), ("EG", "EGP"),
    ("MA", "MAD"), ("TN", "TND"), ("SA", "SAR"), ("IN", "INR"), ("AU", "AUD"), ("KR", "KRW"), ("JP", "JPY"), ("BG", "EUR"), ("HR", "EUR")])
def test_currency_mapping(code, currency):
    assert countries.get(code)["currency"] == currency


@pytest.mark.parametrize("currency, digits", [("DZD", 2), ("EUR", 2), ("JPY", 0), ("KRW", 0), ("TND", 3), ("KWD", 3)])
def test_minor_units_follow_iso_4217(currency, digits):
    assert countries.currency_info(currency)["minor_units"] == digits


def test_every_country_currency_is_described():
    for c in countries.all_countries():
        assert c["currency"] is None or countries.currency_info(c["currency"])["symbol"]


def test_only_britain_and_the_us_use_miles():
    assert {c["code"] for c in countries.all_countries() if c["distance_unit"] == "mi"} == {"GB", "US"}


@pytest.mark.parametrize("bad", ["XX", "", "ITA", "Italy", "../x"])
def test_unknown_country_is_refused(bad):
    with pytest.raises(countries.UnknownCountry):
        countries.get(bad)


def test_unknown_currency_is_refused():
    with pytest.raises(LookupError):
        countries.currency_info("ABC")


def test_algerian_centimes():
    assert dzd_to_million_centimes(2_500_000) == 250       # "250 millions" = 2,500,000 DZD


@pytest.mark.parametrize("value, shown", [(23_456, 23_500), (2_483_120, 2_480_000), (999, 999), (99_960, 100_000), (0, 0), (-5, 0)])
def test_prices_are_rounded_to_three_figures(value, shown):
    assert round_price(value) == shown
