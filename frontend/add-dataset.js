// Change this to your deployed API URL in Week 4.
const API_URL = "http://127.0.0.1:8000";

const $ = (id) => document.getElementById(id);

// Column names and cell values come straight from whatever CSV was uploaded —
// never trust them as HTML. Escape before interpolating into innerHTML.
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

const STANDARD_TARGETS = [
  "brand", "model", "year", "mileage_km", "fuel", "gearbox", "engine_cc", "wilaya",
  "listing_date", "price", "brand_model_combined", "",
];
const TARGET_LABELS = {
  "": "(ignore this column)", brand: "brand", model: "model", year: "year",
  mileage_km: "mileage_km (odometer)", fuel: "fuel", gearbox: "gearbox / transmission",
  engine_cc: "engine_cc", wilaya: "wilaya / province", listing_date: "listing_date",
  price: "price", brand_model_combined: "brand + model (combined, will be split)",
};

let state = { uploadId: null, columns: [], mapping: {}, unmapped: [] };

function showError(msg) {
  $("error").textContent = msg;
  $("error").hidden = false;
}
function clearError() {
  $("error").hidden = true;
}
function setStep(n) {
  document.querySelectorAll("#steps li").forEach((li, i) => li.classList.toggle("active", i < n));
}

async function api(path, options = {}) {
  const res = await fetch(`${API_URL}${path}`, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail ? JSON.stringify(body.detail) : `Error ${res.status}`);
  return body;
}

// --- Step 1: upload --------------------------------------------------------

$("upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const file = $("file").files[0];
  if (!file) return showError("Choose a CSV file first.");

  const form = new FormData();
  form.append("file", file);
  form.append("name", $("name").value);
  form.append("country", $("country").value);
  form.append("currency", $("currency").value);
  form.append("mileage_unit", $("mileage_unit").value);
  if ($("price_column").value) form.append("price_column", $("price_column").value);
  if ($("source").value) form.append("source", $("source").value);
  if ($("license").value) form.append("license", $("license").value);
  if ($("description").value) form.append("description", $("description").value);

  $("upload-btn").disabled = true;
  $("upload-btn").textContent = "Uploading…";
  try {
    const body = await api("/datasets/upload", { method: "POST", body: form });
    state.uploadId = body.upload_id;
    state.columns = body.columns_detected;
    state.mapping = body.suggested_mapping;
    state.unmapped = body.unmapped_columns;
    renderPreview(body.columns_detected, body.preview);
    renderMapping(body.columns_detected, body.suggested_mapping, body.unmapped_columns, body.missing_required_fields);
    $("section-mapping").hidden = false;
    setStep(2);
  } catch (err) {
    showError("Upload failed: " + err.message);
  } finally {
    $("upload-btn").disabled = false;
    $("upload-btn").textContent = "Upload";
  }
});

function renderPreview(columns, rows) {
  $("preview-table").querySelector("thead").innerHTML =
    "<tr>" + columns.map((c) => `<th>${esc(c)}</th>`).join("") + "</tr>";
  $("preview-table").querySelector("tbody").innerHTML = rows.map((r) =>
    "<tr>" + columns.map((c) => `<td>${r[c] == null ? "" : esc(r[c])}</td>`).join("") + "</tr>"
  ).join("");
}

function renderMapping(columns, mapping, unmapped, missingRequired) {
  const options = STANDARD_TARGETS.map((t) => `<option value="${t}">${esc(TARGET_LABELS[t])}</option>`).join("");
  $("mapping-table").querySelector("tbody").innerHTML = columns.map((col) => {
    const current = mapping[col] || "";
    const needsMapping = unmapped.includes(col);
    const sel = options.replace(`value="${current}"`, `value="${current}" selected`);
    return `<tr><td>${esc(col)}${needsMapping ? ' <span class="tag tag-warning">needs mapping</span>' : ""}</td>` +
           `<td><select data-raw-col="${esc(col)}">${sel}</select></td></tr>`;
  }).join("");
  showMissingRequired(missingRequired);
}

function showMissingRequired(missing) {
  const el = $("missing-required");
  if (missing && missing.length) {
    el.textContent = "Still missing required fields: " + missing.join(", ");
    el.hidden = false;
  } else {
    el.hidden = true;
  }
}

// --- Step 2: confirm mapping -------------------------------------------------

