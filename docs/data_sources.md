# Data Sources — Full Comparison

> Algeria only. Sources for other countries: [international-data-research.md](international-data-research.md).

This is the maintained, canonical comparison of every source investigated for the Algerian
used-car dataset. `docs/DATA_CARD.md` §1 points here instead of duplicating this table.

Investigation method: `robots.txt` fetched directly (`curl`), Terms of Service located and read via
web search / web fetch (no browser-automation tool was available in this environment — see note at
the bottom). Nothing below is guessed; every "reject" has a specific, checked reason.

| Source | Country / market | Provenance | License / ToS | Algerian relevance | Features available | Records (approx.) | Currency / units | Redistribution allowed | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| [ouedkniss.com](https://www.ouedkniss.com) | Algeria | Primary market data, if access were granted | **Article 9 of their Terms explicitly prohibits extracting or reusing content without prior written authorization** from SARL OUEDKNISS. `robots.txt` is permissive (`Allow: /`) but the ToS controls. Site is a JS single-page app backed by a GraphQL API — not fetchable with a plain HTTP client even if it were permitted. | Perfect (native market, largest Algerian classifieds site) | brand, model, year, mileage, fuel, transmission, engine, price, wilaya, listing date, photos | Likely tens of thousands of active car ads | DZD | No, without written authorization | **Rejected for now — authorization requested**, see `docs/ouedkniss_authorization_request.md` |
| [caralgeria.com](https://caralgeria.com) | Algeria | — | `robots.txt` permissive; Terms & Conditions page is unfilled Lorem-ipsum placeholder text — no real policy exists | High (Algerian site) | brand, model, year, price, wilaya (via filters) | Unknown | DZD | Unclear → treated as "no" per project rule | Rejected |
| [keurosti.info](https://keurosti.info) | Algeria | — | `robots.txt` explicit `Allow: /`; CGU covers IP over the platform's own code/design, silent on scraping/automated collection | High (Algerian site, 69 wilayas) | brand, model, year, price, wilaya | Unknown | DZD | Unclear → treated as "no" | Rejected |
| [elmarkez.com](https://www.elmarkez.com) | Algeria | — | `robots.txt` carries an explicit `Content-Signal: ai-train=no` — training a model on this content is the exact use case that signal restricts | High | brand, model, year, price, wilaya | Unknown | DZD | No (explicit AI-use restriction) | Rejected |
| [mehwari.com](https://mehwari.com) | Algeria | — | Same explicit `Content-Signal: ai-train=no` as elmarkez.com | High | brand, model, year, price, wilaya | Unknown | DZD | No | Rejected |
| [tonobiles.com](https://tonobiles.com) | Algeria | — | n/a | High | n/a | n/a | n/a | n/a | Rejected (technical) — site sits behind a Vercel bot-challenge; a plain HTTP client can't even reach `robots.txt` |
| [weshcardz.com](https://weshcardz.com) | Algeria | — | n/a | High | n/a | n/a | n/a | n/a | Rejected (technical) — expired SSL certificate, site unreliable |
| [sayaratdz.com](https://www.sayaratdz.com) | Algeria | — | n/a | High | n/a | n/a | n/a | n/a | Rejected (technical) — domain does not resolve |
| [Karim-tchakal/automarket-intelligence](https://github.com/Karim-tchakal/automarket-intelligence) (GitHub) | Algeria (scrapes Ouedkniss) | Third-party scraper project targeting Ouedkniss | License "to be determined"; no data actually committed to the repo (scaffold only) | High in principle | n/a — no data exists yet | 0 | n/a | No | Rejected — no usable data, and scraping Ouedkniss through someone else's unauthorized scraper doesn't change the Article 9 problem, it just outsources it |
| Apify "Ouedkniss Scraper" / ReefAPI Ouedkniss endpoints (third-party commercial scrapers) | Algeria | Commercial scraping-as-a-service products that extract Ouedkniss data | Neither is an authorized Ouedkniss data partner | High | Full listing data | Large | DZD | No | Rejected — using a third party's unauthorized scrape is the same ToS violation at one remove |
| [DJOUHRIELYES/Projet-DALAS](https://github.com/DJOUHRIELYES/Projet-DALAS---Elyes---Adib) (GitHub) | Unstated | Repackages 4 unnamed Kaggle datasets | No license stated; actual CSV lives only on an external Google Drive link, not in the repo | Unverifiable (no geographic info given) | Unverifiable | Claimed 200,000 (unverified) | Unverifiable | Unverifiable | Rejected — unverifiable provenance and license |
| [KTHESAT/european-used-car-market-2m-listings](https://huggingface.co/datasets/KTHESAT/european-used-car-market-2m-listings) (Hugging Face) | Germany / Europe | Third-party commercial resale of a scrape of **mobile.de and autoscout24** | `cc-by-nc-sa-4.0`; dataset card tags `annotations_creators: machine-generated` on some fields | Moderate (overlapping European brands, metric units) | make, model, power, fuel, transmission, price_eur, mileage_km, body type, etc. | 2,000,000+ | EUR, km | Yes, under CC-BY-NC-SA (non-commercial, share-alike) | Considered, not selected — provenance is two steps removed from the original source and partly machine-generated; a cleaner option exists. **Update 2026-12-23:** the tag concerns labels, not the ads; tested in [international-data-research.md](international-data-research.md) and now used for other countries, never for Algeria |
| [nehalbirla/vehicle-dataset-from-cardekho](https://www.kaggle.com/datasets/nehalbirla/vehicle-dataset-from-cardekho) ("Car details v3.csv"), mirrored on GitHub (`imanishshahu/Car-Price-Prediction`) | **India** | Original scrape of real listings from CarDekho.com by the dataset author — not resold, not machine-generated | **ODbL v1.0** (Open Database License) — explicitly permits redistribution and derivative databases, with attribution + share-alike | Low direct relevance (different market, no wilaya/location field, price levels not comparable — Algeria's import taxes inflate used-car prices far above India's) | brand+model (combined `name`), year, `selling_price` (INR), `km_driven` (odometer), fuel, `seller_type`, transmission, owner, `mileage` (fuel efficiency, kmpl — **not odometer**, see `data/DATA_CARD.md`), `engine` (cc), `max_power`, `seats` | ~3,400–4,340 depending on file variant | INR, km | **Yes**, under ODbL v1.0 with attribution | **Selected** as the pipeline-proving reference dataset — real, cleanly licensed, freely downloadable with no authentication |

## Decision — approved by the project owner on 2026-12-08

No Algerian source clears the legal bar yet. Path forward while that's pending:

1. **Ouedkniss**: a written authorization request has been drafted (`docs/ouedkniss_authorization_request.md`) for the project owner to personalize and send. If granted, this becomes the real data source and everything below is superseded.
2. **In the meantime**: the CarDekho (India) dataset is the **active** reference dataset (see `data/datasets/registry.json`), proving the cleaning → training → serving pipeline end-to-end on real, legally-redistributable data. It is cleaned (`data/processed/reference_foreign/cardekho_clean.csv`, via `scripts/add_dataset.py --source cardekho`), trained, and currently serves `/predict` — labelled **India / INR** everywhere (API response, frontend banner, `/model-info`), never as an Algerian price. The raw mirror and its clean derivative stay entirely separate from the Algeria-shaped files (`data/raw/listings_raw.csv` / `data/processed/listings_clean.csv`).

When a real Algerian dataset arrives (Ouedkniss authorization, or a hand-collected sample), add it with `scripts/add_dataset.py --source algeria`, train a candidate with `python -m src.train --dataset-id <id>`, and activate it with `scripts/activate_model.py` — see the README's "Dataset & model workflow" section. The CarDekho model is then archived (not deleted) for rollback.

## Note on tooling

This investigation used `curl` for `robots.txt`, and `WebFetch`/`WebSearch` for Terms-of-Service text and
source discovery. A Playwright (or other) browser-automation MCP tool was requested in the task but is
**not installed in this environment** — confirmed by searching the available tool list before starting,
rather than assumed. Ouedkniss turned out to be a JavaScript single-page app, so even a browser tool
would only have helped with visual inspection, not with legally extracting data — the Article 9
restriction is the actual blocker, not a technical one.
