"""Static checks on the pages: translations, no hard-coded text, no secrets."""
import json
import re
from pathlib import Path

import pytest

from src.markets import countries, normalize as nz, service, sources, training

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "frontend"
TEXT = {lang: json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in countries.LANGUAGES}
SCRIPTS = {p.name: p.read_text(encoding="utf-8") for p in (WEB / n for n in ("common.js", "app.js", "markets.js", "market.js", "settings.js"))}
PAGES = {n: (WEB / n).read_text(encoding="utf-8") for n in ("index.html", "markets.html", "market.html", "settings.html")}


def test_six_languages():
    assert set(TEXT) == {"en", "ar", "fr", "es", "it", "de"}


@pytest.mark.parametrize("lang", TEXT)
def test_every_language_has_every_text(lang):
    english, other = TEXT["en"], TEXT[lang]
    assert set(other) == set(english)
    for key, text in english.items():
        assert other[key].strip(), key
        assert sorted(re.findall(r"\{\w+\}", other[key])) == sorted(re.findall(r"\{\w+\}", text)), key


def test_arabic_is_arabic():
    assert sum(bool(re.search(r"[\u0600-\u06ff]", v)) for v in TEXT["ar"].values()) > 0.97 * len(TEXT["ar"])


def test_every_text_the_code_asks_for_exists():
    code = "\n".join([*SCRIPTS.values(), *PAGES.values()])
    asked = set(re.findall(r'\bt\("([\w.]+)"', code)) | set(re.findall(r'data-i18n="([\w.]+)"', code)) | set(re.findall(r'\["((?:market|markets|metric|result|nav)\.\w+)"', code))
    asked = {key for key in asked if not key.endswith(".html")}          # page addresses in the menu
    assert asked and asked <= set(TEXT["en"]), asked - set(TEXT["en"])


def test_every_code_the_api_can_send_has_a_text():
    keys = set(TEXT["en"])
    need = {f"status.{s}" for s in service.STATUSES} | {f"help.{s}" for s in service.STATUSES}
    need |= {f"fuel.{c}" for c, _ in nz.FUEL_RULES} | {f"gearbox.{c}" for c, _ in nz.GEARBOX_RULES} | {f"body_type.{c}" for c, _ in nz.BODY_RULES}
    need |= {f"region.{s.region_kind}" for s in sources.SOURCES.values() if s.region_kind} | {"region.wilaya"}
    need |= {f"field.{f}" for f in ("brand", "model", "year", "mileage_km", "mileage_mi", "fuel", "gearbox", "body_type", "trim", "power_hp", "engine_cc")}
    research = json.loads((ROOT / "data" / "markets" / "research.json").read_text(encoding="utf-8"))
    need |= {f"reason.{c['reason']}" for c in research["candidates"]} | {f"reason.{c['reason']}" for c in research["country_status"].values()}
    blank = {"median_ape_pct": 1, "coverage_test": 0.8}
    need |= {f"check.{c['check']}" for c in training.model_checks(1, {"mae": 1, "r2_log": 0, "median_ape_pct": 1}, {"mae": 1}, 0.8, 1, blank)}
    registry = json.loads((ROOT / "data" / "markets" / "registry.json").read_text(encoding="utf-8"))
    need |= {f"check.{c['check']}" for d in registry["datasets"].values() for c in d["quality"]["checks"]}
    need |= {f"algorithm.{m['algorithm']}" for m in registry["models"].values()}
    assert need <= keys, need - keys


def test_text_is_never_inserted_as_html():
    assert not [n for n, s in SCRIPTS.items() if re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", s)]


def test_pages_have_no_hard_coded_text():
    for name, page in PAGES.items():
        body = re.sub(r"<script.*?</script>", "", page.split("<body>")[1], flags=re.S)
        assert not re.sub(r"<[^>]+>", "", body).strip(), name


def test_no_secret_in_the_frontend():
    files = [p for p in WEB.rglob("*") if p.suffix in (".js", ".html", ".css", ".json")]
    assert not [p.name for p in files if re.search(r"service_role|SUPABASE_SERVICE_KEY|eyJhbGci", p.read_text(encoding="utf-8"))]


def test_the_frontend_does_not_set_prices_or_models():
    code = SCRIPTS["app.js"]
    assert "model_version:" not in code and "dataset_id:" not in code and "currency: state.options.currency" in code


def test_tables_in_the_docs_match_the_registry():
    """README and docs numbers are generated; this fails when somebody forgets to rebuild them."""
    from scripts import build_market_docs as docs
    for path in docs.DOCS:
        for name, body in re.findall(r"<!-- begin (\w+) -->\n(.*?)\n<!-- end \1 -->", path.read_text(encoding="utf-8"), flags=re.S):
            assert body == docs.BLOCKS[name](), f"{path.name}: run python scripts/build_market_docs.py"
