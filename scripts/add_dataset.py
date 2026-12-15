"""Add a new dataset version: clean, validate, write a report, register as a candidate.

Never activates the dataset — see scripts/activate_dataset.py for that.

Usage:
    python scripts/add_dataset.py --source cardekho --id cardekho_v1 \\
        --raw data/raw/reference_foreign/car_details_v3.csv \\
        --out data/processed/reference_foreign/cardekho_clean.csv

    python scripts/add_dataset.py --source algeria --id algeria_v1 \\
        --raw data/raw/listings_raw.csv --out data/processed/listings_clean.csv

    python scripts/add_dataset.py --source generic --id my_dataset \\
        --raw path/to/file.csv --out data/processed/uploads/my_dataset_clean.csv \\
        --country France --currency EUR --mileage-unit km \\
        --mapping '{"make": "brand", "car_model": "model", "kilometers": "mileage_km"}'
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))

from src.data.ingest import finalize_dataset, ingest_generic  # noqa: E402
from src.data.sources import cardekho  # noqa: E402
from src.data.validate import validate  # noqa: E402


def load_for_source(args) -> tuple:
    """Returns (clean_df, report, country, currency)."""
    if args.source == "cardekho":
        df, country, currency = cardekho.load_raw(args.raw), cardekho.COUNTRY, cardekho.CURRENCY
        clean_df, report = validate(df, country=country, currency=currency)
        return clean_df, report, country, currency
    if args.source == "algeria":
        from src.clean import clean  # Algeria-specific parsing, reused as-is
        import pandas as pd
        raw = pd.read_csv(args.raw)
        df = clean(raw, verbose=False).rename(columns={"price_dzd": "price"})
        clean_df, report = validate(df, country="Algeria", currency="DZD")
        return clean_df, report, "Algeria", "DZD"
    if args.source == "generic":
        if not (args.country and args.currency and args.mapping):
            sys.exit("--source generic requires --country, --currency and --mapping")
        mapping = json.loads(args.mapping)
        clean_df, report = ingest_generic(args.raw, mapping, args.country, args.currency,
                                          mileage_unit=args.mileage_unit)
        return clean_df, report, args.country, args.currency
    raise ValueError(f"unknown source: {args.source}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True, choices=["cardekho", "algeria", "generic"])
    p.add_argument("--id", required=True, help="dataset id to register, e.g. cardekho_v1")
    p.add_argument("--raw", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path, help="where to write the cleaned CSV")
    p.add_argument("--country", default=None, help="required for --source generic")
    p.add_argument("--currency", default=None, help="required for --source generic")
    p.add_argument("--mileage-unit", default="km", choices=["km", "miles"])
    p.add_argument("--mapping", default=None, help='JSON {"raw_col": "standard_col"}, for --source generic')
    args = p.parse_args()
    args.raw = (ROOT / args.raw).resolve() if not args.raw.is_absolute() else args.raw
    args.out = (ROOT / args.out).resolve() if not args.out.is_absolute() else args.out

    clean_df, report, country, currency = load_for_source(args)

    if report.get("errors"):
        print("Validation FAILED:", report["errors"])
        sys.exit(1)

    result = finalize_dataset(args.id, source=args.source, country=country, currency=currency,
                              clean_df=clean_df, report=report, raw_path=args.raw, out_path=args.out)

    print(f"Added dataset '{args.id}' as a candidate ({country}/{currency}, {len(clean_df)} valid rows "
          f"of {report['total_rows']}, {report['invalid_rows']} dropped, {report['duplicate_rows']} duplicates).")
    print(f"Clean data:  {args.out.relative_to(ROOT)}")
    print(f"Report:      {result['report_path'].relative_to(ROOT)}")
    print("Not active yet. Run scripts/activate_dataset.py to activate it.")


if __name__ == "__main__":
    main()
