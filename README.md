# Used-Car Price Predictor — Algeria

> End-to-end ML project: data acquisition → cleaning/validation → feature engineering →
> model comparison → prediction intervals → FastAPI + vanilla-JS web app, with a dataset/model
> versioning system so a new dataset can be added and a model retrained without rebuilding the app.

**API docs:** `http://127.0.0.1:8000/docs` once running locally · **Model report:** [docs/MODEL_REPORT.md](docs/MODEL_REPORT.md)

## Current data status — read this first

**No real Algerian car-listing data exists yet.** Every candidate Algerian source (Ouedkniss,
CarAlgeria, Keurosti, ElMarkez, Mehwari, Tonobiles, Weshcardz, SayaratDZ) was checked and rejected
for a documented legal or technical reason — see [`docs/data_sources.md`](docs/data_sources.md).
A written authorization request for Ouedkniss is drafted and unsent
([`docs/ouedkniss_authorization_request.md`](docs/ouedkniss_authorization_request.md)).

With the project owner's approval, **the deployed model right now is trained on CarDekho (India)
used-car listings** — real data, properly licensed (ODbL v1.0), used to prove the full pipeline
end to end while the Algerian data situation is unresolved. **Every number this app currently
shows is in INR, for the Indian market — not a DZD estimate, not Algerian.** The API, frontend,
and `/model-info` all label this explicitly; see [`data/README.md`](data/README.md) and
[`data/DATA_CARD.md`](data/DATA_CARD.md) for the full story. Swapping in real Algerian data when
it arrives does not require rebuilding the app — see "Dataset & model workflow" below.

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
quantile regression; `PLAN.md` Week 3 flags conformal calibration as the fix, not yet implemented).

The equivalent Week-0 synthetic-data run (Algeria/DZD, for pipeline smoke-testing only, not a real
result) is archived at `models/archive/model_legacy_*.joblib` — see `reports/metrics.json` for its
numbers if you regenerate it with `python -m src.train` (no `--dataset-id`).

## Limitations
- **Wrong market for the stated goal**: all current results are India/INR, not Algeria/DZD —
  see "Current data status" above. This is the single most important limitation of the project
  right now.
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

## Run it locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m src.train                       # legacy Algeria smoke-test path, or use --dataset-id (see above)
uvicorn api.main:app --reload              # http://127.0.0.1:8000/docs
python -m http.server 5500 -d frontend    # http://127.0.0.1:5500 (predictor, dataset status, add-dataset.html)
pytest -q                                  # 41 tests: parsing, data validation, API contract, Add Dataset workflow
```

## Stack
Python · pandas · scikit-learn · FastAPI · vanilla JavaScript · Supabase (Postgres, prediction logging)

## Author
Sid Ahmed Lourghi — CS student
