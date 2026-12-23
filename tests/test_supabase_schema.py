"""Text checks on the SQL. The migration was also run on a local Postgres (see docs/international-market-architecture.md)."""
import re
from pathlib import Path

from api.logging_db import market_row

SQL = Path(__file__).resolve().parents[1] / "supabase"
MIGRATION = next((SQL / "migrations").glob("*_international_markets.sql")).read_text(encoding="utf-8").lower()
SCHEMA = (SQL / "schema.sql").read_text(encoding="utf-8").lower()
COLUMNS = ("country_code", "currency", "dataset_id", "dataset_version", "price", "low", "high", "features")


def code(sql: str) -> str:
    return re.sub(r"--.*", "", sql)


def test_migration_only_adds():
    assert not re.search(r"\b(drop\s+(table|column|policy|index)|truncate|delete\s+from|disable\s+row)", code(MIGRATION))
    assert all(re.search(rf"add column if not exists {c}\b", MIGRATION) for c in COLUMNS)


def test_row_level_security_stays_closed():
    for sql in (MIGRATION, SCHEMA):
        assert "enable row level security" in code(sql) and "create policy" not in code(sql) and not re.search(r"\bgrant\b", code(sql))


def test_new_projects_get_the_same_columns():
    assert all(re.search(rf"^\s*{c}\s", code(SCHEMA), re.M) for c in COLUMNS)


def test_every_logged_value_has_a_column():
    result = dict.fromkeys(("country", "currency", "dataset_id", "dataset_version", "model_version", "price", "low", "high"), 1)
    row = market_row(result, {"brand": "a", "model": "b", "year": 2020, "mileage_km": 1.0})
    assert all(re.search(rf"^\s*{c}\s", code(SCHEMA), re.M) for c in row)
