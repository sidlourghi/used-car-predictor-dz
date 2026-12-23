// Change this to your deployed API URL in Week 4.
const API_URL = "http://127.0.0.1:8000";

const $ = (id) => document.getElementById(id);
let options = null;
let modelInfo = null;

const titleCase = (s) => s.replace(/\b\w/g, (c) => c.toUpperCase());
const fmtMoney = (n, currency) => new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 }).format(n) + " " + currency;

function fillSelect(select, values, placeholder = "—") {
  select.innerHTML = `<option value="">${placeholder}</option>` +
    values.map((v) => `<option value="${v}">${titleCase(v)}</option>`).join("");
}

function showError(msg) {
  $("error").textContent = msg;
  $("error").hidden = false;
}

async function loadModelInfo() {
  try {
    const res = await fetch(`${API_URL}/model-info`);
    modelInfo = await res.json();
    const banner = $("dataset-banner");
    if (modelInfo.consistency_error) {
      banner.textContent = "This model is misconfigured and cannot be trusted: " + modelInfo.consistency_error;
      banner.className = "banner banner-error";
    } else {
      banner.textContent = `Active model trained on ${modelInfo.country} market data (${modelInfo.currency}). ` +
        `This is NOT an Algerian-market price — see the limitations note below.`;
      banner.className = modelInfo.country === "Algeria" ? "banner" : "banner banner-warning";
    }
    banner.hidden = false;
  } catch {
    // non-fatal: the prediction form still works without this banner
  }
}

async function loadOptions() {
  try {
    const res = await fetch(`${API_URL}/options`);
    options = await res.json();
    fillSelect($("brand"), options.brands, "Choose a brand");
    fillSelect($("fuel"), options.fuels);
    fillSelect($("gearbox"), options.gearboxes);
    const [minY, maxY] = options.year_range;
    Object.assign($("year"), { min: minY, max: maxY + 1, placeholder: String(maxY - 8) });

    const hasWilaya = options.wilayas && options.wilayas.length > 0;
    $("wilaya-row").hidden = !hasWilaya;
    if (hasWilaya) fillSelect($("wilaya"), options.wilayas);
  } catch {
    showError("Cannot reach the API. Is it running?");
  }
}

$("brand").addEventListener("change", (e) => {
  const models = options?.models_by_brand[e.target.value] ?? [];
  fillSelect($("model"), models, models.length ? "Choose a model" : "Choose a brand first");
  $("model").disabled = !models.length;
});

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
    wilaya: $("wilaya-row").hidden ? null : str("wilaya"), engine_cc: num("engine_cc"),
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
    $("price").textContent = fmtMoney(p.price, p.currency);
    $("range").textContent = `Between ${fmtMoney(p.low, p.currency)} and ${fmtMoney(p.high, p.currency)}`;
    $("millions").textContent = p.price_millions != null ? `(${Math.round(p.price_millions)} millions)` : "";
    $("version").textContent = p.model_version;
    $("result-country").textContent = p.country;
    $("result").hidden = false;
  } catch (err) {
    showError(err.message);
  } finally {
    $("submit").disabled = false;
    $("submit").textContent = "Estimate price";
  }
});

loadModelInfo();
loadOptions();
