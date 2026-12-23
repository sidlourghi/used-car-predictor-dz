"""Checks on the REAL registered markets: committed records always, local model files when present."""
import json
from pathlib import Path

import joblib
import numpy as np
import pytest

from src.features import build_market_features
from src.markets import countries, pipeline, policy, registry, service, training
from src.markets.currency import round_price
from src.markets.normalize import KM_PER_MILE
from src.markets.sources import SOURCES

ROOT = Path(__file__).resolve().parents[1]
REG = json.loads((ROOT / "data" / "markets" / "registry.json").read_text(encoding="utf-8"))
ACTIVE = sorted(m["active_model"] for m in REG["markets"].values() if m["active_model"])


def test_every_open_market_passed_every_rule():
    assert ACTIVE
    for model_id in ACTIVE:
        model = REG["models"][model_id]
        dataset = REG["datasets"][model["dataset_id"]]
        assert model["validation"]["passed"] and all(c["passed"] for c in model["validation"]["checks"] + dataset["quality"]["checks"])
        assert model["country"] == dataset["country"] and model["currency"] == dataset["currency"]
        assert model["metrics"]["r2_log"] >= policy.MIN_R2_LOG and dataset["licence"] in policy.ALLOWED_LICENCES


def test_failed_models_are_not_open():
    failed = {m["id"] for m in REG["models"].values() if not m["validation"]["passed"]}
    assert not failed & set(ACTIVE)


def test_every_registered_dataset_has_its_provenance():
    for d in REG["datasets"].values():
        owner_file = d["licence"] == policy.OWNER_PERMISSION           # the Algerian file: a permission instead of a web page
        assert d["licence_note"] if owner_file else d["id"] in SOURCES and d["landing_url"].startswith("https://")
        assert d["original_sha256"] and d["clean_sha256"]
        assert 0 < d["clean_rows"] <= d["raw_rows"] and d["upstream_terms"]


def test_reports_repeat_the_registered_numbers():
    for model in REG["models"].values():
        report = json.loads((ROOT / model["report"]).read_text(encoding="utf-8"), parse_constant=lambda c: pytest.fail(f"{c} is not JSON"))
        assert report["metrics"] == model["metrics"] and report["model_id"] == model["id"]


def test_algeria_needs_a_permission():
    ours = [d for d in REG["datasets"].values() if d["country"] == "DZ"]
    assert all(d["licence"] == policy.OWNER_PERMISSION and d["licence_note"] for d in ours)
    if not ours:
        assert service.status("DZ") == {"status": "access_required", "reasons": [{"code": "terms_forbid"}]}


@pytest.mark.parametrize("model_id", ACTIVE)
def test_served_model_reproduces_its_published_accuracy(model_id):
    """Load the file the API serves and measure it again on the untouched test rows."""
    model = REG["models"][model_id]
    dataset = REG["datasets"][model["dataset_id"]]
    artifact = ROOT / model["artifact"]
    if not (artifact.exists() and (ROOT / dataset["clean"]).exists()):
        pytest.skip("model file or cleaned table is not on this computer (git-ignored)")
    assert registry.sha256(artifact) == model["artifact_sha256"]
    bundle, table = joblib.load(artifact), pipeline.load_clean(dataset)
    test = table.loc[training.split(table)[2]]
    price, low, high = training.predict(bundle, build_market_features(test, bundle["fields"], bundle["reference_year"]))
    assert training.metrics(test["price"].to_numpy(), price) == pytest.approx(model["metrics"], rel=1e-6)
    assert float(np.mean((test["price"] >= low) & (test["price"] <= high))) == pytest.approx(model["interval"]["coverage_test"], abs=1e-4)
    assert countries.currency_info(bundle["currency"])

    # The same cars when a visitor fills in the required fields only.
    if model["essentials"]:
        blank = training.only_essentials(test, bundle["fields"], bundle["typical"])
        price, low, high = training.predict(bundle, build_market_features(blank, bundle["fields"], bundle["reference_year"]), bundle["essentials_offset"])
        inside = float(np.mean((test["price"] >= low) & (test["price"] <= high)))
        assert inside == pytest.approx(model["essentials"]["coverage_test"], abs=1e-4) and 0.75 <= inside <= 0.85


@pytest.mark.parametrize("code", sorted(c for c, m in REG["markets"].items() if m["active_model"]))
def test_the_form_and_the_model_agree(code):
    """Every option the form offers is accepted, and the API gives the price that was tested."""
    model = REG["models"][REG["markets"][code]["active_model"]]
    dataset = REG["datasets"][model["dataset_id"]]
    if not ((ROOT / model["artifact"]).exists() and (ROOT / dataset["clean"]).exists()):
        pytest.skip("model file or cleaned table is not on this computer (git-ignored)")
    bundle, unit = service.load_bundle(model), countries.get(code)["distance_unit"]
    form = {f["name"]: f for f in service.options(code)["fields"]}
    brands = bundle["options"]["brands"]
    car = {"brand": brands[0]["code"], "model": brands[0]["models"][0]["code"], "year": form["year"]["max"] - 3, "mileage": 30_000,
           **{f: form[f]["options"][0] for f in ("fuel", "gearbox") if f in form}}
    offered = [{f: o["code"] if f == "region" else o} for f in ("fuel", "gearbox", "body_type", "region") if f in form for o in form[f]["options"]]
    offered += [{"brand": b["code"], "model": m["code"], "trim": t["code"]} for b in brands for m in b["models"] for t in m.get("trims", [])]
    for choice in offered:
        service._clean_input(bundle, dataset, unit, {**car, **choice})

    table = pipeline.load_clean(dataset)
    test = table.loc[training.split(table)[2]].dropna(subset=["mileage_km", *bundle["fields"]]).sample(60, random_state=1)
    expected = training.predict(bundle, build_market_features(test, bundle["fields"], bundle["reference_year"]))
    compared = 0
    for i, row in enumerate(test.to_dict("records")):
        car = {"brand": row["brand"], "model": row["model"], "year": int(row["year"]), "mileage": row["mileage_km"] / (KM_PER_MILE if unit == "mi" else 1), **{f: row[f] for f in bundle["fields"]}}
        try:
            answer = service.predict(code, car)["result"]
        except service.MarketError:                      # rare values the form does not offer
            continue
        assert answer["complete"] and answer["price"] == round_price(float(expected[0][i])) and answer["low"] == round_price(float(expected[1][i]))
        compared += 1
    assert compared >= 20
