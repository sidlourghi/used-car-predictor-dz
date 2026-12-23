# PLAN.md — 4-Week Build Plan

**Rhythm:** ~12 h/week. Each week ends with something that runs and a commit.
**Rule of thumb:** if a task takes more than 2× its estimate, use the "If stuck" fallback and move on.
A finished simple project beats an unfinished ambitious one.

---

## Week 0 — Setup (1–2 evenings, ~3 h)

- [ ] Create a GitHub repo `used-car-predictor-dz`, push this skeleton (local git repo + first commit done — you still need to create the remote on github.com and push, since that needs your account)
- [x] Create venv, `pip install -r requirements.txt`
- [x] `python scripts/make_fake_data.py` → `python -m src.clean` → `python -m src.train`
      (the whole pipeline runs on **synthetic** data before you have real data — this de-risks everything)
- [x] `uvicorn api.main:app --reload`, open http://127.0.0.1:8000/docs, try `/predict`
- [ ] Create a free Supabase project, run `supabase/schema.sql` in the SQL editor, fill `.env` (needs your Supabase account — schema.sql and .env.example are ready to go)

**Deliverable:** pipeline runs end to end on fake data. ✅

---

## Week 1 — Data collection (~12 h)

**Goal: 1,000–5,000 real listings in `data/raw/listings_raw.csv`.**

1. **Pick sources (2 h)**
   - [x] List 2–3 Algerian car-listing websites you know. (checked 7: Ouedkniss, CarAlgeria, Keurosti, ElMarkez, Mehwari, Tonobiles, Weshcardz, SayaratDZ)
   - [x] For each: read the Terms of Service (look for "scraping", "robots", "automated", "extraction").
   - [x] Run `python scraper/robots_check.py <listing-page-url>` for each. (done via robots.txt checks; see docs/DATA_CARD.md)
   - [x] Write the result per source in `docs/DATA_CARD.md` (allowed / not allowed / unclear → treat as not allowed).
         **Result: every source rejected** — Ouedkniss forbids extraction in its ToS, ElMarkez/Mehwari
         carry an explicit no-AI-training robots signal, CarAlgeria/Keurosti have no real ToS ("unclear"
         → "no"), and three sites are technically unreachable. No Algeria-specific public dataset exists
         either (checked Kaggle, Hugging Face, GitHub). **Paused — waiting on a real dataset from the
         project owner before continuing cleaning/EDA/modeling.**
