"""Train, compare, calibrate and validate the model of one country.

Same method for every market, nothing shared between them:

1. Split once, 80/20, seed 42. The test part is only used for the final table.
2. Choose the model by 5-fold cross-validation on the training part.
3. 80% range = two quantile models, then a conformal correction measured on a
   calibration part (20% of the training rows) those two models never saw.
4. The file that goes live is exactly the one that was measured: no refit afterwards.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler, TargetEncoder

from src.features import build_market_features
from src.markets import policy
from src.markets.normalize import brand_label
from src.train import MedianBaseline

SEED = 42
CALIBRATION_SHARE = 0.20
MIN_FIELD_COVERAGE = 0.60        # an optional field filled in less often than this is left out of the market
REQUIRED_IF_PRESENT = ("fuel", "gearbox")                 # asked for whenever the market has them
OPTIONAL = ("power_hp", "engine_cc", "body_type", "trim", "region")
TARGET_ENCODED = ["brand", "brand_model", "brand_model_trim", "region"]    # many categories -> average price level
ONE_HOT = ["fuel", "gearbox", "body_type"]                                # a handful of categories
SIMPLER_WINS_WITHIN = 0.02       # keep hist_gb unless another model is more than 2% better


def market_fields(df: pd.DataFrame) -> list[str]:
    """Which optional columns this market's data supports: filled in often enough, and not constant."""
    return [f for f in (*REQUIRED_IF_PRESENT, *OPTIONAL)
            if df[f].notna().mean() >= MIN_FIELD_COVERAGE and df[f].nunique() > 1]


# --- Models ----------------------------------------------------------------------------------

def preprocessor(columns: list[str], for_linear: bool, impute: bool) -> ColumnTransformer:
    """TargetEncoder is cross-fitted inside fit(), so a row's own price never leaks into its features."""
    target = [c for c in TARGET_ENCODED if c in columns]
    one_hot = [c for c in ONE_HOT if c in columns]
    numeric = [c for c in columns if c not in target + one_hot]
    steps = ([("impute", SimpleImputer(strategy="median"))] if impute else []) + ([("scale", StandardScaler())] if for_linear else [])
    encoder = TargetEncoder(target_type="continuous", cv=KFold(5, shuffle=True, random_state=SEED))
    return ColumnTransformer([
        ("target", Pipeline([("encode", encoder), ("scale", StandardScaler())]) if for_linear else encoder, target),
        ("one_hot", OneHotEncoder(handle_unknown="ignore", sparse_output=False), one_hot),
        ("numeric", Pipeline(steps) if steps else "passthrough", numeric),
    ])


def candidates(columns: list[str], threads: int = 4) -> dict[str, Pipeline]:
    return {
        "ridge": Pipeline([("prep", preprocessor(columns, True, True)), ("model", Ridge(alpha=1.0))]),
        "random_forest": Pipeline([("prep", preprocessor(columns, False, True)),
                                   ("model", RandomForestRegressor(n_estimators=100, min_samples_leaf=3, max_leaf_nodes=2_000,
                                                                   max_features=0.5, n_jobs=threads, random_state=SEED))]),
        "hist_gb": Pipeline([("prep", preprocessor(columns, False, False)),
                             ("model", HistGradientBoostingRegressor(learning_rate=0.08, max_iter=300, random_state=SEED))]),
        "hist_gb_large": Pipeline([("prep", preprocessor(columns, False, False)),
                                   ("model", HistGradientBoostingRegressor(learning_rate=0.06, max_iter=800, max_leaf_nodes=63,
                                                                           l2_regularization=1.0, random_state=SEED))]),
    }


def quantile_model(columns: list[str], alpha: float) -> Pipeline:
    return Pipeline([("prep", preprocessor(columns, False, False)),
                     ("model", HistGradientBoostingRegressor(loss="quantile", quantile=alpha, learning_rate=0.08, max_iter=300,
                                                             random_state=SEED))])


