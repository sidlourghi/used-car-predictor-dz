import pandas as pd

from src.data.mapping import auto_map_columns
from src.data.validate import validate


def test_auto_map_renames_known_aliases():
    mapping, unmapped = auto_map_columns(["make", "car_model", "kilometers", "price", "mystery_col"])
    assert mapping == {"make": "brand", "car_model": "model", "kilometers": "mileage_km", "price": "price"}
    assert unmapped == ["mystery_col"]


def test_validate_drops_invalid_rows_and_reports_counts():
    df = pd.DataFrame({
        "brand": ["renault", "peugeot", "fiat", None],
        "model": ["symbol", "208", "punto", "x"],
        "year": [2016, 1900, 2019, 2020],      # row 2: year out of range
        "mileage_km": [120000, 65000, -500, 10000],  # row 3: negative mileage
        "fuel": ["diesel", "diesel", "diesel", "diesel"],
        "gearbox": ["manual", "manual", "manual", "manual"],
        "engine_cc": [1200, 1600, 1200, 1200],
        "price": [1850000, 3100000, 900000, 500000],
    })
    clean, report = validate(df, country="Algeria", currency="DZD")
    assert report["total_rows"] == 4
    assert report["invalid_rows"] == 3   # year, mileage, missing brand
    assert report["valid_rows"] == 1
    assert len(clean) == 1
    assert clean.iloc[0]["brand"] == "renault"


def test_validate_reports_missing_required_columns():
    df = pd.DataFrame({"brand": ["renault"]})
    clean, report = validate(df, country="Algeria", currency="DZD")
    assert clean.empty
    assert "missing required columns" in report["errors"][0]