2. **Inspect pages (2 h)** — **N/A**: every candidate source was rejected on legal/technical
   grounds before reaching this step (see item 1's result). Nothing to inspect without a source.
3. **Write the parser (4 h)** — **N/A**, same reason as above.
4. **Collect (spread over the week, runs in background)** — **N/A**, same reason as above.
5. **Fallback in parallel (1 h)**
   - [x] Download a Kaggle used-car dataset anyway (search "used cars price"). Keep it ready.
         (CarDekho/India, ODbL-licensed, via public GitHub mirror — see `docs/data_sources.md`.
         **Approved by project owner 2026-12-08** as the active reference dataset.)

**If stuck:** site is JavaScript-only, forbidden, or blocks you → use the Kaggle dataset as the main
dataset and add a small hand-collected Algerian sample (100–200 listings typed into a Google Sheet
from public listings) as a "local test set". This is still a strong, honest story.

**Deliverable:** raw CSV + DATA_CARD section "Sources & legal check". Commit (without raw data).

---

## Week 1.5 — CarDekho reference pipeline, dataset/model versioning (done 2026-12-08)

Not in the original plan — added because the Algerian-data blocker above needed a way to prove
the rest of the app without stalling, and because retraining on a *future* real dataset needed to
not mean rebuilding anything.

- [x] `src/data/` — reusable schema (`schema.py`), column auto-mapping (`mapping.py`), generic
      validation + report (`validate.py`), CarDekho-specific adapter (`sources/cardekho.py`).
- [x] Dataset registry (`data/datasets/registry.json`) + CLI: `scripts/add_dataset.py`,
      `scripts/activate_dataset.py` (archive-not-delete, requires `--confirm`).
- [x] `src/train.py --dataset-id <id>` — trains a candidate model + metrics, without touching the
      active `models/model.joblib`. `scripts/activate_model.py` promotes/rolls back a model
      (requires `--confirm`, archives the previous one).
- [x] CarDekho cleaned (3,091 valid rows / 3,401), trained (Random Forest, R²=0.72, MAPE=21.3%,
      80% interval coverage 62%), and activated as the live model.
- [x] API: `/model-info`, `/datasets`, and a startup currency/country guard (`/health` reports
      `"status": "error"` and `/predict` refuses to serve if the model and the registry's active
      dataset ever disagree on country/currency) — tested live by rolling back to a mismatched
      model and confirming it was blocked, then rolling forward again.
- [x] Frontend: `datasets.html` (read-only dataset/model status page), prediction page now shows
      country/currency and a disclaimer banner, hides `wilaya` when the active dataset has none.
- [x] Upload-via-HTTP, auth-protected training endpoints, interactive column-mapping UI — initially
      cut (CLI scripts + a read-only status page instead); **built in Week 1.6 below** after the
      project owner explicitly requested it, with the token guard that made the original cut
      unnecessary.

---

## Week 1.6 — Add Dataset page, English-only pass (done 2026-12-08)

Explicitly requested: a browser-based way to add a dataset from any country (not just CLI), and
an audit to remove any non-English interface text.

- [x] `src/data/ingest.py` (generic mapping + unit conversion + `finalize_dataset`, shared by the
      CLI and the API — one ingestion path, not two), `src/data/staging.py` (upload wizard state),
      `src/model_ops.py` (model activate/rollback, extracted so the CLI and API share it).
      `scripts/add_dataset.py` gained `--source generic` for the same reason.
- [x] `api/datasets.py` — `/datasets/upload` → `/map` → `/validate` → `/register` → `/activate`,
      `/models/train`, `/models/activate`. All gated by `ADMIN_TOKEN` when set (open on localhost
      by default, same convention as the Supabase key). File upload capped at 15 MB / 200k rows,
      CSV-only, uuid-named on disk (never the client's filename), model activation restricted to
      `models/candidates/` or `models/archive/` (blocks path traversal / arbitrary deserialization).
- [x] `frontend/add-dataset.html` + `.js` — the wizard UI, reusing the existing visual style.
      Fixed a real stored-XSS gap found while building it: `datasets.html` was interpolating
      country/currency (now user-supplied) into `innerHTML` unescaped — added an `esc()` helper
      and applied it on both status pages.
- [x] Tested live end-to-end (not just unit tests): uploaded a France and a Germany CSV through
      the actual HTTP endpoints, mapped a deliberately ambiguous combined "car_name" column,
      validated, registered, activated, trained, activated the trained model, confirmed `/predict`
      served correct EUR/Germany numbers, then rolled back to CarDekho and confirmed recovery.
      Found and fixed a real bug this way: 5-fold CV crashed (and was mis-reported as 404) on a
      5-row test upload — added a minimum-rows check and fixed the error-code mapping.
      10 new automated tests added (`tests/test_add_dataset.py`), 41/41 passing.
- [x] English-only audit: grepped the frontend for French/Arabic text, replaced the French
      "Combien ma voiture ?" title throughout (frontend, README) with "Used-Car Price Predictor".
      Technical field names (`wilaya`) kept but labelled in English ("Wilaya (province)").
- [ ] Browser automation (Playwright MCP) was requested for testing this page — confirmed
      unavailable in this environment (checked the tool list, not assumed) both before and after
      building the feature. Tested instead via the live API endpoints the JS calls, static-serving
      + Node syntax checks, and manual trace of the JS against real API responses. This is a real
      gap: nobody has clicked through this page in an actual browser.

---

## Week 1.7 — International markets (done 2026-12-23)

Requested by the project owner: real data and an independent model per country. Details: `docs/international-market-architecture.md`.

- [x] Research: 539 Kaggle results, Hugging Face, Zenodo, GitHub, 17 government portals (`docs/international-data-research.md`).
- [x] 25 datasets downloaded, cleaned, checked and registered with source, licence and checksums.
- [x] One model per country, split once, chosen by CV, range calibrated (conformal), measured on unseen ads. 20 countries open.
      Tunisia and Azerbaijan failed validation; Indonesia, Pakistan and Bangladesh failed the data checks. They stay closed.
- [x] API `/countries` and `/markets/...`; original endpoints unchanged.
- [x] Frontend in six languages, checked in a real browser on desktop and phone size, including Arabic.
- [x] Supabase migration written and tested on a local Postgres.

**What is left, in order:**

- [ ] **Owner, first:** read the terms of the marketplaces behind the datasets, or get advice, before any public deployment. They were not read
      and may forbid reuse (`docs/international-data-research.md`, licences).
- [ ] Owner: send the Ouedkniss request. With permission: `scripts/market.py ingest-algeria`, then `train DZ`.
- [ ] Owner: run `supabase/migrations/20261223_international_markets.sql` on the Supabase project, fill `.env`, check that `logged` is true.
- [ ] Owner: ask native speakers to read the translations, Arabic first.
- [ ] Deployment: country models are git-ignored (licences), so the host needs its own copy. Set `API_URL`, `ALLOWED_ORIGINS`, `ADMIN_TOKEN`.
- [ ] Refresh old data first: Australia, Morocco, India, Serbia. Then look for better data for Tunisia and Azerbaijan.
- [ ] Repeat the portal searches that timed out (US, Italy, Australia, Brazil, Mexico, South Africa, New Zealand).
- [ ] Time-based split: train on older ads, test on newer ones.

---

## Week 2 — Cleaning, EDA, features (~12 h)

1. **Cleaning (5 h)** — `src/clean.py`
   - [ ] Run `python -m src.clean` on real data; read the printed report (rows dropped at each step).
   - [ ] Add every new price/mileage format you see to `parse_price` / `parse_mileage` **and** to `tests/test_clean.py`.
   - [ ] Extend the brand/fuel/gearbox mapping dicts (French + Arabic spellings).
   - [ ] Check duplicates (same car reposted) and outliers (price 1 DZD, 9,999,999 km...).
2. **EDA (4 h)** — `notebooks/01_eda.ipynb`
   - [ ] Price distribution (raw vs log) → justify the log target.
   - [ ] Price vs age, price vs mileage, top 15 models by count, median price by wilaya.
   - [ ] Write 5 bullet-point insights at the top of the notebook (these go into the README).
3. **Features (3 h)** — `src/features.py`
   - [ ] Understand each feature: `age`, `km_per_year`, `log_km`, `brand_model`, rare-category grouping.
   - [ ] Optional: add one feature of your own (e.g. `is_popular_model`) and test if it helps.

**If stuck:** drop the column that causes trouble (e.g. engine size) and note it as a limitation.

**Deliverable:** clean CSV, EDA notebook with insights, tests passing.

---

## Week 3 — Modeling and prediction intervals (~12 h)

1. **Train and compare (4 h)** — `python -m src.train`
   - [ ] Read `reports/model_comparison.csv`: baseline vs Ridge vs RandomForest vs HistGradientBoosting.
   - [ ] Be able to explain why each model beats (or doesn't beat) the baseline.
2. **Light tuning (3 h)**
   - [ ] Try 3–5 values of 2 hyper-parameters for the best model (e.g. `max_depth`, `learning_rate`)
         using CV on the training set only. No giant grid searches.
3. **Prediction intervals (2 h)**
   - [ ] Check the printed **coverage** of the 80% interval (target: 75–85%).
   - [ ] Explain in one sentence: "80% of real prices in the test set fall inside our range."
   - [ ] Raw quantile models often **under-cover** (on the synthetic data you'll see ~67%). If yours does,
         add *conformalized quantile regression*: hold out 20% of the training set, measure how far
         real prices fall outside the interval there, and widen the interval by that amount
         (~20 lines of code; a great interview talking point).
4. **Error analysis (3 h)** — `notebooks/02_errors.ipynb`
   - [ ] Where is the model worst? (rare brands, very old cars, luxury cars, specific wilayas)
   - [ ] Fill `docs/MODEL_REPORT.md` with the table from `reports/` and these findings.

**If stuck:** keep HistGradientBoosting with default parameters. It is a perfectly good final model.

**Deliverable:** `models/model.joblib`, `reports/metrics.json`, MODEL_REPORT.md.

---

## Week 4 — API, frontend, Supabase, deployment, write-up (~14 h)

1. **API (3 h)** — `api/main.py`
   - [ ] Run locally, test `/predict` from `/docs`. Add input validation messages.
   - [ ] Confirm rows appear in the Supabase `predictions` table.
2. **Frontend (4 h)** — `frontend/` (your JS strength — make it look good)
   - [ ] Brand → model dropdown driven by `/options`.
   - [ ] Show result as a range ("between 160 and 210 millions") + point estimate.
   - [ ] Optional: a small "Was this accurate? Real price: ___" feedback field saved to Supabase.
3. **Deploy (3 h)**
   - [ ] API: a free Python host (e.g. Render, Railway, Hugging Face Spaces — check current free tiers).
         Set env vars `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `ALLOWED_ORIGINS` in the host dashboard.
   - [ ] Frontend: GitHub Pages / Netlify / Vercel. Set `API_URL` in `frontend/app.js`.
4. **Write-up (4 h)**
   - [ ] README: problem, data, results table, screenshot/GIF, limitations, how to run.
   - [ ] Publish dataset only if legally allowed (see DATA_CARD), otherwise code + stats only.
   - [ ] Record a 60–90 s demo video/GIF.

**Deliverable:** public app URL + polished README. 🎓

---

## Using this project in your Italian Master's application

- **CV:** one line under "Projects": *Used-car price predictor for the Algerian market — scraped and
  cleaned N listings, gradient boosting with 80% prediction intervals (MAE ≈ X DZD), deployed with
  FastAPI + Supabase.* Use your real numbers.
- **Motivation letter / statement of purpose:** 3–4 sentences on what you learned (messy real data,
  honest evaluation, uncertainty) and how it connects to the Master's courses you want (machine
  learning, statistical learning, data science).
- **Interview prep:** be ready for: Why log price? Why not accuracy? What is data leakage? How did you
  handle outliers? What does the interval mean? What would you do with more time?
- Keep the README in English; make the repo public and pin it on your GitHub profile.
- Check each university's own admission requirements and deadlines on its official site — projects
  support an application but do not replace the required documents.

## Stretch goals (only if everything above is done)

- [ ] SHAP or permutation importance chart in the README
- [ ] Re-scrape monthly and plot how median prices change over time
- [ ] Time-based split (train on older listings, test on newest) to measure drift
- [x] Arabic/French toggle in the frontend (six languages, Week 1.7)
