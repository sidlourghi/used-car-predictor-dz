"""Train, compare and save models.

Run:  python -m src.train
  Legacy default: trains on the Algeria synthetic smoke-test data, writes
  straight to models/model.joblib (unchanged behaviour, for Week 0/tests).

Run:  python -m src.train --dataset-id cardekho_v1
  Trains on a registered dataset (see src/data/registry.py) and writes a
  timestamped *candidate* model under models/candidates/ instead of
  overwriting the active model.joblib. Use scripts/activate_model.py to
  promote a candidate after reviewing its metrics.

Outputs: a model file + matching reports/*_metrics.json + model_comparison.csv
"""
from __future__ import annotations

import argparse
import json
import sys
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


def scores(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred))),
        "mape_pct": round(float(mean_absolute_percentage_error(y_true, y_pred)) * 100, 2),
        "r2": round(float(r2_score(y_true, y_pred)), 4),
    }


def train_and_save(df: pd.DataFrame, price_col: str, country: str, currency: str,
                    model_path: Path, metrics_path: Path, comparison_path: Path,
                    dataset_id: str | None = None) -> dict:
    """Compare models, fit the best one, save it with metadata, and write reports.

    Shared by the legacy Algeria path and the generic --dataset-id path so
    both go through identical model-selection logic.
    """
    if len(df) < 20:
        raise ValueError(f"Dataset too small to train a model (need at least 20 rows, got {len(df)}). "
                          f"Add more rows, or treat this as a template/smoke-test only.")

    X = build_features(df)
    y = np.log1p(df[price_col])
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=SEED)
    y_te_native = np.expm1(y_te.to_numpy())
    print(f"Train {len(X_tr):,} rows | Test {len(X_te):,} rows")

    rows = []
    base = MedianBaseline().fit(X_tr, y_tr)
    rows.append({"model": "baseline_median", "cv_mae_log": None,
                 **scores(y_te_native, np.expm1(base.predict(X_te)))})

    n_splits = min(5, len(X_tr))
    cv = KFold(n_splits=n_splits, shuffle=True, random_state=SEED)
    fitted = {}
    for name, pipe in candidate_models().items():
        cv_mae = -cross_val_score(pipe, X_tr, y_tr, cv=cv, scoring="neg_mean_absolute_error").mean()
        pipe.fit(X_tr, y_tr)
        fitted[name] = pipe
        rows.append({"model": name, "cv_mae_log": round(float(cv_mae), 4),
                     **scores(y_te_native, np.expm1(pipe.predict(X_te)))})
        print(f"  {name:<24} CV MAE(log)={cv_mae:.4f}")

    table = pd.DataFrame(rows).sort_values("mae")
    # Choose the final model by CV on the training set (not by test score) to stay honest.
    best_name = min(fitted, key=lambda n: table.set_index("model").loc[n, "cv_mae_log"])
    print(f"\nTest-set comparison ({currency}):\n" + table.to_string(index=False))

    # Prediction interval (refit quantile models on train, measure coverage on test)
    low, high = quantile_model(INTERVAL[0]).fit(X_tr, y_tr), quantile_model(INTERVAL[1]).fit(X_tr, y_tr)
    lo_te, hi_te = np.expm1(low.predict(X_te)), np.expm1(high.predict(X_te))
    coverage = float(np.mean((y_te_native >= lo_te) & (y_te_native <= hi_te)))
    width = float(np.median((hi_te - lo_te) / y_te_native))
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
        "wilayas": sorted(df["wilaya"].dropna().unique().tolist()) if "wilaya" in df else [],
        "year_range": [int(df["year"].min()), int(df["year"].max())],
    }
    version = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    model_path.parent.mkdir(parents=True, exist_ok=True)
    best_row = table.set_index("model").loc[best_name].to_dict()
    joblib.dump({"point": final, "low": low_f, "high": high_f, "features": list(X.columns),
                 "options": options, "version": version, "best_model": best_name,
                 "country": country, "currency": currency, "dataset_id": dataset_id,
                 "metrics": {"mae": best_row["mae"], "mape_pct": best_row["mape_pct"], "r2": best_row["r2"],
                             "interval_coverage_test": round(coverage, 4),
                             "interval_median_relative_width": round(width, 4), "n_rows": len(df)},
                 "trained_at": datetime.now(timezone.utc).isoformat()}, model_path, compress=3)

    comparison_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(comparison_path, index=False)
    metrics = {"version": version, "country": country, "currency": currency, "dataset_id": dataset_id,
               "n_rows": len(df), "n_train": len(X_tr), "n_test": len(X_te),
               "best_model": best_name, "interval": "80%", "interval_coverage_test": round(coverage, 4),
               "interval_median_relative_width": round(width, 4),
               "comparison": table.to_dict(orient="records")}
    metrics_path.write_text(json.dumps(metrics, indent=2))
    print(f"Saved {model_path.relative_to(ROOT)} and {metrics_path.relative_to(ROOT)}")
    return metrics


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset-id", default=None,
                    help="a dataset id from src/data/registry.py; omit for the legacy Algeria smoke-test path")
    args = p.parse_args()

    if args.dataset_id is None:
        df = pd.read_csv(CLEAN_PATH)
        train_and_save(df, price_col="price_dzd", country="Algeria", currency="DZD",
                       model_path=MODEL_PATH, metrics_path=REPORTS / "metrics.json",
                       comparison_path=REPORTS / "model_comparison.csv")
        return

    try:
        metrics, model_path = train_candidate(args.dataset_id)
    except (LookupError, ValueError) as exc:
        sys.exit(str(exc))
    print(f"Candidate model saved. Review it, then: python scripts/activate_model.py "
          f"--model {model_path.relative_to(ROOT)} --confirm")


def train_candidate(dataset_id: str) -> tuple[dict, Path]:
    """Train a candidate model for a registered dataset. Shared by the CLI
    (`python -m src.train --dataset-id ...`) and the "Add Dataset" API's
    /models/train endpoint — one training path, two callers."""
    sys.path.append(str(ROOT))
    from src.data import registry
    entry = registry.load()["datasets"].get(dataset_id)
    if entry is None:
        raise LookupError(f"Unknown dataset id '{dataset_id}'. Add it first with scripts/add_dataset.py.")

    df = pd.read_csv(ROOT / entry["processed_path"])
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    model_path = ROOT / "models" / "candidates" / f"{dataset_id}_{ts}.joblib"
    metrics_path = ROOT / "reports" / "candidates" / f"{dataset_id}_{ts}_metrics.json"
    comparison_path = ROOT / "reports" / "candidates" / f"{dataset_id}_{ts}_comparison.csv"
    metrics = train_and_save(df, price_col="price", country=entry["country"], currency=entry["currency"],
                             model_path=model_path, metrics_path=metrics_path, comparison_path=comparison_path,
                             dataset_id=dataset_id)
    return metrics, model_path


if __name__ == "__main__":
    main()
