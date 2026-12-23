"""Build data/reference/inflation.json: annual consumer price inflation per country.

Source: World Bank, indicator FP.CPI.TOTL.ZG (CC BY 4.0). It decides how fast a price
dataset goes stale (src/markets/policy.py). Re-run it once a year.
Usage:  python scripts/build_inflation.py
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "reference" / "inflation.json"
FIRST_YEAR = 2020
URL = ("https://api.worldbank.org/v2/country/all/indicator/FP.CPI.TOTL.ZG"
       f"?format=json&per_page=20000&date={FIRST_YEAR}:{date.today().year}")


def main() -> None:
    known = {c["code"] for c in json.loads((ROOT / "data/reference/countries.json").read_text(encoding="utf-8"))["countries"]}
    page, rows = requests.get(URL, timeout=60).json()
    annual: dict[str, dict[str, float]] = {}
    for row in rows:
        code = row["country"]["id"]
        if code in known and row["value"] is not None:      # skips regional aggregates
            annual.setdefault(code, {})[row["date"]] = round(row["value"], 1)
    data = {"_source": URL, "_licence": "CC BY 4.0, World Bank", "_updated": page["lastupdated"],
            "annual_pct": {c: dict(sorted(annual[c].items())) for c in sorted(annual)}}
    OUT.write_text(json.dumps(data, indent=0), encoding="utf-8")
    print(f"{len(annual)} countries, World Bank update {page['lastupdated']} -> {OUT.name}")


if __name__ == "__main__":
    main()
