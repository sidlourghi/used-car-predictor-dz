// Shared by every page: API calls, translations, formatting, header, country picker.
// Nothing here decides a price, a currency or a model. Those come from the API.

// Change this to the deployed API address.
const API_URL = "http://127.0.0.1:8000";

const LANGUAGES = { en: "English", ar: "العربية", fr: "Français", es: "Español", it: "Italiano", de: "Deutsch" };
const PAGES = [["index.html", "nav.estimate"], ["markets.html", "nav.markets"], ["settings.html", "nav.settings"]];

const App = (() => {
  let lang = "en";
  let strings = {};
  let countries = [];

  // --- Preferences (this browser only) ---------------------------------------------------
  const prefs = {
    get(key) { try { return localStorage.getItem(`ucp.${key}`); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(`ucp.${key}`, value); } catch { /* private mode */ } },
    clear() { try { ["lang", "country"].forEach((k) => localStorage.removeItem(`ucp.${k}`)); } catch { /* private mode */ } },
  };

  // --- Translations ----------------------------------------------------------------------
  const has = (key) => key in strings;
  const t = (key, vars = {}) => (strings[key] ?? key).replace(/\{(\w+)\}/g, (m, name) => vars[name] ?? m);

  async function setLanguage(next) {
    const res = await fetch(`i18n/${next}.json`);
    strings = await res.json();
    lang = next;
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  }

  function firstLanguage() {
    const wanted = [prefs.get("lang"), ...(navigator.languages ?? []).map((l) => l.slice(0, 2))];
    return wanted.find((l) => l in LANGUAGES) ?? "en";
  }

  // --- DOM: text always goes in as text, never as HTML -----------------------------------
  const real = (children) => children.flat().filter((c) => c !== null && c !== undefined && c !== false);
  const put = (el, ...children) => el.replaceChildren(...real(children));      // replaceChildren(null) would print "null"
  function h(tag, props = {}, ...children) {
    const el = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue;
      if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
      else if (key === "class") el.className = value;
      else el.setAttribute(key, value === true ? "" : value);
    }
    el.append(...real(children));
    return el;
  }

  // Only http(s) links from the API are made clickable.
  const link = (url, text) => (/^https?:\/\//.test(url) ? h("a", { href: url, rel: "noopener", target: "_blank" }, text) : text);
  const flag = (code) => h("img", { class: "flag", src: `assets/flags/${code.toLowerCase()}.svg`, alt: "", width: 24, height: 18, loading: "lazy" });

  // --- Formatting ------------------------------------------------------------------------
  const locale = () => (lang === "ar" ? "ar-u-nu-latn" : lang);
  const number = (n, digits = 0) => new Intl.NumberFormat(locale(), { maximumFractionDigits: digits }).format(n);
  const money = (n, currency) => new Intl.NumberFormat(locale(), { style: "currency", currency, maximumFractionDigits: 0 }).format(n);
  const percent = (share, digits = 0) => new Intl.NumberFormat(locale(), { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(share);
  const month = (iso) => new Intl.DateTimeFormat(locale(), { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${iso.slice(0, 7)}-01T00:00:00Z`));
  const day = (iso) => new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeZone: "UTC" }).format(new Date(iso));

  const SHARES = ["top3_brand_share", "mileage_coverage", "mae_gain_vs_baseline", "median_ape", "interval_coverage", "essentials_median_ape", "essentials_coverage"];
  function checkValue(code, value) {
    if (typeof value !== "number") return String(value ?? "–");
    return SHARES.includes(code) ? percent(value, 1) : number(value, 2);
  }
  function checkRequired(code, rule) {
    if (code === "licence") return "✓";
    const text = rule.replace(/\d+(\.\d+)?/g, (n) => checkValue(code, Number(n)));
    const range = text.match(/^(\S.*) to (.*)$/);
    return range ? t("form.between", { min: range[1], max: range[2] }) : text.replace("<=", "≤").replace(">=", "≥");
  }
  function reason(r) {
    if (has(`reason.${r.code}`)) return t(`reason.${r.code}`);
    if (has(`check.${r.code}`)) return `${t(`check.${r.code}`)}: ${checkValue(r.code, r.value)} (${t("market.required")}: ${checkRequired(r.code, r.required)})`;
    return t("reason.technical");
  }
  const status = (code) => h("span", { class: `status status-${code}` }, t(`status.${code}`));

  // --- API -------------------------------------------------------------------------------
  class ApiError extends Error {
    constructor(detail) { super(detail.message ?? detail.code); Object.assign(this, detail); }
  }
  async function api(path, body) {
    let res;
    try {
      res = await fetch(API_URL + path, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    } catch { throw new ApiError({ code: "api_down" }); }
    const data = await res.json().catch(() => ({}));
    if (res.ok) return data;
    const d = data.detail;
    if (Array.isArray(d)) throw new ApiError({ code: "generic", field: d[0]?.loc?.at(-1) });   // shape refused by the API
    throw new ApiError(d && typeof d === "object" ? d : { code: "generic" });
  }
  function errorText(err) {
    if (!has(`error.${err.code}`)) return t("error.generic");
    return t(`error.${err.code}`, { min: number(err.min), max: number(err.max) });
  }

  // --- Countries -------------------------------------------------------------------------
  const country = (code) => countries.find((c) => c.code === code);
  const countryName = (code) => country(code)?.names[lang] ?? code;
  const byName = (a, b) => a.names[lang].localeCompare(b.names[lang], lang);
  async function loadCountries() {
    if (!countries.length) countries = (await api("/countries")).countries;
    return countries;
  }

  /** The licence-plate button that shows the chosen country and opens the picker. */
  function plate(code, onpick) {
    const chosen = country(code);
    return h("button", { type: "button", class: "plate", "aria-haspopup": "dialog", onclick: () => openPicker(code, onpick) },
      h("span", { class: "plate-band" }, chosen ? flag(chosen.code) : null, h("span", {}, chosen?.code ?? "?")),
      h("span", { class: "plate-name" }, h("span", { class: "sr-only" }, `${t("country.label")}: `), chosen ? countryName(code) : t("country.choose")),
      h("span", { class: "chevron", "aria-hidden": "true" }));
  }

  const plain = (s) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

  function openPicker(current, onpick) {
    let shown = [];
    let active = 0;
    const list = h("ul", { id: "picker-list", role: "listbox", class: "picker-list", "aria-label": t("country.label") });
    const count = h("p", { class: "picker-count", role: "status" });
    const search = h("input", { type: "search", role: "combobox", "aria-expanded": "true", "aria-controls": "picker-list", "aria-autocomplete": "list",
      "aria-label": t("country.search"), placeholder: t("country.search"), autocomplete: "off", spellcheck: "false" });
    const only = h("input", { type: "checkbox" });
    const dialog = h("dialog", { class: "picker", "aria-label": t("country.choose") },
      h("div", { class: "picker-head" }, search, h("button", { type: "button", class: "plain", onclick: () => dialog.close() }, t("country.close"))),
      h("label", { class: "check" }, only, t("country.only_available")), count, list);

    const choose = (code) => { dialog.close(); onpick(code); };
    function mark(index) {
      active = Math.max(0, Math.min(index, shown.length - 1));
      [...list.children].forEach((li, i) => li.classList.toggle("active", i === active));
      const li = list.children[active];
      if (li?.id) { search.setAttribute("aria-activedescendant", li.id); li.scrollIntoView({ block: "nearest" }); } else search.removeAttribute("aria-activedescendant");
    }
    function draw() {
      const q = plain(search.value.trim());
      shown = countries.filter((c) => (!only.checked || c.status === "available")
        && (!q || c.code.toLowerCase() === q || c.alpha3.toLowerCase() === q || plain(c.names[lang]).includes(q) || plain(c.names.en).includes(q))).sort(byName);
      list.replaceChildren(...shown.map((c) => h("li", { id: `pick-${c.code}`, role: "option", "aria-selected": String(c.code === current), onclick: () => choose(c.code) },
        flag(c.code), h("span", { class: "pick-name" }, c.names[lang], h("small", {}, [c.code, c.currency].filter(Boolean).join(", "))), status(c.status))));
      count.textContent = shown.length ? t("country.shown", { n: number(shown.length) }) : t("country.none", { q: search.value.trim() });
      mark(q ? 0 : Math.max(0, shown.findIndex((c) => c.code === current)));
    }
    search.addEventListener("input", draw);
    only.addEventListener("change", draw);
    search.addEventListener("keydown", (e) => {
      const move = { ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8 }[e.key];
      if (move) { e.preventDefault(); mark(active + move); }
      if (e.key === "Enter" && shown[active]) { e.preventDefault(); choose(shown[active].code); }
    });
    dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
    dialog.addEventListener("close", () => dialog.remove());
    document.body.append(dialog);
    dialog.showModal();
    draw();
    search.focus();
  }

  // --- Page frame ------------------------------------------------------------------------
  function frame(render) {
    const here = location.pathname.split("/").pop() || "index.html";
    const current = here === "market.html" ? "markets.html" : here;
    const select = h("select", { "aria-label": t("nav.language"), onchange: (e) => changeLanguage(e.target.value, render) },
      Object.entries(LANGUAGES).map(([code, name]) => h("option", { value: code, lang: code, selected: code === lang }, name)));
    document.getElementById("header").replaceChildren(
      h("a", { class: "skip", href: "#main" }, t("app.skip")),
      h("a", { class: "wordmark", href: "index.html" }, t("app.title")),
      h("nav", { "aria-label": t("nav.label") }, PAGES.map(([href, key]) => h("a", { href, "aria-current": href === current ? "page" : null }, t(key)))),
      select);
    document.getElementById("footer").textContent = t("app.footer");
    document.title = document.querySelector("h1")?.textContent ? `${document.querySelector("h1").textContent} | ${t("app.title")}` : t("app.title");
  }

  async function changeLanguage(next, render) {
    prefs.set("lang", next);
    await setLanguage(next);
    await render();
    frame(render);
  }

  /** Every page calls this once. `render` redraws the page; it also runs after a language change. */
  async function start(render) {
    await setLanguage(firstLanguage());
    frame(render);
    try { await render(); } catch (err) { showFatal(err); }
    frame(render);
  }
  function showFatal(err) {
    if (!(err instanceof ApiError)) console.error(err);
    document.getElementById("content").replaceChildren(h("p", { class: "message message-bad", role: "alert" }, errorText(err)));
  }

  const loadedCountries = () => countries;

  return { api, byName, changeLanguage, checkRequired, checkValue, countryName, country, day, errorText, flag, h, has, link, loadCountries, loadedCountries,
    money, month, number, percent, plate, prefs, put, reason, setLanguage, start, status, t, get lang() { return lang; } };
})();
