# Model Report

> For the country models see [model-training-guide.md](model-training-guide.md). This page is the template for the original Algerian model.

All numbers come from `reports/metrics.json` and `reports/model_comparison.csv` (model version: _…_).

## 1. Setup
- Target: `log1p(price_dzd)` — prices are right-skewed; the log makes errors relative (10% off on a
  cheap car and on an expensive car count similarly).
- Split: 80% train / 20% test, `random_state=42`. Model selection by 5-fold CV on train only.
- Metrics (on DZD scale): MAE, MAPE, R².

## 2. Comparison
_paste table_

Why the best model wins: _2–3 sentences (non-linear effects of age × mileage, interactions brand × age…)_

## 3. Prediction interval
- Method: quantile gradient boosting at 0.10 and 0.90 (+ conformal calibration if added)
- Coverage on test: _X%_ (target 80%) · Median relative width: _Y%_

## 4. Error analysis
- Worst segments: _rare brands? old cars? luxury? specific wilayas?_
- 3 example predictions that went very wrong and why: _…_

## 5. What I would do with more time
- _e.g. more data, time-based validation, text features from titles, monthly retraining_
