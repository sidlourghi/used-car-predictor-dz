# Used-Car Price Predictor

> Estimates the asking price of a used car, as a **price range**, in the country where it is for sale. Every country has its own real data,
> its own model and its own currency. A country without good data stays closed and the app says what is missing.

Started as a predictor for the Algerian market; Algeria itself is still waiting for data that may legally be used (see below).

<!-- begin summary -->
**20 of 249 countries have estimates.** Their models were trained and tested on 1,226,817 cleaned ads, taken from 3,325,800 downloaded rows. 25 datasets are registered; 41 more were examined and not used.
<!-- end summary -->

- Choose any of the 249 ISO countries. The form shows only the fields that country's data has, in km or miles, with local regions.
- English, Arabic (right to left), French, Spanish, Italian and German, chosen separately from the country.
- Every estimate names its dataset, date, model version and typical error.

## Results by country

Measured on ads the models never saw. Generated from `data/markets/registry.json` by `scripts/build_market_docs.py`, never typed by hand.

<!-- begin results -->
| Country | Currency | Prices as of | Ads used | Model | Test ads | Median error | Median error, required fields only | MAPE | MAE | RMSE | R² | 80% range coverage | Coverage, required fields only |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Australia | AUD | 2025-03 | 13,135 | Gradient boosting | 2,627 | 8.1% | 9.3% | 10.6% | 4,343 | 6,694 | 0.912 | 80.4% | 79.5% |
| Austria | EUR | 2026-10 | 61,404 | Gradient boosting, larger | 12,281 | 8.1% | 9.7% | 10.8% | 3,412 | 6,596 | 0.923 | 79.6% | 80.1% |
| Belgium | EUR | 2026-10 | 73,956 | Gradient boosting, larger | 14,792 | 8.0% | 9.6% | 10.8% | 2,757 | 6,415 | 0.938 | 80.9% | 81.1% |
| Egypt | EGP | 2026-08 | 19,399 | Random forest | 3,880 | 8.4% | 8.4% | 12.2% | 126,404 | 372,809 | 0.923 | 80.5% | 80.0% |
| Finland | EUR | 2026-12 | 47,193 | Gradient boosting, larger | 9,439 | 6.3% | 7.5% | 8.9% | 2,636 | 4,957 | 0.926 | 80.0% | 80.4% |
| France | EUR | 2026-10 | 54,200 | Gradient boosting, larger | 10,840 | 7.4% | 9.4% | 10.5% | 3,664 | 9,252 | 0.944 | 79.3% | 79.3% |
| Germany | EUR | 2026-10 | 98,867 | Gradient boosting, larger | 19,774 | 7.6% | 9.9% | 10.1% | 3,262 | 7,580 | 0.932 | 79.6% | 79.8% |
| India | INR | 2024-12 | 12,954 | Gradient boosting | 2,591 | 13.5% | – | 28.3% | 159,642 | 403,684 | 0.870 | 79.8% | – |
| Italy | EUR | 2026-10 | 98,861 | Gradient boosting, larger | 19,773 | 8.2% | 9.3% | 10.9% | 2,632 | 6,019 | 0.946 | 80.4% | 80.2% |
| Morocco | MAD | 2025-04 | 55,793 | Gradient boosting | 11,159 | 9.4% | – | 17.3% | 24,819 | 110,986 | 0.486 | 79.5% | – |
| Netherlands | EUR | 2026-10 | 99,000 | Gradient boosting, larger | 19,800 | 6.9% | 8.2% | 9.7% | 2,616 | 5,521 | 0.947 | 80.1% | 80.2% |
| Poland | PLN | 2026-10 | 97,943 | Gradient boosting | 19,589 | 12.6% | 14.4% | 23.6% | 11,725 | 25,703 | 0.898 | 80.5% | 79.8% |
| Saudi Arabia | SAR | 2026-11 | 2,224 | Random forest | 445 | 8.1% | 8.3% | 10.0% | 8,462 | 17,452 | 0.917 | 78.6% | 80.2% |
| Serbia | EUR | 2024-10 | 6,478 | Random forest | 1,296 | 16.1% | 17.3% | 29.4% | 855 | 1,474 | 0.885 | 81.0% | 80.6% |
| South Korea | KRW | 2026-12 | 99,516 | Gradient boosting, larger | 19,904 | 9.5% | 10.1% | 12.9% | 3,628,041 | 11,022,970 | 0.846 | 79.8% | 80.0% |
| Spain | EUR | 2026-10 | 59,461 | Gradient boosting | 11,893 | 7.3% | 8.4% | 9.7% | 2,741 | 7,220 | 0.926 | 80.5% | 79.5% |
| Switzerland | CHF | 2026-11 | 77,168 | Gradient boosting, larger | 15,434 | 9.3% | 11.9% | 16.5% | 4,573 | 9,351 | 0.916 | 79.7% | 79.4% |
| Türkiye | TRY | 2026-04 | 52,656 | Gradient boosting | 10,532 | 7.8% | 9.4% | 10.6% | 71,589 | 108,955 | 0.947 | 79.1% | 79.6% |
| United Kingdom | GBP | 2026-10 | 98,310 | Gradient boosting, larger | 19,662 | 7.8% | 9.1% | 11.8% | 1,863 | 5,786 | 0.912 | 80.0% | 80.1% |
| United States | USD | 2026-10 | 98,299 | Gradient boosting, larger | 19,660 | 7.2% | 9.7% | 11.2% | 3,607 | 9,317 | 0.904 | 80.8% | 80.2% |
<!-- end results -->

