"""Smoke tests against the currently active model.joblib. They describe the
contract (status codes, required fields), not specific price numbers, since
those depend on whichever dataset is active."""
from fastapi.testclient import TestClient

from api.main import app, check_consistency

client = TestClient(app)


def test_consistency_check_passes_when_currencies_match():
    assert check_consistency("India", "INR", "cardekho_v1", "cardekho_v1",
                             {"country": "India", "currency": "INR"}) is None


def test_consistency_check_fails_on_currency_mismatch():
    error = check_consistency("India", "INR", "cardekho_v1", "algeria_v1",
                              {"country": "Algeria", "currency": "DZD"})
    assert error is not None and "DZD" in error and "INR" in error


def test_consistency_check_skips_when_no_registry_entry():
    assert check_consistency("Algeria", "DZD", None, None, None) is None


def test_health_ok():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["currency"] and body["country"]


def test_options_has_brands():
    res = client.get("/options")
    assert res.status_code == 200
    assert len(res.json()["brands"]) > 0


def test_model_info_matches_health_currency():
    health = client.get("/health").json()
    info = client.get("/model-info").json()
    assert info["currency"] == health["currency"]
    assert info["metrics"] is not None


def test_predict_rejects_bad_year():
    res = client.post("/predict", json={"brand": "x", "model": "y", "year": 1800})
    assert res.status_code == 422


def test_predict_valid_input_returns_consistent_currency():
    options = client.get("/options").json()
    brand = options["brands"][0]
    model = options["models_by_brand"][brand][0]
    res = client.post("/predict", json={"brand": brand, "model": model, "year": options["year_range"][0] + 1})
    assert res.status_code == 200
    body = res.json()
    assert body["low"] <= body["price"] <= body["high"]
    info = client.get("/model-info").json()
    assert body["currency"] == info["currency"]
    if body["currency"] != "DZD":
        assert body["price_millions"] is None
