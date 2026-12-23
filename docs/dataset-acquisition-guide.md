# Getting data for a country

## Load a country that already has a source

```bash
python scripts/market.py ingest IT                  # download, clean, check, register
python scripts/market.py ingest all --cache D:/cars # keep the original downloads in a folder (several GB for all)
```

No account or key is needed. The originals are never changed. For each dataset this writes to `data/markets/<country>/<dataset id>/`:

| File | Content | In git |
|---|---|---|
| `raw.parquet` | the columns we read, untouched, with each row's position in the original file | no |
| `clean.parquet` | the common format, with the same row number and the seller's wording of the car model | no |
| `report.json` | rows left after each cleaning step, words that were not understood, quality checks | yes |

`data/markets/registry.json` stores the source, licence, dates and SHA-256 checksums. If a publisher changes a file, `ingest` stops: give the
new file a new id and version instead of overwriting the old one.

## Add a country

1. **Find data.** One row per car, with brand, model, year, mileage, price in local currency, and a date.
2. **Check it before using it.**
   - Read the licence on the dataset page. "Unknown" or "other" counts as no. NoDerivatives is refused.
   - Read the terms of the original website. Never get around a login, a paywall, a CAPTCHA or a rate limit.
   - Are prices really local? Converted prices are rarely round numbers.
   - Is it real? The quality rules catch random tables, but look at it too.
3. **Record what you reject** in `data/markets/research.json`, so nobody repeats the work.
4. **Describe the source** in `src/markets/sources.py`. Read only car attributes: no seller names, phones, plates, photos or descriptions.

```python
def _pt(raw: pd.DataFrame) -> pd.DataFrame:
    return _frame(raw, brand=nz.brand(raw["marca"]), model=nz.text(raw["modelo"]), year=nz.number(raw["ano"]),
                  mileage_km=nz.number(raw["km"]), fuel=nz.fuel(raw["combustivel"]), gearbox=nz.gearbox(raw["caixa"]),
                  price=nz.number(raw["preco"]), raw_model=raw["modelo"])

Source(id="pt_example_2027_01", country="PT", version="2027-01", currency="EUR", adapter=_pt,
       title="...", publisher="...", landing_url="https://...", licence="CC-BY-4.0", upstream="...",
       snapshot_date="2027-01-15", snapshot_basis="scrape date in the file",
       download={"kind": "kaggle", "ref": "owner/name", "file": "cars.csv"},      # or {"kind": "url", "url": "https://..."}
       columns=["marca", "modelo", "ano", "km", "combustivel", "caixa", "preco"], price_bounds=(300, 500_000))
```

5. **Run it**: `ingest PT`, read `report.json`, add missing words to `src/markets/normalize.py`, then `train PT` and `activate`.
6. **Refresh the docs**: `python scripts/build_market_docs.py`, then `pytest`.

## Units

| Field | Stored as | Conversion |
|---|---|---|
| Mileage | km | miles × 1.609344 (UK and US sources). A published range becomes its midpoint |
| Engine | cm³ | litres × 1000 |
| Power | as published, in hp or metric hp (PS), which differ by 1.4% | none |
| Price | whole units of the local currency | none. Prices are never converted between currencies |

## Algeria

Algerian ads may only be used with written permission. With a permission and a CSV with the columns `brand, model, year, mileage, fuel, gearbox,
engine, price, wilaya, listing_date`:

```bash
python scripts/market.py ingest-algeria ads.csv --snapshot 2027-01-15 --upstream "Ouedkniss" --permission "Letter from ... dated ..."
python scripts/market.py train DZ
python scripts/market.py activate <model id>
```

Prices such as "250 millions" are read as centimes, so 250 millions = 2,500,000 DZD. The result shows both. The command refuses files made by
`scripts/make_fake_data.py`: invented cars can never open the Algerian market.

## Sources that need something from you

| Source | What it needs |
|---|---|
| Ouedkniss (Algeria) | written permission from SARL OUEDKNISS |
| Datasets marked "Access required" in the [research tables](international-data-research.md) | a clear licence from the publisher |
