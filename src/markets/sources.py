"""Where every market's real data comes from, and how its columns are read.

One `Source` = one country's dataset version. An adapter only translates columns and
units; filtering, de-duplication and the quality rules are shared (pipeline.py).

Privacy: `columns` is a whitelist. Seller names, phone numbers,
addresses, VINs, photos and free text are never read from the original file.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src import clean as dz
from src.markets import normalize as nz
from src.markets.policy import OWNER_PERMISSION

AMA_NOTE = ("Published by AutoMarketAPI (KTHESAT STUDIO) as CC BY 4.0 on Hugging Face and as "
            "CC BY-NC-SA 4.0 on Kaggle. The stricter terms are applied here.")


@dataclass(frozen=True)
class Source:
    id: str
    country: str
    version: str                       # snapshot month, YYYY-MM
    title: str
    publisher: str
    landing_url: str
    download: dict                     # {"kind": "kaggle", "ref", "file"} or {"kind": "url", "url"}
    licence: str                       # SPDX id; must be in policy.ALLOWED_LICENCES
    upstream: str                      # marketplace(s) the publisher collected the ads from
    snapshot_date: str                 # YYYY-MM-DD, used for freshness and "prices as of"
    snapshot_basis: str                # how that date is known
    currency: str                      # currency the ads are priced in
    columns: list[str]
    adapter: Callable[[pd.DataFrame], pd.DataFrame]
    price_bounds: tuple[float, float]  # plausible asking prices, in `currency`
    region_kind: str | None = None     # "state", "county", ... or None if the source has no region
    row_filter: Callable[[pd.DataFrame], pd.DataFrame] | None = None   # applied while extracting
    licence_note: str = ""
    mileage_is_range: bool = False     # the source gives "20 000 - 24 999", so equal mileage says nothing
    limitations: list[str] = field(default_factory=list)


def _frame(raw: pd.DataFrame, **cols) -> pd.DataFrame:
    """Assemble the standard columns, keeping source_row so each row traces back to the raw file."""
    out = pd.DataFrame({"source_row": raw["source_row"], **cols}, index=raw.index)
    for col in ("fuel", "gearbox", "engine_cc", "power_hp", "body_type", "region", "trim", "listing_date"):
        if col not in out:
            out[col] = np.nan
    return out


# --- AutoMarketAPI files (GB, US, CH, FI, PL and the euro-area countries) --------------------

def _ama_eu(raw: pd.DataFrame) -> pd.DataFrame:
    # model_group ("3 Series") is comparable across portals; "320" / "M340" is not. power_hp keeps the variant.
    model = raw["model_group"].where(nz.text(raw["model_group"]).notna(), raw["model"])
    return _frame(raw, brand=nz.brand(raw["make"]), model=nz.text(model), year=nz.number(raw["reg_year"]),
                  mileage_km=nz.number(raw["mileage_km"]), fuel=nz.fuel(raw["fuel"]), gearbox=nz.gearbox(raw["transmission"]),
                  power_hp=nz.number(raw["power_hp"]), body_type=nz.body_type(raw["body_type"]),
                  price=nz.number(raw["price_eur"]), listing_date=raw["last_verified_at"], raw_model=model)


def _ama_eu_source(code: str, name: str) -> Source:
    return Source(
        id=f"{code.lower()}_automarketapi_2026_10", country=code, version="2026-10",
        title=f"European Used Car Market (2M+ listings): {name} rows",
        publisher="AutoMarketAPI (KTHESAT STUDIO)",
        landing_url="https://huggingface.co/datasets/KTHESAT/european-used-car-market-2m-listings",
        download={"kind": "url", "url": "https://huggingface.co/datasets/KTHESAT/european-used-car-market-2m-listings/resolve/main/data/train-00000-of-00001.parquet"},
        licence="CC-BY-NC-SA-4.0", upstream="AutoScout24", snapshot_date="2026-10-15",
        snapshot_basis="latest last_verified_at in the file", currency="EUR",
        columns=["id", "source_site", "seller_country", "make", "model", "model_group", "price_eur", "mileage_km",
                 "reg_year", "power_hp", "fuel", "transmission", "body_type", "last_verified_at"],
        # One portal only: mobile.de calls a model "320" where AutoScout24 says "3 Series",
        # so mixing them would split the same car into two.
        row_filter=lambda df: df[(df["seller_country"] == code) & (df["source_site"] == "autoscout")], adapter=_ama_eu, price_bounds=(500, 500_000),
        limitations=["No region and no engine size in the source.", "Dealer listings dominate; private sales are under-represented."])


def _gb(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[raw["condition"] == "Used"]
    return _frame(raw, brand=nz.brand(raw["make"]), model=nz.text(raw["model"]), year=nz.number(raw["reg_year"]),
                  mileage_km=nz.miles_to_km(nz.number(raw["mileage_miles"])), fuel=nz.fuel(raw["fuel"]),
                  gearbox=nz.gearbox(raw["transmission"]), power_hp=nz.number(raw["power_hp"]),
                  body_type=nz.body_type(raw["body_type"]), region=nz.text(raw["seller_county"]),
                  price=nz.number(raw["price_gbp"]), listing_date=raw["first_seen_at"], raw_model=raw["model"],
                  raw_region=raw["seller_county"])


def _us(raw: pd.DataFrame) -> pd.DataFrame:
    return _frame(raw, brand=nz.brand(raw["make"]), model=nz.text(raw["model"]), year=nz.number(raw["year"]),
                  mileage_km=nz.miles_to_km(nz.number(raw["mileage_miles"])), fuel=nz.fuel(raw["fuel"]),
                  body_type=nz.body_type(raw["body_type"]), region=nz.us_state(raw["seller_zip"]), trim=nz.text(raw["trim"]),
                  price=nz.number(raw["price_usd"]), listing_date=raw["first_seen_at"], raw_model=raw["model"],
                  raw_trim=raw["trim"])


def _ch(raw: pd.DataFrame) -> pd.DataFrame:
    return _frame(raw, brand=nz.brand(raw["make"]), model=nz.text(raw["model"]), year=nz.number(raw["first_reg_year"]),
                  mileage_km=nz.number(raw["mileage"]), engine_cc=nz.engine_cc(raw["engine_ccm"]),
                  power_hp=nz.number(raw["power_hp"]), region=nz.text(raw["canton"]), price=nz.number(raw["price"]),
                  listing_date=raw["last_seen"], raw_model=raw["model"], raw_region=raw["canton"])


def _fi(raw: pd.DataFrame) -> pd.DataFrame:
    model = raw["model_group"].where(nz.text(raw["model_group"]).notna(), raw["model"])
    return _frame(raw, brand=nz.brand(raw["make"]), model=nz.text(model), year=nz.number(raw["reg_year"]),
                  mileage_km=nz.number(raw["mileage_km"]), fuel=nz.fuel(raw["fuel_raw"]),
                  gearbox=nz.gearbox(raw["transmission_raw"]), power_hp=nz.number(raw["power_hp"]),
                  body_type=nz.body_type(raw["body_type_raw"]), price=nz.number(raw["price_eur"]),
                  listing_date=raw["last_verified_at"], raw_model=model)


def _pl(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[raw["currency"] == "PLN"]     # a few ads are priced in EUR; converting them would invent a price
    return _frame(raw, brand=nz.brand(raw["make"]), model=nz.text(raw["model"]), year=nz.number(raw["year"]),
                  mileage_km=nz.number(raw["mileage_km"]), fuel=nz.fuel(raw["fuel_type"]),
                  gearbox=nz.gearbox(raw["transmission"]), engine_cc=nz.engine_cc(raw["engine_capacity"]),
                  power_hp=nz.number(raw["power_hp"]), body_type=nz.body_type(raw["body_type"]),
                  region=nz.text(raw["region"]), price=nz.number(raw["price_pln"]), listing_date=raw["updated_at"],
                  raw_model=raw["model"], raw_region=raw["region"])


# --- Kaggle / Zenodo files --------------------------------------------------------------------

def _tr(raw: pd.DataFrame) -> pd.DataFrame:
    return _frame(raw, brand=nz.brand(raw["marka"]), model=nz.text(raw["seri"]), year=nz.number(raw["yil"]),
                  mileage_km=nz.number(raw["kilometre"]), fuel=nz.fuel(raw["yakit_tipi"]),
                  gearbox=nz.gearbox(raw["vites_tipi"]), engine_cc=nz.engine_cc(raw["motor_hacmi"]),
                  power_hp=nz.number(raw["motor_gucu"]), body_type=nz.body_type(raw["kasa_tipi"]),
                  region=nz.text(raw["konum"]), price=nz.number(raw["fiyat"]), raw_model=raw["seri"],
                  raw_region=raw["konum"].astype(str).str.strip())


EGYPT_GOVERNORATES = ["cairo", "giza", "alexandria", "qalyubia", "sharqia", "dakahlia", "gharbia", "monufia", "beheira",
                      "kafr el-sheikh", "damietta", "port said", "ismailia", "suez", "fayoum", "beni suef", "minya",
                      "asyut", "sohag", "qena", "luxor", "aswan", "red sea", "matrouh", "north sinai", "south sinai"]
EGYPT_AREAS = {"october": "giza", "zayed": "giza", "haram": "giza", "faisal": "giza", "dokki": "giza", "mohandes": "giza",
               "nasr city": "cairo", "heliopolis": "cairo", "maadi": "cairo", "tagamo": "cairo", "obour": "qalyubia",
               "10th of ramadan": "sharqia", "tanta": "gharbia", "mansoura": "dakahlia", "zagazig": "sharqia",
               "menoufia": "monufia", "hurghada": "red sea", "assiut": "asyut", "damanhour": "beheira"}


def _egypt_region(value: str) -> str | float:
    text = nz.norm_text(value)
    if not isinstance(text, str):
        return np.nan
    return (next((g for g in EGYPT_GOVERNORATES if g in text), None)
            or next((g for area, g in EGYPT_AREAS.items() if area in text), np.nan))


def _egypt_model(value: str) -> str | float:
    """The three portals write one car three ways: 'C 180' / 'C180', '320i' / '320'."""
    text = nz.norm_text(value)
    if not isinstance(text, str):
        return np.nan
    return re.sub(r"^([a-z]{1,3}) (\d{3})\b", r"\1\2", re.sub(r"^(\d{3})i\b", r"\1", text))


def _eg(raw: pd.DataFrame) -> pd.DataFrame:
    return _frame(raw, brand=nz.brand(raw["brand"]), model=nz.map_unique(raw["model"], _egypt_model).astype(object), year=nz.number(raw["year"]),
                  mileage_km=nz.number(raw["mileage_km"]), fuel=nz.fuel(raw["fuel"]), gearbox=nz.gearbox(raw["transmission"]),
                  region=nz.map_unique(raw["location"], _egypt_region), price=nz.number(raw["price_egp"]),
                  listing_date=raw["scraped_at"], raw_model=raw["model"])


def _ma(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[~raw["etat"].isin(["Neuf", "Endommagé", "Pour Pièces"]) & (raw["origine"] != "Pas encore dédouanée")]
    return _frame(raw, brand=nz.brand(raw["marque"]), model=nz.text(raw["modele"]), year=nz.number(raw["annee"]),
                  mileage_km=nz.number_range_midpoint(raw["kilometrage"]), fuel=nz.fuel(raw["carburant"]),
                  gearbox=nz.gearbox(raw["boite"]), price=nz.number(raw["prix"]), raw_model=raw["modele"])


def _tn(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[raw["Vehicle_condition"] == "Avec kilométrage"]   # drops new, damaged and not-cleared cars
    return _frame(raw, brand=nz.brand(raw["brand"]), model=nz.text(raw["model"]), year=nz.number(raw["year"]),
                  mileage_km=nz.number(raw["Mileage"]), fuel=nz.fuel(raw["fuel"]), gearbox=nz.gearbox(raw["gearbox"]),
                  engine_cc=nz.engine_cc(raw["engine_size"]), body_type=nz.body_type(raw["car_body"]),
                  region=nz.text(raw["location"]), price=nz.number(raw["Price"]), raw_model=raw["model"],
                  raw_region=raw["location"])


def _sa(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[raw["Condition"] == "used"]
    return _frame(raw, brand=nz.brand(raw["Brand"]), model=nz.text(raw["Model_Name"]), year=nz.number(raw["Year"]),
                  mileage_km=nz.number(raw["Mileage"]), fuel=nz.fuel(raw["Fuel"]), gearbox=nz.gearbox(raw["Gear"]),
                  engine_cc=nz.engine_cc(raw["Engine_Size"]), price=nz.number(raw["Cash_Price"]), raw_model=raw["Model_Name"])


def _in(raw: pd.DataFrame) -> pd.DataFrame:
    # Only the columns the publisher calls real listing data. Engine size and registration region are
    # described as "domain-informed enriched features", i.e. added afterwards, so they are left out.
    # CNG cars are filed under "hybrid" / "Hybrid/CNG" (the site category is "CNG & Hybrids"),
    # so those two values cannot be told apart and get their own honest code.
    fuel = nz.fuel(raw["FuelType"]).mask(raw["FuelType"].isin(["hybrid", "Hybrid/CNG"]), "cng_or_hybrid")
    return _frame(raw, brand=nz.brand(raw["Brand"]), model=nz.text(raw["model"]), year=nz.number(raw["Year"]),
                  mileage_km=nz.number(raw["kmDriven"]), fuel=fuel, gearbox=nz.gearbox(raw["Transmission"]),
                  price=nz.number(raw["AskPrice"]), listing_date=pd.to_datetime(raw["PostedDate"], format="%b-%y", errors="coerce"),
                  raw_model=raw["model"])


def _id(raw: pd.DataFrame) -> pd.DataFrame:
    price = pd.to_numeric(raw["harga_raw"].astype(str).str.replace(r"\D", "", regex=True), errors="coerce")
    km = raw["kilometer_raw"].astype(str).str.replace(r"[Kk]\s*km", "", regex=True)       # "45 - 50K km" -> thousands
    return _frame(raw, brand=nz.brand(raw["merek_raw"]), model=nz.text(raw["model_raw"]), year=nz.number(raw["tahun"]),
                  mileage_km=nz.number_range_midpoint(km) * 1000, fuel=nz.fuel(raw["bb_raw"]),
                  gearbox=nz.gearbox(raw["transmisi_raw"]), engine_cc=nz.engine_cc(raw["cc_raw"]),
                  region=nz.text(raw["lokasi_raw"].astype(str).str.split(",").str[0]), price=price, raw_model=raw["model_raw"],
                  raw_region=raw["lokasi_raw"].astype(str).str.split(",").str[0])


def _rs(raw: pd.DataFrame) -> pd.DataFrame:
    brand, model = nz.split_brand_model(raw["car_name"])
    return _frame(raw, brand=brand, model=model, year=nz.number(raw["year"]), mileage_km=nz.number(raw["car_mileage, km"]),
                  fuel=nz.fuel(raw["fuel"]), gearbox=nz.gearbox(raw["gearbox"]), engine_cc=nz.engine_cc(raw["engine_capacity, cc"]),
                  power_hp=nz.number(raw["horsepower"]), body_type=nz.body_type(raw["car_type"]), price=nz.number(raw["price"]))


def _au(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[raw[" Car Type"] == "Used"]
    return _frame(raw, brand=nz.brand(raw["Marks"]), model=nz.text(raw["Model"]), year=nz.number(raw["Year"]),
                  mileage_km=nz.number(raw["Mileage"]), fuel=nz.fuel(raw["Fuel Type"]), gearbox=nz.gearbox(raw["Transmission"]),
                  engine_cc=nz.engine_cc(raw["Engine Size"]), body_type=nz.body_type(raw["Body Type"]), region=nz.text(raw["City"]),
                  price=nz.number(raw["Price($)"]), raw_model=raw["Model"], raw_region=raw["City"])


def _pk(raw: pd.DataFrame) -> pd.DataFrame:
    brand, model = nz.split_brand_model(raw["Title"], first_word_only=True)
    amount = raw["Price"].astype(str).str.extract(r"PKR\s*([\d.]+)\s*(lacs?|crore)", expand=True)
    price = pd.to_numeric(amount[0], errors="coerce") * amount[1].map({"lac": 1e5, "lacs": 1e5, "crore": 1e7})
    return _frame(raw, brand=brand, model=model, year=nz.number(raw["Model"]), mileage_km=nz.number(raw["Mileage"]),
                  fuel=nz.fuel(raw["FuelType"]), gearbox=nz.gearbox(raw["Transmission"]), engine_cc=nz.engine_cc(raw["EngineCapacity"]),
                  body_type=nz.body_type(raw["BodyType"]), price=price, listing_date=pd.to_datetime(raw["LastUpdated"], errors="coerce"))


def _az(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[(raw["Currency"] == "AZN") & (raw["New"] == "Xeyr")]      # USD/EUR ads are not converted
    return _frame(raw, brand=nz.brand(raw["Brand"]), model=nz.text(raw["Model"]), year=nz.number(raw["Year"]),
                  mileage_km=nz.number(raw["Distance"]), fuel=nz.fuel(raw["Fuel Type"]), gearbox=nz.gearbox(raw["Transmission"]),
                  engine_cc=nz.engine_cc(raw["Engine Size"]), power_hp=nz.number(raw["Horsepower"]),
                  body_type=nz.body_type(raw["Body Type"]), region=nz.text(raw["City"]), price=nz.number(raw["Price"]),
                  raw_model=raw["Model"], raw_region=raw["City"])


def _bd(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw[raw["condition"] != "New"]
    region = raw["area"].astype(str).str.split("\n").str[0]
    return _frame(raw, brand=nz.brand(raw["brand"]), model=nz.text(raw["model"]), year=nz.number(raw["man_year"]),
                  mileage_km=nz.number(raw["km_run"]), fuel=nz.fuel(raw["Fuel type:"]), gearbox=nz.gearbox(raw["transmission"]),
                  engine_cc=nz.engine_cc(raw["engine_capacity"]), body_type=nz.body_type(raw["body_type"]), region=nz.text(region),
                  price=nz.number(raw["price"]), listing_date=pd.to_datetime(raw["posted_on"], format="%d/%m/%Y %H:%M", errors="coerce"),
                  raw_model=raw["model"], raw_region=region)


KOREAN_BRANDS = {
    "기아": "Kia", "현대": "Hyundai", "벤츠": "Mercedes-Benz", "제네시스": "Genesis", "KG모빌리티(쌍용)": "KGM", "르노코리아(삼성)": "Renault Korea",
    "쉐보레(GM대우)": "Chevrolet", "쉐보레": "Chevrolet", "아우디": "Audi", "테슬라": "Tesla", "미니": "MINI", "포르쉐": "Porsche", "폭스바겐": "Volkswagen",
    "랜드로버": "Land Rover", "볼보": "Volvo", "지프": "Jeep", "포드": "Ford", "렉서스": "Lexus", "도요타": "Toyota", "혼다": "Honda", "링컨": "Lincoln",
    "푸조": "Peugeot", "캐딜락": "Cadillac", "마세라티": "Maserati", "폴스타": "Polestar", "재규어": "Jaguar", "벤틀리": "Bentley", "닛산": "Nissan",
    "인피니티": "Infiniti", "람보르기니": "Lamborghini", "페라리": "Ferrari", "롤스로이스": "Rolls-Royce", "닷지": "Dodge", "피아트": "Fiat",
    "애스턴마틴": "Aston Martin", "맥라렌": "McLaren", "BMW": "BMW", "BYD": "BYD", "GMC": "GMC"}
# Latin names shown next to the Korean ones, so the model list can be searched either way.
KOREAN_MODELS = {
    "그랜저": "Grandeur", "카니발": "Carnival", "쏘렌토": "Sorento", "아반떼": "Avante", "싼타페": "Santa Fe", "쏘나타": "Sonata", "레이": "Ray",
    "스포티지": "Sportage", "팰리세이드": "Palisade", "투싼": "Tucson", "렉스턴": "Rexton", "셀토스": "Seltos", "모닝": "Morning", "캐스퍼": "Casper",
    "스타렉스": "Starex", "티볼리": "Tivoli", "코나": "Kona", "니로": "Niro", "스타리아": "Staria", "아이오닉": "Ioniq", "아이오닉5": "Ioniq 5",
    "아이오닉6": "Ioniq 6", "스파크": "Spark", "모하비": "Mohave", "트랙스": "Trax", "모델 Y": "Model Y", "모델 3": "Model 3", "코란도": "Korando",
    "토레스": "Torres", "말리부": "Malibu", "쿠퍼": "Cooper", "트레일블레이저": "Trailblazer", "티구안": "Tiguan", "스팅어": "Stinger",
    "익스플로러": "Explorer", "카이엔": "Cayenne", "컨트리맨": "Countryman", "베뉴": "Venue", "랭글러": "Wrangler", "클럽맨": "Clubman",
    "체로키": "Cherokee", "디스커버리 스포츠": "Discovery Sport", "디스커버리": "Discovery", "파나메라": "Panamera", "넥쏘": "Nexo", "스토닉": "Stonic",
    "벨로스터": "Veloster", "콜로라도": "Colorado", "레니게이드": "Renegade", "레인지로버": "Range Rover", "레인지로버 이보크": "Range Rover Evoque",
    "레인지로버 스포츠": "Range Rover Sport", "머스탱": "Mustang", "어코드": "Accord", "맥스크루즈": "Maxcruz", "엑센트": "Accent", "에쿠스": "Equus",
    "골프": "Golf", "캠리": "Camry", "제타": "Jetta", "마칸": "Macan", "타이칸": "Taycan", "크루즈": "Cruze", "디펜더": "Defender", "올란도": "Orlando",
    "쏘울": "Soul", "아르카나": "Arkana"}


def _korean_label(name: str) -> str:
    latin = KOREAN_MODELS.get(name) or name.replace("-클래스", "-Class").replace("시리즈", " Series")
    return latin if latin == name or name not in KOREAN_MODELS else f"{latin} ({name})"


def _kr(raw: pd.DataFrame) -> pd.DataFrame:
    # 9,999 man-won is what sellers type once a car is reserved or sold, not a price.
    raw = raw[(raw["is_lease_rent"] == 0) & ~raw["price_manwon"].isin([9_999, 99_999])]
    label = nz.map_unique(raw["model_group"], _korean_label)
    fuel = nz.fuel(raw["fuel_type"].replace({"가솔린": "petrol", "디젤": "diesel", "전기": "electric", "수소": "hydrogen", "가솔린+전기": "hybrid",
                                             "디젤+전기": "hybrid", "LPG+전기": "hybrid", "LPG(일반인 구입)": "lpg", "가솔린+LPG": "lpg", "가솔린+CNG": "cng"}))
    gearbox = nz.gearbox(raw["transmission"].replace({"오토": "automatic", "세미오토": "automatic", "수동": "manual"}))
    return _frame(raw, brand=nz.brand(raw["manufacturer"].map(KOREAN_BRANDS)), model=nz.text(raw["model_group"]),
                  year=nz.number(raw["year_month"].astype(str).str[:4]), mileage_km=nz.number(raw["mileage_km"]), fuel=fuel, gearbox=gearbox,
                  engine_cc=nz.engine_cc(raw["displacement_cc"]), price=nz.number(raw["price_krw"]), listing_date=raw["last_seen_at"], raw_model=label)


def _hf(repo: str, file: str) -> dict:
    return {"landing_url": f"https://huggingface.co/datasets/KTHESAT/{repo}",
            "download": {"kind": "url", "url": f"https://huggingface.co/datasets/KTHESAT/{repo}/resolve/main/{file}"},
            "publisher": "AutoMarketAPI (KTHESAT STUDIO)", "licence": "CC-BY-NC-SA-4.0", "licence_note": AMA_NOTE}


def _kaggle(ref: str, file: str) -> dict:
    return {"landing_url": f"https://www.kaggle.com/datasets/{ref}", "publisher": f"{ref.split('/')[0]} (Kaggle)",
            "download": {"kind": "kaggle", "ref": ref, "file": file}}


KOREA = _hf("south-korea-used-cars-encar-delisted", "south_korea_encar_delisted_249k.parquet") | {
    "licence_note": AMA_NOTE.replace("CC BY 4.0", "CC BY-NC 4.0")}
PUBLISHED = "publication date on the dataset page (no date column in the file)"

SOURCES: dict[str, Source] = {s.id: s for s in [
    _ama_eu_source("IT", "Italy"),
    _ama_eu_source("DE", "Germany"),
    _ama_eu_source("FR", "France"),
    _ama_eu_source("ES", "Spain"),
    _ama_eu_source("NL", "Netherlands"),
    _ama_eu_source("BE", "Belgium"),
    _ama_eu_source("AT", "Austria"),
    Source(id="gb_autotrader_2026_10", country="GB", version="2026-10", title="UK Used Car Market (AutoTrader, 480K listings)",
           **_hf("uk-used-car-market-autotrader", "uk_used_cars_autotrader_480k.parquet"), upstream="AutoTrader UK",
           snapshot_date="2026-10-17", snapshot_basis="first_seen_at / last_checked_at in the file", currency="GBP",
           columns=["id", "make", "model", "price_gbp", "mileage_miles", "reg_year", "fuel", "transmission", "power_hp",
                    "body_type", "condition", "seller_county", "first_seen_at"],
           adapter=_gb, price_bounds=(300, 500_000), region_kind="county"),
    Source(id="us_carscom_2026_10", country="US", version="2026-10", title="USA Used Car Market (Cars.com, 1.6M listings)",
           **_hf("usa-used-car-market-cars-com", "usa_used_cars_carscom_1_6m.parquet"), upstream="Cars.com",
           snapshot_date="2026-10-17", snapshot_basis="first_seen_at in the file", currency="USD",
           columns=["id", "make", "model", "trim", "year", "price_usd", "mileage_miles", "fuel", "body_type", "stock_type",
                    "seller_zip", "first_seen_at"],
           row_filter=lambda df: df[df["stock_type"] == "Used"], adapter=_us, price_bounds=(500, 500_000), region_kind="state",
           limitations=["Gearbox and engine are missing for about half of the ads, so they are not used.", "Dealer listings only."]),
    Source(id="ch_autolina_2026_11", country="CH", version="2026-11", title="Switzerland Used Car Market (Autolina, 115K listings)",
           **_hf("switzerland-used-car-market-autolina", "switzerland_used_cars_autolina_115k.parquet"), upstream="Autolina.ch",
           snapshot_date="2026-11-01", snapshot_basis="latest last_seen in the file", currency="CHF",
           columns=["car_id", "make", "model", "price", "mileage", "first_reg_year", "power_hp", "engine_ccm", "canton", "last_seen"],
           adapter=_ch, price_bounds=(500, 500_000), region_kind="canton",
           limitations=["Fuel and gearbox are not in the source; engine size and power stand in for them."]),
    Source(id="kr_encar_2026_12", country="KR", version="2026-12", title="South Korea Used Cars Delisted Dataset (Encar, 249K)",
           **KOREA, upstream="Encar", snapshot_date="2026-12-08", snapshot_basis="latest delisted_at in the file", currency="KRW",
           columns=["car_id", "manufacturer", "model_group", "year_month", "mileage_km", "fuel_type", "transmission", "displacement_cc",
                    "price_manwon", "price_krw", "is_lease_rent", "last_seen_at"],
           adapter=_kr, price_bounds=(1_000_000, 1_000_000_000),
           limitations=["Ads that were taken down between September and December 2026: the last asking price, not the sale price."]),
    Source(id="fi_nordic_2026_12", country="FI", version="2026-12", title="Nordic Used Car Market: Finland rows",
           **_hf("nordic-used-car-market-dataset", "data/nordic_used_cars_active.parquet"), upstream="Nettiauto, Autotalli, Saka",
           snapshot_date="2026-12-12", snapshot_basis="stated by the publisher", currency="EUR",
           columns=["id", "source_site", "seller_country", "make", "model", "model_group", "price_eur", "mileage_km", "reg_year",
                    "fuel_raw", "transmission_raw", "body_type_raw", "power_hp", "last_verified_at"],
           row_filter=lambda df: df[(df["seller_country"] == "FI") & (df["source_site"] != "mobile.de")], adapter=_fi,
           price_bounds=(500, 500_000), limitations=["Cars from 2017 onwards only."]),
    Source(id="pl_otomoto_2026_10", country="PL", version="2026-10", title="Poland Used Car Market (Otomoto, 290K listings)",
           **_hf("poland-used-car-market-otomoto", "poland_used_cars_otomoto_290k.parquet"), upstream="Otomoto",
           snapshot_date="2026-10-28", snapshot_basis="updated_at in the file", currency="PLN",
           columns=["id", "make", "model", "price_pln", "currency", "year", "mileage_km", "power_hp", "engine_capacity", "fuel_type",
                    "transmission", "body_type", "region", "updated_at"],
           adapter=_pl, price_bounds=(1_500, 2_000_000), region_kind="voivodeship"),
    Source(id="tr_used_2026_04", country="TR", version="2026-04", title="Turkey Used Car Prices - April 2026",
           **_kaggle("oguzarar/turkey-used-car-prices-april-2026", "cars1.csv"), licence="CC-BY-SA-4.0",
           upstream="not stated by the publisher", snapshot_date="2026-04-15", snapshot_basis=PUBLISHED, currency="TRY",
           columns=["konum", "fiyat", "marka", "seri", "yil", "kilometre", "vites_tipi", "yakit_tipi", "kasa_tipi", "motor_hacmi",
                    "motor_gucu"],
           adapter=_tr, price_bounds=(50_000, 20_000_000), region_kind="province",
           limitations=["Inflation is above 30% a year: prices date quickly."]),
    Source(id="eg_classifieds_2026_08", country="EG", version="2026-08", title="Egypt Used Cars Dataset (until Aug 2026)",
           **_kaggle("horiaradwan/egypt-used-cars-until-aug-2026", "egypt_used_cars.csv"), licence="Apache-2.0",
           upstream="Hatla2ee, ContactCars, Dubizzle Egypt", snapshot_date="2026-08-11", snapshot_basis="scraped_at in the file",
           currency="EGP", columns=["listing_id", "brand", "model", "year", "mileage_km", "transmission", "fuel", "price_egp",
                                    "location", "scraped_at", "source"],
           adapter=_eg, price_bounds=(30_000, 40_000_000), region_kind="governorate",
           limitations=["Engine size is missing for 74% of the ads, so it is not used."]),
    Source(id="ma_avito_2025_04", country="MA", version="2025-04", title="Car listings in Morocco",
           **_kaggle("abderrahmanechakir/car-listings-in-morocco", "avito_cars.csv"), licence="Apache-2.0",
           licence_note="Tagged Apache 2.0, but the description adds 'for educational and research purposes only'. Used on those terms.",
           upstream="Avito.ma", snapshot_date="2025-04-01", snapshot_basis="scrape date stated by the publisher (04/01/2025)",
           currency="MAD", columns=["annee", "boite", "carburant", "kilometrage", "marque", "modele", "etat", "origine", "prix"],
           adapter=_ma, price_bounds=(8_000, 5_000_000), mileage_is_range=True,
           limitations=["Mileage is published as a range; the midpoint is used.", "No region in a usable form."]),
    Source(id="tn_used_2024_09", country="TN", version="2024-09", title="Tunisian Used Cars Data",
           **_kaggle("yosrizayani/tunisian-used-cars-data", "TN_used_cars_data.csv"), licence="MIT",
           upstream="not stated by the publisher", snapshot_date="2024-09-07", snapshot_basis=PUBLISHED, currency="TND",
           columns=["location", "Mileage", "Price", "Vehicle_condition", "engine_size", "year", "gearbox", "brand", "model", "car_body", "fuel"],
           adapter=_tn, price_bounds=(3_000, 1_000_000), region_kind="governorate"),
    Source(id="sa_used_2026_11", country="SA", version="2026-11", title="Saudi cars market dataset",
           **_kaggle("mohamedelbaz2010/saudi-cars-market-dataset", "final_cleaned_cars_dataset.csv"), licence="CC-BY-SA-4.0",
           upstream="not stated by the publisher", snapshot_date="2026-11-15", snapshot_basis=PUBLISHED, currency="SAR",
           columns=["Brand", "Model_Name", "Year", "Fuel", "Gear", "Condition", "Engine_Size", "Mileage", "Cash_Price"],
           adapter=_sa, price_bounds=(5_000, 3_000_000)),
    Source(id="in_used_2024_11", country="IN", version="2024-11", title="Indian Used Cars Dataset (15K listings)",
           **_kaggle("vanshhala/used-car-dataset", "Used_Car_Dataset.csv"), licence="CC0-1.0", upstream="not stated by the publisher",
           snapshot_date="2024-12-01", snapshot_basis="PostedDate in the file (88% November 2024)", currency="INR",
           columns=["Brand", "model", "Year", "Transmission", "FuelType", "kmDriven", "PostedDate", "AskPrice"],
           adapter=_in, price_bounds=(30_000, 50_000_000),
           limitations=["CNG and hybrid cars share one category in the source.",
                        "The publisher added engine size and region afterwards ('enriched'), so neither is used.",
                        "The publisher blanked about 2.5% of the mileage, fuel and gearbox values on purpose."]),
    Source(id="id_mobil123_2026_08", country="ID", version="2026-08", title="Indonesian marketplace data: Mobil123 rows",
           publisher="Thania & Oktavia (Zenodo, research dataset)", landing_url="https://zenodo.org/records/21792616",
           download={"kind": "url", "url": "https://zenodo.org/api/records/21792616/files/dataset_raw_29747.csv/content"},
           licence="CC-BY-4.0", upstream="Mobil123 (the OLX rows lack mileage in 66% of cases and are not used)",
           snapshot_date="2026-08-04", snapshot_basis="publication date; ads collected 2025-2026", currency="IDR",
           columns=["sumber", "merek_raw", "model_raw", "tahun", "harga_raw", "kilometer_raw", "transmisi_raw", "cc_raw", "bb_raw",
                    "tanggal_raw", "lokasi_raw"],
           row_filter=lambda df: df[df["sumber"] == "Mobil123"], adapter=_id, price_bounds=(20_000_000, 20_000_000_000), mileage_is_range=True,
           region_kind="city", limitations=["Greater Jakarta only, and mostly the few brands the study covered."]),
    Source(id="rs_used_2024_10", country="RS", version="2024-10", title="Car Price Prediction 2024 (Serbia)",
           **_kaggle("mmakarovlab/serbia-car-sales-prices", "serbia_car_sales_price_2024_v2.csv"), licence="MIT",
           upstream="an online marketplace the publisher does not name", snapshot_date="2024-10-09", snapshot_basis=PUBLISHED, currency="EUR",
           columns=["price", "car_name", "year", "horsepower", "car_mileage, km", "engine_capacity, cc", "fuel", "car_type", "gearbox"],
           adapter=_rs, price_bounds=(300, 300_000), limitations=["Serbian ads are priced in euros, not dinars."]),
    Source(id="au_used_2025_03", country="AU", version="2025-03", title="Car Prices in Australia",
           **_kaggle("misganawtboltana/australian-cars-for-sale", "AUSTRALIAN CAR PIRCE.csv"), licence="CC-BY-SA-4.0",
           upstream="Drive.com.au", snapshot_date="2025-03-23", snapshot_basis=PUBLISHED, currency="AUD",
           columns=["Year", "Marks", "Model", "Body Type", "Mileage", "Engine Size", "Transmission", "Fuel Type", "Price($)", "City", " Car Type"],
           adapter=_au, price_bounds=(1_000, 1_000_000), region_kind="state"),
    Source(id="pk_used_2025_06", country="PK", version="2025-06", title="Pakistan Used Cars 2025",
           **_kaggle("zainmahmod/pakistan-used-cars-2025", "PakistanUsedCarsData (1).csv"), licence="MIT",
           upstream="PakWheels", snapshot_date="2025-06-30", snapshot_basis="LastUpdated in the file", currency="PKR",
           columns=["Title", "Mileage", "Model", "BodyType", "EngineCapacity", "FuelType", "Transmission", "Price", "LastUpdated"],
           adapter=_pk, price_bounds=(150_000, 300_000_000)),
    Source(id="az_turboaz_2025_06", country="AZ", version="2025-06", title="Turbo.az cars dataset",
           **_kaggle("fuadibrahimli/turbo-azcar-marketplace-cars-dataset", "data.csv"), licence="MIT", upstream="Turbo.az",
           snapshot_date="2025-06-26", snapshot_basis=PUBLISHED, currency="AZN",
           columns=["Brand", "Model", "Price", "Currency", "Year", "Engine Size", "Horsepower", "Fuel Type", "Distance", "Body Type",
                    "Transmission", "New", "City"],
           adapter=_az, price_bounds=(1_000, 1_000_000), region_kind="city", limitations=["Only ads priced in manat; USD and EUR ads are left out."]),
    Source(id="bd_bikroy_2025_07", country="BD", version="2025-07", title="Bikroy Car Price Prediction",
           **_kaggle("taeefnajib/bikroy-car-price-prediction", "bikroy car prices kaggle.csv"), licence="MIT", upstream="Bikroy.com",
           snapshot_date="2025-08-01", snapshot_basis="posted_on in the file", currency="BDT",
           columns=["area", "body_type", "brand", "condition", "engine_capacity", "Fuel type:", "km_run", "model", "posted_on", "price",
                    "transmission", "man_year"],
           adapter=_bd, price_bounds=(100_000, 100_000_000), region_kind="city"),
]}


# --- Algeria: a file supplied by the project owner --------------------------------------------

def _dz(raw: pd.DataFrame) -> pd.DataFrame:
    """Same columns and the same parsers as src/clean.py ("250 millions", "120 000 km", Arabic fuel names)."""
    return _frame(raw, brand=nz.brand(raw["brand"]), model=nz.text(raw["model"]), year=nz.number(raw["year"]),
                  mileage_km=raw["mileage"].map(dz.parse_mileage), fuel=nz.fuel(dz.map_category(raw["fuel"], dz.FUEL_MAP)),
                  gearbox=nz.gearbox(dz.map_category(raw["gearbox"], dz.GEARBOX_MAP)), engine_cc=raw["engine"].map(dz.parse_engine_cc),
                  region=nz.text(raw["wilaya"]), price=raw["price"].map(dz.parse_price), listing_date=raw["listing_date"],
                  raw_model=raw["model"], raw_region=raw["wilaya"])


def algeria_source(snapshot_date: str, upstream: str, permission: str) -> Source:
    """Algeria has no freely licensed dataset (docs/data_sources.md), so its file comes from the owner,
    together with the written permission that allows its use."""
    if len(permission.strip()) < 10:
        raise ValueError("Describe the written permission: who gave it, and when.")
    return Source(
        id=f"dz_owner_{snapshot_date[:7].replace('-', '_')}", country="DZ", version=snapshot_date[:7], title=f"Algerian used cars, {upstream}",
        publisher="Project owner", landing_url="", download={"kind": "owner_file"}, licence=OWNER_PERMISSION, licence_note=permission,
        upstream=upstream, snapshot_date=snapshot_date, snapshot_basis="given by the project owner", currency="DZD",
        columns=["brand", "model", "year", "mileage", "fuel", "gearbox", "engine", "price", "wilaya", "listing_date"],
        adapter=_dz, price_bounds=(dz.MIN_PRICE_DZD, dz.MAX_PRICE_DZD), region_kind="wilaya")


def refuse_synthetic(raw: pd.DataFrame, generated_models: set[tuple[str, str]]) -> None:
    """scripts/make_fake_data.py writes this same layout. Its rows must never open a market."""
    if set(zip(raw["brand"], raw["model"])) <= generated_models:
        raise ValueError("Every car in this file is one that scripts/make_fake_data.py invents. Synthetic data cannot open a market.")


def for_country(code: str) -> list[Source]:
    return [s for s in SOURCES.values() if s.country == code.upper()]
