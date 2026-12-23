"""The "Add Dataset" workflow: upload -> map columns -> validate -> register
-> activate -> train -> activate model -> roll back if needed.

Every step reuses the existing data layer (src/data/*) and model tooling
(src/train.py, src/model_ops.py, src/data/registry.py) — this file only
adds the HTTP wrapper around them, so there is exactly one implementation
of "what a dataset/model activation does", not a second one for the web UI.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import joblib
import pandas as pd
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

from src import model_ops  # noqa: E402
from src.data import registry, staging  # noqa: E402
from src.data.ingest import finalize_dataset, ingest_generic  # noqa: E402
from src.data.mapping import COMBINED_NAME_TARGET, auto_map_columns  # noqa: E402
from src.data.schema import REQUIRED_COLUMNS  # noqa: E402
from src.train import train_candidate  # noqa: E402

# Set ADMIN_TOKEN before exposing the app beyond localhost — unset (the local
# dev default) means these endpoints are open, same convention as the
# Supabase key in api/main.py.
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")


def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    if ADMIN_TOKEN and x_admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Missing or invalid admin token.")


# Every route here adds, validates, activates or trains on a dataset/model —
# all mutating, all gated by the same check.
router = APIRouter(dependencies=[Depends(require_admin)])


def _safe_model_path(raw: str) -> Path:
    """Only models/candidates/*.joblib or models/archive/*.joblib — never an
    arbitrary path. joblib.load() deserializes with pickle, so this also
    keeps activation from being used to load an arbitrary file off disk."""
    candidate = (ROOT / raw).resolve()
    allowed_dirs = {(ROOT / "models" / "candidates").resolve(), (ROOT / "models" / "archive").resolve()}
    if candidate.parent not in allowed_dirs or candidate.suffix != ".joblib":
        raise HTTPException(status_code=400, detail="model path must be under models/candidates/ or models/archive/")
    if not candidate.exists():
        raise HTTPException(status_code=404, detail=f"No such file: {raw}")
    return candidate


def _json_safe_preview(df: pd.DataFrame, n: int = 5) -> list[dict]:
    return df.head(n).where(pd.notna(df.head(n)), None).to_dict(orient="records")


def _load_upload(upload_id: str) -> dict:
    """An upload in progress, or a 404 when the id is unknown or expired."""
    try:
        return staging.load_meta(upload_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/datasets/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=200),
    country: str = Form(..., min_length=1, max_length=100),
    currency: str = Form(..., min_length=1, max_length=10),
    price_column: str | None = Form(None),
    mileage_unit: str = Form("km"),
    source: str | None = Form(None, max_length=300),
    license: str | None = Form(None, max_length=200),
    description: str | None = Form(None, max_length=2000),
) -> dict:
    """Step 1: upload + metadata. Validates the file itself, stages it, and
    suggests a column mapping — nothing is registered or activated yet."""
    if mileage_unit not in ("km", "miles"):
        raise HTTPException(status_code=400, detail="mileage_unit must be 'km' or 'miles'")
    if not file.filename or not file.filename.lower().endswith(staging.ALLOWED_EXTENSION):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")

    content = await file.read(staging.MAX_UPLOAD_BYTES + 1)
    if len(content) > staging.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"File too large (max {staging.MAX_UPLOAD_BYTES // (1024*1024)} MB).")

    upload_id = staging.new_upload_id()
    raw_path = staging.save_raw(upload_id, content)
    try:
        raw_df = pd.read_csv(raw_path)
    except Exception as exc:
        staging.cleanup(upload_id)
        raise HTTPException(status_code=400, detail=f"Could not parse this as CSV: {exc}") from exc
    if len(raw_df) > staging.MAX_ROWS:
        staging.cleanup(upload_id)
        raise HTTPException(status_code=413, detail=f"Too many rows (max {staging.MAX_ROWS:,}).")
    if len(raw_df) == 0:
        staging.cleanup(upload_id)
        raise HTTPException(status_code=400, detail="The file has no data rows.")

    mapping, unmapped = auto_map_columns(list(raw_df.columns))
    if price_column:
        if price_column not in raw_df.columns:
            staging.cleanup(upload_id)
            raise HTTPException(status_code=400, detail=f"price_column '{price_column}' is not a column in this file.")
        mapping[price_column] = "price"
        unmapped = [c for c in unmapped if c != price_column]

    missing_required = sorted(set(REQUIRED_COLUMNS) - set(mapping.values()))
    meta = {
        "upload_id": upload_id, "original_filename": file.filename, "name": name,
        "country": country, "currency": currency, "mileage_unit": mileage_unit,
        "source": source, "license": license, "description": description,
        "mapping": mapping, "status": "uploaded",
    }
    staging.save_meta(upload_id, meta)

    return {
        "upload_id": upload_id, "n_rows": len(raw_df), "columns_detected": list(raw_df.columns),
        "preview": _json_safe_preview(raw_df), "suggested_mapping": mapping,
        "unmapped_columns": unmapped, "missing_required_fields": missing_required,
        "combined_name_target": COMBINED_NAME_TARGET,
    }


class MapRequest(BaseModel):
    mapping_overrides: dict[str, str] = {}
    combined_name_column: str | None = None


@router.post("/datasets/{upload_id}/map")
def map_columns(upload_id: str, body: MapRequest) -> dict:
    """Step 2: resolve ambiguous/unmapped columns. Never guesses — only
    applies mappings the caller explicitly confirms."""
    meta = _load_upload(upload_id)
    mapping = dict(meta["mapping"])
    mapping.update(body.mapping_overrides)
    if body.combined_name_column:
        mapping[body.combined_name_column] = COMBINED_NAME_TARGET

    targets = {v for v in mapping.values() if v != COMBINED_NAME_TARGET}
    if body.combined_name_column:
        targets |= {"brand", "model"}
    missing_required = sorted(set(REQUIRED_COLUMNS) - targets)

    meta["mapping"] = mapping
    meta["status"] = "mapped" if not missing_required else "uploaded"
    staging.save_meta(upload_id, meta)
    return {"upload_id": upload_id, "mapping": mapping, "missing_required_fields": missing_required}


@router.post("/datasets/{upload_id}/validate")
def validate_dataset(upload_id: str) -> dict:
    """Step 3: apply the confirmed mapping + unit conversion, run the same
    generic validation every dataset goes through, and return the report for
    review. Nothing is registered yet."""
    meta = _load_upload(upload_id)
    targets = {v for v in meta["mapping"].values() if v != COMBINED_NAME_TARGET}
    if any(v == COMBINED_NAME_TARGET for v in meta["mapping"].values()):
        targets |= {"brand", "model"}
    missing_required = sorted(set(REQUIRED_COLUMNS) - targets)
    if missing_required:
        raise HTTPException(status_code=400, detail=f"Map these required fields first: {missing_required}")

    clean_df, report = ingest_generic(staging.raw_path(upload_id), meta["mapping"],
                                      country=meta["country"], currency=meta["currency"],
                                      mileage_unit=meta["mileage_unit"])
    staging.save_clean(upload_id, clean_df)
    meta["status"] = "validated"
    meta["report"] = report
    staging.save_meta(upload_id, meta)
    return {"upload_id": upload_id, "report": report, "ok_to_register": not report["errors"]}


@router.post("/datasets/{upload_id}/register")
def register_dataset(upload_id: str) -> dict:
    """Step 4: write the dataset permanently and register it as a candidate
    (status "candidate" — never auto-activated). Reuses the exact same
    finalize_dataset() that scripts/add_dataset.py uses."""
    meta = _load_upload(upload_id)
    if meta.get("status") != "validated" or meta.get("report", {}).get("errors"):
        raise HTTPException(status_code=400, detail="Run /validate first and resolve any errors before registering.")

    dataset_id = registry.unique_id(_slugify(meta["name"]))
    final_raw = ROOT / "data" / "raw" / "uploads" / f"{dataset_id}.csv"
    final_raw.parent.mkdir(parents=True, exist_ok=True)
    staging.raw_path(upload_id).replace(final_raw)

    clean_df = staging.load_clean(upload_id)
    out_path = ROOT / "data" / "processed" / "uploads" / f"{dataset_id}_clean.csv"
    result = finalize_dataset(
        dataset_id, source="upload", country=meta["country"], currency=meta["currency"],
        clean_df=clean_df, report=meta["report"], raw_path=final_raw, out_path=out_path,
        extra={"license": meta.get("license"), "description": meta.get("description"),
               "source_description": meta.get("source"), "mileage_unit": meta["mileage_unit"],
               "original_filename": meta.get("original_filename"), "column_mapping": meta["mapping"]},
    )
    staging.cleanup(upload_id)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail="Validation failed, nothing was registered.")
    return {"dataset_id": dataset_id, **registry.load()["datasets"][dataset_id]}


def _slugify(name: str) -> str:
    slug = "".join(c.lower() if c.isalnum() else "_" for c in name).strip("_")
    while "__" in slug:
        slug = slug.replace("__", "_")
    return slug or "dataset"


class ConfirmRequest(BaseModel):
    confirm: bool = False


@router.post("/datasets/{dataset_id}/activate")
def activate_dataset(dataset_id: str, body: ConfirmRequest) -> dict:
    """Reuses src/data/registry.py::set_active — the same function
    scripts/activate_dataset.py calls."""
    reg = registry.load()
    if dataset_id not in reg["datasets"]:
        raise HTTPException(status_code=404, detail=f"Unknown dataset id: {dataset_id}")
    before_id, before = registry.get_active()
    if not body.confirm:
        return {"dry_run": True, "current_active": before_id, "requested": dataset_id}
    registry.set_active(dataset_id)
    return {"activated": dataset_id, "previous_active": before_id}


class TrainRequest(BaseModel):
    dataset_id: str


@router.post("/models/train")
def train_model(body: TrainRequest) -> dict:
    """Reuses src/train.py::train_candidate — the same training path as
    `python -m src.train --dataset-id ...`. Does not touch the active model."""
    try:
        metrics, model_path = train_candidate(body.dataset_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"model_path": str(model_path.relative_to(ROOT)), "metrics": metrics}


class ActivateModelRequest(BaseModel):
    model_path: str
    confirm: bool = False


@router.post("/models/activate")
def activate_model(body: ActivateModelRequest) -> dict:
    """Reuses src/model_ops.py::activate — the same function
    scripts/activate_model.py calls."""
    path = _safe_model_path(body.model_path)
    candidate = model_ops.describe(joblib.load(path))
    current = model_ops.describe(model_ops.load_current()) if model_ops.load_current() else None
    if not body.confirm:
        return {"dry_run": True, "candidate": candidate, "current": current}
    return model_ops.activate(path)
