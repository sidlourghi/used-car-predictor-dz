# Data Card

## 1. Sources and legal check
One row per source considered, including rejected ones. Rule: "unclear" counts as "no".

| Source (site) | ToS allows automated collection? | robots.txt allows path? | Decision | Date checked |
|---------------|----------------------------------|-------------------------|----------|--------------|
| [ouedkniss.com](https://www.ouedkniss.com) — largest Algerian classifieds site | **no** — Art. 9 of their Terms explicitly prohibits "reuse or extraction of all or part of the content or service" without prior written authorization from SARL OUEDKNISS | yes (`Allow: /`) | reject | 2026-12-07 |
| [caralgeria.com](https://caralgeria.com) | unclear — Terms & Conditions page is unfilled Lorem-ipsum placeholder text, no real policy | yes (no relevant `Disallow`) | reject | 2026-12-07 |
| [keurosti.info](https://keurosti.info) | unclear — CGU covers IP over the platform's own design/code, silent on scraping/automated access | yes (`Allow: /`) | reject | 2026-12-07 |
| [elmarkez.com](https://www.elmarkez.com) | no — robots.txt carries an explicit `Content-Signal: ai-train=no` (training an ML model on the extracted data falls under this) | partially (general `Allow: /`, but AI-use signal governs) | reject | 2026-12-07 |
| [mehwari.com](https://mehwari.com) | no — same explicit `Content-Signal: ai-train=no` as elmarkez.com | partially | reject | 2026-12-07 |
| [tonobiles.com](https://tonobiles.com) | n/a | can't even reach robots.txt — site is behind a Vercel JS bot-challenge, blocks non-browser clients outright | reject (technical) | 2026-12-07 |
| [weshcardz.com](https://weshcardz.com) | n/a | n/a | reject (technical — expired SSL certificate, site unreliable) | 2026-12-07 |
| [sayaratdz.com](https://www.sayaratdz.com) | n/a | n/a | reject (technical — domain does not resolve) | 2026-12-07 |
| Kaggle fallback: _dataset name + link + license_ | n/a | n/a | **pending — see note below** | |

**Conclusion:** every real Algerian car-listing source checked either explicitly forbids automated
extraction (Ouedkniss), carries an explicit no-AI-training signal (ElMarkez, Mehwari), has no real
ToS to rely on (CarAlgeria, Keurosti — "unclear" → treated as "no" per our own rule), or is technically
unreachable (Tonobiles, Weshcardz, SayaratDZ). This matches PLAN.md Week 1's anticipated "if stuck"
case. **Decision: do not scrape. Use the Kaggle fallback + optionally a small hand-collected sample**,
as PLAN.md already recommends for exactly this situation.

**Blocker:** downloading a Kaggle dataset requires a Kaggle account + API token, which this
environment does not have configured. Needs a decision from the project owner — see chat.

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
