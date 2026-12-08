"use strict";
const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.hash.slice(1));
const token = params.get("token") || "";
if (location.hash) history.replaceState(null, "", location.pathname);
let providerModels = {}, activeReview = null, activePackage = null;
let selectedFiles = new Set();
function notice(message, error = false) {
  const el = $("notice"); el.hidden = !message; el.textContent = message;
  el.classList.toggle("error", error);
}
function setOptions(select, names, initial) {
  const previous = initial || select.value;
  select.replaceChildren();
  for (const name of names) {
    const option = document.createElement("option");
    option.value = name; option.textContent = name; select.append(option);
  }
  if (names.includes(previous)) select.value = previous;
}
async function api(endpoint, data = {}) {
  if (!token) throw Error("Нужна ссылка запуска с токеном сессии. Снова откройте URL из терминала OWL.");
  const response = await fetch(endpoint, {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-OWL-Session": token},
    cache: "no-store",
    body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || ("HTTP " + response.status));
  return result;
}
async function busy(button, task) {
  if (button.disabled) return;
  button.disabled = true; notice("");
  try { await task(); }
  catch (error) { notice(error.message, true); }
  finally { button.disabled = false; updatePrepareButton(); }
}
function invalidate() {
  activeReview = null; $("review-panel").hidden = true;
  $("step-review").classList.remove("active", "done");
  $("consent-plaintext").checked = false;
  $("consent-provider").checked = false;
  updatePrepareButton();
}
function updatePrepareButton() {
  $("prepare-btn").disabled = !activeReview ||
    !$("consent-plaintext").checked || !$("consent-provider").checked;
}
function checkedFiles() { return [...selectedFiles].sort(); }
function updateFileControls() {
  const files = checkedFiles();
  $("file-count").textContent = files.length + " выбрано · До 24 файлов";
  const availableSources = files.filter((f) => f !== "CLAUDE.md");
  setOptions($("sourcefile"), availableSources.length ? availableSources : files);
  if (files.length) $("sourcefile").value ||= files[0];
}
function renderFiles(all) {
  const root = $("files");
  root.replaceChildren();
  for (const file of all) {
    const row = document.createElement("label");
    row.className = "file-row";
    const check = document.createElement("input");
    check.type = "checkbox"; check.checked = selectedFiles.has(file);
    check.disabled = file === "CLAUDE.md";
    const name = document.createElement("code");
    name.textContent = file; row.append(check, name);
    if (file === "CLAUDE.md") {
      const required = document.createElement("span");
      required.className = "file-badge"; required.textContent = "Обязательный";
      row.append(required);
    }
    check.addEventListener("change", () => {
      if (check.checked && selectedFiles.size >= 24) {
        check.checked = false; notice("Можно перенести максимум 24 файла.", true); return;
      }
      check.checked ? selectedFiles.add(file) : selectedFiles.delete(file);
      invalidate(); updateFileControls();
    });
    root.append(row);
  }
  updateFileControls();
}
async function loadFiles() {
  const project = $("project").value;
  selectedFiles = new Set(); invalidate();
  if (!project) { renderFiles([]); return; }
  const data = await api("/api/files", {project});
  const suggested = data.files.filter(f => f !== "CLAUDE.md" &&
    (f.endsWith(".json") || f.endsWith(".md")));
  selectedFiles.add("CLAUDE.md");
  if (suggested.length) selectedFiles.add(suggested[0]);
  else if (data.files.length > 1) selectedFiles.add(data.files.find(f => f !== "CLAUDE.md"));
  renderFiles(data.files);
}
async function init() {
  if (!token) { notice("Откройте OWL по ссылке из терминала: она содержит временный токен сессии.", true); return; }
  try {
    const data = await api("/api/projects");
    providerModels = data.providers;
    setOptions($("project"), data.projects);
    if (!data.projects.length) notice("В workspace нет папок проектов с файлом CLAUDE.md.", true);
    await loadFiles();
  } catch (error) { notice(error.message, true); }
}
$("project").addEventListener("change", () => busy($("preview-btn"), loadFiles));
$("provider").addEventListener("change", () => {
  $("model").value = providerModels[$("provider").value] || ""; invalidate();
});
for (const id of ["sourcefile", "model", "goal"]) $(id).addEventListener("input", invalidate);
$("preview-btn").addEventListener("click", () => busy($("preview-btn"), async () => {
  const payload = {
    project: $("project").value, files: checkedFiles(),
    source_file: $("sourcefile").value, goal: $("goal").value,
    provider: $("provider").value, model: $("model").value
  };
  const response = await api("/api/preview", payload);
  activeReview = response.review_id;
  const review = response.preview;
  $("preview-count").textContent = review.file_count;
  $("preview-size").textContent = (review.total_text_bytes / 1024).toFixed(1) + " КБ";
  const list = $("hash-list"); list.replaceChildren();
  for (const [path, hash] of Object.entries(review.selected_file_sha256)) {
    const row = document.createElement("div"); row.className = "hash-row";
    const name = document.createElement("span"); name.textContent = path;
    const digest = document.createElement("span"); digest.textContent = hash.slice(0, 12) + "…";
    row.append(name, digest); list.append(row);
  }
  $("review-panel").hidden = false; $("step-review").classList.add("active");
  updatePrepareButton(); $("review-panel").scrollIntoView({behavior:"smooth",block:"start"});
}));
for (const id of ["consent-plaintext", "consent-provider"]) $(id).addEventListener("change", updatePrepareButton);
$("prepare-btn").addEventListener("click", () => busy($("prepare-btn"), async () => {
  const response = await api("/api/prepare", {
    review_id: activeReview,
    consent_plaintext: $("consent-plaintext").checked,
    consent_provider: $("consent-provider").checked
  });
  activeReview = null; activePackage = response.package_id;
  $("package-path").textContent = response.package_path;
  $("result-panel").hidden = false;
  $("step-review").classList.remove("active"); $("step-review").classList.add("done");
  $("step-package").classList.add("active");
  $("verify-result").textContent = "Пакет прошёл первичную проверку.";
  $("result-panel").scrollIntoView({behavior:"smooth",block:"start"});
}));
$("copy-path").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("package-path").textContent); notice("Путь скопирован."); }
  catch (_error) { notice("Выделите путь и скопируйте вручную.", true); }
});
$("verify-btn").addEventListener("click", () => busy($("verify-btn"), async () => {
  const result = await api("/api/verify", {package_id: activePackage});
  $("verify-result").textContent = "Подтверждено: " + result.verification.status;
  notice("Контрольные суммы и цепочка пакета совпадают.");
}));
$("next-btn").addEventListener("click", () => busy($("next-btn"), async () => {
  const result = await api("/api/next", {
    package_id: activePackage, response_json: $("response-json").value,
    provider: $("next-provider").value, model: $("next-model").value,
    acknowledge_unverified_response: $("consent-response").checked
  });
  activePackage = result.package_id;
  $("package-path").textContent = result.package_path;
  $("verify-result").textContent = "Следующий запрос подготовлен локально.";
  $("response-json").value = ""; $("consent-response").checked = false;
  notice("Подготовлен следующий запрос; подлинность вставленного JSON не доказана.");
}));
init();
