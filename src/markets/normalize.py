"""Turn the many spellings found in real listings into canonical codes.

Codes are language-neutral ("petrol", "automatic"); the frontend translates them.
Anything not recognised becomes NaN and is counted in the quality report: no guessing.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

KM_PER_MILE = 1.609344

# Order matters: the first match wins ("Petrol Plug-in Hybrid" is not "petrol").
FUEL_RULES = [
    ("plugin_hybrid", r"plug.?in|phev"),
    ("hybrid", r"hybrid|hybryd|hibrit|hibrid|e-?power|mhev|hev\b"
               r"|^(elektro|electro|elettrica|electrique|elektrisch|electric)\s*/"),   # AutoScout24: "Elektro/Benzin"
    ("lpg", r"lpg|gpl|glp|autogas|petrol \+ gas|gasoline \+ gas|bi.?fuel|sirghaz"),
    ("cng", r"cng|natural gas|gnv|methan|metano|maakaasu|erdgas|aardgas|gaz naturel|qaz$"),
    ("hydrogen", r"hydrogen|wasserstof|waterstof|wodor|vety"),
    ("electric", r"electri|elettri|elektr|sahko|listrik|strom|\bev\b|\bbev\b|^e$"),
    ("diesel", r"diesel|dizel|gasoil|gazole|solar|mazot|^d$"),
    ("ethanol", r"e85|flex|ethanol|etanol"),
    ("petrol", r"petrol|gasoline|benzin|benzyna|bensin|bensiini|essence|octane|unleaded|nafta|gasolina"
               r"|\bsuper\b|\bgas\b|^b$"),
]
GEARBOX_RULES = [
    ("automatic", r"auto|cvt|dct|dsg|tiptronic|otomat|avtomat|variator|variable|robot|reduktor|reduction|dual.?clutch|^at$|^a$"),
    ("manual", r"manu|duz|mexan|schal|geschak|^mt$|^m$"),
]
BODY_RULES = [
    ("suv", r"suv|crossover|off.?road|gelande|4 ?x ?4|terrein|fuoristrada|todoterreno"),
    ("pickup", r"pick.?up|pikap|truck|\bute\b|double cab"),
    ("wagon", r"wagon|estate|kombi|station|\bbreak\b|touring|caravan|karavan|universal|familiar"),
    ("van", r"kastenwagen|bestelwagen|bedrijfswagen|transporter|furg|fourgon|utilitaire|panel van|commercial"),
    ("minivan", r"mpv|minivan|monovol|monospace|minibus|kleinbus|people|\bvan\b|passenger van"),
    ("convertible", r"convert|[ck]abrio|roadster|spider"),
    ("coupe", r"coup|kupe|sports ?car|sportwagen"),
    ("hatchback", r"hatch|lift?back|hetcbek|liftbek|[ck]ompa[ck]t|city ?car|small ?car|kleinwagen|citadine|stadswagen|pequeno|miejskie|auta male"),
    ("sedan", r"sedan|saloon|limousine|berlin"),
]
BRAND_ALIASES = {
    "vw": "volkswagen", "volks": "volkswagen", "mercedes": "mercedes-benz", "mercedes benz": "mercedes-benz",
    "merc": "mercedes-benz", "land-rover": "land rover", "landrover": "land rover", "alfa-romeo": "alfa romeo",
    "alfa": "alfa romeo", "alfaromeo": "alfa romeo", "aston-martin": "aston martin", "chevy": "chevrolet",
    "hundai": "hyundai", "ssang yong": "ssangyong", "ssang-yong": "ssangyong", "vauxhall ": "vauxhall",
    "rolls royce": "rolls-royce", "maruti": "maruti suzuki", "mini cooper": "mini", "ds automobiles": "ds",
    "lynk&co": "lynk & co", "gwm": "great wall", "mg motor": "mg", "tofas - fiat": "tofas", "skoda ": "skoda",
}
# Brand names whose usual spelling is not simple title case.
BRAND_LABELS = {
    "bmw": "BMW", "mg": "MG", "mini": "MINI", "kia": "Kia", "gmc": "GMC", "ram": "RAM", "byd": "BYD", "ds": "DS",
    "jac": "JAC", "gac": "GAC", "baic": "BAIC", "faw": "FAW", "daf": "DAF", "dfsk": "DFSK", "dfm": "DFM", "seat": "SEAT",
    "cupra": "CUPRA", "smart": "smart", "mclaren": "McLaren", "ssangyong": "SsangYong", "kgm": "KGM", "ldv": "LDV",
    "hsv": "HSV", "tvr": "TVR", "aito": "AITO", "vgv": "VGV", "gaz": "GAZ", "uaz": "UAZ", "mercedes-benz": "Mercedes-Benz",
    "rolls-royce": "Rolls-Royce", "lynk & co": "Lynk & Co", "infiniti": "Infiniti", "citroen": "Citroën", "skoda": "Škoda",
    "xpeng": "XPENG", "nio": "NIO", "gwm": "GWM", "hdt": "HDT", "tofas": "Tofaş", "jaecoo": "JAECOO", "omoda": "OMODA",
}


# Letters Unicode does not decompose into base + accent.
NOT_DECOMPOSED = str.maketrans({"ı": "i", "ə": "a", "ß": "ss", "ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "æ": "ae", "đ": "d"})


def strip_accents(text: str) -> str:
    text = text.translate(NOT_DECOMPOSED)
    decomposed = unicodedata.normalize("NFKD", text)
    return unicodedata.normalize("NFC", "".join(c for c in decomposed if not unicodedata.combining(c)))   # NFC rebuilds Korean syllables


def norm_text(value: object) -> str | float:
    """Lowercase, no accents, single spaces. Empty and placeholder values become NaN."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    text = re.sub(r"\s+", " ", strip_accents(str(value))).strip().lower()
    return np.nan if text in ("", "nan", "none", "-", "n/a", "unknown", "unlisted", "other", "others", "undefined") else text


