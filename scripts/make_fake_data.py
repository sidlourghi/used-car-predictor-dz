"""Generate SYNTHETIC messy listings to test the pipeline before real data exists.

These numbers are invented. Never report results trained on this data.
Run: python scripts/make_fake_data.py [n_rows]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "listings_raw.csv"
rng = np.random.default_rng(0)

# brand, model, base price new (DZD), typical engine (litres)
CARS = [
    ("Renault", "Symbol", 2_400_000, 1.2), ("Renault", "Clio", 2_900_000, 1.5),
    ("Dacia", "Logan", 2_300_000, 1.4), ("Dacia", "Sandero", 2_500_000, 1.5),
    ("Hyundai", "Accent", 2_800_000, 1.4), ("Hyundai", "Tucson", 5_500_000, 2.0),
    ("Kia", "Picanto", 2_000_000, 1.0), ("Peugeot", "208", 3_200_000, 1.2),
    ("Peugeot", "301", 3_000_000, 1.6), ("Volkswagen", "Golf", 4_800_000, 1.6),
    ("VW", "Polo", 3_500_000, 1.2), ("Seat", "Ibiza", 3_300_000, 1.2),
    ("Toyota", "Hilux", 7_500_000, 2.5), ("Chevrolet", "Sail", 2_100_000, 1.4),
    ("Mercedes-Benz", "Classe C", 9_000_000, 2.0), ("Suzuki", "Swift", 2_600_000, 1.2),
]
WILAYAS = ["Alger", "Oran", "Constantine", "Sétif", "Blida", "Béjaïa", "Tizi Ouzou", "Annaba", "Batna", "Tlemcen"]
FUELS = ["Essence", "Diesel", "GPL", "essence", "diesel", "بنزين", None]
GEARS = ["Manuelle", "manuel", "Automatique", "auto", None]


def fmt_price(dzd: float) -> str:
    """Write prices the way Algerian sellers do — many formats."""
    millions = dzd / 10_000
    style = rng.integers(0, 6)
    if style == 0:
        return f"{millions:.0f} millions"
    if style == 1:
        return f"{millions:.0f}"
    if style == 2:
        return f"{int(dzd):,} DA".replace(",", " ")
    if style == 3 and millions >= 1000:
        return f"{int(millions // 1000)} milliard {int(millions % 1000)}"
    if style == 4:
        return f"{millions:.0f} M"
    return str(int(dzd))


def main(n: int = 3000) -> None:
    rows = []
    for _ in range(n):
        brand, model, new_price, engine = CARS[rng.integers(len(CARS))]
        year = int(rng.integers(2000, 2026))
        age = 2026 - year
        km = max(0, rng.normal(15_000 * age, 6_000 * max(age, 1)))
        price = new_price * (0.9 ** age) * (1 - min(km, 400_000) / 1_500_000) * rng.lognormal(0, 0.12)
        price = max(price, 300_000)
        fuel = FUELS[rng.integers(len(FUELS))]
        if fuel and fuel.lower() == "diesel":
            price *= 1.08
        km_txt = rng.choice([f"{int(km):,} km".replace(",", " "), f"{int(km/1000)}k", str(int(km)), None],
                            p=[0.5, 0.2, 0.2, 0.1])
        rows.append({
            "brand": brand, "model": model, "year": year, "mileage": km_txt,
            "fuel": fuel, "gearbox": GEARS[rng.integers(len(GEARS))], "engine": f"{engine}",
            "price": "Négociable" if rng.random() < 0.03 else fmt_price(round(price, -4)),
            "wilaya": WILAYAS[rng.integers(len(WILAYAS))],
            "listing_date": f"2026-{rng.integers(1, 12):02d}-{rng.integers(1, 28):02d}",
        })
    df = pd.DataFrame(rows)
    df = pd.concat([df, df.sample(frac=0.05, random_state=1)])        # reposted duplicates
    df.iloc[:5, df.columns.get_loc("price")] = "1"                     # junk prices
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"Wrote {len(df):,} SYNTHETIC rows → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3000)
