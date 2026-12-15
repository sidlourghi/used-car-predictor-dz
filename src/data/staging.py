"""Holds an in-progress upload between the Add Dataset page's steps
(upload -> map -> validate -> register). A plain directory per upload,
identified by a random id — never the user's filename, so nothing here is
reachable by path traversal from client input.

Not cleaned up automatically if a user abandons the wizard midway — a known,
documented limitation (see HOW_TO_RUN.txt), acceptable for a local dev tool.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from uuid import uuid4

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
STAGING_DIR = ROOT / "data" / "uploads" / "staging"

MAX_UPLOAD_BYTES = 15 * 1024 * 1024    # 15 MB
MAX_ROWS = 200_000
ALLOWED_EXTENSION = ".csv"


def new_upload_id() -> str:
    return uuid4().hex[:12]


def _dir(upload_id: str) -> Path:
    # upload_id is always our own uuid4().hex[:12] (hex chars only), but guard
    # anyway in case a caller ever passes something else through.
    if not upload_id.isalnum():
        raise ValueError("invalid upload id")
    return STAGING_DIR / upload_id


def save_raw(upload_id: str, content: bytes) -> Path:
    path = _dir(upload_id)
    path.mkdir(parents=True, exist_ok=True)
    raw_path = path / "raw.csv"
    raw_path.write_bytes(content)
    return raw_path


def raw_path(upload_id: str) -> Path:
    return _dir(upload_id) / "raw.csv"


def save_meta(upload_id: str, meta: dict) -> None:
    (_dir(upload_id) / "meta.json").write_text(json.dumps(meta, indent=2, default=str))


def load_meta(upload_id: str) -> dict:
    meta_path = _dir(upload_id) / "meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"No such upload: {upload_id} (expired, or never uploaded)")
    return json.loads(meta_path.read_text())


def save_clean(upload_id: str, df: pd.DataFrame) -> Path:
    clean_path = _dir(upload_id) / "clean.csv"
    df.to_csv(clean_path, index=False)
    return clean_path


def load_clean(upload_id: str) -> pd.DataFrame:
    return pd.read_csv(_dir(upload_id) / "clean.csv")


def cleanup(upload_id: str) -> None:
    shutil.rmtree(_dir(upload_id), ignore_errors=True)
