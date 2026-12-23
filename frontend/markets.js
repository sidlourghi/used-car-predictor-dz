// Every country and whether estimates work there.
const { h, t } = App;
const view = { status: "", text: "" };

async function render() {
  await App.loadCountries();
  const details = Object.fromEntries((await App.api("/markets")).markets.map((m) => [m.code, m]));
  const all = App.loadedCountries();
  const open = all.filter((c) => c.status === "available");
  const statuses = ["available", "temporarily_unavailable", "validation_required", "model_training", "dataset_processing", "access_required", "dataset_needed"]
    .filter((s) => all.some((c) => c.status === s));
  const body = h("tbody");
  const count = h("p", { class: "picker-count", role: "status" });

  function draw() {
    const q = view.text.trim().toLowerCase();
    const rows = all.filter((c) => (!view.status || c.status === view.status) && (!q || c.code.toLowerCase() === q || c.names[App.lang].toLowerCase().includes(q)))
      .sort((a, b) => statuses.indexOf(a.status) - statuses.indexOf(b.status) || App.byName(a, b));
    App.put(body, ...rows.map((c) => row(c, details[c.code])));
    count.textContent = rows.length ? t("country.shown", { n: App.number(rows.length) }) : t("country.none", { q: view.text });
  }
  const cell = (key, value) => h("td", { "data-label": t(key), class: value ? null : "blank" }, value || "–");
  const row = (c, m) => h("tr", {},
    h("th", { scope: "row" }, App.flag(c.code), h("a", { href: `market.html?country=${c.code}` }, c.names[App.lang])),
    h("td", { "data-label": t("markets.filter") }, App.status(c.status)),
    cell("markets.currency", m?.currency ?? c.currency), cell("markets.as_of", m?.as_of && App.month(m.as_of)),
    cell("markets.listings", m?.listings && App.number(m.listings)), cell("markets.error", m?.median_error_pct && App.percent(m.median_error_pct / 100, 1)));

  App.put(document.getElementById("content"),
    h("p", { class: "count" }, t("markets.count", { n: App.number(open.length), total: App.number(all.length) })),
    h("div", { class: "filters" },
      h("input", { type: "search", "aria-label": t("country.search"), placeholder: t("country.search"), value: view.text, oninput: (e) => { view.text = e.target.value; draw(); } }),
      h("label", {}, t("markets.filter"), h("select", { onchange: (e) => { view.status = e.target.value; draw(); } }, h("option", { value: "" }, t("markets.all")),
        statuses.map((s) => h("option", { value: s, selected: s === view.status }, t(`status.${s}`)))))),
    count,
    h("table", { class: "stack" }, h("thead", {}, h("tr", {}, ["country.label", "markets.filter", "markets.currency", "markets.as_of", "markets.listings", "markets.error"]
      .map((k) => h("th", { scope: "col" }, t(k))))), body));
  draw();
}

App.start(render);
