"""Train, compare and save models.

Run:  python -m src.train
Outputs: models/model.joblib, reports/metrics.json, reports/model_comparison.csv
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, r2_score
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.features import CATEGORICAL, NUMERIC, build_features

ROOT = Path(__file__).resolve().parents[1]
CLEAN_PATH = ROOT / "data" / "processed" / "listings_clean.csv"
MODEL_PATH = ROOT / "models" / "model.joblib"
REPORTS = ROOT / "reports"
SEED = 42
INTERVAL = (0.10, 0.90)  # → 80% prediction interval


def make_preprocessor(scale: bool) -> ColumnTransformer:
    """One-hot for categories (rare ones grouped), median-impute numbers."""
    num_steps = [("impute", SimpleImputer(strategy="median"))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    return ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=5,
                              sparse_output=False), CATEGORICAL),
        ("num", Pipeline(num_steps), NUMERIC),
    ])


def candidate_models() -> dict[str, Pipeline]:
    return {
        "ridge": Pipeline([("prep", make_preprocessor(scale=True)), ("model", Ridge(alpha=1.0))]),
        "random_forest": Pipeline([("prep", make_preprocessor(scale=False)),
                                   ("model", RandomForestRegressor(n_estimators=200, min_samples_leaf=3,
                                                                   n_jobs=-1, random_state=SEED))]),
        "hist_gradient_boosting": Pipeline([("prep", make_preprocessor(scale=False)),
                                            ("model", HistGradientBoostingRegressor(
                                                learning_rate=0.06, max_iter=500, random_state=SEED))]),
    }


def quantile_model(alpha: float) -> Pipeline:
    return Pipeline([("prep", make_preprocessor(scale=False)),
                     ("model", HistGradientBoostingRegressor(loss="quantile", quantile=alpha,
                                                             learning_rate=0.06, max_iter=400,
                                                             random_state=SEED))])


class MedianBaseline:
    """Median price of the same brand+model, falling back to brand, then global median."""

    def fit(self, X: pd.DataFrame, y_log: pd.Series) -> "MedianBaseline":
        d = X.assign(y=y_log.values)
        self.by_model = d.groupby("brand_model")["y"].median()
        self.by_brand = d.groupby("brand")["y"].median()
        self.global_ = float(np.median(y_log))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        pred = X["brand_model"].map(self.by_model)
        pred = pred.fillna(X["brand"].map(self.by_brand)).fillna(self.global_)
        return pred.to_numpy()


def scores(y_true_dzd: np.ndarray, y_pred_dzd: np.ndarray) -> dict[str, float]:
    return {
        "mae_dzd": round(float(mean_absolute_error(y_true_dzd, y_pred_dzd))),
        "mape_pct": round(float(mean_absolute_percentage_error(y_true_dzd, y_pred_dzd)) * 100, 2),
        "r2": round(float(r2_score(y_true_dzd, y_pred_dzd)), 4),
    }


def main() -> None:
    df = pd.read_csv(CLEAN_PATH)
    X = build_features(df)
    y = np.log1p(df["price_dzd"])
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=SEED)
    y_te_dzd = np.expm1(y_te.to_numpy())
    print(f"Train {len(X_tr):,} rows | Test {len(X_te):,} rows")

    rows = []
    base = MedianBaseline().fit(X_tr, y_tr)
    rows.append({"model": "baseline_median", "cv_mae_log": None,
                 **scores(y_te_dzd, np.expm1(base.predict(X_te)))})

    cv = KFold(n_splits=5, shuffle=True, random_state=SEED)
    fitted = {}
    for name, pipe in candidate_models().items():
        cv_mae = -cross_val_score(pipe, X_tr, y_tr, cv=cv, scoring="neg_mean_absolute_error").mean()
        pipe.fit(X_tr, y_tr)
        fitted[name] = pipe
        rows.append({"model": name, "cv_mae_log": round(float(cv_mae), 4),
                     **scores(y_te_dzd, np.expm1(pipe.predict(X_te)))})
        print(f"  {name:<24} CV MAE(log)={cv_mae:.4f}")

    table = pd.DataFrame(rows).sort_values("mae_dzd")
    # Choose the final model by CV on the training set (not by test score) to stay honest.
    best_name = min(fitted, key=lambda n: table.set_index("model").loc[n, "cv_mae_log"])
    print("\nTest-set comparison (DZD):\n" + table.to_string(index=False))

    # Prediction interval (refit quantile models on train, measure coverage on test)
    low, high = quantile_model(INTERVAL[0]).fit(X_tr, y_tr), quantile_model(INTERVAL[1]).fit(X_tr, y_tr)
    lo_te, hi_te = np.expm1(low.predict(X_te)), np.expm1(high.predict(X_te))
    coverage = float(np.mean((y_te_dzd >= lo_te) & (y_te_dzd <= hi_te)))
    width = float(np.median((hi_te - lo_te) / y_te_dzd))
    print(f"\nBest model: {best_name} | 80% interval coverage on test: {coverage:.1%} "
          f"| median relative width: {width:.1%}")

    # Refit everything on all data for deployment (standard practice once evaluation is done).
    final = candidate_models()[best_name].fit(X, y)
    low_f, high_f = quantile_model(INTERVAL[0]).fit(X, y), quantile_model(INTERVAL[1]).fit(X, y)

    options = {
        "brands": sorted(df["brand"].dropna().unique().tolist()),
        "models_by_brand": {b: sorted(g["model"].dropna().unique().tolist()) for b, g in df.groupby("brand")},
        "fuels": sorted(df["fuel"].dropna().unique().tolist()),
        "gearboxes": sorted(df["gearbox"].dropna().unique().tolist()),
        "wilayas": sorted(df["wilaya"].dropna().unique().tolist()),
        "year_range": [int(df["year"].min()), int(df["year"].max())],
    }
    version = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"point": final, "low": low_f, "high": high_f, "features": list(X.columns),
                 "options": options, "version": version, "best_model": best_name,
                 "trained_at": datetime.now(timezone.utc).isoformat()}, MODEL_PATH, compress=3)

    REPORTS.mkdir(exist_ok=True)
    table.to_csv(REPORTS / "model_comparison.csv", index=False)
    metrics = {"version": version, "n_rows": len(df), "n_train": len(X_tr), "n_test": len(X_te),
               "best_model": best_name, "interval": "80%", "interval_coverage_test": round(coverage, 4),
               "interval_median_relative_width": round(width, 4),
               "comparison": table.to_dict(orient="records")}
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(f"Saved {MODEL_PATH.relative_to(ROOT)} and reports/")


if __name__ == "__main__":
    main()