"Median error": half of the estimates are closer than this. "80% range coverage": how many real prices fell inside the shown range.
"Required fields only": the same test when a visitor leaves every optional field, such as power, empty.
How the models are trained and why: [model-training-guide.md](docs/model-training-guide.md).

## Start the app

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/market.py ingest SA              # Saudi Arabia, the smallest; "all" downloads several GB
python scripts/market.py train SA --activate
uvicorn api.main:app --port 8000                # http://127.0.0.1:8000/docs
python -m http.server 5500 -d frontend          # second terminal: http://127.0.0.1:5500
```

Tests: `pytest -q`. Tests that measure the real models again are skipped for countries you have not trained.

## Documentation

| Guide | Answers |
|---|---|
| [international-data-research.md](docs/international-data-research.md) | which datasets exist, their licences, and why some are not used |
| [market-availability-rules.md](docs/market-availability-rules.md) | when a country opens or closes, and which ones are closed |
| [dataset-acquisition-guide.md](docs/dataset-acquisition-guide.md) | how to add a country, and how to load Algerian data |
| [model-training-guide.md](docs/model-training-guide.md) | method, results, activation and rollback |
| [international-market-architecture.md](docs/international-market-architecture.md) | how the parts fit and why |
| [api-internationalization.md](docs/api-internationalization.md) | endpoints, errors, languages, currencies |

## Limits

- These are **asking** prices, mostly from dealers. Sale prices are often lower.
- Prices belong to the month in the table. Where inflation is high they age quickly, and the country closes by itself.
- Most datasets were collected from marketplaces by third parties. Their declared licence is recorded, but **the marketplaces' own
  terms were not read and may forbid reuse**, as Ouedkniss's do. Settle this before any public deployment.
- Rare cars have wider, less reliable ranges. Each country's page shows where its model is weak.

## Algeria

**No real Algerian car-listing data can be used yet.** Every candidate source (Ouedkniss, CarAlgeria, Keurosti, ElMarkez, Mehwari, Tonobiles,
Weshcardz, SayaratDZ) was checked and rejected for a documented legal or technical reason: see [`docs/data_sources.md`](docs/data_sources.md).
A written authorization request for Ouedkniss is drafted and unsent
([`docs/ouedkniss_authorization_request.md`](docs/ouedkniss_authorization_request.md)). Everything else is ready: dinars, "millions de centimes",
wilayas, French and Arabic words. One command loads a permitted file.

---

# The original single-model tools

The first version of this project served one model at a time. It still works, at `frontend/original.html`, `datasets.html` and
`add-dataset.html`, with the endpoints below. **Its active model is trained on CarDekho (India) listings, in INR**: a reference dataset
(ODbL v1.0) used to prove the pipeline. See [`data/README.md`](data/README.md) and [`data/DATA_CARD.md`](data/DATA_CARD.md).

## Why this project
Used-car prices in Algeria are hard to judge: listings are quoted in "millions de centimes", data is
scattered across classifieds, and the market reacts strongly to import policy. This app gives a
**price range**, not just a number, so users see how uncertain the estimate is.

## Method
1. **Data loading & validation** (`src/data/`) — a reusable schema/mapping/validation layer, plus
   per-source adapters (e.g. `src/data/sources/cardekho.py`) for dataset-specific parsing (unit
   conversion, combined fields). A JSON registry (`data/datasets/registry.json`) tracks every
   dataset version added, which one is active, and which are archived.
2. **Cleaning** — Algeria-specific: parse price formats ("250 millions", "1 milliard 200",
   "2 500 000 DA"), mileage, French/Arabic categories; remove reposts and per-model outliers
   (`src/clean.py`, reused as-is by `scripts/add_dataset.py --source algeria`).
3. **Features** — age at listing time, log mileage, km/year, brand+model, fuel, gearbox, wilaya
   (optional), engine size (`src/features.py::build_features`, the single source of feature logic
   shared by training and the API).
4. **Models** — median baseline vs Ridge vs Random Forest vs Histogram Gradient Boosting, on log
   price, 5-fold CV on the training set, final comparison on a held-out 20% test set.
5. **Uncertainty** — quantile gradient boosting (10th / 90th percentile) → 80% prediction interval,
   coverage measured on the test set.

## Results — CarDekho (India) reference dataset, in INR

_From `reports/candidates/cardekho_v1_*_metrics.json`, produced by `python -m src.train
--dataset-id cardekho_v1` — not typed by hand. 3,091 valid rows after validation (2,472 train /
619 test)._

| Model | MAE (INR) | MAPE | R² |
|-------|-----------|------|----|
| Baseline (median by model) | 162,987 | 37.76% | 0.536 |
| Ridge | 120,166 | 22.90% | 0.660 |
| Hist. Gradient Boosting | 106,460 | 20.28% | 0.737 |
| **Random Forest (selected by CV)** | 113,093 | 21.32% | 0.720 |

80% interval coverage on test: **62.0%** (target 75–85% — under-covers, a known limitation of raw
quantile regression. The country models above fix this with conformal calibration).

The equivalent Week-0 synthetic-data run (Algeria/DZD, for pipeline smoke-testing only, not a real
result) is archived at `models/archive/model_legacy_*.joblib` — see `reports/metrics.json` for its
numbers if you regenerate it with `python -m src.train` (no `--dataset-id`).

## Limitations
- **Wrong market for the stated goal**: this model is India/INR, not Algeria/DZD.
- Asking prices, not final sale prices.
- Rare brands/models have few examples → wider, less reliable ranges.
- The 80% interval under-covers (62% measured, not 75–85%) — see Results.
- `wilaya` is unused for this dataset (CarDekho has no equivalent field); the API and frontend
  handle a dataset without it, but no location signal is used in predictions.

## Dataset & model workflow

Datasets and models are versioned, never overwritten in place:

```text
Dataset → Validation → Training → Evaluation → Candidate Model → Activation → Rollback if needed
```

**From the browser:** open `frontend/add-dataset.html` — a wizard that walks through upload,
column mapping, validation, registration, dataset activation, training, and model activation for
any country/currency, using the exact same backend functions as the CLI below (one implementation,
two front ends). Uploads are capped at 15 MB / 200,000 rows, CSV only, and never execute file
content — only `pandas.read_csv`. See "Security" below before exposing this beyond localhost.

**From the terminal — add a new dataset** (validates, cleans, registers as a candidate — never
auto-activated):
```bash
python scripts/add_dataset.py --source cardekho --id cardekho_v1 \
  --raw data/raw/reference_foreign/car_details_v3.csv --out data/processed/reference_foreign/cardekho_clean.csv
