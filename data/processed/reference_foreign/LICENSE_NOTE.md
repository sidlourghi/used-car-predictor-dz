# License note — CarDekho reference dataset and its (future) derivative

**Status: no derivative file exists in this directory yet.** This note documents the license
terms that will apply once one is produced — don't read the rest of this file as describing a
file that is currently here.

The raw file (`data/raw/reference_foreign/car_details_v3.csv`) is distributed under the
**Open Database License (ODbL) v1.0**: https://opendatacommons.org/licenses/odbl/1-0/

ODbL explicitly permits copying, distributing, and producing derivative databases, subject to:

- **Attribution** — this project attributes the data to "Vehicle dataset" by nehalbirla on
  Kaggle, originally sourced from CarDekho.com. See `data/raw/reference_foreign/SOURCE.md`.
- **Share-alike** (§4.4) — a derivative database built from ODbL-licensed data must itself be
  released under ODbL. If a `cardekho_clean.csv` is produced in this directory (cleaned,
  renamed, re-typed columns from the raw file), it would be such a derivative and would therefore
  be **also licensed under ODbL v1.0**, with the same attribution requirement.

This note should travel with that derivative file once it exists, for exactly that reason —
anyone redistributing `cardekho_clean.csv` on its own would still owe the same attribution and
share-alike terms.
