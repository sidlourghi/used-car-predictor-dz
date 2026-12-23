"""The country endpoints over HTTP, against two SYNTHETIC markets (see conftest.py)."""
import json

import pytest
from fastapi.testclient import TestClient

from api import logging_db
from api.main import app
from src.markets import registry, service

client = TestClient(app)
DZ = {"brand": "brand03", "model": "model 3a", "year": 2018, "mileage": 90_000, "fuel": "petrol", "gearbox": "manual", "region": "oran"}
GB = {"brand": "brand03", "model": "model 3a", "year": 2018, "mileage": 56_000, "fuel": "petrol", "gearbox": "manual", "power_hp": 100}


@pytest.fixture(autouse=True)
def no_real_logging(monkeypatch):
    """Tests never write to a real Supabase project, even when .env has a key."""
    monkeypatch.setattr(logging_db, "SUPABASE_URL", "")
    monkeypatch.setattr(logging_db, "SUPABASE_KEY", "")


def post(code: str, car: dict):
    return client.post(f"/markets/{code}/predict", json=car)


def refused(res, status: int, code: str, field: str | None = None):
    assert res.status_code == status, res.text
    detail = res.json()["detail"]
    assert detail["code"] == code and detail.get("field") == field and detail["message"]
    return detail


# --- Countries and markets -------------------------------------------------------------------

def test_countries_list_everything_the_selector_needs(markets):
    rows = client.get("/countries").json()["countries"]
    assert len(rows) == 249
    by_code = {c["code"]: c for c in rows}
    assert {"code", "names", "currency", "symbol", "distance_unit", "status"} <= set(by_code["DZ"])
    assert by_code["DZ"]["status"] == by_code["GB"]["status"] == "available"
    assert all(c["status"] in service.STATUSES for c in rows) and by_code["TV"]["status"] == "dataset_needed"


def test_a_closed_market_says_why(markets):
    market = client.get("/markets/TV").json()
    assert market["status"] == "dataset_needed" and market["reasons"] == [{"code": "no_dataset"}] and market["active_model"] is None
    detail = refused(post("TV", DZ), 409, "market_unavailable")
    assert detail["status"] == "dataset_needed" and detail["reasons"]
    refused(client.get("/markets/TV/options"), 409, "market_unavailable")
    refused(client.get("/markets/TV/model-info"), 404, "no_model")


@pytest.mark.parametrize("path", ["/markets/XX", "/markets/XX/options", "/markets/XX/model-info", "/markets/italy"])
def test_unknown_country(markets, path):
    refused(client.get(path), 404, "unknown_country")


def test_options_describe_each_market_differently(markets):
    dz, gb = (client.get(f"/markets/{c}/options").json() for c in ("DZ", "GB"))
    fields = lambda o: {f["name"]: f for f in o["fields"]}      # noqa: E731
    assert (dz["currency"], fields(dz)["mileage"]["unit"], fields(dz)["region"]["kind"]) == ("DZD", "km", "wilaya")
    assert (gb["currency"], fields(gb)["mileage"]["unit"]) == ("GBP", "mi")
    assert "region" not in fields(gb) and "power_hp" in fields(gb) and "power_hp" not in fields(dz)


def test_model_info_is_complete(markets):
    info = client.get("/markets/dz/model-info").json()          # lower case works too
    assert info["country"] == "DZ" and info["active"] and info["validation"]["passed"]
    assert {"id", "trained_at", "dataset_id", "dataset_version", "currency", "metrics", "interval", "comparison", "segments"} <= set(info)


def test_server_paths_and_checksums_are_never_sent(markets):
    for path in ("/countries", "/markets", "/markets/DZ", "/markets/DZ/options", "/markets/DZ/model-info"):
        text = client.get(path).text.lower()
        assert not [w for w in ("joblib", "parquet", "sha256", "models/", "\\\\", str(markets).lower()) if w in text], path


# --- Predictions -----------------------------------------------------------------------------

def test_prediction_in_algeria(markets):
    body = post("DZ", DZ).json()
    assert body["low"] <= body["price"] <= body["high"] and body["currency"] == "DZD" and body["country"] == "DZ"
    assert body["price_million_centimes"] == body["price"] / 10_000
    assert body["dataset_id"] == "dz_owner_2026_11" and body["model_version"] == "dz_owner_2026_11-m1" and body["logged"] is False


