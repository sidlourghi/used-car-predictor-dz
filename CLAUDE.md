# CLAUDE.md — Used-Car Price Predictor (Algeria)

This file tells Claude Code how to work in this repository. Read it fully before doing anything.
The week-by-week plan lives in `PLAN.md`; always check which phase is current before starting work.

## 1. Project in one paragraph

An end-to-end ML project that estimates the price of a used car on the Algerian market.
It collects real listings (scraped politely and legally, or a Kaggle fallback), cleans messy
real-world data (prices in "millions de centimes", French/Arabic text, missing mileage),
engineers features, compares regression models, outputs a **price range** (prediction interval)
rather than a single number, and serves it through a FastAPI backend + plain JavaScript
frontend. Every prediction is logged to Supabase.

## 2. Who I am and why this project exists

- I am a CS student (strong in JavaScript and Supabase, intermediate in Python, beginner–intermediate in ML).
- I am building this as a portfolio project for applications to **Master's degrees in AI / Data Science in Italy**.
- The goal is a project I fully understand and can explain in an interview — not the most complex project possible.
- Time budget: **3–4 weeks**, roughly 10–15 hours/week.

## 3. How Claude should work with me (important)

1. **Keep it simple.** Prefer pandas + scikit-learn + FastAPI + vanilla JS. Do not add new
   frameworks (no React, no Docker, no Airflow, no deep learning, no MLflow) unless I ask.
2. **Explain the why.** When you write or change ML code, add a 2–4 line explanation in your
   reply: what it does and why it is the right choice. I must be able to defend every decision.
3. **Small steps.** Work on one task from `PLAN.md` at a time. Do not build several phases at once.
4. **Let me write some code.** If I say "teach mode", give me hints, pseudo-code and the
   function signature, and let me write the implementation. Review it afterwards.
5. **Never invent results.** Metrics in the README / report must come from `reports/metrics.json`
   produced by `src/train.py`. Never type numbers by hand.
6. **Ask before** deleting data, changing the database schema, or changing the API contract.
7. When a task is finished, tick it in `PLAN.md` and suggest the next one.

## 4. Tech stack

| Layer      | Tool                                                  |
|------------|-------------------------------------------------------|
| Collection | `requests`, `beautifulsoup4`, `urllib.robotparser`    |
| Data       | `pandas`, `numpy`                                     |
| ML         | `scikit-learn` (Ridge, RandomForest, HistGradientBoosting, quantile loss) |
| Plots      | `matplotlib` (in notebooks only)                      |
| API        | `FastAPI`, `uvicorn`, `pydantic`                      |
| Frontend   | HTML + CSS + vanilla JavaScript (`fetch`)             |
| Logging DB | Supabase (Postgres) via REST from the API             |
| Tests      | `pytest`                                              |

Python 3.11+. Install with `pip install -r requirements.txt` inside a virtualenv.

## 5. Repository structure

```
used-car-predictor-dz/
├── CLAUDE.md               ← this file
├── PLAN.md                 ← 4-week plan with checkboxes (source of truth for progress)
├── README.md               ← public project page (English)
├── requirements.txt
├── .env.example            ← copy to .env, never commit .env
├── data/
│   ├── raw/                ← scraped HTML / raw CSV (git-ignored)
│   └── processed/          ← cleaned CSV (git-ignored unless legally shareable)
├── scraper/
│   ├── robots_check.py     ← check robots.txt before ANY scraping
│   ├── scrape.py           ← polite fetcher: rate limit, cache, user-agent
│   └── parse.py            ← HTML → rows (site-specific selectors go here)
├── scripts/
│   └── make_fake_data.py   ← synthetic messy data to test the pipeline before real data exists
├── src/
│   ├── clean.py            ← raw rows → clean table (price/mileage parsing, dedup, outliers)
│   ├── features.py         ← feature engineering shared by training AND the API
│   └── train.py            ← model comparison, intervals, saves models/ and reports/
├── api/main.py             ← FastAPI: /health, /options, /predict (+ Supabase logging)
├── frontend/               ← index.html, app.js, style.css
├── supabase/schema.sql     ← predictions table + RLS
├── notebooks/              ← EDA only (01_eda.ipynb, 02_errors.ipynb)
├── docs/
│   ├── DATA_CARD.md        ← where data came from, legal status, columns, known biases
│   └── MODEL_REPORT.md     ← model comparison and error analysis (fill from metrics.json)
├── models/                 ← model.joblib (git-ignored)
├── reports/                ← metrics.json, model_comparison.csv
└── tests/test_clean.py
```

