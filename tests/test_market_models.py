"""Training, validation, registration, activation and rollback. All data here is synthetic."""
import json

import joblib
import numpy as np
import pandas as pd
import pytest

from src.features import build_market_features, market_feature_names
from src.markets import pipeline, registry, service, training

DZ, GB = "dz_owner_2026_11-m1", "gb_synthetic-m1"


def test_test_rows_are_never_used_for_fitting(markets):
    table = pipeline.load_clean(registry.load()["datasets"]["dz_owner_2026_11"])
    train, calibration, test = training.split(table)
    assert not set(train) & set(test) and set(calibration) < set(train) and len(train) + len(test) == len(table)
    assert len(test) == pytest.approx(0.2 * len(table), abs=1)


def test_split_is_reproducible(markets):
    table = pipeline.load_clean(registry.load()["datasets"]["dz_owner_2026_11"])
    assert all(a.equals(b) for a, b in zip(training.split(table), training.split(table)))


def test_outliers_are_found_per_car_model():
    X = pd.DataFrame({"brand_model": ["a"] * 20 + ["b"] * 20})
    y = pd.Series([10 + i / 100 for i in range(20)] + [14 + i / 100 for i in range(20)])
    y[5] = 14.0                 # normal for b, a typing error for a
    assert set(X.index) - set(training.without_outliers(X, y)) == {5}


def test_conformal_correction_reaches_its_target():
    rng = np.random.default_rng(0)
    y, zeros = rng.normal(size=4_000), np.zeros(4_000)
    offset = training.conformal_offset(y[:2_000], zeros[:2_000], zeros[:2_000])         # a useless range of width 0
    assert np.mean(np.abs(y[2_000:]) <= offset) == pytest.approx(0.80, abs=0.03)
    assert training.conformal_offset(y[:2_000], zeros[:2_000] - 9, zeros[:2_000] + 9) < 0    # too wide: it shrinks


def test_report_matches_the_saved_model(markets):
    """Recompute the published numbers from the file that would be served."""
    reg = registry.load()
    for model_id in (DZ, GB):
        model = reg["models"][model_id]
        bundle, table = joblib.load(markets / model["artifact"]), pipeline.load_clean(reg["datasets"][model["dataset_id"]])
        test = table.loc[training.split(table)[2]]
        price, low, high = training.predict(bundle, build_market_features(test, bundle["fields"], bundle["reference_year"]))
        assert training.metrics(test["price"].to_numpy(), price) == model["metrics"]
        assert float(np.mean((test["price"] >= low) & (test["price"] <= high))) == pytest.approx(model["interval"]["coverage_test"], abs=1e-4)
        assert (low <= price).all() and (price <= high).all()


def test_empty_fields_get_their_own_range(markets):
    """Power decides the price of these synthetic British cars, so leaving it out must widen the range, not break its promise."""
    model = registry.load()["models"][GB]
    bundle = joblib.load(markets / model["artifact"])
    assert set(training.optional_fields(bundle["fields"])) >= {"power_hp"} and 0.70 <= model["essentials"]["coverage_test"] <= 0.90
    table = pipeline.load_clean(registry.load()["datasets"]["gb_synthetic"])
    train, _, test = training.split(table)
    assert bundle["typical"] == training.typical_values(table.loc[train], bundle["fields"])          # nothing learned from test rows
    blank = training.only_essentials(table.loc[test], bundle["fields"], bundle["typical"])
    assert blank["power_hp"].notna().all() and blank["price"].equals(table.loc[test, "price"])


def test_report_is_valid_json_with_every_section(markets):
    report = json.loads((markets / "DZ.json").read_text(encoding="utf-8"), parse_constant=lambda c: pytest.fail(f"{c} is not JSON"))
    assert {r["model"] for r in report["comparison"]} == {"baseline_median", "ridge", "hist_gb"}
    assert {"price", "age", "brand", "fuel", "region"} == set(report["segments"]) and report["validation"]["passed"]


def test_markets_have_their_own_fields(markets):
    reg = registry.load()
    assert "region" in reg["models"][DZ]["fields"] and "power_hp" not in reg["models"][DZ]["fields"]
    assert "power_hp" in reg["models"][GB]["fields"] and "region" not in reg["models"][GB]["fields"]
    assert reg["models"][GB]["features"] == market_feature_names(reg["models"][GB]["fields"])


def test_columns_that_are_mostly_empty_are_left_out(markets):
    table = pipeline.load_clean(registry.load()["datasets"]["dz_owner_2026_11"])
    assert "region" in training.market_fields(table)
    assert "region" not in training.market_fields(table.assign(region=table["region"].where(table.index % 2 == 0)))


GOOD = {"mae": 80.0, "r2_log": 0.9, "median_ape_pct": 9.0}


