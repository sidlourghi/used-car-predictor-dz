// One country: its data, its model, how it was tested, and what else was examined.
const { h, t } = App;
const code = (new URLSearchParams(location.search).get("country") ?? App.prefs.get("country") ?? "").toUpperCase();

const facts = (rows) => h("dl", { class: "facts" }, rows.filter(([, v]) => v !== null && v !== undefined && v !== "")
  .map(([key, value]) => h("div", {}, h("dt", {}, t(key)), h("dd", {}, value))));
const table = (heads, rows) => h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, heads.map((x) => h("th", { scope: "col" }, x)))),
  h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c, i) => h(i ? "td" : "th", i ? {} : { scope: "row" }, c)))))));
const english = (text) => h("span", { lang: "en", dir: "ltr" }, text);

async function render() {
  await App.loadCountries();
  const market = await App.api(`/markets/${encodeURIComponent(code)}`);
  let model = null;
  if (market.datasets.length) try { model = await App.api(`/markets/${code}/model-info`); } catch (err) { if (err.code !== "no_model") throw err; }
  const name = App.countryName(code);
  document.querySelector("h1").replaceChildren(App.flag(code), name);
  const open = market.status === "available";
  App.put(document.getElementById("content"),
    h("p", {}, App.status(market.status)), h("p", {}, t(`help.${market.status}`)),
    open ? h("p", {}, h("a", { class: "go", href: `index.html?country=${code}` }, t("market.estimate", { country: name })))
      : h("section", {}, h("h2", {}, t("market.why")), h("ul", {}, market.reasons.map((r) => h("li", {}, App.reason(r)))), h("p", {}, t("closed.no_borrow"))),
    ...market.datasets.map(dataset), ...(model ? [modelSection(model)] : []), ...(market.examined.length ? [examined(market.examined)] : []));
}

function dataset(d) {
  return h("section", {}, h("h2", {}, t("market.data")),
    facts([["market.dataset", App.link(d.landing_url, english(d.title))], ["market.publisher", english(d.publisher)], ["market.upstream", english(d.upstream)],
      ["market.licence", d.non_commercial ? `${d.licence} (${t("market.non_commercial")})` : d.licence],
      ["markets.currency", d.currency], ["market.collected", App.month(d.snapshot_date)], ["market.valid_until", App.month(d.valid_until)],
      ["market.rows", t("market.rows_value", { used: App.number(d.clean_rows), raw: App.number(d.raw_rows) })],
      ["market.years", d.year_range && h("bdi", {}, d.year_range.join("–"))]]),
    h("p", { class: "message message-warn" }, t("market.terms")),
    d.limitations.length || d.licence_note ? h("div", {}, h("h3", {}, t("market.notes")), h("ul", { lang: "en", dir: "ltr" }, [d.licence_note, ...d.limitations].filter(Boolean).map((x) => h("li", {}, x)))) : null,
    checks(d.quality.checks));
}

const checks = (list) => h("details", {}, h("summary", {}, t("market.checks")),
  table(["market.checks", "market.measured", "market.required", "market.result"].map((k) => t(k)), list.map((c) => [t(`check.${c.check}`), App.checkValue(c.check, c.value),
    App.checkRequired(c.check, c.required), h("span", { class: c.passed ? "ok" : "bad" }, t(c.passed ? "market.passed" : "market.failed"))])));

function modelSection(m) {
  const money = (n) => App.money(n, m.currency);
  const group = (kind, g) => (App.has(`group.${g}`) ? t(`group.${g}`) : kind === "fuel" ? t(`fuel.${g}`) : h("span", { class: "names" }, g));
  return h("section", {}, h("h2", {}, t("market.model")),
    m.active ? null : h("p", { class: "message message-warn" }, t("market.refused")),
    facts([["market.model_version", h("bdi", {}, m.id)], ["market.trained_at", App.day(m.trained_at)], ["metric.median_ape_pct", App.percent(m.metrics.median_ape_pct / 100, 1)],
      ["metric.mae", money(m.metrics.mae)], ["metric.r2", App.number(m.metrics.r2, 2)], ["metric.coverage", App.percent(m.interval.coverage_test, 1)]]),
    h("p", {}, t("market.tested", { n: App.number(m.test_rows) })),
    m.essentials ? h("p", {}, t("market.essentials", { error: App.percent(m.essentials.median_ape_pct / 100, 1), inside: App.percent(m.essentials.coverage_test, 1) })) : null,
    m.comparison ? h("div", {}, h("h3", {}, t("market.comparison")),
      table([t("market.model"), ...["mae", "rmse", "mape_pct", "median_ape_pct", "r2"].map((k) => t(`metric.${k}`))],
        m.comparison.map((c) => [h("span", {}, t(`algorithm.${c.model}`), c.model === m.algorithm ? h("strong", {}, ` (${t("market.chosen")})`) : null), money(c.mae), money(c.rmse),
          App.percent(c.mape_pct / 100, 1), App.percent(c.median_ape_pct / 100, 1), App.number(c.r2, 3)]))) : null,
    m.segments ? h("div", {}, h("h3", {}, t("market.where_better")),
      Object.entries(m.segments).filter(([, rows]) => rows.length).map(([kind, rows], i) => h("details", { open: i === 0 }, h("summary", {}, t(`segment.${kind}`)),
        table([t("market.group"), t("check.test_rows"), t("metric.median_ape_pct"), t("metric.mae"), t("metric.coverage")],
          rows.map((r) => [group(kind, r.group), App.number(r.rows), App.percent(r.median_ape_pct / 100, 1), money(r.mae), App.percent(r.coverage)]))))) : null,
    checks(m.validation.checks));
}

const examined = (list) => h("section", {}, h("h2", {}, t("market.examined")),
  table(["market.dataset", "market.records", "market.dates", "market.licence", "market.verdict"].map((k) => t(k)),
    list.map((c) => [App.link(c.url, english(c.title)), c.records === null ? "–" : App.number(c.records), c.dates, english(c.licence), t(`reason.${c.reason}`)])));

App.start(render);
