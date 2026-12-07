"""HTML → rows. The CSS selectors below are PLACEHOLDERS: fill them in for your source.

How to find selectors: open a page in Chrome → right-click the price → Inspect →
note the tag/class (e.g. <span class="ad-price">) → selector "span.ad-price".
Test on saved pages first:  python scraper/parse.py data/raw/html/<file>.html

If the downloaded HTML has no listing data (only <script> tags), the site renders with
JavaScript and BeautifulSoup alone won't work → see "If stuck" in PLAN.md Week 1.

PRIVACY: never extract seller names, phone numbers, emails, photos or free-text descriptions.
"""
from __future__ import annotations

import sys

from bs4 import BeautifulSoup

# ---- Fill these in -------------------------------------------------------
SEARCH_RESULT_LINK = "a.listing-card"          # link to each ad on a search page
FIELD_SELECTORS = {                            # on a single ad page
    "title": "h1",                             # often "Renault Symbol 2016"
    "price": ".price",
    "year": ".spec-year",
    "mileage": ".spec-mileage",
    "fuel": ".spec-fuel",
    "gearbox": ".spec-gearbox",
    "engine": ".spec-engine",
    "wilaya": ".location",
    "listing_date": "time",
    "brand": ".spec-brand",
    "model": ".spec-model",
}
# -------------------------------------------------------------------------


def parse_search_page(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    return [a["href"] for a in soup.select(SEARCH_RESULT_LINK) if a.get("href")]


def _text(soup: BeautifulSoup, selector: str) -> str | None:
    node = soup.select_one(selector)
    return node.get_text(" ", strip=True) if node else None


def parse_listing_page(html: str) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")
    row = {field: _text(soup, sel) for field, sel in FIELD_SELECTORS.items()}
    # Fallback: get brand/model from the title if there are no dedicated fields.
    if (not row.get("brand") or not row.get("model")) and row.get("title"):
        words = row["title"].split()
        row["brand"] = row.get("brand") or (words[0] if words else None)
        row["model"] = row.get("model") or (words[1] if len(words) > 1 else None)
    row.pop("title", None)
    return row if row.get("price") and row.get("brand") else None


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(path, parse_listing_page(open(path, encoding="utf-8").read()))
