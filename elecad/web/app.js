// ElecCAD browser interface. Talks to the local server (app.py).
// Tables and forms are built from the server's schema, so a column added in
// data.py shows up here without touching this file.

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

const S = {
  schema: null,
  data: null,
  path: null,
  dirty: false,
  issues: [],
  sheets: [],
  zoom: "fit",
  current: null,       // sheet number in the preview
};

// ---------- server ---------------------------------------------------------
async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const res = await fetch(path, opts);
  const out = await res.json();
  if (!res.ok) throw new Error(out.error || res.statusText);
  return out;
}

// ---------- small UI helpers ---------------------------------------------
function toast(msg, isError = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (isError ? " error" : "");
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), isError ? 6000 : 2500);
}

// A small in-page dialog. buttons: [{label, value, primary}]; resolves to the value.
function modal(title, text, buttons, input = null) {
  return new Promise((resolve) => {
    $("#modalTitle").textContent = title;
    $("#modalText").textContent = text;
    const inp = $("#modalInput");
    inp.hidden = input === null;
    if (input !== null) inp.value = input;
    const box = $("#modalButtons");
    box.innerHTML = "";
    const done = (v) => { $("#modal").hidden = true; document.removeEventListener("keydown", onKey); resolve(v); };
    for (const b of buttons) {
      const el = document.createElement("button");
      el.textContent = b.label;
      if (b.primary) el.className = "primary";
      el.onclick = () => done(input !== null && b.value ? inp.value.trim() : b.value);
      box.appendChild(el);
    }
    const onKey = (e) => {
      if (e.key === "Escape") done(null);
      if (e.key === "Enter" && input !== null) done(inp.value.trim());
    };
    document.addEventListener("keydown", onKey);
    $("#modal").hidden = false;
    if (input !== null) { inp.focus(); inp.select(); }
  });
}

function setDirty(v = true) {
  S.dirty = v;
  $("#dirty").hidden = !v;
}

function changed() {
  setDirty(true);
  scheduleValidate();
  updateHeader();
}

function updateHeader() {
  $("#projName").textContent = S.data.project.name || "UNTITLED";
  $("#projPath").textContent = S.path || "(not saved yet)";
  $("#cntMotors").textContent = S.data.motors.length;
  $("#cntIo").textContent = S.data.io.length;
}