def without_outliers(X: pd.DataFrame, y: pd.Series) -> pd.Index:
    """Rows to fit on: drops typing errors, i.e. prices far (2 x IQR) from others of the same car model.

    Only ever applied to rows used for fitting. Calibration and test rows keep their oddities,
    otherwise the reported error would look better than it is.
    """
    groups = y.groupby(X["brand_model"])
    q1, q3, size = groups.transform("quantile", 0.25), groups.transform("quantile", 0.75), groups.transform("size")
    spread = 2 * (q3 - q1)
    keep = ((y >= q1 - spread) & (y <= q3 + spread)) | (size < policy.MIN_LISTINGS_PER_MODEL)
    return X.index[keep]


def conformal_offset(y: np.ndarray, low: np.ndarray, high: np.ndarray, target: float = policy.TARGET_COVERAGE) -> float:
    """How far (in log price) to move both ends so that `target` of the calibration rows fall inside.

    Conformalised quantile regression, Romano et al. 2019. Negative = the raw range was too wide.
    """
    miss = np.maximum(low - y, y - high)
    rank = min(1.0, np.ceil((len(y) + 1) * target) / len(y))
    return float(np.quantile(miss, rank, method="higher"))


# --- Measuring -------------------------------------------------------------------------------

def metrics(true: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    """Errors in the market's own currency, plus relative ones. true / pred are prices, not logs."""
    ape = np.abs(pred - true) / true
    return {"mae": round(float(np.abs(pred - true).mean()), 2),
            "rmse": round(float(np.sqrt(((pred - true) ** 2).mean())), 2),
            "mape_pct": round(float(ape.mean()) * 100, 2),
            "median_ape_pct": round(float(np.median(ape)) * 100, 2),
            "r2": round(float(r2_score(true, pred)), 4),
            "r2_log": round(float(r2_score(np.log1p(true), np.log1p(pred))), 4)}


def segments(test: pd.DataFrame, columns: dict[str, pd.Series]) -> dict[str, list[dict]]:
    """Error and range coverage by category; groups under 30 test rows are skipped as too noisy."""
    out = {}
    for name, key in columns.items():
        rows = []
        for value, g in test.groupby(key, observed=True):
            if len(g) >= 30:
                rows.append({"group": str(value), "rows": len(g), "median_ape_pct": round(float(g["ape"].median()) * 100, 1),
                             "mae": round(float(g["abs_error"].mean()), 2), "coverage": round(float(g["inside"].mean()), 3)})
        out[name] = sorted(rows, key=lambda r: -r["rows"])[:12] if name in ("brand", "region") else rows
    return out


def model_checks(n_test: int, best: dict, baseline: dict, coverage: float, size_mb: float, essentials: dict | None = None) -> list[dict]:
    """The model half of the gate. Every rule lives in policy.py. `essentials` = results with every optional field empty."""
    gain = 1 - best["mae"] / baseline["mae"]
    low, high = policy.COVERAGE_RANGE
    checks = [
        policy.check("test_rows", n_test >= policy.MIN_TEST_ROWS, n_test, f">= {policy.MIN_TEST_ROWS}"),
        policy.check("mae_gain_vs_baseline", gain >= policy.MIN_MAE_GAIN_VS_BASELINE, round(gain, 3), f">= {policy.MIN_MAE_GAIN_VS_BASELINE}"),
        policy.check("r2_log", best["r2_log"] >= policy.MIN_R2_LOG, best["r2_log"], f">= {policy.MIN_R2_LOG}"),
        policy.check("median_ape", best["median_ape_pct"] / 100 <= policy.MAX_MEDIAN_APE, round(best["median_ape_pct"] / 100, 4), f"<= {policy.MAX_MEDIAN_APE}"),
        policy.check("interval_coverage", low <= coverage <= high, round(coverage, 4), f"{low} to {high}"),
        policy.check("artifact_mb", size_mb <= policy.MAX_ARTIFACT_MB, round(size_mb, 1), f"<= {policy.MAX_ARTIFACT_MB}"),
    ]
    if essentials:
        error, inside = essentials["median_ape_pct"] / 100, essentials["coverage_test"]
        checks += [policy.check("essentials_median_ape", error <= policy.MAX_MEDIAN_APE, round(error, 4), f"<= {policy.MAX_MEDIAN_APE}"),
                   policy.check("essentials_coverage", low <= inside <= high, inside, f"{low} to {high}")]
    return checks


# --- What the form needs ---------------------------------------------------------------------

def form_options(df: pd.DataFrame, fields: list[str], labels: dict) -> dict:
    """Brands, models and choices really present in the data, with how many ads back each one."""
    names, trims = labels.get("model", {}), labels.get("trim", {})
    brands = []
    for brand, cars in df.groupby("brand"):
        models = []
        for model, ads in cars.groupby("model"):
            item = {"code": model, "label": names.get(model, model), "listings": len(ads)}
            if "trim" in fields:
                counts = ads["trim"].value_counts()
                item["trims"] = [{"code": t, "label": trims.get(t, t), "listings": int(n)} for t, n in counts.items() if t != "other"]
            models.append(item)
        brands.append({"code": brand, "label": brand_label(brand), "listings": len(cars), "models": models})
    years = df["year"].value_counts()
    years = years[years >= policy.MIN_LISTINGS_PER_MODEL].index
    options = {"brands": brands, "year_min": int(min(years)), "year_max": int(max(years)),
               "mileage_max_km": int(np.ceil(df["mileage_km"].quantile(0.999) / 10_000) * 10_000)}
    for f in ("fuel", "gearbox", "body_type"):
        if f in fields:
            counts = df[f].value_counts()
            options[f] = counts[counts >= policy.MIN_LISTINGS_PER_MODEL].index.tolist()
    if "region" in fields:
        regions = labels.get("region", {})
        options["region"] = sorted(({"code": r, "label": regions.get(r, r)} for r in df["region"].dropna().unique() if r != "other"),
                                   key=lambda r: r["label"])
    for f in ("power_hp", "engine_cc"):
        if f in fields:
            options[f] = {"min": int(df[f].quantile(0.001)), "max": int(np.ceil(df[f].quantile(0.999)))}
    return options


def typical_values(df: pd.DataFrame, fields: list[str]) -> dict[str, dict]:
    """Usual power, engine, body and trim of each car, used when the visitor leaves them empty.

    Keyed 'brand|model|fuel' and 'brand|model' (an electric version has other values than a petrol one).
    """
    def usual(g: pd.DataFrame) -> dict:
        out = {f: float(g[f].median()) for f in ("power_hp", "engine_cc") if f in fields and g[f].notna().any()}
        out |= {f: g[f].mode().iloc[0] for f in ("body_type", "trim") if f in fields and g[f].notna().any()}
        return out
    wanted = [f for f in ("power_hp", "engine_cc", "body_type", "trim") if f in fields]
    if not wanted:
        return {}
    table = {"|".join(k): usual(g) for k, g in df.groupby(["brand", "model"])}
    if "fuel" in fields:
        table |= {"|".join(k): usual(g) for k, g in df.groupby(["brand", "model", "fuel"]) if len(g) >= 5}
    return table


def usual_values(typical: dict[str, dict], brand: str, model: str, fuel: str | None) -> dict:
    """The usual power, engine, body and trim of one car. The API and the test below share this lookup."""
    return typical.get(f"{brand}|{model}|{fuel}") or typical.get(f"{brand}|{model}") or {}


def optional_fields(fields: list[str]) -> list[str]:
    """Fields a visitor may leave empty. Fuel and gearbox are always asked."""
    return [f for f in fields if f not in ("fuel", "gearbox")]


def only_essentials(df: pd.DataFrame, fields: list[str], typical: dict[str, dict]) -> pd.DataFrame:
    """The same cars as if the visitor had filled in the required fields only."""
    fuel = df["fuel"] if "fuel" in fields else [None] * len(df)
    usual = [usual_values(typical, *car) for car in zip(df["brand"], df["model"], fuel)]
    return df.assign(**{f: pd.Series([u.get(f, np.nan) for u in usual], index=df.index) for f in optional_fields(fields)})


def calibrate_essentials(bundle: dict, df: pd.DataFrame) -> dict | None:
    """Give the bundle a second range correction for visitors who leave optional fields empty, and measure it.

    A range tuned on complete cars is too narrow for them. The correction comes from the calibration rows, the usual values
    from training rows only, and the test rows are used once, to measure.
    """
    fields = bundle["fields"]
    train_rows, calibration_rows, test_rows = split(df)
    bundle["typical"] = typical_values(df.loc[train_rows], fields)
    bundle["essentials_offset"] = bundle["offset"]
    if not optional_fields(fields):
        return None
    without_calibration = typical_values(df.loc[train_rows.difference(calibration_rows)], fields)
    rows = df.loc[calibration_rows]
    X = build_market_features(only_essentials(rows, fields, without_calibration), fields, bundle["reference_year"])
    bundle["essentials_offset"] = conformal_offset(np.log1p(rows["price"]).to_numpy(), bundle["low"].predict(X), bundle["high"].predict(X))

    test, true = df.loc[test_rows], df.loc[test_rows, "price"].to_numpy()
    X = build_market_features(only_essentials(test, fields, bundle["typical"]), fields, bundle["reference_year"])
    price, low, high = predict(bundle, X, bundle["essentials_offset"])
    return {**{k: v for k, v in metrics(true, price).items() if k in ("mae", "median_ape_pct")},
            "coverage_test": round(float(np.mean((true >= low) & (true <= high))), 4), "median_width_pct": round(float(np.median((high - low) / price)) * 100, 1)}


# --- All together ----------------------------------------------------------------------------

def split(df: pd.DataFrame) -> tuple[pd.Index, pd.Index, pd.Index]:
    """Row labels of (training, calibration, test). Calibration is a part of training."""
    train, test = train_test_split(df.index, test_size=0.20, random_state=SEED)
    _, calibration = train_test_split(train, test_size=CALIBRATION_SHARE, random_state=SEED)
    return train, calibration, test


def train(dataset: dict, df: pd.DataFrame, labels: dict, model_id: str, trained_at: str, artifact: Path, threads: int = 4) -> dict:
    """Train and validate; write the model file; return the full report (JSON-ready)."""
    fields = market_fields(df)
    snapshot_year = int(dataset["snapshot_date"][:4])
    X, y = build_market_features(df, fields, snapshot_year), np.log1p(df["price"])
    train_rows, calibration_rows, test_rows = split(df)
    price_test = df.loc[test_rows, "price"].to_numpy()
    fit_rows = without_outliers(X.loc[train_rows], y.loc[train_rows])

    baseline = MedianBaseline().fit(X.loc[fit_rows], y.loc[fit_rows])
    table = [{"model": "baseline_median", "cv_mae_log": None, **metrics(price_test, np.expm1(baseline.predict(X.loc[test_rows])))}]
    fitted, cv_error = {}, {}
    folds = KFold(5, shuffle=True, random_state=SEED)
    for name, pipe in candidates(list(X.columns), threads).items():
        cv_error[name] = float(-cross_val_score(pipe, X.loc[fit_rows], y.loc[fit_rows], cv=folds, scoring="neg_mean_absolute_error").mean())
        fitted[name] = pipe.fit(X.loc[fit_rows], y.loc[fit_rows])
        table.append({"model": name, "cv_mae_log": round(cv_error[name], 4), **metrics(price_test, np.expm1(pipe.predict(X.loc[test_rows])))})
    best = min(cv_error, key=cv_error.get)
    if cv_error["hist_gb"] <= cv_error[best] * (1 + SIMPLER_WINS_WITHIN):
        best = "hist_gb"

    # The two range models must not see the calibration rows.
    range_rows = fit_rows.difference(calibration_rows)
    low_model, high_model = (quantile_model(list(X.columns), a).fit(X.loc[range_rows], y.loc[range_rows]) for a in (0.10, 0.90))
    offset = conformal_offset(y.loc[calibration_rows].to_numpy(), low_model.predict(X.loc[calibration_rows]), high_model.predict(X.loc[calibration_rows]))

    bundle = {"point": fitted[best], "low": low_model, "high": high_model, "offset": offset, "fields": fields, "features": list(X.columns),
              "reference_year": snapshot_year, "options": form_options(df, fields, labels),
              "country": dataset["country"], "currency": dataset["currency"], "dataset_id": dataset["id"],
              "dataset_version": dataset["version"], "model_id": model_id, "trained_at": trained_at, "sklearn": sklearn.__version__}
    essentials = calibrate_essentials(bundle, df)
    artifact.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, artifact, compress=3)

    point, low, high = predict(bundle, X.loc[test_rows])
    inside = (price_test >= low) & (price_test <= high)
    test = df.loc[test_rows].assign(ape=np.abs(point - price_test) / price_test, abs_error=np.abs(point - price_test), inside=inside)
    signed = (point - price_test) / price_test
    keys = {"price": pd.qcut(test["price"], 4, labels=["cheapest quarter", "2nd quarter", "3rd quarter", "dearest quarter"]),
            "age": pd.cut(X.loc[test_rows, "age"], [-1, 2, 5, 10, 15, 60], labels=["0-2 years", "3-5", "6-10", "11-15", "16+"]),
            "brand": test["brand"], **({"fuel": test["fuel"]} if "fuel" in fields else {}), **({"region": test["region"]} if "region" in fields else {})}
    by_name = {row["model"]: row for row in table}
    checks = model_checks(len(test_rows), by_name[best], by_name["baseline_median"], float(inside.mean()), artifact.stat().st_size / 1e6, essentials)
    return {
        "model_id": model_id, "country": dataset["country"], "currency": dataset["currency"], "dataset_id": dataset["id"],
        "dataset_version": dataset["version"], "trained_at": trained_at, "algorithm": best, "fields": fields, "features": list(X.columns),
        "rows": {"total": len(df), "train": len(train_rows), "used_for_fitting": len(fit_rows), "calibration": len(calibration_rows), "test": len(test_rows)},
        "comparison": table, "metrics": {k: v for k, v in by_name[best].items() if k not in ("model", "cv_mae_log")},
        "interval": {"target": policy.TARGET_COVERAGE, "coverage_test": round(float(inside.mean()), 4), "conformal_offset_log": round(offset, 4),
                     "median_width_pct": round(float(np.median((high - low) / point)) * 100, 1)},
        "essentials": essentials,
        "error_distribution_pct": {f"p{int(q * 100)}": round(float(np.quantile(signed, q)) * 100, 1) for q in (0.05, 0.25, 0.5, 0.75, 0.95)},
        "segments": segments(test, keys),
        "validation": {"passed": all(c["passed"] for c in checks), "checks": checks},
    }


def predict(bundle: dict, X: pd.DataFrame, offset: float | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(price, low, high) in the market's currency. Used for validation and for serving alike."""
    offset = bundle["offset"] if offset is None else offset
    point = bundle["point"].predict(X)
    low = np.minimum(bundle["low"].predict(X) - offset, point)      # the price is always inside its own range
    high = np.maximum(bundle["high"].predict(X) + offset, point)
    return np.expm1(point), np.expm1(low), np.expm1(high)
