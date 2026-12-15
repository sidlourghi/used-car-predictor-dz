# Source of `car_details_v3.csv`

- **Original dataset:** "Vehicle dataset" by nehalbirla on Kaggle —
  https://www.kaggle.com/datasets/nehalbirla/vehicle-dataset-from-cardekho
  (file `Car details v3.csv`), originally scraped from CarDekho.com (India).
- **Retrieved from (mirror, no authentication needed):**
  https://raw.githubusercontent.com/imanishshahu/Car-Price-Prediction/main/Car%20details%20v3.csv
- **Retrieved on:** 2026-12-07
- **License:** ODbL v1.0 (Open Database License) — see `../../processed/reference_foreign/LICENSE_NOTE.md`
  for the attribution and share-alike terms that apply to this file and its cleaned derivative.
- **Row count at retrieval:** 3,400 data rows (verify with `wc -l` if this file is ever refreshed
  from the mirror, since it's a third party's copy, not Kaggle's own hosting).
- **Why this file, not `CAR DETAILS FROM CAR DEKHO.csv`:** the same Kaggle dataset ships several
  file variants; `v3` is the only one with an `engine` (cc) column, which this project's feature
  set needs (`engine_cc`). See `data/DATA_CARD.md` for the full column mapping.
