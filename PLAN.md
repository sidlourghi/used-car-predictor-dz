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
2. **Inspect pages (2 h)**
   - [ ] Open a listing page, right-click → Inspect. Is the data in the HTML (BeautifulSoup works)
         or loaded by JavaScript (HTML is almost empty)?
   - [ ] Identify fields: brand, model, year, mileage, fuel, gearbox, engine, price, wilaya, date.
3. **Write the parser (4 h)**
   - [ ] Fill the CSS selectors in `scraper/parse.py`; test on 3 saved pages first.
   - [ ] Run `scraper/scrape.py` on a small batch (20 pages), check the CSV by eye.
4. **Collect (spread over the week, runs in background)**
   - [ ] Scrape politely (≥ 3 s delay). Stop at ~5,000 listings — more is not needed.
5. **Fallback in parallel (1 h)**
   - [ ] Download a Kaggle used-car dataset anyway (search "used cars price"). Keep it ready.

**If stuck:** site is JavaScript-only, forbidden, or blocks you → use the Kaggle dataset as the main
dataset and add a small hand-collected Algerian sample (100–200 listings typed into a Google Sheet
from public listings) as a "local test set". This is still a strong, honest story.

**Deliverable:** raw CSV + DATA_CARD section "Sources & legal check". Commit (without raw data).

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
         (~20 lines of code; a great interview talking point). Ask Claude in "teach mode".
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
- [ ] Arabic/French toggle in the frontend
