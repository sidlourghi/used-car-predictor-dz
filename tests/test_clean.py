import math

import pytest

from src.clean import parse_engine_cc, parse_mileage, parse_price


@pytest.mark.parametrize("text, expected", [
    ("250 millions", 2_500_000),
    ("250 Millions", 2_500_000),
    ("185", 1_850_000),
    ("2 500 000 DA", 2_500_000),
    ("2.500.000", 2_500_000),
    ("1 milliard 200", 12_000_000),
    ("1 milliard", 10_000_000),
    ("190 M", 1_900_000),
    ("2500000", 2_500_000),
])
def test_parse_price(text, expected):
    assert parse_price(text) == expected


@pytest.mark.parametrize("text", ["Négociable", "", None, "prix à débattre"])
def test_parse_price_missing(text):
    assert math.isnan(parse_price(text))


@pytest.mark.parametrize("text, expected", [
    ("120 000 km", 120_000), ("120k", 120_000), ("120.000", 120_000), ("85000", 85_000),
])
def test_parse_mileage(text, expected):
    assert parse_mileage(text) == expected


@pytest.mark.parametrize("text, expected", [("1.5", 1500), ("1.5 dCi", 1500), ("1600 cc", 1600)])
def test_parse_engine(text, expected):
    assert parse_engine_cc(text) == expected
