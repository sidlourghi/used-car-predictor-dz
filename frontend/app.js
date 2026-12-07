// Change this to your deployed API URL in Week 4.
const API_URL = "http://127.0.0.1:8000";

const $ = (id) => document.getElementById(id);
let options = null;

const fmtDzd = (n) => new Intl.NumberFormat("fr-DZ").format(n) + " DA";
const fmtMillions = (n) => `${Math.round(n / 10000)} millions`;
const titleCase = (s) => s.replace(/\b\w/g, (c) => c.toUpperCase());

function fillSelect(select, values, placeholder = "—") {
  select.innerHTML = `<option value="">${placeholder}</option>` +
    values.map((v) => `<option value="${v}">${titleCase(v)}</option>`).join("");
}

async function loadOptions() {
  try {
    const res = await fetch(`${API_URL}/options`);
    options = await res.json();
    fillSelect($("brand"), options.brands, "Choose a brand");
    fillSelect($("fuel"), options.fuels);
    fillSelect($("gearbox"), options.gearboxes);
    fillSelect($("wilaya"), options.wilayas);
    const [minY, maxY] = options.year_range;
    Object.assign($("year"), { min: minY, max: maxY + 1, placeholder: String(maxY - 8) });
  } catch {
    showError("Cannot reach the API. Is it running?");
  }
}

$("brand").addEventListener("change", (e) => {
  const models = options?.models_by_brand[e.target.value] ?? [];
  fillSelect($("model"), models, models.length ? "Choose a model" : "Choose a brand first");
  $("model").disabled = !models.length;
});

function showError(msg) {
  $("error").textContent = msg;
  $("error").hidden = false;
}

$("car-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("error").hidden = true;
  $("submit").disabled = true;
  $("submit").textContent = "Estimating…";

  const num = (id) => ($(id).value === "" ? null : Number($(id).value));
  const str = (id) => $(id).value || null;
  const body = {
    brand: str("brand"), model: str("model"), year: num("year"),
    mileage_km: num("mileage_km"), fuel: str("fuel"), gearbox: str("gearbox"),
    wilaya: str("wilaya"), engine_cc: num("engine_cc"),
  };

  try {
    const res = await fetch(`${API_URL}/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail?.[0]?.msg ?? err.detail ?? `Error ${res.status}`);
    }
    const p = await res.json();
    $("price").textContent = `${fmtMillions(p.price_dzd)} · ${fmtDzd(p.price_dzd)}`;
    $("range").textContent = `Between ${fmtMillions(p.low_dzd)} and ${fmtMillions(p.high_dzd)}`;
    $("version").textContent = p.model_version;
    $("result").hidden = false;
  } catch (err) {
    showError(err.message);
  } finally {
    $("submit").disabled = false;
    $("submit").textContent = "Estimate price";
  }
});

loadOptions();
