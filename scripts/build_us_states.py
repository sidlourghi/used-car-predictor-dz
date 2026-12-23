"""Build data/reference/us_zip3_state.json: first three ZIP digits -> US state name.

Source: GeoNames postal codes (CC BY 4.0), https://download.geonames.org/export/zip/US.zip
Usage:  python scripts/build_us_states.py
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pandas as pd
import requests

OUT = Path(__file__).resolve().parents[1] / "data" / "reference" / "us_zip3_state.json"
URL = "https://download.geonames.org/export/zip/US.zip"


def main() -> None:
    archive = zipfile.ZipFile(io.BytesIO(requests.get(URL, timeout=60).content))
    df = pd.read_csv(archive.open("US.txt"), sep="\t", header=None, dtype=str, usecols=[1, 3], names=["zip", "state"])
    df = df.dropna()
    majority = df.groupby(df["zip"].str[:3])["state"].agg(lambda s: s.value_counts().index[0])
    data = {"_source": f"{URL} (GeoNames, CC BY 4.0)", "zip3_to_state": majority.to_dict()}
    OUT.write_text(json.dumps(data, indent=0), encoding="utf-8")
    print(f"{len(majority)} ZIP3 prefixes, {majority.nunique()} states/territories -> {OUT.name}")


if __name__ == "__main__":
    main()
