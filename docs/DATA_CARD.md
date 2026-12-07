# Data Card

## 1. Sources and legal check
Fill one row per source you considered — including the ones you rejected.

| Source (site) | ToS allows automated collection? | robots.txt allows path? | Decision | Date checked |
|---------------|----------------------------------|-------------------------|----------|--------------|
| _site A_      | yes / no / unclear               | yes / no                | use / reject | |
| _site B_      |                                  |                         |          | |
| Kaggle fallback: _dataset name + link + license_ | n/a | n/a | | |

Rule: "unclear" counts as "no".

## 2. Collection
- Period: _from – to_
- Method: polite scraper (≥ 3 s delay, cached pages, honest User-Agent) / manual sampling / Kaggle
- Raw rows: _N_ · Clean rows: _M_ (see cleaning report printed by `python -m src.clean`)

## 3. Columns (clean table)
| Column | Type | Description |
|--------|------|-------------|
| brand | text | normalized brand (lowercase) |
| model | text | normalized model |
| year | int | model year |
| mileage_km | float | kilometres; NaN if not given |
| fuel | text | essence / diesel / gpl / hybride / electrique |
| gearbox | text | manuelle / automatique |
| engine_cc | float | engine size in cc |
| wilaya | text | location of the listing |
| listing_date | date | when the ad was posted |
| price_dzd | float | asking price in DZD |

## 4. Privacy
No seller names, phone numbers, emails, photos, or free-text descriptions were collected.

## 5. Known biases and limitations
- Asking prices ≠ sale prices (usually higher, negotiation happens offline)
- Over-representation of popular models and big wilayas (Alger, Oran, …)
- _add what you discover_

## 6. Sharing
- Can the clean dataset be published? _yes (license: …) / no — only code and aggregate statistics are shared_
