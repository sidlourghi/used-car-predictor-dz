"""Polite scraper: robots.txt check, rate limit, on-disk cache, no personal data.

Usage:
    python scraper/scrape.py "https://site.dz/voitures?page={page}" 1 50

Only use on a site whose Terms of Service and robots.txt allow it (see robots_check.py).
"""
from __future__ import annotations

import csv
import hashlib
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import requests

sys.path.append(str(Path(__file__).resolve().parent))
from parse import parse_listing_page, parse_search_page  # noqa: E402
from robots_check import USER_AGENT, check  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "raw" / "html"
OUT = ROOT / "data" / "raw" / "listings_raw.csv"
DELAY_S = 3.0
FIELDS = ["brand", "model", "year", "mileage", "fuel", "gearbox", "engine", "price", "wilaya",
          "listing_date", "source_url"]

session = requests.Session()
session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "fr,en;q=0.8"})


def fetch(url: str) -> str | None:
    """Return page HTML, from cache if we already downloaded it."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".html")
    if path.exists():
        return path.read_text(encoding="utf-8")
    time.sleep(DELAY_S)
    try:
        r = session.get(url, timeout=20)
    except requests.RequestException as exc:
        print(f"  ! {exc}")
        return None
    if r.status_code == 429 or r.status_code >= 500:
        print(f"  ! HTTP {r.status_code} — stopping to be polite. Try again later.")
        sys.exit(1)
    if r.status_code != 200:
        print(f"  ! HTTP {r.status_code} for {url}")
        return None
    path.write_text(r.text, encoding="utf-8")
    return r.text


def main(template: str, first: int, last: int) -> None:
    if not check(template.format(page=first)):
        sys.exit("robots.txt disallows this path. Stopping.")
    seen: set[str] = set()
    new_file = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        for page in range(first, last + 1):
            search_url = template.format(page=page)
            html = fetch(search_url)
            if not html:
                continue
            links = [urljoin(search_url, href) for href in parse_search_page(html)]
            print(f"page {page}: {len(links)} listings")
            for link in links:
                if link in seen:
                    continue
                seen.add(link)
                detail = fetch(link)
                if detail and (row := parse_listing_page(detail)):
                    writer.writerow({**row, "source_url": link})
            f.flush()


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
