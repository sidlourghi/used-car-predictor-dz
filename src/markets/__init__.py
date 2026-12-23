"""Multi-market layer: one country = one dataset + one model, never shared.

countries.py  ISO 3166-1 / ISO 4217 metadata (generated file, read-only)
currency.py   rounding and minor units
normalize.py  text -> canonical brand / fuel / gearbox / body codes, numbers, units
sources.py    where each real dataset comes from, its licence, and its adapter
pipeline.py   raw extract -> clean table -> quality report
policy.py     every threshold a dataset or model has to pass, in one place
registry.py   data/markets/registry.json: datasets, models, activation, rollback
training.py   model comparison, calibrated intervals, evaluation
service.py    availability status, strict checks, prediction
"""