// ---------- tabs -------------------------------------------------------------
function showTab(name) {
  $$(".tabs button[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + name));
}

// ---------- project tab -------------------------------------------------------
function renderForm(container, fields, obj, section) {
  container.innerHTML = "";
  for (const f of fields) {
    const label = document.createElement("label");
    label.textContent = f.label;
    let input;
    if (f.type === "select") {
      input = document.createElement("select");
      for (const o of f.options) input.add(new Option(o || "(auto)", o));
    } else {
      input = document.createElement("input");
      input.placeholder = f.default || "";
    }
    input.value = obj[f.name] ?? "";
    input.dataset.section = section;
    input.dataset.name = f.name;
    input.addEventListener("input", () => { obj[f.name] = input.value; changed(); });
    input.addEventListener("change", () => { obj[f.name] = input.value; changed(); });
    container.append(label, input);
    if (f.hint) {
      const h = document.createElement("div");
      h.className = "fieldhint";
      h.textContent = f.hint;
      container.append(h);
    }
  }
}

function renderModules() {
  const tb = $("#modulesTable tbody");
  tb.innerHTML = "";
  S.data.modules.forEach((m, i) => {
    const tr = document.createElement("tr");
    for (const key of ["slot", "catalog"]) {
      const td = document.createElement("td");
      const inp = document.createElement("input");
      inp.value = m[key];
      inp.dataset.section = "modules";
      inp.dataset.row = i;
      inp.dataset.name = key;
      inp.addEventListener("input", () => { m[key] = inp.value; changed(); });
      td.append(inp);
      tr.append(td);
    }
    const td = document.createElement("td");
    const del = document.createElement("button");
    del.className = "small";
    del.textContent = "✕";
    del.title = "Remove";
    del.onclick = () => { S.data.modules.splice(i, 1); renderModules(); changed(); };
    td.append(del);
    tr.append(td);
    tb.append(tr);
  });
}

function renderProject() {
  renderForm($("#projectForm"), S.schema.project, S.data.project, "project");
  renderForm($("#terminalForm"), S.schema.terminals, S.data.terminals, "terminals");
  renderModules();
}

// ---------- data tables --------------------------------------------------------
const TABLE_EL = { motors: "#motorsTable", io: "#ioTable" };

function optionsFor(table, col, row) {
  if (table === "io" && col.name === "device") {
    const list = S.schema.devices[(row.io_type || "").toUpperCase()] || col.options;
    return ["", ...list];
  }
  return col.options;
}

function cellEditor(table, col, row, r) {
  let el;
  if (col.type === "select") {
    el = document.createElement("select");
    const opts = optionsFor(table, col, row);
    for (const o of opts) el.add(new Option(o || "(auto)", o));
    // keep a value that isn't in the list (e.g. imported), so it isn't lost
    if (row[col.name] && !opts.includes(row[col.name])) el.add(new Option(row[col.name], row[col.name]));
  } else {
    el = document.createElement("input");
    if (col.default) el.placeholder = col.default;
  }
  el.value = row[col.name] ?? "";
  el.dataset.r = r;
  el.dataset.c = col.name;
  el.style.width = col.width + "px";
  return el;
}

function renderTable(table) {
  const cols = S.schema[table];
  const el = $(TABLE_EL[table]);
  const head = "<thead><tr><th>#</th>" + cols.map((c) =>
    `<th${c.hint ? ` title="${c.hint.replace(/"/g, "&quot;")}"` : ""}>${c.label}</th>`).join("") + "</tr></thead>";
  el.innerHTML = head + "<tbody></tbody>";
  const tb = $("tbody", el);
  S.data[table].forEach((row, r) => {
    const tr = document.createElement("tr");
    const num = document.createElement("td");
    num.className = "rownum";
    num.innerHTML = `<input type="checkbox" data-sel="${r}">${r + 1}`;
    tr.append(num);
    for (const col of cols) {
      const td = document.createElement("td");
      td.dataset.r = r;
      td.dataset.c = col.name;
      td.append(cellEditor(table, col, row, r));
      tr.append(td);
    }
    tb.append(tr);
  });
  updateHeader();
  markIssues();
}

function bindTable(table) {
  const el = $(TABLE_EL[table]);
  const onEdit = (e) => {
    const t = e.target;
    if (t.dataset.sel !== undefined) {
      t.closest("tr").classList.toggle("selected", t.checked);
      return;
    }
    if (t.dataset.c === undefined) return;
    const row = S.data[table][+t.dataset.r];
    row[t.dataset.c] = t.value;
    if (table === "io" && t.dataset.c === "io_type") {
      // refresh the device list for the new type
      const td = el.querySelector(`td[data-r="${t.dataset.r}"][data-c="device"]`);
      const col = S.schema.io.find((c) => c.name === "device");
      td.innerHTML = "";
      td.append(cellEditor("io", col, row, +t.dataset.r));
    }
    changed();
  };
  el.addEventListener("input", onEdit);
  el.addEventListener("change", onEdit);

  el.addEventListener("keydown", (e) => {
    const t = e.target;
    if (t.dataset.c === undefined) return;
    let dr = 0;
    if (e.key === "Enter") dr = e.shiftKey ? -1 : 1;
    else if (t.tagName === "INPUT" && e.key === "ArrowDown") dr = 1;
    else if (t.tagName === "INPUT" && e.key === "ArrowUp") dr = -1;
    if (!dr) return;
    e.preventDefault();
    focusCell(table, +t.dataset.r + dr, t.dataset.c);
  });

  el.addEventListener("paste", (e) => {
    const t = e.target;
    if (t.dataset.c === undefined) return;
    const text = e.clipboardData.getData("text/plain");
    if (!text.includes("\t") && !text.includes("\n")) return;   // single value: normal paste
    e.preventDefault();
    pasteGrid(table, +t.dataset.r, t.dataset.c, text);
  });
}

function focusCell(table, r, c) {
  const el = $(`${TABLE_EL[table]} [data-r="${r}"][data-c="${c}"]:is(input,select)`);
  if (el) { el.focus(); if (el.select) el.select(); el.scrollIntoView({ block: "nearest" }); }
}

