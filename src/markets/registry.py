"""data/markets/registry.json: every market dataset and model, and which one is live.

Separate from data/datasets/registry.json on purpose. That file has a single "active"
slot used by the original /predict endpoint; here every country has its own.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "data" / "markets" / "registry.json"
SCHEMA_VERSION = 1


class ActivationError(RuntimeError):
    """The dataset or model does not meet the conditions to go live."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def rel(path: Path) -> str:
    """Repo-relative path with forward slashes, so the file works on Windows and Linux."""
    return path.resolve().relative_to(ROOT).as_posix()


def load() -> dict:
    if not REGISTRY_PATH.exists():
        return {"schema_version": SCHEMA_VERSION, "markets": {}, "datasets": {}, "models": {}}
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def save(registry: dict) -> None:
    """Write to a temporary file then swap it in, so a reader never sees half a file."""
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=REGISTRY_PATH.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(registry, fh, indent=1, ensure_ascii=False, allow_nan=False)
        fh.write("\n")
    os.replace(tmp, REGISTRY_PATH)


def _market(registry: dict, country: str) -> dict:
    return registry["markets"].setdefault(country, {"active_dataset": None, "active_model": None, "history": []})


def add_dataset(entry: dict) -> None:
    registry = load()
    registry["datasets"][entry["id"]] = entry
    _market(registry, entry["country"])
    save(registry)


def add_model(entry: dict) -> None:
    registry = load()
    if entry["dataset_id"] not in registry["datasets"]:
        raise LookupError(f"model {entry['id']} refers to unknown dataset {entry['dataset_id']}")
    registry["models"][entry["id"]] = entry
    save(registry)


def activation_problems(registry: dict, model_id: str) -> list[dict]:
    """Every reason this model may not serve predictions, as {"code", "detail"}. Empty = it may.

    Checked when a model is activated and again every time a market's status is asked for.
    """
    model = registry["models"].get(model_id)
    if model is None:
        return [{"code": "unknown_model_id", "detail": f"unknown model '{model_id}'"}]
    dataset = registry["datasets"].get(model["dataset_id"])
    if dataset is None:
        return [{"code": "unknown_dataset_id", "detail": f"unknown dataset '{model['dataset_id']}'"}]
    problems = []
    if not dataset["quality"]["passed"]:
        problems.append({"code": "dataset_not_validated", "detail": f"dataset '{dataset['id']}' failed its quality checks"})
    if not model["validation"]["passed"]:
        problems.append({"code": "model_not_validated", "detail": f"model '{model_id}' failed validation"})
    for key in ("country", "currency"):
        if model[key] != dataset[key]:
            problems.append({"code": f"{key}_mismatch", "detail": f"{key} mismatch: model {model[key]}, dataset {dataset[key]}"})
    if model["dataset_version"] != dataset["version"] or model["clean_sha256"] != dataset["clean_sha256"]:
        problems.append({"code": "dataset_version_mismatch", "detail": "the dataset changed after this model was trained: train again"})
    path = ROOT / model["artifact"]
    if not path.exists():
        problems.append({"code": "model_file_missing", "detail": "model file is missing: run scripts/market.py train"})
    elif _sha256_cached(path, path.stat().st_mtime_ns) != model["artifact_sha256"]:
        problems.append({"code": "model_file_changed", "detail": "model file does not match its registered checksum"})
    return problems


@lru_cache(maxsize=256)
def _sha256_cached(path: Path, _mtime_ns: int) -> str:
    return sha256(path)


def _refuse_if(problems: list[dict]) -> None:
    if problems:
        raise ActivationError("; ".join(p["detail"] for p in problems))


def activate(model_id: str) -> dict:
    """Make a model (and its dataset) live for its country. The previous one stays in history."""
    registry = load()
    _refuse_if(activation_problems(registry, model_id))
    model = registry["models"][model_id]
    market = _market(registry, model["country"])
    if market["active_model"] and market["active_model"] != model_id:
        market["history"].append(market["active_model"])
    market.update(active_model=model_id, active_dataset=model["dataset_id"], activated_at=now())
    save(registry)
    return market


def rollback(country: str) -> dict:
    """Return to the model that was live before the current one, after the same checks."""
    registry = load()
    market = registry["markets"].get(country.upper())
    if not market or not market["history"]:
        raise ActivationError(f"no earlier model to roll back to for {country.upper()}")
    previous = market["history"][-1]
    _refuse_if(activation_problems(registry, previous))
    market["history"].pop()
    market.update(active_model=previous, active_dataset=registry["models"][previous]["dataset_id"], activated_at=now())
    save(registry)
    return market


def deactivate(country: str) -> None:
    """Close a market without deleting anything."""
    registry = load()
    market = _market(registry, country.upper())
    if market["active_model"]:
        market["history"].append(market["active_model"])
    market.update(active_model=None, active_dataset=None)
    save(registry)
