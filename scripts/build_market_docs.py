"""Fill the generated tables in the docs from the registry, the reports and the research notes.

Text between <!-- begin NAME --> and <!-- end NAME --> is replaced; everything else is hand-written.
Numbers in the docs therefore always come from files the pipeline wrote.

python scripts/build_market_docs.py            rewrite the tables
python scripts/build_market_docs.py --check    exit 1 if a table is out of date
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.markets import countries, policy, service  # noqa: E402

DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
TEXT = json.loads((ROOT / "frontend" / "i18n" / "en.json").read_text(encoding="utf-8"))
REG = json.loads((ROOT / "data" / "markets" / "registry.json").read_text(encoding="utf-8"))
RESEARCH = json.loads((ROOT / "data" / "markets" / "research.json").read_text(encoding="utf-8"))
READINESS = {"available": "Ready", "temporarily_unavailable": "Needs validation", "validation_required": "Needs validation",
             "model_training": "Needs processing", "dataset_processing": "Needs processing", "access_required": "Access required",
             "dataset_needed": "Unavailable"}
ACCESS = {"terms_forbid", "licence_missing", "licence_restrictive"}


def name(code: str) -> str:
    return countries.get(code)["names"]["en"]


def state(code: str) -> dict:
    """Status by the registry alone, so the tables do not depend on today's date or on local model files."""
    market = REG["markets"].get(code)
    return {"status": "available", "reasons": []} if market and market["active_model"] else service.status(code)


def table(heads: list[str], rows: list[list]) -> str:
    clean = [[str(c).replace("|", "/").replace("\n", " ") for c in row] for row in rows]
    return "\n".join(["| " + " | ".join(heads) + " |", "|" + "---|" * len(heads), *("| " + " | ".join(r) + " |" for r in clean)])


def why(code: str) -> str:
    """Plain reasons a market is closed, with the measured value where there is one."""
    parts = []
    for r in state(code)["reasons"]:
        if f"check.{r['code']}" in TEXT and "required" in r:
            parts.append(f"{TEXT['check.' + r['code']]}: {r['value']} (required {r['required']})")
        else:
            parts.append(TEXT.get(f"reason.{r['code']}", r["code"]).rstrip("."))
    return "; ".join(parts)


def active() -> list[tuple[str, dict, dict]]:
    rows = [(code, REG["models"][m["active_model"]], REG["datasets"][m["active_dataset"]]) for code, m in REG["markets"].items() if m["active_model"]]
    return sorted(rows, key=lambda r: name(r[0]))


def summary() -> str:
    used = [d for _, _, d in active()]
    return (f"**{len(used)} of {len(countries.all_countries())} countries have estimates.** Their models were trained and tested on "
            f"{sum(d['clean_rows'] for d in used):,} cleaned ads, taken from {sum(d['raw_rows'] for d in used):,} downloaded rows. "
            f"{len(REG['datasets'])} datasets are registered; {len(RESEARCH['candidates'])} more were examined and not used.")


def results() -> str:
    rows = []
    for code, m, d in active():
        k = m["metrics"]
        rows.append([name(code), m["currency"], d["snapshot_date"][:7], f"{d['clean_rows']:,}", TEXT[f"algorithm.{m['algorithm']}"], f"{m['test_rows']:,}",
                     f"{k['median_ape_pct']:.1f}%", f"{m['essentials']['median_ape_pct']:.1f}%" if m["essentials"] else "–", f"{k['mape_pct']:.1f}%", f"{k['mae']:,.0f}", f"{k['rmse']:,.0f}", f"{k['r2']:.3f}", f"{m['interval']['coverage_test']:.1%}", f"{m['essentials']['coverage_test']:.1%}" if m["essentials"] else "–"])
    return table(["Country", "Currency", "Prices as of", "Ads used", "Model", "Test ads", "Median error", "Median error, required fields only", "MAPE", "MAE", "RMSE", "R²", "80% range coverage", "Coverage, required fields only"], rows)


def baseline() -> str:
    rows = []
    for code, m, _ in active():
        report = json.loads((ROOT / m["report"]).read_text(encoding="utf-8"))
        by = {c["model"]: c for c in report["comparison"]}
        rows.append([name(code), m["currency"], *(f"{by[a]['mae']:,.0f}" if a in by else "–" for a in ("baseline_median", "ridge", "random_forest", "hist_gb", "hist_gb_large"))])
    return table(["Country", "Currency", "Baseline MAE", "Ridge", "Random forest", "Gradient boosting", "Gradient boosting, larger"], rows)


def closed() -> str:
    rows = [r for r in service.market_list() if state(r["code"])["status"] != "available"]
    return table(["Country", "Status", "Why"], [[name(r["code"]), TEXT[f"status.{r['status']}"], why(r["code"])] for r in rows])


def datasets() -> str:
    rows = []
    for d in sorted(REG["datasets"].values(), key=lambda d: name(d["country"])):
        failed = [TEXT[f"check.{c['check']}"] for c in d["quality"]["checks"] if not c["passed"]]
        years = f", model years {d['year_range'][0]}–{d['year_range'][1]}"
        rows.append([name(d["country"]), f"[{d['title']}]({d['landing_url']})" if d["landing_url"] else d["title"], f"{d['upstream']}, published by {d['publisher']}", f"{d['raw_rows']:,} ({d['clean_rows']:,} after cleaning)",
                     d["currency"], f"{d['snapshot_date'][:7]} ({d['snapshot_basis']}){years}", d["licence"], "Downloaded", "Passed" if not failed else "Failed: " + ", ".join(failed), READINESS[state(d["country"])["status"]]])
    return table(["Country", "Dataset", "Original Source", "Records", "Currency", "Date Range", "License", "Download Status", "Quality", "Model Readiness"], rows)


