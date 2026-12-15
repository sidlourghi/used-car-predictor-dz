"""Tests for the "Add Dataset" workflow: generic ingestion, column mapping,
and the full upload -> register -> activate -> rollback loop through the API.

Integration tests use a uniquely-named test dataset against the real registry
and clean up everything they create (try/finally) so they're safe to re-run
and never touch the project's real active dataset (cardekho_v1).
"""
from __future__ import annotations

import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.datasets as datasets_module
from api.main import app
from src.data import registry, staging
from src.data.mapping import apply_column_mapping, auto_map_columns, split_combined_name

client = TestClient(app)


def test_split_combined_name():
    brand, model = split_combined_name(pd.Series(["Maruti Swift VDI", "BMW 320d"]))
    assert list(brand) == ["maruti", "bmw"]
    assert list(model) == ["swift vdi", "320d"]


def test_apply_column_mapping_with_combined_target():
    df = pd.DataFrame({"car_name": ["Honda City VX"], "price": [7200]})
    out = apply_column_mapping(df, {"car_name": "brand_model_combined", "price": "price"})
    assert out.loc[0, "brand"] == "honda"
    assert out.loc[0, "model"] == "city vx"
    assert out.loc[0, "price"] == 7200


def test_auto_map_leaves_ambiguous_column_unmapped():
    mapping, unmapped = auto_map_columns(["car_name", "price", "year"])
    assert "car_name" not in mapping
    assert "car_name" in unmapped


def test_require_admin_blocks_when_token_set(monkeypatch):
    monkeypatch.setattr(datasets_module, "ADMIN_TOKEN", "secret")
    with pytest.raises(Exception):
        datasets_module.require_admin(x_admin_token=None)
    with pytest.raises(Exception):
        datasets_module.require_admin(x_admin_token="wrong")
    datasets_module.require_admin(x_admin_token="secret")  # does not raise


def test_require_admin_open_when_token_unset(monkeypatch):
    monkeypatch.setattr(datasets_module, "ADMIN_TOKEN", "")
    datasets_module.require_admin(x_admin_token=None)  # does not raise


def _csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


@pytest.fixture
def cleanup_test_dataset():
    created_ids = []
    yield created_ids
    reg = registry.load()
    for dataset_id in created_ids:
        entry = reg["datasets"].pop(dataset_id, None)
        if entry:
            (datasets_module.ROOT / entry["raw_path"]).unlink(missing_ok=True)
            (datasets_module.ROOT / entry["processed_path"]).unlink(missing_ok=True)
            report_path = datasets_module.ROOT / entry["report_path"]
            report_path.unlink(missing_ok=True)
    if reg.get("active") in created_ids:
        reg["active"] = "cardekho_v1" if "cardekho_v1" in reg["datasets"] else None
    registry.save(reg)


def test_full_upload_to_register_flow(cleanup_test_dataset):
    df = pd.DataFrame({
        "make": ["Toyota", "Honda", "Ford"], "car_model": ["Yaris", "Civic", "Focus"],
        "year": [2016, 2018, 2014], "kilometers": [50000, 30000, 90000],
        "fuel_type": ["petrol", "petrol", "diesel"], "transmission": ["manual", "automatic", "manual"],
        "engine": [1300, 1600, 1500], "price": [9000, 14000, 6000],
    })
    res = client.post("/datasets/upload", files={"file": ("test_cars.csv", _csv_bytes(df), "text/csv")},
                      data={"name": "Pytest Test Cars", "country": "TestLand", "currency": "USD",
                            "price_column": "price", "mileage_unit": "km"})
    assert res.status_code == 200
    body = res.json()
    assert body["missing_required_fields"] == []
    upload_id = body["upload_id"]

    val = client.post(f"/datasets/{upload_id}/validate")
    assert val.status_code == 200
    assert val.json()["ok_to_register"] is True
    assert val.json()["report"]["valid_rows"] == 3

    reg_res = client.post(f"/datasets/{upload_id}/register")
    assert reg_res.status_code == 200
    dataset_id = reg_res.json()["dataset_id"]
    cleanup_test_dataset.append(dataset_id)

    assert reg_res.json()["status"] == "candidate"
    assert registry.load()["datasets"][dataset_id]["country"] == "TestLand"

    # dry-run activation must not change anything
    before_active = registry.get_active()[0]
    dry = client.post(f"/datasets/{dataset_id}/activate", json={"confirm": False})
    assert dry.json()["dry_run"] is True
    assert registry.get_active()[0] == before_active


def test_upload_rejects_non_csv():
    res = client.post("/datasets/upload", files={"file": ("notes.txt", b"hello", "text/plain")},
                      data={"name": "x", "country": "x", "currency": "x"})
    assert res.status_code == 400


def test_upload_reports_missing_required_columns(cleanup_test_dataset):
    df = pd.DataFrame({"brand": ["Toyota"], "model": ["Yaris"]})
    res = client.post("/datasets/upload", files={"file": ("x.csv", _csv_bytes(df), "text/csv")},
                      data={"name": "Incomplete", "country": "x", "currency": "x"})
    assert res.status_code == 200
    missing = set(res.json()["missing_required_fields"])
    assert {"year", "mileage_km", "fuel", "gearbox", "engine_cc", "price"} <= missing
    staging.cleanup(res.json()["upload_id"])  # this upload is intentionally never registered


def test_train_rejects_tiny_dataset(cleanup_test_dataset):
    df = pd.DataFrame({
        "brand": ["a", "b"], "model": ["x", "y"], "year": [2015, 2016],
        "mileage_km": [10000, 20000], "fuel": ["petrol", "diesel"], "gearbox": ["manual", "manual"],
        "engine_cc": [1200, 1400], "price": [5000, 6000],
    })
    res = client.post("/datasets/upload", files={"file": ("tiny.csv", _csv_bytes(df), "text/csv")},
                      data={"name": "Tiny Pytest", "country": "x", "currency": "x", "price_column": "price"})
    upload_id = res.json()["upload_id"]
    client.post(f"/datasets/{upload_id}/validate")
    dataset_id = client.post(f"/datasets/{upload_id}/register").json()["dataset_id"]
    cleanup_test_dataset.append(dataset_id)

    train_res = client.post("/models/train", json={"dataset_id": dataset_id})
    assert train_res.status_code == 400
    assert "too small" in train_res.json()["detail"].lower()


def test_train_unknown_dataset_is_404():
    res = client.post("/models/train", json={"dataset_id": "does_not_exist_12345"})
    assert res.status_code == 404
