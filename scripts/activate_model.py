"""Activate a candidate model (or roll back to a previously archived one).

Requires --confirm. Prints the candidate's metrics next to the currently
active model's metrics so you can compare before switching. The old active
model is moved to models/archive/, never deleted, so rollback is always
just running this script again with an archived path.

Usage:
    python scripts/activate_model.py --model models/candidates/cardekho_v1_<ts>.joblib --confirm
    python scripts/activate_model.py --model models/archive/model_2026-12-07.joblib --confirm  # rollback
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

from src import model_ops  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", required=True, type=Path)
    p.add_argument("--confirm", action="store_true")
    args = p.parse_args()
    model_path = (ROOT / args.model) if not args.model.is_absolute() else args.model

    if not model_path.exists():
        sys.exit(f"No such file: {model_path}")
    print(f"Candidate: {model_ops.describe(joblib.load(model_path))}")

    current = model_ops.load_current()
    print(f"Current:   {model_ops.describe(current) if current else '(no active model yet)'}")

    if not args.confirm:
        print("Dry run only — re-run with --confirm to activate.")
        return

    result = model_ops.activate(model_path)
    if result["previous"]:
        print(f"Archived previous model (dataset={result['previous']['dataset_id']}, "
              f"version={result['previous']['version']}) to models/archive/")
    print(f"Activated {model_path.relative_to(ROOT)} as {result['activated_path']}. "
          f"Restart the API to pick it up.")


if __name__ == "__main__":
    main()
