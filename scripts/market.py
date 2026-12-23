"""Command line for the country markets. Run from the repo root.

python scripts/market.py ingest IT            download, clean, check and register the dataset(s) of a country
python scripts/market.py ingest all --cache D keep/reuse the original downloads in folder D
python scripts/market.py ingest-algeria F.csv --snapshot D --upstream NAME --permission TEXT
python scripts/market.py train IT             train, validate and register a model for the country's dataset
python scripts/market.py activate <model id>  make a validated model live
python scripts/market.py rollback IT          return to the previous live model
python scripts/market.py deactivate IT        close a market (nothing is deleted)
python scripts/market.py status               one line per market
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

THREADS = 4        # per training process
os.environ.setdefault("OMP_NUM_THREADS", str(THREADS))      # must be set before scikit-learn is imported

from src.markets import registry  # noqa: E402
from src.markets.pipeline import fetch, ingest, load_clean  # noqa: E402
from src.markets.sources import SOURCES, for_country  # noqa: E402

WORKERS = 4        # each worker loads one country; four fit comfortably in 16 GB of memory


def selected(countries: list[str]) -> list:
    if countries == ["all"]:
        return list(SOURCES.values())
    found = [s for c in countries for s in for_country(c)]
    if not found:
        sys.exit(f"No source defined for {' '.join(countries)}. See docs/dataset-acquisition-guide.md")
    return found


def _ingest(source_id: str, path: Path) -> dict:
    return ingest(SOURCES[source_id], path)


def cmd_ingest(args: argparse.Namespace) -> int:
    failed = 0
    with tempfile.TemporaryDirectory() as tmp:          # without --cache the originals are deleted afterwards
        cache = Path(args.cache) if args.cache else Path(tmp)
        paths = {s.id: fetch(s, cache) for s in selected(args.countries)}
        with ProcessPoolExecutor(min(WORKERS, len(paths))) as pool:
            jobs = {pool.submit(_ingest, sid, path): sid for sid, path in paths.items()}
            for job in as_completed(jobs):
                try:
                    entry = job.result()
                except Exception as exc:                 # one bad file must not stop the others
                    failed += 1
                    print(f"{jobs[job]}: ERROR {type(exc).__name__}: {exc}", flush=True)
                    continue
                registry.add_dataset(entry)
                bad = [f"{c['check']}={c['value']} (need {c['required']})" for c in entry["quality"]["checks"] if not c["passed"]]
                print(f"{entry['id']}: {entry['raw_rows']:,} -> {entry['clean_rows']:,} rows  "
                      f"{'quality ok' if not bad else 'FAILED ' + ', '.join(bad)}", flush=True)
    return 1 if failed else 0


def cmd_ingest_algeria(args: argparse.Namespace) -> int:
    import pandas as pd

    from scripts.make_fake_data import CARS
    from src.markets.sources import algeria_source, refuse_synthetic

    refuse_synthetic(pd.read_csv(args.file, usecols=["brand", "model"], encoding="utf-8-sig"), {(brand, model) for brand, model, *_ in CARS})
    entry = ingest(algeria_source(args.snapshot, args.upstream, args.permission), Path(args.file))
    registry.add_dataset(entry)
    print(f"{entry['id']}: {entry['clean_rows']:,} rows, quality {'ok' if entry['quality']['passed'] else 'FAILED'}. Next: python scripts/market.py train DZ")
    return 0


def _train(dataset: dict, model_id: str) -> tuple[dict, dict]:
    """Runs in its own process. Returns (registry entry, report)."""
    from src.markets.training import train

    labels = json.loads((registry.ROOT / dataset["report"]).read_text(encoding="utf-8"))["labels"]
    artifact = registry.ROOT / "models" / "markets" / dataset["country"] / f"{model_id}.joblib"
    report = train(dataset, load_clean(dataset), labels, model_id, registry.now(), artifact, THREADS)
    path = registry.ROOT / "reports" / "markets" / dataset["country"] / f"{model_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    entry = {"id": model_id, **{k: report[k] for k in ("country", "currency", "dataset_id", "dataset_version", "algorithm", "trained_at",
                                                       "fields", "features", "metrics", "interval", "essentials", "validation")},
             "clean_sha256": dataset["clean_sha256"], "test_rows": report["rows"]["test"], "artifact": registry.rel(artifact), "artifact_sha256": registry.sha256(artifact),
             "report": registry.rel(path)}
    return entry, report


def cmd_train(args: argparse.Namespace) -> int:
    known = registry.load()
    datasets = [d for d in known["datasets"].values() if args.countries == ["all"] or d["country"] in [c.upper() for c in args.countries]]
    if not datasets:
        sys.exit("No registered dataset for that country: run `ingest` first.")
    failed = 0
    with ProcessPoolExecutor(min(args.workers, len(datasets))) as pool:
        jobs = {}
        for d in datasets:
            if not d["quality"]["passed"]:
                print(f"{d['id']}: skipped, the dataset failed its quality checks", flush=True)
                continue
            number = 1 + sum(m["dataset_id"] == d["id"] for m in known["models"].values())
            jobs[pool.submit(_train, d, f"{d['id']}-m{number}")] = d["id"]
        for job in as_completed(jobs):
            try:
                entry, report = job.result()
            except Exception as exc:                     # one failed market must not stop the others
                failed += 1
                print(f"{jobs[job]}: ERROR {type(exc).__name__}: {exc}", flush=True)
                continue
            registry.add_model(entry)
            m, bad = entry["metrics"], [f"{c['check']}={c['value']}" for c in entry["validation"]["checks"] if not c["passed"]]
            print(f"{entry['id']}: {entry['algorithm']} MAE {m['mae']:,.0f} {entry['currency']}, median error {m['median_ape_pct']}%, "
                  f"R2 {m['r2']}, coverage {entry['interval']['coverage_test']:.1%}  {'VALID' if not bad else 'FAILED ' + ', '.join(bad)}", flush=True)
            if args.activate and not bad:
                registry.activate(entry["id"])
    return 1 if failed else 0


def cmd_change(args: argparse.Namespace) -> int:
    """activate, rollback and deactivate."""
    try:
        getattr(registry, args.command)(args.target)
    except registry.ActivationError as exc:
        print(f"Refused: {exc}")
        return 1
    print(f"{args.command} {args.target}: done")
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    from src.markets.service import market_list

    for m in market_list():
        why = "" if m["status"] == "available" else ", ".join(r["code"] for r in m["reasons"])
        print(f"{m['code']}  {m['status']:<24} {m.get('as_of', ''):<8} {why}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("ingest")
    p.add_argument("countries", nargs="+")
    p.add_argument("--cache", help="folder for the original downloads (default: temporary)")
    p.set_defaults(func=cmd_ingest)
    p = sub.add_parser("ingest-algeria")
    p.add_argument("file", help="CSV with brand, model, year, mileage, fuel, gearbox, engine, price, wilaya, listing_date")
    p.add_argument("--snapshot", required=True, help="date the ads were collected, YYYY-MM-DD")
    p.add_argument("--upstream", required=True, help="where the ads come from")
    p.add_argument("--permission", required=True, help="the written permission: who gave it, and when")
    p.set_defaults(func=cmd_ingest_algeria)
    p = sub.add_parser("train")
    p.add_argument("countries", nargs="+")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--activate", action="store_true", help="make each model live if, and only if, it passes validation")
    p.set_defaults(func=cmd_train)
    for name in ("activate", "rollback", "deactivate"):
        p = sub.add_parser(name)
        p.add_argument("target", help="model id" if name == "activate" else "country code")
        p.set_defaults(func=cmd_change)
    sub.add_parser("status").set_defaults(func=cmd_status)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