def test_each_country_uses_its_own_model(markets):
    gb = post("GB", GB).json()
    assert gb["currency"] == "GBP" and gb["model_version"] == "gb_synthetic-m1" and "price_million_centimes" not in gb
    assert gb["price"] < post("DZ", DZ).json()["price"] / 50


def test_miles_are_converted(markets):
    """90,000 km and the same distance in miles describe the same car."""
    table = service._clean_input(service.load_bundle(registry.load()["models"]["gb_synthetic-m1"]), {"snapshot_date": "2026-11-15"}, "mi", GB)
    assert table["mileage_km"] == pytest.approx(56_000 * 1.609344)


def test_newer_cars_cost_more_and_mileage_lowers_the_price(markets):
    assert post("DZ", {**DZ, "year": 2024}).json()["price"] > post("DZ", {**DZ, "year": 2012}).json()["price"]
    assert post("DZ", {**DZ, "mileage": 10_000}).json()["price"] > post("DZ", {**DZ, "mileage": 200_000}).json()["price"]


def test_empty_optional_fields_are_filled_and_reported(markets):
    full, without = post("GB", GB).json(), post("GB", {k: v for k, v in GB.items() if k != "power_hp"}).json()
    assert full["assumed"] == {} and full["complete"] and without["assumed"] == {"power_hp": 100} and not without["complete"]
    model = registry.load()["models"]["gb_synthetic-m1"]
    assert full["median_error_pct"] == model["metrics"]["median_ape_pct"] and without["median_error_pct"] == model["essentials"]["median_ape_pct"]


def test_an_empty_region_counts_as_incomplete(markets):
    body = post("DZ", {k: v for k, v in DZ.items() if k != "region"}).json()
    assert not body["complete"] and body["low"] <= body["price"] <= body["high"]


def test_options_with_capital_letters_are_accepted(markets):
    """US states are stored as "Alabama"; lower-casing the visitor's choice used to refuse all of them."""
    model = registry.load()["models"]["dz_owner_2026_11-m1"]
    bundle = service.load_bundle(model)
    bundle = {**bundle, "options": {**bundle["options"], "region": [{"code": "New York", "label": "New York"}]}}
    for text in ("New York", "new york"):
        assert service._clean_input(bundle, {"snapshot_date": "2026-11-15"}, "km", {**DZ, "region": text})["region"] == "New York"


@pytest.mark.parametrize("change, code, field", [
    ({"brand": "ferrari"}, "unknown_brand", "brand"), ({"model": "model 4a"}, "unknown_model", "model"),
    ({"year": 1950}, "out_of_range", "year"), ({"year": 2040}, "out_of_range", "year"), ({"mileage": 5_000_000}, "out_of_range", "mileage"),
    ({"fuel": "plutonium"}, "unknown_option", "fuel"), ({"region": "paris"}, "unknown_option", "region"), ({"fuel": None}, "field_required", "fuel"),
    ({"power_hp": 90}, "field_not_supported", "power_hp"), ({"currency": "EUR"}, "currency_mismatch", "currency")])
def test_bad_cars_are_refused(markets, change, code, field):
    refused(post("DZ", {**DZ, **change}), 422, code, field)


@pytest.mark.parametrize("change", [{"model_version": "other"}, {"dataset_id": "x"}, {"year": "abc"}, {"mileage": -1}, {"mileage": None}])
def test_the_visitor_cannot_choose_the_model(markets, change):
    assert post("DZ", {**DZ, **change}).status_code == 422


def test_matching_currency_is_accepted(markets):
    assert post("DZ", {**DZ, "currency": "dzd"[:3].upper()}).status_code == 200


# --- A market closes itself when anything stops matching -------------------------------------

def change_file(reg, root):
    (root / reg["models"]["dz_owner_2026_11-m1"]["artifact"]).write_bytes(b"not the model")