// Paste a block copied from Excel. If the first line is a header row (column
// names or labels), columns are matched by name; otherwise cells fill to the
// right of the cell you pasted into.
function pasteGrid(table, r0, c0, text) {
  const cols = S.schema[table];
  let lines = text.replace(/\r/g, "").split("\n");
  if (lines.at(-1) === "") lines.pop();
  const grid = lines.map((l) => l.split("\t"));
  const norm = (s) => s.trim().toLowerCase();
  const byName = {};
  cols.forEach((c) => { byName[norm(c.name)] = c.name; byName[norm(c.label)] = c.name; });
  const headerHits = grid[0].filter((h) => byName[norm(h)]).length;
  let mapping;
  if (headerHits >= 2) {
    mapping = grid.shift().map((h) => byName[norm(h)] || null);
  } else {
    const start = cols.findIndex((c) => c.name === c0);
    mapping = grid[0].map((_, i) => cols[start + i]?.name || null);
  }
  grid.forEach((cells, i) => {
    const r = r0 + i;
    while (S.data[table].length <= r) S.data[table].push(blankRow(table));
    cells.forEach((v, j) => { if (mapping[j]) S.data[table][r][mapping[j]] = v.trim(); });
  });
  renderTable(table);
  changed();
  toast(`Pasted ${grid.length} row${grid.length === 1 ? "" : "s"}`);
}

function blankRow(table) {
  const row = {};
  for (const c of S.schema[table]) row[c.name] = c.default || "";
  return row;
}

// M101 -> M102, PB109 -> PB110; tags without a number stay the same.
function nextTag(tag) {
  const m = /^(.*?)(\d+)(\D*)$/.exec(tag || "");
  if (!m) return tag;
  const n = String(+m[2] + 1).padStart(m[2].length, "0");
  return m[1] + n + m[3];
}

function addRow(table) {
  const rows = S.data[table];
  const prev = rows.at(-1);
  const row = blankRow(table);
  if (prev) {
    if (table === "motors") {
      for (const k of ["volts", "starter", "starter_loc", "protection"]) row[k] = prev[k];
      row.motor_tag = nextTag(prev.motor_tag);
    } else {
      row.io_type = prev.io_type;
      row.slot = prev.slot;
      row.point = /^\d+$/.test(prev.point) ? String(+prev.point + 1) : "";
    }
  }
  rows.push(row);
  renderTable(table);
  changed();
  focusCell(table, rows.length - 1, table === "motors" ? "motor_tag" : "tag");
}

function selectedRows(table) {
  return $$(`${TABLE_EL[table]} input[data-sel]:checked`).map((c) => +c.dataset.sel);
}

function duplicateRows(table) {
  let sel = selectedRows(table);
  const focused = document.activeElement?.dataset?.r;
  if (!sel.length && focused !== undefined) sel = [+focused];
  if (!sel.length) return toast("Tick a row (or click into one) to duplicate");
  const rows = S.data[table];
  const tagKey = table === "motors" ? "motor_tag" : "tag";
  sel.sort((a, b) => b - a).forEach((r) => {
    const copy = { ...rows[r], [tagKey]: nextTag(rows[r][tagKey]) };
    if (table === "motors") for (const k of ["drive_tag", "prot_tag"]) copy[k] = nextTag(copy[k]);
    if (table === "io" && /^\d+$/.test(copy.point)) copy.point = String(+copy.point + 1);
    rows.splice(r + 1, 0, copy);
  });
  renderTable(table);
  changed();
}

async function deleteRows(table) {
  const sel = selectedRows(table);
  if (!sel.length) return toast("Tick the rows to delete first");
  const ok = await modal("Delete rows", `Delete ${sel.length} row${sel.length === 1 ? "" : "s"}?`,
    [{ label: "Cancel", value: false }, { label: "Delete", value: true, primary: true }]);
  if (!ok) return;
  S.data[table] = S.data[table].filter((_, i) => !sel.includes(i));
  renderTable(table);
  changed();
}

// ---------- validation ---------------------------------------------------------
function scheduleValidate() {
  clearTimeout(scheduleValidate.t);
  scheduleValidate.t = setTimeout(validate, 300);
}

