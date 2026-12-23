// Language and country are separate choices, stored in this browser only.
const { h, t } = App;
let message = null;

async function render() {
  await App.loadCountries();
  const pick = (code) => { App.prefs.set("country", code); message = null; render(); };
  App.put(document.getElementById("content"),
    h("p", { class: "message", role: "status", hidden: !message }, message && t(message)),
    h("section", {}, h("h2", {}, t("nav.language")),
      h("div", { class: "languages", role: "radiogroup", "aria-label": t("nav.language") }, Object.entries(LANGUAGES).map(([code, name]) => h("label", { class: "check" },
        h("input", { type: "radio", name: "language", value: code, checked: code === App.lang, onchange: () => { message = null; App.changeLanguage(code, render); } }), h("span", { lang: code }, name)))),
      h("p", {}, t("settings.language_note"))),
    h("section", {}, h("h2", {}, t("country.label")), App.plate(App.prefs.get("country"), pick)),
    h("section", {}, h("button", { type: "button", class: "plain", onclick: () => { App.prefs.clear(); message = "settings.reset_done"; render(); } }, t("settings.reset"))),
    h("section", {}, h("h2", {}, t("settings.tools")), h("ul", {},
      h("li", {}, h("a", { href: "datasets.html" }, t("settings.tool_datasets"))), h("li", {}, h("a", { href: "add-dataset.html" }, t("settings.tool_add"))))));
}

App.start(render);