## 6. Commands

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/make_fake_data.py                    # synthetic data → data/raw/listings_raw.csv
python scraper/robots_check.py https://example.dz/annonces/voitures   # legal check first
python -m src.clean                                 # data/raw/listings_raw.csv → data/processed/listings_clean.csv
python -m src.train                                 # trains, compares, writes models/ + reports/
uvicorn api.main:app --reload                       # API on http://127.0.0.1:8000 (docs at /docs)
python -m http.server 5500 -d frontend              # frontend on http://127.0.0.1:5500
pytest -q                                           # tests
```

## 7. Data rules (legal and ethical — non-negotiable)

- Before scraping any site: read its **Terms of Service** and run `scraper/robots_check.py`.
  If the ToS forbids automated collection or robots.txt disallows the path → **do not scrape it**.
  Use the Kaggle fallback or manual sampling instead, and write the decision in `docs/DATA_CARD.md`.
- Rate limit: at least 3 seconds between requests, identify with an honest User-Agent, cache pages
  so nothing is downloaded twice, scrape only listing pages (no logins, no CAPTCHAs bypassing).
- **Never store personal data**: no seller names, phone numbers, emails, photos, or free-text
  descriptions that could contain them. Keep only car attributes, price, wilaya, listing date.
- Never commit `data/raw/`, `.env`, or API keys. Publish the cleaned dataset only if the source's
  terms allow redistribution; otherwise publish the code + aggregate statistics only.

## 8. Data conventions (Algeria-specific)

- Final price unit is **DZD (dinars)**, column `price_dzd`.
  Listings often say "250 millions" = 250 million **centimes** = **2,500,000 DZD**.
  "1 milliard" (centimes) = 10,000,000 DZD. Parsing lives in `src/clean.py::parse_price`. Test it.
- Mileage in km (`mileage_km`); handle "120 000 km", "120k", "120.000".
- Text can be French, Arabic, or Darija: normalize fuel (`essence`, `diesel`, `gpl`, `hybride`,
  `electrique`) and gearbox (`manuelle`, `automatique`) via mapping dicts in `clean.py`.
- Keep `listing_date`: prices in Algeria move with import policy and inflation, so age is computed
  as `listing_year - year`, not `current_year - year`.

## 9. ML rules

- Target: `log1p(price_dzd)`; report metrics back in DZD (MAE, MAPE, R²).
- Split **once** at the start (80/20, `random_state=42`). The test set is used only for the
  final comparison. Use 5-fold CV on the training set for model choice.
- No leakage: every encoder/scaler lives inside a scikit-learn `Pipeline` fitted on train only.
- Always compare against a **baseline** (median price per brand+model, fallback to brand, then global).
- Prediction interval: two extra `HistGradientBoostingRegressor(loss="quantile")` models at
  alpha 0.10 and 0.90 → an 80% interval. Report its **coverage** on the test set.
- `src/features.py::build_features` is the single source of feature logic. The API must import
  it — never duplicate feature code in `api/`.
- Save one artifact: `models/model.joblib` = dict with `point`, `low`, `high`, `features`,
  `options`, `version`, `trained_at`.

## 10. API contract (do not change without asking)

`POST /predict`
```json
{ "brand": "renault", "model": "symbol", "year": 2016, "mileage_km": 120000,
  "fuel": "essence", "gearbox": "manuelle", "wilaya": "alger", "engine_cc": 1200 }
```
Response:
```json
{ "price_dzd": 1850000, "low_dzd": 1600000, "high_dzd": 2100000,
  "price_millions": 185.0, "model_version": "2026-12-xx", "logged": true }
```
`GET /options` → brands, models per brand, fuels, gearboxes, wilayas seen in training.
`GET /health` → `{"status": "ok"}`.

## 11. Code style

- Small functions with docstrings and type hints; `snake_case`; no notebook code in `src/`.
- Paths via `pathlib.Path`, relative to the repo root.
- Secrets only from environment variables (`os.getenv`), loaded from `.env` in development.
- The Supabase **service role key** stays in the API server only — never in `frontend/`.

## 12. Definition of done (whole project)

- [ ] ≥ 1,000 clean listings (real, or Kaggle fallback clearly labelled)
- [ ] `docs/DATA_CARD.md` filled in, including legal decision per source
- [ ] Model comparison table (baseline + 3 models) generated by code
- [ ] 80% interval with measured coverage
- [ ] API + frontend deployed with public URLs, predictions logged in Supabase
- [ ] README in English with screenshot/GIF, results, limitations, and how to run
- [ ] I can explain every step in 5 minutes without notes
