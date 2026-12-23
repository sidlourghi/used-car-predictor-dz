"""Build data/reference/countries.json and frontend/assets/flags/ from maintained sources.

Nothing in countries.json is typed by hand. Sources:
  - ISO 3166-1 code list ... datasets/country-codes (ODC-PDDL)
  - names, currencies ...... Unicode CLDR (Unicode License v3)
  - minor units ............ ISO 4217 "list one", published by SIX, the ISO maintenance agency
  - flags .................. flag-icons (MIT)

Usage:
    python scripts/build_country_metadata.py                  # downloads the sources
    python scripts/build_country_metadata.py --cache some/dir # re-uses files already there
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "data" / "reference" / "countries.json"
FLAGS_DIR = ROOT / "frontend" / "assets" / "flags"
LANGUAGES = ["en", "ar", "fr", "es", "it", "de"]

CLDR = "https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json"
SOURCES = {
    "country-codes.csv": "https://raw.githubusercontent.com/datasets/country-codes/main/data/country-codes.csv",
    "iso4217.xml": "https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml",
    "currencyData.json": f"{CLDR}/cldr-core/supplemental/currencyData.json",
    "unitPref.json": f"{CLDR}/cldr-core/supplemental/unitPreferenceData.json",
    "version.json": f"{CLDR}/cldr-core/package.json",
    **{f"terr_{lang}.json": f"{CLDR}/cldr-localenames-full/main/{lang}/territories.json" for lang in LANGUAGES},
    **{f"cur_{lang}.json": f"{CLDR}/cldr-numbers-full/main/{lang}/currencies.json" for lang in LANGUAGES},
}
# English CLDR only has the bare ISO code for these; CLDR's own fr-DZ and fr-TN
# locales use the abbreviations people actually write.
LOCAL_SYMBOLS = {"DZD": "DA", "TND": "DT"}
# Where CLDR also has a shorter, more familiar form of a long name.
USE_SHORT_NAME = {"HK", "MO", "PS", "MM"}


def fetch(cache: Path) -> None:
    """Download any source file not already in the cache directory."""
    cache.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        if not (cache / name).exists():
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            (cache / name).write_bytes(r.content)
    if not (cache / "flags.tgz").exists():
        tarball = requests.get("https://registry.npmjs.org/flag-icons/latest", timeout=60).json()["dist"]["tarball"]
        (cache / "flags.tgz").write_bytes(requests.get(tarball, timeout=120).content)


def current_currency(entries: list[dict]) -> str | None:
    """First currency CLDR lists as legal tender with no end date (CLDR orders by preference)."""
    for entry in entries:
        for code, info in entry.items():
            if "_to" not in info and info.get("_tender") != "false" and "_from" in info:
                return code
    return None


def build(cache: Path) -> dict:
    def load(name: str) -> dict:
        return json.loads((cache / name).read_text(encoding="utf-8"))

    regions = load("currencyData.json")["supplemental"]["currencyData"]["region"]
    road = load("unitPref.json")["supplemental"]["unitPreferenceData"]["length"]["road"]
    names = {lang: load(f"terr_{lang}.json")["main"][lang]["localeDisplayNames"]["territories"] for lang in LANGUAGES}
    money = {lang: load(f"cur_{lang}.json")["main"][lang]["numbers"]["currencies"] for lang in LANGUAGES}

    iso_root = ET.parse(cache / "iso4217.xml").getroot()
    minor_units = {}
    for entry in iso_root.iter("CcyNtry"):
        units = entry.findtext("CcyMnrUnts")
        if entry.findtext("Ccy") and units and units.isdigit():
            minor_units[entry.findtext("Ccy")] = int(units)

    countries, used = [], set()
    with (cache / "country-codes.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = row["ISO3166-1-Alpha-2"]
            currency = current_currency(regions.get(code, []))
            if currency:
                used.add(currency)
            unit = "mi" if any(u["unit"] == "mile" for u in road.get(code, [])) else "km"
            countries.append({
                "code": code, "alpha3": row["ISO3166-1-Alpha-3"],
                "numeric": row["ISO3166-1-numeric"].zfill(3),
                "names": {lang: (names[lang].get(f"{code}-alt-short") if code in USE_SHORT_NAME else None)
                          or names[lang][code] for lang in LANGUAGES},
                "currency": currency, "distance_unit": unit,
            })

    currencies = {}
    for code in sorted(used):
        en = money["en"][code]
        currencies[code] = {
            "symbol": LOCAL_SYMBOLS.get(code) or en.get("symbol-alt-narrow") or en.get("symbol") or code,
            "minor_units": minor_units[code],   # KeyError here = CLDR and ISO 4217 disagree; investigate
            "names": {lang: money[lang][code]["displayName"] for lang in LANGUAGES},
        }
    return {
        "_meta": {
            "generated_by": "scripts/build_country_metadata.py",
            "iso_3166_1": "https://github.com/datasets/country-codes (ODC-PDDL)",
            "cldr_version": load("version.json")["version"],
            "iso_4217_published": iso_root.attrib["Pblshd"],
            "flags": "https://github.com/lipis/flag-icons (MIT)",
        },
        "countries": sorted(countries, key=lambda c: c["names"]["en"]),
        "currencies": currencies,
    }


def copy_flags(cache: Path, codes: list[str]) -> None:
    """Bundle one SVG per country. Emoji flags are not an option: Windows does not render them."""
    FLAGS_DIR.mkdir(parents=True, exist_ok=True)
    with tarfile.open(cache / "flags.tgz") as tar:
        for code in codes:
            data = tar.extractfile(f"package/flags/4x3/{code.lower()}.svg").read()
            (FLAGS_DIR / f"{code.lower()}.svg").write_bytes(data)
        (FLAGS_DIR / "LICENSE.txt").write_bytes(tar.extractfile("package/LICENSE").read())


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=None)
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        cache = args.cache or Path(tmp)
        fetch(cache)
        data = build(cache)
        copy_flags(cache, [c["code"] for c in data["countries"]])
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out = io.StringIO()
    json.dump(data, out, ensure_ascii=False, indent=1)
    OUT_PATH.write_text(out.getvalue() + "\n", encoding="utf-8")
    print(f"{len(data['countries'])} countries, {len(data['currencies'])} currencies -> {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