def candidates() -> str:
    rows = []
    for c in sorted(RESEARCH["candidates"], key=lambda c: (name(c["country"]), c["title"])):
        ready = "Access required" if c["reason"] in ACCESS else "Needs validation" if c["reason"] == "prices_converted" else "Unavailable"
        title = f"[{c['title']}]({c['url']})" if str(c["url"]).startswith("http") else c["title"]
        rows.append([name(c["country"]), title, c["source"], f"{c['records']:,}" if isinstance(c["records"], int) else "–", c["currency"], c["dates"], c["licence"], c["download"],
                     f"{TEXT['reason.' + c['reason']].rstrip('.')}. {c['note']}", ready])
    return table(["Country", "Dataset", "Original Source", "Records", "Currency", "Date Range", "License", "Download Status", "Quality", "Model Readiness"], rows)


def all_countries() -> str:
    groups: dict[str, list[str]] = {}
    known = {r["code"] for r in service.market_list()}
    for c in countries.all_countries():
        group = READINESS[state(c["code"])["status"]] if c["code"] in known else "Unavailable, nothing found"
        groups.setdefault(group, []).append(c["names"]["en"])
    order = ["Ready", "Needs processing", "Needs validation", "Access required", "Unavailable", "Unavailable, nothing found"]
    return table(["Class", "Countries", "Which"], [[g, len(groups.get(g, [])), ", ".join(sorted(groups.get(g, []))) or "none"] for g in order])


def notes() -> str:
    lines = []
    for d in sorted(REG["datasets"].values(), key=lambda d: name(d["country"])):
        points = [p for p in [d["licence_note"], *d["limitations"]] if p]
        if points:
            lines.append(f"- **{name(d['country'])}** (`{d['id']}`): " + " ".join(points))
    return "\n".join(lines)


def rules() -> str:
    p = policy
    rows = [["Cleaned ads", f"at least {p.MIN_CLEAN_ROWS:,}"], ["Ads per car model", f"at least {p.MIN_LISTINGS_PER_MODEL}, or the car model is not offered"],
            ["Brands", f"at least {p.MIN_BRANDS}"], ["Share of the three biggest brands", f"at most {p.MAX_TOP3_BRAND_SHARE:.0%}"],
            ["Ads with a mileage", f"at least {p.MIN_MILEAGE_COVERAGE:.0%}"], ["Newer cars cost more, within one car model", f"rank correlation at least {p.MIN_PRICE_YEAR_CORR}"],
            ["Higher mileage costs less, within one car model", f"rank correlation at most {p.MAX_PRICE_KM_CORR}"], ["Licence", "one of: " + ", ".join(sorted(p.ALLOWED_LICENCES))],
            ["Age of the data", f"at most {p.MAX_AGE_MONTHS} months; {p.MAX_AGE_MONTHS_HIGH_INFLATION} where yearly inflation reached {p.HIGH_INFLATION_PCT:.0f}% since the snapshot"],
            ["Test ads", f"at least {p.MIN_TEST_ROWS}"], ["Average error (MAE)", f"at least {p.MIN_MAE_GAIN_VS_BASELINE:.0%} lower than the baseline"],
            ["R² on log price", f"at least {p.MIN_R2_LOG}"], ["Median error", f"at most {p.MAX_MEDIAN_APE:.0%}"],
            ["80% range", f"holds {p.COVERAGE_RANGE[0]:.0%} to {p.COVERAGE_RANGE[1]:.0%} of test prices"],
            ["Median error and 80% range when every optional field is empty", "same limits"], ["Model file", f"at most {p.MAX_ARTIFACT_MB} MB"]]
    return table(["Rule", "Limit"], rows)


def authenticity() -> str:
    found = json.loads((ROOT / "data" / "markets" / "authenticity.json").read_text(encoding="utf-8"))["checks"]
    return table(["Country", "Check", "Rows or groups", "Result"], [[name(r["country"]), r["check"], f"{r['rows']:,}", f"{r['result']:.3f}" if r["check"].startswith("Corr") else f"{r['result']:.1%}"] for r in found])


BLOCKS = {f.__name__: f for f in (authenticity, summary, results, baseline, closed, datasets, candidates, all_countries, notes, rules)}


def main() -> int:
    stale = []
    for path in DOCS:
        old = path.read_text(encoding="utf-8")
        new = re.sub(r"<!-- begin (\w+) -->.*?<!-- end \1 -->", lambda m: f"<!-- begin {m[1]} -->\n{BLOCKS[m[1]]()}\n<!-- end {m[1]} -->", old, flags=re.S)
        if new != old:
            stale.append(path.name)
            if "--check" not in sys.argv:
                path.write_text(new, encoding="utf-8", newline="\n")
    print(("Out of date: " if "--check" in sys.argv else "Rewritten: ") + ", ".join(stale) if stale else "All tables are up to date.")
    return 1 if stale and "--check" in sys.argv else 0


if __name__ == "__main__":
    raise SystemExit(main())