async function validate() {
  try {
    S.issues = (await api("/api/validate", { data: S.data })).issues;
  } catch (e) {
    return toast("Couldn't check the data: " + e.message, true);
  }
  markIssues();
}

function markIssues() {
  $$("td.e, td.w").forEach((td) => { td.classList.remove("e", "w"); td.title = ""; });
  $$(".form .bad, #modulesTable .bad").forEach((i) => { i.classList.remove("bad"); i.title = ""; });
  for (const is of S.issues) {
    if (is.table in TABLE_EL) {
      const td = $(`${TABLE_EL[is.table]} td[data-r="${is.row}"][data-c="${is.field}"]`);
      if (!td) continue;
      if (is.level === "error" || !td.classList.contains("e")) {
        td.classList.remove("w");
        td.classList.add(is.level === "error" ? "e" : "w");
      }
      td.title = (td.title ? td.title + "\n" : "") + is.msg;
    } else {
      const sel = is.table === "modules"
        ? `#modulesTable [data-row="${is.row}"][data-name="${is.field}"]`
        : `[data-section="${is.table}"][data-name="${is.field}"]`;
      const inp = $(sel);
      if (inp) { inp.classList.add("bad"); inp.title = is.msg; }
    }
  }
  for (const table of ["motors", "io"]) {
    const box = $(`#${table}Issues`);
    const list = S.issues.filter((i) => i.table === table)
      .sort((a, b) => (a.level === b.level ? a.row - b.row : a.level === "error" ? -1 : 1));
    box.innerHTML = "";
    for (const is of list) {
      const d = document.createElement("div");
      d.className = is.level;
      const label = S.schema[table].find((c) => c.name === is.field)?.label || is.field;
      d.textContent = `Row ${is.row + 1} · ${label}: ${is.msg}`;
      d.onclick = () => focusCell(table, is.row, is.field);
      box.append(d);
    }
  }
  const nErr = S.issues.filter((i) => i.level === "error").length;
  const nWarn = S.issues.length - nErr;
  const st = $("#status");
  if (nErr) st.innerHTML = `<span class="err">${nErr} error${nErr > 1 ? "s" : ""}</span>` +
    (nWarn ? ` · <span class="wrn">${nWarn} warning${nWarn > 1 ? "s" : ""}</span>` : "");
  else if (nWarn) st.innerHTML = `<span class="okk">Ready</span> · <span class="wrn">${nWarn} warning${nWarn > 1 ? "s" : ""}</span>`;
  else st.innerHTML = `<span class="okk">Ready to generate</span>`;
}

// ---------- files ----------------------------------------------------------------
function loadData(data, path) {
  S.data = data;
  S.path = path;
  S.sheets = [];
  renderProject();
  renderTable("motors");
  renderTable("io");
  renderSheets(null);
  setDirty(false);
  updateHeader();
  validate();
}

async function save() {
  let filename = null;
  if (!S.path) {
    const base = (S.data.project.name || "project").toLowerCase().replace(/[^a-z0-9]+/g, "_");
    filename = await modal("Save project", "File name (saved as .eccad.json next to where ElecCAD was started):",
      [{ label: "Cancel", value: null }, { label: "Save", value: true, primary: true }], base);
    if (!filename) return;
  }
  try {
    const out = await api("/api/save", { data: S.data, filename });
    S.path = out.path;
    setDirty(false);
    updateHeader();
    toast("Saved " + out.path);
  } catch (e) { toast("Save failed: " + e.message, true); }
}