$("confirm-mapping-btn").addEventListener("click", async () => {
  clearError();
  const overrides = {};
  let combinedCol = null;
  document.querySelectorAll("#mapping-table select").forEach((sel) => {
    const col = sel.dataset.rawCol;
    if (sel.value === "brand_model_combined") combinedCol = col;
    else if (sel.value) overrides[col] = sel.value;
  });

  try {
    const body = await api(`/datasets/${state.uploadId}/map`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mapping_overrides: overrides, combined_name_column: combinedCol }),
    });
    showMissingRequired(body.missing_required_fields);
    if (body.missing_required_fields.length) return;
    const report = await api(`/datasets/${state.uploadId}/validate`, { method: "POST" });
    renderReport(report.report, report.ok_to_register);
    $("section-validate").hidden = false;
    setStep(3);
  } catch (err) {
    showError("Mapping/validation failed: " + err.message);
  }
});

function renderReport(report, okToRegister) {
  const rows = [
    ["Total rows", report.total_rows], ["Valid rows", report.valid_rows],
    ["Invalid rows", report.invalid_rows], ["Duplicate rows", report.duplicate_rows],
    ["Country", report.country], ["Currency", report.currency],
    ["Mileage unit", report.mileage_unit], ["Columns detected", report.columns_detected.join(", ")],
  ];
  $("report-table").querySelector("tbody").innerHTML = rows.map(([k, v]) =>
    `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`
  ).join("");

  const msgs = [];
  if (report.errors.length) msgs.push(`<p class="banner banner-error">${report.errors.map(esc).join("<br>")}</p>`);
  if (report.warnings.length) msgs.push(`<p class="banner banner-warning">${report.warnings.map(esc).join("<br>")}</p>`);
  $("report-messages").innerHTML = msgs.join("");
  $("register-btn").disabled = !okToRegister;
}

// --- Step 3: register --------------------------------------------------------

$("register-btn").addEventListener("click", async () => {
  clearError();
  $("register-btn").disabled = true;
  try {
    const entry = await api(`/datasets/${state.uploadId}/register`, { method: "POST" });
    state.datasetId = entry.dataset_id;
    $("register-summary").textContent =
      `Registered as "${entry.dataset_id}" — ${entry.n_rows} rows, ${entry.country}/${entry.currency}, status: ${entry.status}.`;
    $("section-register").hidden = false;
    $("train-btn").disabled = false;
    setStep(4);
  } catch (err) {
    showError("Registration failed: " + err.message);
    $("register-btn").disabled = false;
  }
});

// --- Step 4/5: activate dataset, train, activate model ----------------------

$("activate-dataset-btn").addEventListener("click", async () => {
  clearError();
  const confirm = $("confirm-activate-dataset").checked;
  try {
    const body = await api(`/datasets/${state.datasetId}/activate`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirm }),
    });
    $("activate-dataset-result").textContent = confirm
      ? `Activated "${body.activated}" (previously active: ${body.previous_active ?? "none"}).`
      : `Dry run: would activate "${body.requested}" (currently active: ${body.current_active ?? "none"}). Check the box and click again to confirm.`;
  } catch (err) {
    showError("Dataset activation failed: " + err.message);
  }
});

$("train-btn").addEventListener("click", async () => {
  clearError();
  $("train-btn").disabled = true;
  $("train-btn").textContent = "Training… (this can take a few seconds)";
  try {
    const body = await api("/models/train", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataset_id: state.datasetId }),
    });
    state.candidateModelPath = body.model_path;
    const m = body.metrics;
    $("train-result").innerHTML = `<p>Best model: <strong>${esc(m.best_model)}</strong> | ` +
      `80% interval coverage: ${(m.interval_coverage_test * 100).toFixed(1)}%</p>` +
      `<table><thead><tr><th>Model</th><th>MAE</th><th>MAPE</th><th>R²</th></tr></thead><tbody>` +
      m.comparison.map((r) => `<tr><td>${esc(r.model)}</td><td>${Math.round(r.mae).toLocaleString()}</td>` +
        `<td>${r.mape_pct}%</td><td>${r.r2}</td></tr>`).join("") + `</tbody></table>`;
    $("confirm-activate-model").disabled = false;
    $("activate-model-btn").disabled = false;
  } catch (err) {
    showError("Training failed: " + err.message);
  } finally {
    $("train-btn").disabled = false;
    $("train-btn").textContent = "Train model on this dataset";
  }
});

$("activate-model-btn").addEventListener("click", async () => {
  clearError();
  const confirm = $("confirm-activate-model").checked;
  try {
    const body = await api("/models/activate", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_path: state.candidateModelPath, confirm }),
    });
    $("activate-model-result").textContent = confirm
      ? `Activated. Previous model (dataset: ${body.previous ? body.previous.dataset_id : "none"}) archived. Restart the API to pick it up.`
      : `Dry run — candidate: ${JSON.stringify(body.candidate)}. Check the box and click again to confirm.`;
  } catch (err) {
    showError("Model activation failed: " + err.message);
  }
});