@pytest.mark.parametrize("change, broken", [
    ({}, None), ({"n_test": 150}, "test_rows"), ({"best": {**GOOD, "mae": 95.0}}, "mae_gain_vs_baseline"), ({"best": {**GOOD, "r2_log": 0.6}}, "r2_log"),
    ({"best": {**GOOD, "median_ape_pct": 25.0}}, "median_ape"), ({"coverage": 0.60}, "interval_coverage"), ({"coverage": 0.95}, "interval_coverage"),
    ({"size_mb": 90}, "artifact_mb"), ({"essentials": {"median_ape_pct": 9.0, "coverage_test": 0.70}}, "essentials_coverage"),
    ({"essentials": {"median_ape_pct": 25.0, "coverage_test": 0.80}}, "essentials_median_ape")])
def test_model_gate(change, broken):
    checks = training.model_checks(**{"n_test": 500, "best": GOOD, "baseline": {"mae": 100.0}, "coverage": 0.8, "size_mb": 3, **change})
    assert [c["check"] for c in checks if not c["passed"]] == ([broken] if broken else [])


# --- Activation ------------------------------------------------------------------------------

@pytest.mark.parametrize("change, message", [
    (lambda r: r["models"][DZ].update(currency="EUR"), "currency mismatch"),
    (lambda r: r["models"][DZ].update(country="IT"), "country mismatch"),
    (lambda r: r["models"][DZ].update(dataset_version="2020-01"), "dataset changed"),
    (lambda r: r["datasets"]["dz_owner_2026_11"].update(clean_sha256="0"), "dataset changed"),
    (lambda r: r["models"][DZ]["validation"].update(passed=False), "failed validation"),
    (lambda r: r["datasets"]["dz_owner_2026_11"]["quality"].update(passed=False), "failed its quality checks"),
    (lambda r: r["models"][DZ].update(artifact="models/gone.joblib"), "missing"),
    (lambda r: r["models"][DZ].update(artifact_sha256="0"), "checksum"),
    (lambda r: r["models"][DZ].update(dataset_id="nope"), "unknown dataset")])
def test_activation_is_refused(edit_registry, change, message):
    edit_registry(change)
    with pytest.raises(registry.ActivationError, match=message):
        registry.activate(DZ)
    with pytest.raises(registry.ActivationError):
        registry.activate("no such model")


def second_model(reg):
    reg["models"]["dz_owner_2026_11-m2"] = {**reg["models"][DZ], "id": "dz_owner_2026_11-m2"}


def test_activation_and_rollback(edit_registry):
    edit_registry(second_model)
    registry.activate("dz_owner_2026_11-m2")
    assert registry.load()["markets"]["DZ"]["history"] == [DZ]
    registry.rollback("dz")
    market = registry.load()["markets"]["DZ"]
    assert market["active_model"] == DZ and market["history"] == [] and "dz_owner_2026_11-m2" in registry.load()["models"]
    with pytest.raises(registry.ActivationError, match="no earlier model"):
        registry.rollback("DZ")
    assert registry.load()["markets"]["GB"]["active_model"] == GB        # other countries are untouched


def test_rollback_checks_the_older_model_again(edit_registry):
    edit_registry(second_model)
    registry.activate("dz_owner_2026_11-m2")
    edit_registry(lambda r: r["models"][DZ]["validation"].update(passed=False))
    with pytest.raises(registry.ActivationError):
        registry.rollback("DZ")
    assert registry.load()["markets"]["DZ"]["active_model"] == "dz_owner_2026_11-m2"


def test_deactivate_keeps_everything(markets):
    registry.deactivate("DZ")
    service._parsed.cache_clear()
    assert service.status("DZ") == {"status": "temporarily_unavailable", "reasons": [{"code": "not_activated"}]}
    registry.rollback("DZ")
    service._parsed.cache_clear()
    assert service.status("DZ")["status"] == "available"


def test_a_model_needs_a_registered_dataset(markets):
    with pytest.raises(LookupError):
        registry.add_model({"id": "x", "dataset_id": "nope"})


def test_a_changed_download_needs_a_new_version(markets, tmp_path):
    path = tmp_path / "new.csv"
    from tests.conftest import synthetic_raw
    from src.markets.sources import algeria_source
    synthetic_raw(1_200, seed=9).to_csv(path, index=False)
    with pytest.raises(ValueError, match="changed the file"):
        pipeline.ingest(algeria_source("2026-11-15", "SYNTHETIC", "synthetic test data"), path)


def test_registry_paths_use_forward_slashes(markets):
    reg = registry.load()
    paths = [d[k] for d in reg["datasets"].values() for k in ("clean", "report")] + [m["artifact"] for m in reg["models"].values()]
    assert paths and not any("\\" in p for p in paths)


@pytest.mark.parametrize("key, value, named", [("country", "IT", "country"), ("currency", "EUR", "currency"), ("model_id", "x", "model_id"),
                                               ("sklearn", "0.1", "sklearn_version"), ("features", ["age"], "feature_schema")])
def test_a_file_that_is_not_the_registered_model_is_refused(markets, key, value, named):
    model = registry.load()["models"][DZ]
    bundle = joblib.load(markets / model["artifact"])
    assert service.bundle_problems(bundle, model) == []
    assert named in service.bundle_problems({**bundle, key: value}, model)
