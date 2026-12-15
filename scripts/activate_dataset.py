"""Activate a dataset version (or roll back to a previously archived one).

Requires --confirm. Prints a before/after summary; never deletes anything,
the previously active version is kept with status "archived".

Usage: python scripts/activate_dataset.py --id cardekho_v1 --confirm
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

from src.data import registry  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--id", required=True)
    p.add_argument("--confirm", action="store_true", help="required, otherwise this is a dry run")
    args = p.parse_args()

    reg = registry.load()
    if args.id not in reg["datasets"]:
        print(f"No such dataset '{args.id}'. Known: {list(reg['datasets'])}")
        sys.exit(1)

    old_id, old = registry.get_active()
    new = reg["datasets"][args.id]
    print(f"Current active: {old_id or '(none)'} "
          f"({old['country']}/{old['currency']}, {old['n_rows']} rows)" if old else "Current active: (none)")
    print(f"Requested:      {args.id} ({new['country']}/{new['currency']}, {new['n_rows']} rows)")

    if not args.confirm:
        print("Dry run only — re-run with --confirm to activate.")
        return

    registry.set_active(args.id)
    print(f"Activated '{args.id}'."
          + (f" '{old_id}' is now archived (not deleted)." if old_id else ""))


if __name__ == "__main__":
    main()