python scripts/add_dataset.py --source algeria --id algeria_v1 \
  --raw data/raw/listings_raw.csv --out data/processed/listings_clean.csv
```
Each run writes a validation report (`<out>_validation_report.json`): total/valid/invalid rows,
duplicates, missing values, detected columns, country and currency.

**Train a candidate model** on a registered dataset (never overwrites the active model):
```bash
python -m src.train --dataset-id cardekho_v1   # -> models/candidates/, reports/candidates/
```

**Activate a dataset or a model** (prints a before/after comparison, archives the previous one,
requires `--confirm`):
```bash
python scripts/activate_dataset.py --id cardekho_v1 --confirm
python scripts/activate_model.py --model models/candidates/cardekho_v1_<timestamp>.joblib --confirm
```

**Roll back** — the exact same command, pointed at an archived file instead of a new candidate:
```bash
python scripts/activate_model.py --model models/archive/model_<old-version>.joblib --confirm
```

The API refuses to serve predictions if the active model's country/currency ever disagrees with
the registry's active dataset (`GET /health` reports `"status": "error"` with the reason) — this
is what stops an INR model from ever being served as if it predicted DZD prices.

View the current state (read-only) at `frontend/datasets.html`, or `GET /model-info` and
`GET /datasets`.

### Security

The upload/mapping/validation/training/activation endpoints (`/datasets/upload`, `/datasets/*/map`,
`/datasets/*/validate`, `/datasets/*/register`, `/datasets/*/activate`, `/models/train`,
`/models/activate`) are open on localhost by default — the same convention as the Supabase key.
**Before exposing the API beyond localhost, set the `ADMIN_TOKEN` environment variable**; every
request to those endpoints then needs an `X-Admin-Token` header matching it, or it gets a 401.
`/health`, `/options`, `/predict`, `/model-info`, and `/datasets` (read-only) stay open either way.
Model activation only ever loads a file already inside `models/candidates/` or `models/archive/`
(path-traversal and arbitrary-file-deserialization are rejected with a 400), and uploads are
written under a random id, never the client's filename.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | `{"status", "country", "currency", "detail"}` — `status` is `"error"` if the model/dataset mismatch |
| `GET /options` | brands, models, fuels, gearboxes, wilayas (may be empty), year range — from the active model |
| `POST /predict` | `{price, low, high, currency, country, price_millions, model_version, logged}` — `price_millions` is Algeria-only (null otherwise) |
| `GET /model-info` | active model's version, dataset id, country/currency, metrics |
| `GET /datasets` | the dataset registry (read-only) |
| `POST /datasets/upload` | multipart: CSV file + name/country/currency/price_column/mileage_unit/source/license/description → preview + suggested column mapping |
| `POST /datasets/{upload_id}/map` | confirm/override the column mapping (admin-gated) |
| `POST /datasets/{upload_id}/validate` | run validation, return the report (admin-gated) |
| `POST /datasets/{upload_id}/register` | write the dataset permanently as a new candidate (admin-gated) |
| `POST /datasets/{id}/activate` | `{"confirm": bool}` — dry-run unless confirmed (admin-gated) |
| `POST /models/train` | `{"dataset_id"}` → trains a candidate model, doesn't touch the active one (admin-gated) |
| `POST /models/activate` | `{"model_path", "confirm"}` → promote/roll back the active model (admin-gated) |

### Train the original model
```bash
python -m src.train --dataset-id cardekho_v1    # candidate for the original tools
python -m src.train                             # Algerian pipeline on data/raw/listings_raw.csv (smoke test)
```

## Stack
Python · pandas · scikit-learn · FastAPI · vanilla JavaScript · Supabase (Postgres, prediction logging)

## Author
Sid Ahmed Lourghi — CS student