@pytest.mark.parametrize("change", [
    lambda r, root: r["models"]["dz_owner_2026_11-m1"].update(currency="EUR"),
    lambda r, root: r["models"]["dz_owner_2026_11-m1"].update(country="GB"),
    lambda r, root: r["models"]["dz_owner_2026_11-m1"].update(dataset_version="2020-01"),
    lambda r, root: r["models"]["dz_owner_2026_11-m1"]["validation"].update(passed=False),
    lambda r, root: r["datasets"]["dz_owner_2026_11"].update(snapshot_date="2015-01-01"),
    change_file])
def test_market_closes_when_something_does_not_match(markets, edit_registry, change):
    edit_registry(lambda reg: change(reg, markets))
    detail = refused(post("DZ", DZ), 409, "market_unavailable")
    assert detail["status"] == "temporarily_unavailable" and detail["reasons"]
    assert post("GB", GB).status_code == 200                   # the other country keeps working


def test_changed_feature_list_is_refused_at_loading(markets, edit_registry):
    edit_registry(lambda r: r["models"]["dz_owner_2026_11-m1"].update(features=["age"]))
    refused(post("DZ", DZ), 503, "model_mismatch")


# --- Logging ---------------------------------------------------------------------------------

def test_a_prediction_is_logged_with_its_origin(markets, monkeypatch):
    sent = []
    monkeypatch.setattr(logging_db, "insert", lambda payload: sent.append(payload) or True)
    body = post("GB", GB).json()
    assert body["logged"] is True
    row = json.loads(json.dumps(sent[0]))
    assert (row["country_code"], row["currency"], row["dataset_id"], row["model_version"]) == ("GB", "GBP", "gb_synthetic", "gb_synthetic-m1")
    assert row["low"] <= row["price"] <= row["high"] and row["features"] == {"power_hp": 100} and row["mileage_km"] == pytest.approx(90_123.3)
    assert not {"ip", "email", "user"} & set(row)


def test_supabase_problems_never_break_a_prediction(markets, monkeypatch):
    monkeypatch.setattr(logging_db, "SUPABASE_URL", "https://example.invalid")
    monkeypatch.setattr(logging_db, "SUPABASE_KEY", "test-key")

    def down(*args, **kwargs):
        raise logging_db.requests.ConnectionError
    monkeypatch.setattr(logging_db.requests, "post", down)
    res = post("DZ", DZ)
    assert res.status_code == 200 and res.json()["logged"] is False


# --- The original API ------------------------------------------------------------------------

def test_original_endpoints_are_untouched():
    paths = app.openapi()["paths"]
    for path, method in (("/health", "get"), ("/options", "get"), ("/predict", "post"), ("/model-info", "get"), ("/datasets", "get")):
        assert method in paths[path]
    assert set(client.get("/options").json()) >= {"brands", "models_by_brand", "year_range"}


def test_market_endpoints_cannot_change_anything():
    """Training, activation and rollback exist only on the command line."""
    methods = {(p, m) for p, ops in app.openapi()["paths"].items() if p.startswith(("/markets", "/countries")) for m in ops}
    assert {m for _, m in methods} == {"get", "post"} and [p for p, m in methods if m == "post"] == ["/markets/{country_code}/predict"]


@pytest.mark.parametrize("path", ["/datasets/abc/map", "/datasets/abc/validate", "/datasets/abc/register", "/datasets/abc/activate", "/models/train", "/models/activate"])
def test_owner_endpoints_need_the_token(monkeypatch, path):
    from api import datasets
    monkeypatch.setattr(datasets, "ADMIN_TOKEN", "test-token")
    body = {"dataset_id": "none", "model_path": "none", "confirm": False, "mapping": {}}
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers={"X-Admin-Token": "wrong"}).status_code == 401
    assert client.post(path, json=body, headers={"X-Admin-Token": "test-token"}).status_code in (400, 404)      # allowed in, but no such thing


def test_upload_needs_the_token(monkeypatch):
    from api import datasets
    monkeypatch.setattr(datasets, "ADMIN_TOKEN", "test-token")
    form = {"name": "x", "country": "France", "currency": "EUR"}
    assert client.post("/datasets/upload", data=form, files={"file": ("a.csv", b"a,b\n1,2\n")}).status_code == 401
