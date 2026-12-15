"""Promote or roll back the active model (models/model.joblib).

Shared by scripts/activate_model.py and the "Add Dataset" page's model-activation
endpoint, so there is exactly one place that touches the active model file.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "models" / "model.joblib"
ARCHIVE_DIR = ROOT / "models" / "archive"


def describe(artifact: dict) -> dict:
    return {
        "version": artifact.get("version"), "dataset_id": artifact.get("dataset_id") or "legacy",
        "country": artifact.get("country", "Algeria"), "currency": artifact.get("currency", "DZD"),
        "best_model": artifact.get("best_model"), "metrics": artifact.get("metrics"),
    }


def load_current() -> dict | None:
    return joblib.load(MODEL_PATH) if MODEL_PATH.exists() else None


def activate(candidate_path: Path) -> dict:
    """Promote candidate_path to models/model.joblib, archiving the previous one.

    Returns {"candidate": describe(...), "previous": describe(...) | None,
    "activated_path": "models/model.joblib"}. Caller is responsible for asking
    for confirmation before calling this — it always writes.
    """
    if not candidate_path.exists():
        raise FileNotFoundError(f"No such file: {candidate_path}")
    candidate = joblib.load(candidate_path)
    current = load_current()

    if current is not None:
        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
        archived_name = f"model_{current.get('dataset_id') or 'legacy'}_{current.get('version')}.joblib"
        shutil.copy2(MODEL_PATH, ARCHIVE_DIR / archived_name)

    shutil.copy2(candidate_path, MODEL_PATH)
    return {
        "candidate": describe(candidate),
        "previous": describe(current) if current is not None else None,
        "activated_path": str(MODEL_PATH.relative_to(ROOT)),
    }
