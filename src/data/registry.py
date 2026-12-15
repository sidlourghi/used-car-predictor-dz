"""Tracks every dataset version on disk: which one is active, which are archived.

A plain JSON file (`data/datasets/registry.json`), not a database — this
project has one developer and a handful of dataset versions; a file is
the simplest thing that works and is trivial to inspect by hand.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "data" / "datasets" / "registry.json"


def load() -> dict:
    if not REGISTRY_PATH.exists():
        return {"active": None, "datasets": {}}
    return json.loads(REGISTRY_PATH.read_text())


def save(registry: dict) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(registry, indent=2))


def add_dataset(dataset_id: str, *, source: str, country: str, currency: str,
                 raw_path: str, processed_path: str, report_path: str, n_rows: int,
                 extra: dict | None = None) -> dict:
    """Register a new dataset version as a candidate (never auto-activated).

    `extra` carries optional free-form metadata (license, description, original
    filename, mileage unit, ...) kept alongside the required fields, unchanged.
    """
    registry = load()
    registry["datasets"][dataset_id] = {
        "source": source,
        "country": country,
        "currency": currency,
        "raw_path": raw_path,
        "processed_path": processed_path,
        "report_path": report_path,
        "n_rows": n_rows,
        "added_at": datetime.now(timezone.utc).isoformat(),
        "status": "candidate",
        **(extra or {}),
    }
    save(registry)
    return registry


def unique_id(base: str) -> str:
    """A dataset id that doesn't collide with an existing one (base, base_2, base_3, ...)."""
    registry = load()
    if base not in registry["datasets"]:
        return base
    i = 2
    while f"{base}_{i}" in registry["datasets"]:
        i += 1
    return f"{base}_{i}"


def set_active(dataset_id: str) -> dict:
    """Activate a dataset version (candidate or previously archived). Archives the old active one."""
    registry = load()
    if dataset_id not in registry["datasets"]:
        raise KeyError(f"unknown dataset id: {dataset_id}")
    old_active = registry.get("active")
    if old_active and old_active in registry["datasets"]:
        registry["datasets"][old_active]["status"] = "archived"
    registry["datasets"][dataset_id]["status"] = "active"
    registry["active"] = dataset_id
    save(registry)
    return registry


def get_active() -> tuple[str, dict] | tuple[None, None]:
    registry = load()
    active_id = registry.get("active")
    if not active_id:
        return None, None
    return active_id, registry["datasets"][active_id]
