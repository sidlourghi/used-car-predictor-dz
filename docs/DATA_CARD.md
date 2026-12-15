# Data Card — Algerian dataset (pending)

> This file documents the **real Algerian dataset** (still pending — see status below). The
> dataset currently used to prove the pipeline end-to-end is a different, foreign reference
> dataset, documented separately in [`data/DATA_CARD.md`](../data/DATA_CARD.md) — don't confuse
> the two. The full source-by-source comparison (both Algerian candidates and the foreign
> reference options) lives in [`docs/data_sources.md`](data_sources.md); this section is kept
> short to avoid two copies of the same table drifting apart.

## 1. Sources and legal check

**Status: no legally usable Algerian source yet.** Every Algerian site checked (Ouedkniss,
CarAlgeria, Keurosti, ElMarkez, Mehwari, Tonobiles, Weshcardz, SayaratDZ) was rejected for a
specific, documented reason — see `docs/data_sources.md` for the full table. Ouedkniss is the
one with a real path forward: a written-authorization request has been drafted in
`docs/ouedkniss_authorization_request.md` for the project owner to send. Rule for this project:
"unclear" ToS language counts as "no".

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