function downloadProject() {
  const name = (S.path ? S.path.split(/[\\/]/).pop() : (S.data.project.name || "project") + ".eccad.json");
  const blob = new Blob([JSON.stringify(S.data, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

async function confirmDiscard() {
  if (!S.dirty) return true;
  return modal("Unsaved changes", "Your changes haven't been saved. Continue anyway?",
    [{ label: "Cancel", value: false }, { label: "Discard changes", value: true, primary: true }]);
}

function readFile(file, asBase64) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(asBase64 ? fr.result.split(",")[1] : fr.result);
    fr.onerror = reject;
    asBase64 ? fr.readAsDataURL(file) : fr.readAsText(file);
  });
}

async function openFile(file) {
  if (!(await confirmDiscard())) return;
  try {
    const out = await api("/api/open", { text: await readFile(file), filename: file.name });
    loadData(out.data, out.path);
    toast("Opened " + file.name);
  } catch (e) { toast("Couldn't open " + file.name + ": " + e.message, true); }
}

async function importFile(file) {
  const xlsx = file.name.toLowerCase().endsWith(".xlsx");
  let out;
  try {
    out = await api("/api/import", { filename: file.name, content: await readFile(file, xlsx) });
  } catch (e) { return toast("Couldn't import " + file.name + ": " + e.message, true); }

  if (out.settings) {
    for (const k of ["project", "terminals"]) Object.assign(S.data[k], out.settings[k]);
    if (out.settings.modules.length) S.data.modules = out.settings.modules;
    renderProject();
    changed();
    showTab("project");
    return toast("Project settings imported from " + file.name);
  }
  if (out.project) {
    if (!(await confirmDiscard())) return;
    loadData(out.project, S.path);
    setDirty(true);
    return toast("Loaded " + file.name);
  }
  const table = out.table;
  const what = table === "motors" ? "motor" : "I/O";
  let mode = "append";
  if (S.data[table].length) {
    mode = await modal(`Import ${what} list`,
      `${out.rows.length} rows in ${file.name}. The ${what} table already has ${S.data[table].length} rows.`,
      [{ label: "Cancel", value: null }, { label: "Replace", value: "replace" },
       { label: "Add to end", value: "append", primary: true }]);
    if (!mode) return;
  }
  S.data[table] = mode === "replace" ? out.rows : S.data[table].concat(out.rows);
  renderTable(table);
  changed();
  showTab(table);
  toast(`Imported ${out.rows.length} ${what} rows`);
}

async function newProject() {
  if (!(await confirmDiscard())) return;
  const blank = { project: {}, terminals: {}, modules: [], motors: [], io: [] };
  for (const f of S.schema.project) blank.project[f.name] = f.default;
  for (const f of S.schema.terminals) blank.terminals[f.name] = f.default;
  const out = await api("/api/open", { text: JSON.stringify(blank), new: true });
  loadData(out.data, null);
  showTab("project");
}

// ---------- sheets ------------------------------------------------------------
async function generate() {
  const btn = $("#btnGenerate");
  btn.disabled = true;
  btn.textContent = "Generating…";
  try {
    const out = await api("/api/generate", { data: S.data });
    renderSheets(out);
    toast(`Generated ${out.sheets.length} sheets`);
  } catch (e) {
    renderSheets(null, e.message);
    toast("Can't generate yet - fix the errors first", true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate sheets";
  }
}

function renderSheets(out, error = null) {
  const list = $("#sheetList"), reports = $("#reportList"), msgs = $("#messages");
  list.innerHTML = reports.innerHTML = msgs.innerHTML = "";
  $("#btnZip").disabled = !out;
  $("#btnPdf").disabled = !out;
  $("#outDir").textContent = out ? "Saved to " + out.out_dir : "";
  if (!out) {
    list.innerHTML = '<p class="hint">Generate to see the sheets.</p>';
    $("#preview").innerHTML = "";
    $("#previewTitle").textContent = "";
    if (error) for (const line of error.split("\n")) addMessage(msgs, line);
    return;
  }
  S.sheets = out.sheets;
  for (const s of out.sheets) {
    const b = document.createElement("button");
    b.dataset.sheet = s.number;
    b.innerHTML = `${s.file.replace(".dxf", "")}<small>${s.title}</small>`;
    b.onclick = () => showSheet(s.number);
    list.append(b);
  }
  reports.innerHTML = "<h4 class='hint'>Files</h4>" +
    [...out.sheets.map((s) => s.file), ...out.reports]
      .map((f) => `<a href="/api/file/${encodeURIComponent(f)}">${f}</a>`).join("");
  for (const m of out.messages) addMessage(msgs, m);
  showSheet(out.sheets[0]?.number);
}

async function downloadPdf() {
  const btn = $("#btnPdf");
  btn.disabled = true;
  btn.textContent = "Making PDF…";
  try {
    const res = await fetch(`/api/sheets.pdf?color=${$("#pdfColor").value}`);
    if (!res.ok) {
      const msg = await res.text();
      addMessage($("#messages"), "WARNING " + msg);
      return toast(msg.split("\n")[0], true);
    }
    const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "sheets.pdf";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = name;
    a.click();
    URL.revokeObjectURL(a.href);
    // list it with the other files (it's also saved in the output folder)
    if (![...$$("#reportList a")].some((l) => l.textContent === name)) {
      $("#reportList").insertAdjacentHTML("beforeend",
        `<a href="/api/file/${encodeURIComponent(name)}">${name}</a>`);
    }
    toast("PDF saved: " + name);
  } catch (e) {
    toast("Couldn't make the PDF: " + e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Download PDF";
  }
}

function addMessage(box, text) {
  const d = document.createElement("div");
  d.textContent = text;
  if (text.startsWith("ERROR")) d.className = "error";
  else if (text.startsWith("WARNING")) d.className = "warning";
  box.append(d);
}

function showSheet(n) {
  if (n === undefined) return;
  S.current = n;
  $$("#sheetList button").forEach((b) => b.classList.toggle("active", +b.dataset.sheet === n));
  const s = S.sheets.find((x) => x.number === n);
  $("#previewTitle").textContent = s ? `${s.file} · ${s.title}` : "";
  const url = `/api/preview/${n}.svg?t=${Date.now()}`;
  $("#preview").innerHTML = `<img alt="sheet ${n}" src="${url}">`;
  // If the server can't draw it, show why (e.g. a missing package) instead of a broken image.
  $("#preview img").onerror = async () => {
    const msg = await fetch(url).then((r) => r.text()).catch(() => "Preview failed.");
    $("#preview").innerHTML = "";
    const box = document.createElement("pre");
    box.className = "previewError";
    box.textContent = msg;
    $("#preview").append(box);
  };
  applyZoom();
}

function applyZoom() {
  const pv = $("#preview"), img = $("img", pv);
  pv.classList.toggle("fit", S.zoom === "fit");
  if (img) img.style.width = S.zoom === "fit" ? "" : pv.clientWidth * +S.zoom + "px";
  $$(".zoom button").forEach((b) => b.classList.toggle("active", b.dataset.zoom === S.zoom));
}

// ---------- start ------------------------------------------------------------------
async function init() {
  S.schema = await api("/api/schema");
  const p = await api("/api/project");
  S.outDir = p.out_dir;

  $$(".tabs button[data-tab]").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  for (const t of ["motors", "io"]) bindTable(t);
  $$(".toolbar button[data-act]").forEach((b) => {
    const t = b.dataset.table;
    b.onclick = { add: () => addRow(t), dup: () => duplicateRows(t), del: () => deleteRows(t) }[b.dataset.act];
  });
  $("#addModule").onclick = () => {
    const last = S.data.modules.at(-1);
    S.data.modules.push({ slot: last && /^\d+$/.test(last.slot) ? String(+last.slot + 1) : "1", catalog: "" });
    renderModules();
    changed();
  };
  $("#btnNew").onclick = newProject;
  $("#btnOpen").onclick = () => $("#fileOpen").click();
  $("#btnImport").onclick = () => $("#fileImport").click();
  $("#fileOpen").onchange = (e) => { if (e.target.files[0]) openFile(e.target.files[0]); e.target.value = ""; };
  $("#fileImport").onchange = (e) => { if (e.target.files[0]) importFile(e.target.files[0]); e.target.value = ""; };
  $("#btnSave").onclick = save;
  $("#btnDownloadProj").onclick = downloadProject;
  $("#btnGenerate").onclick = generate;
  $("#btnZip").onclick = () => (location.href = "/api/download.zip");
  $("#btnPdf").onclick = downloadPdf;
  $$(".zoom button").forEach((b) => (b.onclick = () => { S.zoom = b.dataset.zoom; applyZoom(); }));
  window.addEventListener("resize", applyZoom);
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); }
  });
  window.addEventListener("beforeunload", (e) => { if (S.dirty) { e.preventDefault(); e.returnValue = ""; } });

  loadData(p.data, p.path);
}

init().catch((e) => toast("ElecCAD couldn't start: " + e.message, true));