def map_unique(series: pd.Series, func) -> pd.Series:
    """Apply func once per distinct value (listing columns repeat the same few values)."""
    return series.map({v: func(v) for v in series.dropna().unique()})


def _classify(series: pd.Series, rules: list[tuple[str, str]]) -> pd.Series:
    def one(value: object) -> str | float:
        text = norm_text(value)
        if not isinstance(text, str):
            return np.nan
        return next((code for code, pattern in rules if re.search(pattern, text)), np.nan)
    return map_unique(series, one).astype(object)


def fuel(series: pd.Series) -> pd.Series:
    return _classify(series, FUEL_RULES)


def gearbox(series: pd.Series) -> pd.Series:
    return _classify(series, GEARBOX_RULES)


def body_type(series: pd.Series) -> pd.Series:
    return _classify(series, BODY_RULES)


def brand(series: pd.Series) -> pd.Series:
    def one(value: object) -> str | float:
        text = norm_text(value)
        return BRAND_ALIASES.get(text, text) if isinstance(text, str) else np.nan
    return map_unique(series, one).astype(object)


def text(series: pd.Series) -> pd.Series:
    return map_unique(series, norm_text).astype(object)


def number(series: pd.Series) -> pd.Series:
    """'1,234,567 EGP' / '120 000 km' / '2.0L' -> float. A comma or a space groups thousands."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)

    def one(value: object) -> float:
        match = re.search(r"\d[\d,\s\u00a0\u202f]*(?:\.\d+)?", str(value))
        if not match:
            return np.nan
        return float(re.sub(r"[,\s\u00a0\u202f]", "", match.group()))
    return pd.to_numeric(map_unique(series, one), errors="coerce")


def number_range_midpoint(series: pd.Series) -> pd.Series:
    """'20 000 - 24 999' -> 22499.5; a single number is returned as is."""
    def one(value: object) -> float:
        parts = [float(re.sub(r"\D", "", p)) for p in re.split(r"\s[-–]\s", str(value)) if re.search(r"\d", p)]
        return float(np.mean(parts)) if parts else np.nan
    return pd.to_numeric(map_unique(series, one), errors="coerce")


def engine_cc(series: pd.Series) -> pd.Series:
    """Litres or cc -> cc. Values outside 500-8500 cc are treated as not given."""
    values = number(series)
    values = values.where(values >= 20, values * 1000)
    return values.where(values.between(500, 8500))


def miles_to_km(miles: pd.Series | float):
    return miles * KM_PER_MILE


def brand_label(code: str) -> str:
    """How a brand is normally written. Brand names are never translated."""
    return BRAND_LABELS.get(code) or re.sub(r"(^|[\s-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), code)


# --- Helpers for sources that need a lookup --------------------------------------------------

TWO_WORD_BRANDS = ("alfa romeo", "aston martin", "land rover", "mercedes benz", "great wall", "rolls royce", "range rover")
# Pakistani titles read "<brand> <model> <trim> <year>"; these models are two words long.
TWO_WORD_MODELS = ("land cruiser", "wagon r", "corolla cross", "santa fe", "grand starex", "n wgn", "n box", "every wagon",
                   "corolla axio", "corolla fielder", "town ace", "hr v", "br v", "cr v", "oshan x7", "tiggo 8", "tiggo 4")


def split_brand_model(names: pd.Series, first_word_only: bool = False) -> tuple[pd.Series, pd.Series]:
    """'Alfa Romeo 147' -> ('alfa romeo', '147'). Used when a source has one combined column.

    first_word_only keeps just the model name and drops the trim words after it.
    """
    def one(value: object) -> tuple:
        words = norm_text(value)
        if not isinstance(words, str):
            return (np.nan, np.nan)
        words = words.replace("-", " ") if words.startswith(("mercedes-", "rolls-")) else words
        size = 2 if words.startswith(TWO_WORD_BRANDS) else 1
        parts = words.split(" ")
        brand_name, rest = " ".join(parts[:size]), " ".join(parts[size:])
        if first_word_only and rest:
            rest = next((m for m in TWO_WORD_MODELS if rest.startswith(m)), rest.split(" ")[0])
        return (BRAND_ALIASES.get(brand_name, brand_name), rest or np.nan)

    table = {v: one(v) for v in names.dropna().unique()}
    return (names.map({k: v[0] for k, v in table.items()}).astype(object),
            names.map({k: v[1] for k, v in table.items()}).astype(object))


def us_state(zip_codes: pd.Series) -> pd.Series:
    """US ZIP code -> state name, from the GeoNames ZIP3 table (scripts/build_us_states.py)."""
    path = Path(__file__).resolve().parents[2] / "data" / "reference" / "us_zip3_state.json"
    table = json.loads(path.read_text(encoding="utf-8"))["zip3_to_state"]
    return zip_codes.astype(str).str.zfill(5).str[:3].map(table).astype(object)
