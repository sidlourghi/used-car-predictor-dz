"""Are the AutoMarketAPI ads real? Tests facts that invented rows would get wrong. Writes data/markets/authenticity.json.

13 countries use files from this one publisher, whose dataset pages carry the tag "annotations_creators: machine-generated".
Chassis numbers and plates are read in memory to count matches; none is stored or printed.

python scripts/check_authenticity.py --originals D:/cars --compare D:/other
--originals: the folder given to `market.py ingest --cache`. --compare: the independent datasets named in COMPARE below.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.markets.pipeline import cached_path  # noqa: E402
from src.markets.sources import SOURCES  # noqa: E402

EU = ("AT", "BE", "DE", "ES", "FR", "IT", "NL")
VIN_VALUES = {**{str(i): i for i in range(10)}, **dict(zip("ABCDEFGH", range(1, 9))), **dict(zip("JKLMN", range(1, 6))), "P": 7, "R": 9,
              **dict(zip("STUVWXYZ", range(2, 10)))}
VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
VIN_YEARS = {c: 2010 + i for i, c in enumerate("ABCDEFGHJKLMNPRSTVWXY123456789")}
# Independent collections: (file in --compare, author and date, years between the two collections)
COMPARE = {"eu": ("as24_min.parquet", "AutoScout24, Nov 2025, zenodo.org/records/17643343", 0),
           "PL": ("car-prices-poland.csv", "Kaggle aleksandrglotov/car-prices-poland, Jan 2022", 4),
           "US": ("cars.csv", "Kaggle andreinovikov/used-cars-dataset, Apr 2023", 3)}


def original(source_id: str, folder: Path, columns: list[str]) -> pd.DataFrame:
    return pd.read_parquet(cached_path(SOURCES[source_id], folder), columns=columns)


def us_chassis_numbers(folder: Path) -> list[dict]:
    d = original("us_carscom_2026_10", folder, ["vin", "year"]).dropna().sample(200_000, random_state=0)
    vin = d["vin"].astype(str).str.upper()
    d = d[vin.str.fullmatch(r"[A-HJ-NPR-Z0-9]{17}")]
    vin = vin[d.index]
    rest = (np.array([[VIN_VALUES[c] for c in v] for v in vin]) * VIN_WEIGHTS).sum(axis=1) % 11
    digit = np.where(rest == 10, "X", rest.astype(str)) == vin.str[8].to_numpy()
    year = vin.str[9].map(VIN_YEARS)
    return [{"country": "US", "check": "Check digit of the chassis number is right (9% if invented)", "rows": len(d), "result": float(digit.mean())},
            {"country": "US", "check": "Year coded in the chassis number is the year in the ad", "rows": len(d), "result": float(((year == d["year"]) | (year - 30 == d["year"])).mean())}]


def gb_plates(folder: Path) -> list[dict]:
    d = original("gb_autotrader_2026_10", folder, ["plate", "reg_year"])
    code = pd.to_numeric(d["plate"].astype(str).str.extract(r"\b(\d{2})\b")[0], errors="coerce")
    ok = code.notna() & d["reg_year"].notna()
    year = np.where(code >= 51, 1950 + code, 2000 + code)
    return [{"country": "GB", "check": "Age code of the plate fits the registration year", "rows": int(ok.sum()), "result": float((d["reg_year"] - year)[ok].isin([0, 1]).mean())}]


def eu_ad_text(folder: Path) -> list[dict]:
    d = original("it_automarketapi_2026_10", folder, ["source_site", "seller_country", "version", "power_hp"])
    d = d[d["source_site"].eq("autoscout")]
    text = d["version"].astype(str).str.extract(r"(?i)\b(\d{2,3})\s?(?:cv|ch|ps|pk|hp)\b")[0].astype(float)
    rows = []
    for code in EU:
        ok = text.notna() & d["power_hp"].notna() & d["seller_country"].eq(code)
        rows.append({"country": code, "check": "Power written in the ad title is the power in the table (within 5 hp)", "rows": int(ok.sum()), "result": float(((text - d["power_hp"]).abs() <= 5)[ok].mean())})
    return rows


def medians(brand: pd.Series, model: pd.Series, year: pd.Series, price: pd.Series, shift: int = 0) -> pd.Series:
    """Log median price per brand, model and year, for groups of 15 ads or more."""
    def plain(s: pd.Series) -> pd.Series:
        return s.astype(str).str.lower().str.normalize("NFKD").str.encode("ascii", "ignore").str.decode("ascii").str.replace(r"[^a-z0-9]", "", regex=True)
    t = pd.DataFrame({"car": plain(brand) + "|" + plain(model), "year": pd.to_numeric(year, errors="coerce") + shift, "price": pd.to_numeric(price, errors="coerce")}).dropna()
    g = t[t["price"] > 0].groupby(["car", "year"])["price"].agg(["median", "size"])
    return np.log(g.loc[g["size"] >= 15, "median"])


def prices(folder: Path) -> list[dict]:
    """Do two people who collected the same market separately find the same price for the same car and age?"""
    eu = pd.read_parquet(folder / COMPARE["eu"][0])
    eu = eu.assign(year=pd.to_datetime(eu["registration_date"], errors="coerce").dt.year)
    pl, us = pd.read_csv(folder / COMPARE["PL"][0]), pd.read_csv(folder / COMPARE["US"][0], usecols=["manufacturer", "model", "year", "price"])
    first = lambda s: s.astype(str).str.split().str[0]      # noqa: E731  (the 2023 file writes the trim after the model)
    other = {**{c: ("eu", medians(q["make"], q["model"], q["year"], q["price"])) for c in EU for q in [eu[eu["country_code"].eq(c)]]},
             "PL": ("PL", medians(pl["mark"], pl["model"], pl["year"], pl["price"], COMPARE["PL"][2])),
             "US": ("US", medians(us["manufacturer"], first(us["model"]), us["year"], us["price"], COMPARE["US"][2]))}
    registered = json.loads((ROOT / "data" / "markets" / "registry.json").read_text(encoding="utf-8"))["datasets"].values()
    rows = []
    for d in registered:
        if d["country"] not in other or "AutoMarketAPI" not in d["publisher"]:
            continue
        t = pd.read_parquet(ROOT / d["clean"])
        ours = medians(t["brand"], first(t["model"]) if d["country"] == "US" else t["model"], t["year"], t["price"])
        kind, theirs = other[d["country"]]
        both = pd.concat([ours, theirs], axis=1, join="inner")
        rows.append({"country": d["country"], "check": f"Correlation of median prices, same car and age, with {COMPARE[kind][1]}", "rows": len(both), "result": float(both.iloc[:, 0].corr(both.iloc[:, 1]))})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--originals", type=Path, required=True)
    parser.add_argument("--compare", type=Path, required=True)
    args = parser.parse_args()
    rows = us_chassis_numbers(args.originals) + gb_plates(args.originals) + eu_ad_text(args.originals) + prices(args.compare)
    rows = [{**r, "result": round(r["result"], 3)} for r in rows]
    out = ROOT / "data" / "markets" / "authenticity.json"
    out.write_text(json.dumps({"checked_on": date.today().isoformat(), "checks": rows}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for r in rows:
        print(r["country"], r["check"], r["rows"], r["result"])


if __name__ == "__main__":
    main()
