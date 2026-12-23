// Home page: choose a country, describe the car, see the price range.
// The form is drawn from GET /markets/{country}/options, so each country shows only the fields its data has.
const { h, t } = App;

const state = { country: null, options: null, values: {}, result: null, request: 0 };
const box = (id) => document.getElementById(id);

const fromUrl = new URLSearchParams(location.search).get("country")?.toUpperCase();

async function render() {
  await App.loadCountries();
  state.country ??= [fromUrl, App.prefs.get("country")].find((c) => App.country(c)) ?? null;
  App.put(box("plate"), App.plate(state.country, chooseCountry));
  await drawCountry();
}

async function chooseCountry(code) {
  App.prefs.set("country", code);
  history.replaceState(null, "", "index.html");
  Object.assign(state, { country: code, options: null, values: {}, result: null });
  App.put(box("plate"), App.plate(code, chooseCountry));
  box("plate").firstChild.focus();
  await drawCountry();
}

async function drawCountry() {
  const request = ++state.request;              // a slow answer for the previous country is ignored
  const content = box("content");
  if (!state.country) return App.put(content, availableCountries());
  if (App.country(state.country).status !== "available") return drawClosed(content, request);
  if (!state.options) {
    App.put(content, h("p", { role: "status" }, t("form.loading")));
    try {
      const options = await App.api(`/markets/${state.country}/options`);
      if (request !== state.request) return;
      state.options = options;
    } catch (err) {
      if (request === state.request) App.put(content, h("p", { class: "message message-bad", role: "alert" }, App.errorText(err)));
      return;
    }
  }
  App.put(content, h("div", { class: "estimate" }, form(), h("div", { id: "result", class: "result", role: "status" })));
  drawResult();
}

// --- Form --------------------------------------------------------------------------------

const brandOf = () => state.options.brands.find((b) => b.code === state.values.brand);
const modelOf = () => brandOf()?.models.find((m) => m.code === state.values.model);

function choicesFor(field) {
  if (field.name === "brand") return state.options.brands;
  if (field.name === "model") return brandOf()?.models ?? [];
  if (field.name === "trim") return modelOf()?.trims ?? [];
  if (field.name === "region") return field.options;
  return field.options.map((code) => ({ code, label: t(`${field.name}.${code}`) }));
}

function labelFor(field) {
  if (field.name === "mileage") return t(`field.mileage_${field.unit}`);
  if (field.name === "region") return t(App.has(`region.${field.kind}`) ? `region.${field.kind}` : "region.region");
  return t(`field.${field.name}`);
}

function emptyChoice(field) {
  if (field.name === "model" && !brandOf()) return t("form.brand_first");
  if (field.name === "trim" && !modelOf()) return t("form.model_first");
  return t(field.required ? "form.choose" : "form.usual");
}

function fillChoices(select, field) {
  const list = choicesFor(field);
  const sorted = field.options && field.name !== "region" ? list : [...list].sort((a, b) => a.label.localeCompare(b.label, App.lang, { numeric: true }));
  App.put(select, h("option", { value: "" }, emptyChoice(field)),
    ...sorted.map((c) => h("option", { value: c.code, selected: state.values[field.name] === c.code }, c.label)));
  select.disabled = !list.length;
}

function control(field) {
  const id = `f-${field.name}`;
  const common = { id, name: field.name, "aria-describedby": `${id}-help`, "aria-required": field.required ? "true" : null };
  if (field.type === "choice") {
    const select = h("select", { ...common, onchange: (e) => changed(field, e.target.value || null) });
    fillChoices(select, field);
    return select;
  }
  return h("input", { ...common, type: "number", inputmode: "numeric", min: field.min, max: field.max, step: "any", value: state.values[field.name] ?? null,
    oninput: (e) => changed(field, e.target.value === "" ? null : Number(e.target.value)) });
}

function changed(field, value) {
  state.values[field.name] = value;
  setError(field.name, null);
  for (const name of { brand: ["model", "trim"], model: ["trim"] }[field.name] ?? []) {
    const child = state.options.fields.find((f) => f.name === name);
    if (!child) continue;
    state.values[name] = null;
    fillChoices(box(`f-${name}`), child);
  }
  if (state.result) { state.result = null; drawResult(); }       // the old price no longer describes this car
}

function form() {
  const groups = state.options.fields.map((field) => {
    const range = field.type === "number"
      ? t("form.between", field.name === "year" ? { min: field.min, max: field.max } : { min: App.number(field.min), max: App.number(field.max) }) : "";
    return h("div", { class: `field field-${field.name}` },
      h("label", { for: `f-${field.name}` }, labelFor(field), field.required ? null : h("span", { class: "optional" }, ` (${t("form.optional")})`)),
      control(field), h("p", { id: `f-${field.name}-help`, class: "help", "data-range": range }, range));
  });
  return h("form", { class: "car", novalidate: true, "aria-label": t("form.title"), onsubmit: submit },
    groups, h("p", { id: "form-error", class: "message message-bad", role: "alert", hidden: true }), h("button", { class: "go", id: "go" }, t("form.submit")));
}

function setError(name, text) {
  const input = box(`f-${name}`);
  const help = box(`f-${name}-help`);
  if (!input) return false;
  input.toggleAttribute("aria-invalid", Boolean(text));
  if (text) input.setAttribute("aria-invalid", "true");
  help.textContent = text ?? help.dataset.range;
  help.classList.toggle("help-bad", Boolean(text));
  return true;
}

/** Quick checks for the visitor. The API checks everything again and has the last word. */
function firstProblem() {
  let first = null;
  for (const f of state.options.fields) {
    const v = state.values[f.name];
    let problem = null;
    if (v === null || v === undefined || Number.isNaN(v)) problem = f.required ? { code: "field_required" } : null;
    else if (f.type === "number" && (v < f.min || v > f.max)) problem = { code: "out_of_range", min: f.min, max: f.max };
    if (problem) { setError(f.name, problem.code === "out_of_range" && f.name === "year" ? t("error.out_of_range", problem) : App.errorText(problem)); first ??= f.name; }
  }
  return first;
}

async function submit(event) {
  event.preventDefault();
  box("form-error").hidden = true;
  const problem = firstProblem();
  if (problem) return box(`f-${problem}`).focus();
  const asked = JSON.stringify([state.country, state.values]);
  const outdated = () => asked !== JSON.stringify([state.country, state.values]);     // edited while we waited
  box("go").disabled = true;
  box("go").textContent = t("form.working");
  try {
    const car = Object.fromEntries(Object.entries(state.values).filter(([, v]) => v !== null));
    const result = await App.api(`/markets/${state.country}/predict`, { ...car, currency: state.options.currency });
    if (outdated()) return;
    state.result = result;
    drawResult();
    box("result").scrollIntoView({ block: "nearest" });
  } catch (err) {
    if (outdated()) return;
    if (!(err.field && setError(err.field, App.errorText(err)))) Object.assign(box("form-error"), { textContent: App.errorText(err), hidden: false });
  } finally {
    if (box("go")) Object.assign(box("go"), { disabled: false, textContent: t("form.submit") });
  }
}

// --- Result ------------------------------------------------------------------------------

function assumedText([name, value]) {
  const field = state.options.fields.find((f) => f.name === name);
  const shown = typeof value === "number" ? App.number(value) : choicesFor(field).find((c) => c.code === value)?.label ?? value;
  return h("li", {}, `${labelFor(field)}: `, h("bdi", {}, shown));
}

function drawResult() {
  const r = state.result;
  const target = box("result");
  if (!r) return App.put(target, h("p", { class: "result-empty" }, t("result.empty")));
  const at = r.high > r.low ? ((r.price - r.low) / (r.high - r.low)) * 100 : 50;
  const assumed = Object.entries(r.assumed);
  const facts = [["result.as_of", App.month(r.as_of)], ["result.listings", App.number(r.listings)], ["result.error", App.percent(r.median_error_pct / 100, 1)]];
  App.put(target,
    h("h2", {}, t("result.title")),
    h("p", { class: "price-plate" }, h("bdi", {}, App.money(r.price, r.currency))),
    r.price_million_centimes === undefined ? null : h("p", { class: "centimes" }, t("result.centimes", { n: App.number(r.price_million_centimes) })),
    h("p", { class: "range" }, t("result.range", { low: App.money(r.low, r.currency), high: App.money(r.high, r.currency) })),
    h("div", { class: "scale", "aria-hidden": "true" }, h("span", { style: `inset-inline-start:${at}%` })),
    h("p", {}, t("result.range_note")), h("p", {}, t("result.asking")),
    r.listings < 30 ? h("p", { class: "message message-warn" }, t("result.few")) : null,
    assumed.length ? h("div", {}, h("p", {}, t("result.assumed")), h("ul", {}, assumed.map(assumedText))) : null,
    h("dl", { class: "facts" }, facts.map(([key, value]) => h("div", {}, h("dt", {}, t(key)), h("dd", {}, value)))),
    h("p", {}, h("a", { href: `market.html?country=${r.country}` }, t("result.more"))));
}

// --- Countries without estimates ---------------------------------------------------------

function availableCountries() {
  const open = App.loadedCountries().filter((c) => c.status === "available").sort(App.byName);
  return h("section", {}, h("h2", {}, t("closed.available")),
    h("ul", { class: "country-links" }, open.map((c) => h("li", {}, h("button", { type: "button", onclick: () => chooseCountry(c.code) }, App.flag(c.code), c.names[App.lang])))));
}

async function drawClosed(content, request) {
  const code = state.country;
  let market;
  try { market = await App.api(`/markets/${code}`); } catch (err) { App.put(content, h("p", { class: "message message-bad", role: "alert" }, App.errorText(err))); return; }
  if (request !== state.request) return;
  App.put(content,
    h("section", { class: "closed" }, h("h2", {}, t("closed.title", { country: App.countryName(code) })), h("p", {}, App.status(market.status)),
      h("p", {}, t(`help.${market.status}`)), h("h3", {}, t("closed.missing")), h("ul", {}, market.reasons.map((r) => h("li", {}, App.reason(r)))),
      h("p", {}, t("closed.no_borrow")), h("p", {}, h("a", { href: `market.html?country=${code}` }, t("closed.more")))),
    availableCountries());
}

App.start(render);
