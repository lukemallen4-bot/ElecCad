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
  sizing: [],          // calculated sizes per distribution row
  ctrlSizing: {},      // calculated sizes per control power row, by table
  sheets: [],
  zoom: "fit",
  current: null,       // sheet number in the preview
};

// ---------- server (local app) or in-browser engine (online) ------------------
const ONLINE = !!window.ELECCAD_ONLINE;
// a phone or tablet: a finger is the main pointer
const TOUCH = window.matchMedia?.("(pointer: coarse)").matches || navigator.maxTouchPoints > 1;
// Which published copy this is: "review" (the frozen copy at the site root) or
// "dev" (the working copy at /dev/). Empty for the local app.
const CHANNEL = window.ELECCAD_CHANNEL || "";
// The dev copy keeps its own automatic copy, so trying new work there never
// overwrites what's open in the review copy (same site, same browser storage).
const AUTOSAVE_BASE = "eleccad.autosave";
const AUTOSAVE_KEY = CHANNEL === "dev" ? AUTOSAVE_BASE + ".dev" : AUTOSAVE_BASE;

async function api(path, body) {
  if (ONLINE) return onlineApi(path, body);
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const res = await fetch(path, opts);
  const out = await res.json();
  if (!res.ok) throw new Error(out.error || res.statusText);
  return out;
}

// Same answers as app.py's endpoints, worked out by the engine in this browser.
async function onlineApi(path, body) {
  const E = window.ElecEngine;
  await E.ready;
  switch (path) {
    case "/api/schema": return E.json("schema");
    case "/api/project": {
      const saved = loadAutosave();
      return saved ? { data: E.json("normalize", JSON.stringify(saved.data)), path: saved.path, restored: true }
                   : { data: E.json("empty"), path: null };
    }
    case "/api/validate": return E.json("validate", JSON.stringify(body.data));
    case "/api/open": return { data: E.json("normalize", body.text), path: body.new ? null : body.filename };
    case "/api/import": return E.json("import_file", body.filename, body.content);
    case "/api/titleblock": return E.json("title_block", body.filename, body.content);
    case "/api/generate": return E.json("generate", JSON.stringify(body.data));
    case "/api/example": {
      const res = await fetch("sample_project.eccad.json");
      if (!res.ok) throw new Error(`couldn't load the example (${res.status})`);
      return { text: await res.text() };
    }
    default: throw new Error("not available online: " + path);
  }
}

function loadAutosave() {
  try {
    // the dev copy starts from the review copy's work the first time it's opened
    return JSON.parse(localStorage.getItem(AUTOSAVE_KEY) || localStorage.getItem(AUTOSAVE_BASE) || "null");
  } catch { return null; }
}

function autosave() {
  if (!ONLINE) return;
  clearTimeout(autosave.t);
  autosave.t = setTimeout(() => {
    try { localStorage.setItem(AUTOSAVE_KEY, JSON.stringify({ data: S.data, path: S.path })); } catch {}
  }, 600);
}

function downloadBytes(bytes, name, type = "application/octet-stream") {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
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
  autosave();
}

function updateHeader() {
  $("#projName").textContent = S.data.project.name || "UNTITLED";
  $("#projPath").textContent = ONLINE
    ? (S.path ? S.path + " · kept in this browser" : "kept in this browser")
    : (S.path || "(not saved yet)");
  $("#cntMotors").textContent = S.data.motors.length;
  $("#cntIo").textContent = S.data.io.length;
  $("#cntDist").textContent = (S.data.distribution || []).length;
  $("#cntControl").textContent = CONTROL_TABLES.reduce((n, t) => n + (S.data[t] || []).length, 0);
}

// ---------- tabs -------------------------------------------------------------
function showTab(name) {
  $$(".tabs button[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((t) => t.classList.toggle("active", t.id === "tab-" + name));
  // on a narrow screen the tab bar scrolls: keep the open tab in view
  $(`.tabs button[data-tab="${name}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  if (name === "sheets") applyZoom();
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
    } else if (f.type === "textarea") {
      input = document.createElement("textarea");
      input.rows = 4;
      input.placeholder = f.hint || "";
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
    if (f.hint && container.closest(".compact")) {
      input.title = f.hint;                 // tight forms: the hint is a tooltip
    } else if (f.hint) {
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
    // card size: 8 or 16 points, one card a ladder
    const ptd = document.createElement("td");
    const sel = document.createElement("select");
    for (const n of ["16", "8"]) sel.add(new Option(n, n));
    sel.value = m.points || "16";
    sel.dataset.section = "modules";
    sel.dataset.row = i;
    sel.dataset.name = "points";
    sel.onchange = () => { m.points = sel.value; changed(); };
    ptd.append(sel);
    tr.append(ptd);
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

// Approximate on-screen colors for the swatches next to each wire color.
const SWATCH = {
  BLK: "#111", WHT: "#f4f4f4", RED: "#e03131", BLU: "#1c6ef2", GRN: "#2f9e44", YEL: "#f5d90a",
  ORG: "#f08c00", BRN: "#8b5a2b", GRY: "#999", VIO: "#9c36b5", PNK: "#f783ac",
  "WHT-BLU": "linear-gradient(90deg,#f4f4f4 60%,#1c6ef2 60%)",
  "GRN-YEL": "linear-gradient(90deg,#2f9e44 60%,#f5d90a 60%)",
  "RED-WHT": "linear-gradient(90deg,#e03131 60%,#f4f4f4 60%)",
};

function renderWires() {
  const W = S.schema.wires, w = S.data.wires;
  const mode = $("#wireMode");
  mode.innerHTML = "";
  for (const m of W.modes) mode.add(new Option(m, m));
  if (w.mode === "all white") {        // projects saved before v0.27
    w.mode = "one wire layer"; w.layer = "WIRES"; w.callouts = "off";
  }
  for (const [k, v] of [["layer", "WIRES"], ["callouts", "on"], ["callout_format", W.callout_format]]) {
    if (!w[k]) w[k] = v;
  }
  mode.value = w.mode;
  mode.onchange = () => { w.mode = mode.value; renderWires(); renderWireTypes(); changed(); };
  const single = w.mode !== "by wire type";
  const layer = $("#wireLayer");
  layer.value = w.layer;
  layer.disabled = !single;
  layer.onchange = () => { w.layer = layer.value.trim().toUpperCase() || "WIRES"; layer.value = w.layer; changed(); };
  const co = $("#wireCallouts");
  co.innerHTML = "";
  for (const c of W.callouts) co.add(new Option(c, c));
  co.value = w.callouts;
  const fmt = $("#wireCalloutFormat");
  fmt.value = w.callout_format;
  fmt.disabled = w.callouts === "off";
  co.onchange = () => { w.callouts = co.value; renderWires(); changed(); };
  fmt.onchange = () => { w.callout_format = fmt.value.trim() || W.callout_format; fmt.value = w.callout_format; changed(); };
  const tb = $("#wiresTable tbody");
  tb.innerHTML = "";
  const off = false;
  for (const t of W.types) {
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    name.textContent = t.label;
    tr.append(name);
    for (const [suffix, opts] of [["color", W.colors], ["awg", W.gauges]]) {
      const key = `${t.key}_${suffix}`;
      const td = document.createElement("td");
      const sel = document.createElement("select");
      for (const o of opts) sel.add(new Option(suffix === "awg" ? o + " AWG" : o, o));
      if (!opts.includes(w[key])) sel.add(new Option(w[key], w[key]));   // keep an odd value visible
      sel.value = w[key];
      sel.dataset.section = "wires";
      sel.dataset.name = key;
      sel.onchange = () => { w[key] = sel.value; renderWires(); changed(); };
      if (suffix === "color") {
        const sw = document.createElement("span");
        sw.className = "swatch";
        sw.style.background = SWATCH[w[key]] || "transparent";
        td.append(sw);
      }
      td.append(sel);
      tr.append(td);
    }
    tr.classList.toggle("dimmed", off);
    tb.append(tr);
  }
}

// The project's own wire types: name, color, AWG. Rows pick one by name.
function renderWireTypes() {
  const W = S.schema.wires;
  const tb = $("#wireTypesTable tbody");
  tb.innerHTML = "";
  S.data.wire_types.forEach((t, i) => {
    const tr = document.createElement("tr");
    const nameTd = document.createElement("td");
    const name = document.createElement("input");
    name.value = t.name;
    name.placeholder = "e.g. SAFETY 24VDC";
    name.dataset.section = "wire_types";
    name.dataset.row = i;
    name.dataset.name = "name";
    name.oninput = () => { t.name = name.value.toUpperCase(); changed(); };
    // rows that used the old name follow the rename; dropdowns get the new list
    name.onchange = () => {
      const old = name.dataset.was || "";
      t.name = name.value.trim().toUpperCase();
      if (old && old !== t.name) {
        for (const table of ["motors", "io"]) for (const r of S.data[table]) {
          if ((r.wire_type || "").toUpperCase() === old) r.wire_type = t.name;
        }
      }
      name.dataset.was = t.name;
      renderWireTypes(); renderTable("motors"); renderTable("io"); changed();
    };
    name.dataset.was = t.name;
    nameTd.append(name);
    tr.append(nameTd);
    for (const [key, opts] of [["color", W.colors], ["awg", W.gauges]]) {
      const td = document.createElement("td");
      const sel = document.createElement("select");
      for (const o of opts) sel.add(new Option(key === "awg" ? o + " AWG" : o, o));
      if (!opts.includes(t[key])) sel.add(new Option(t[key], t[key]));
      sel.value = t[key];
      sel.dataset.section = "wire_types";
      sel.dataset.row = i;
      sel.dataset.name = key;
      sel.onchange = () => { t[key] = sel.value; renderWireTypes(); changed(); };
      if (key === "color") {
        const sw = document.createElement("span");
        sw.className = "swatch";
        sw.style.background = SWATCH[t.color] || "transparent";
        td.append(sw);
      }
      td.append(sel);
      tr.append(td);
    }
    const layer = document.createElement("td");
    layer.className = "muted";
    layer.textContent = S.data.wires.mode === "by wire type"
      ? `${t.color}_${String(t.awg).replace("/", "-")}AWG` : (S.data.wires.layer || "WIRES");
    tr.append(layer);
    const td = document.createElement("td");
    const del = document.createElement("button");
    del.className = "small";
    del.textContent = "✕";
    del.title = "Remove";
    del.onclick = async () => {
      const used = ["motors", "io"].reduce((n, table) =>
        n + S.data[table].filter((r) => (r.wire_type || "").toUpperCase() === t.name).length, 0);
      if (used) {
        const ok = await modal("Remove wire type", `${t.name} is used on ${used} row${used > 1 ? "s" : ""}. ` +
          "Remove it and put those rows back on the standard wire type?",
          [{ label: "Cancel", value: false }, { label: "Remove", value: true, primary: true }]);
        if (!ok) return;
        for (const table of ["motors", "io"]) for (const r of S.data[table]) {
          if ((r.wire_type || "").toUpperCase() === t.name) r.wire_type = "";
        }
      }
      S.data.wire_types.splice(i, 1);
      renderWireTypes(); renderTable("motors"); renderTable("io"); changed();
    };
    td.append(del);
    tr.append(td);
    tb.append(tr);
  });
}

function renderMainDevices() {
  if ($("#cntMain")) $("#cntMain").textContent = S.data.main_devices.length;
  const cols = S.schema.main_devices;
  const head = $("#mainDevicesTable thead tr");
  head.innerHTML = cols.map((c) => `<th title="${c.hint || ""}">${c.label}</th>`).join("") + "<th></th>";
  const tb = $("#mainDevicesTable tbody");
  tb.innerHTML = "";
  S.data.main_devices.forEach((d, i) => {
    const tr = document.createElement("tr");
    for (const c of cols) {
      const td = document.createElement("td");
      let el;
      if (c.type === "select") {
        el = document.createElement("select");
        for (const o of c.options) el.add(new Option(o || "(none)", o));
        if (d[c.name] && !c.options.includes(d[c.name])) el.add(new Option(d[c.name], d[c.name]));
      } else {
        el = document.createElement("input");
        el.placeholder = c.name === "tag" ? "auto" : "";
      }
      el.value = d[c.name] ?? c.default ?? "";
      el.title = c.hint || "";
      el.dataset.section = "main_devices";
      el.dataset.row = i;
      el.dataset.name = c.name;
      el.style.minWidth = (c.width || 80) + "px";
      const set = () => { d[c.name] = c.name === "description" ? el.value : el.value.toUpperCase(); changed(); };
      el.addEventListener("input", set);
      el.addEventListener("change", set);
      td.append(el);
      tr.append(td);
    }
    const td = document.createElement("td");
    const del = document.createElement("button");
    del.className = "small";
    del.textContent = "✕";
    del.title = "Remove";
    del.onclick = () => { S.data.main_devices.splice(i, 1); renderMainDevices(); changed(); };
    td.append(del);
    tr.append(td);
    tb.append(tr);
  });
}

function addMainDevice() {
  const row = {};
  for (const c of S.schema.main_devices) row[c.name] = c.default || "";
  S.data.main_devices.push(row);
  renderMainDevices();
  changed();
}

function addWireType() {
  S.data.wire_types.push({ name: "", color: "YEL", awg: "18" });
  renderWireTypes();
  changed();
  const inputs = $$("#wireTypesTable input");
  inputs.at(-1)?.focus();
}

// ---------- your own title block ----------------------------------------------
function renderTitleBlock() {
  const tb = S.data.title_block || {};
  const own = !!tb.dxf, classic = tb.style === "classic", builtin = !own && !classic;
  const def = S.schema.title_block_default || { file: "the built-in title block", map: {}, defaults: {} };
  $("#tbStatus").innerHTML = own
    ? `Using <b></b> on every sheet.`
    : classic ? "Using the plain 11x17 title block." : "Using <b></b> on every sheet.";
  if (!classic) $("#tbStatus b").textContent = own ? (tb.file || "your title block") : def.file;
  $("#btnTitleBuiltin").hidden = builtin;
  $("#btnTitleClassic").hidden = classic;
  $("#btnTitleUpload").textContent = own ? "Replace title block (DXF)…" : "Upload title block (DXF)…";
  const warn = $("#tbWarnings");
  warn.innerHTML = "";
  for (const w of own ? S.tbWarnings || [] : []) {
    const d = document.createElement("div");
    d.className = "warning";
    d.textContent = w;
    warn.append(d);
  }
  // the built-in one's fields can be remapped too; only changes are saved
  const map = own ? tb.map || {} : builtin ? { ...def.map, ...(tb.map || {}) } : {};
  const drawn = own ? S.tbDefaults : def.defaults;
  const table = $("#tbTable"), body = $("tbody", table);
  table.hidden = classic || !Object.keys(map).length;
  body.innerHTML = "";
  if (classic) return;
  const fixedText = tb.fixed || {};
  const save = (tag, key, value) => {
    if (!S.data.title_block || S.data.title_block.style) S.data.title_block = {};
    const t = S.data.title_block;
    t[key] = t[key] || {};
    t[key][tag] = value;
  };
  for (const tag of Object.keys(map)) {
    if (tag === "WD_TB") continue;          // ACE's field list, not a field
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    name.textContent = tag;
    const pick = document.createElement("td");
    const sel = document.createElement("select");
    for (const [k, label] of Object.entries(S.schema.title_block_sources)) sel.add(new Option(label, k));
    sel.value = map[tag];
    sel.dataset.section = "title_block";
    sel.dataset.name = tag;
    sel.onchange = () => { save(tag, "map", sel.value); renderTitleBlock(); changed(); };
    pick.append(sel);
    const fixed = document.createElement("td");
    if (map[tag] === "fixed") {
      const inp = document.createElement("input");
      inp.value = fixedText[tag] || "";
      inp.placeholder = "text for every sheet";
      inp.oninput = () => { save(tag, "fixed", inp.value); changed(); };
      fixed.append(inp);
    } else {
      fixed.className = "muted";
      fixed.textContent = map[tag] === "keep" ? (drawn?.[tag] || "as drawn") : "";
    }
    tr.append(name, pick, fixed);
    body.append(tr);
  }
}

async function uploadTitleBlock(file) {
  if (!/\.dxf$/i.test(file.name)) {
    return toast(/\.dwg$/i.test(file.name)
      ? "That's a DWG. In AutoCAD use SAVEAS and pick DXF, then upload the DXF"
      : "Upload the title block as a .dxf file", true);
  }
  try {
    const out = await api("/api/titleblock", { filename: file.name, content: await readFile(file, true) });
    S.data.title_block = { file: out.file, dxf: out.dxf, map: out.map, fixed: {} };
    S.tbWarnings = out.warnings;
    S.tbDefaults = Object.fromEntries(out.fields.map((f) => [f.tag, f.default]));
    renderTitleBlock();
    changed();
    const n = out.fields.length;
    toast(`Title block loaded: ${n} field${n === 1 ? "" : "s"} found. Generate to see it on the sheets`);
  } catch (e) { toast("Couldn't use that title block: " + e.message, true); }
}

function renderProject() {
  // PLC platform is kept with the project but set on the I/O tab, with the controller.
  renderForm($("#projectForm"), S.schema.project.filter((f) => f.name !== "platform"), S.data.project, "project");
  renderForm($("#plcPlatformForm"), S.schema.project.filter((f) => f.name === "platform"), S.data.project, "project");
  S.data.plc = S.data.plc || {};
  renderForm($("#plcForm"), S.schema.plc, S.data.plc, "plc");
  renderForm($("#terminalForm"), S.schema.terminals, S.data.terminals, "terminals");
  S.data.sections = S.data.sections || {};
  renderForm($("#sectionsForm"), S.schema.sections, S.data.sections, "sections");
  S.data.main_power = S.data.main_power || {};
  S.data.main_devices = S.data.main_devices || [];
  renderForm($("#mainPowerForm"), S.schema.main_power, S.data.main_power, "main_power");
  S.data.dist_settings = S.data.dist_settings || {};
  S.data.distribution = S.data.distribution || [];
  renderForm($("#distSettingsForm"), S.schema.dist_settings, S.data.dist_settings, "dist_settings");
  S.data.control_settings = S.data.control_settings || {};
  for (const t of CONTROL_TABLES) S.data[t] = S.data[t] || [];
  renderForm($("#controlSettingsForm"), S.schema.control_settings, S.data.control_settings, "control_settings");
  // Picking a voltage sets the phases that go with it, so they can't disagree:
  // 120 / 277 V are single phase only; 208 / 480 / 600 V are usually 3 phase; 240 V usually 1.
  const volts = $('#mainPowerForm select[data-name="volts"]');
  const phases = $('#mainPowerForm select[data-name="phases"]');
  const syncPhases = (pick) => {
    const v = S.data.main_power.volts;
    const only1 = v === "120" || v === "277";
    for (const o of phases.options) o.disabled = only1 && o.value === "3";
    if (pick) S.data.main_power.phases = only1 || v === "240" ? "1" : "3";
    if (only1) S.data.main_power.phases = "1";
    phases.value = S.data.main_power.phases;
  };
  volts.addEventListener("change", () => { syncPhases(true); changed(); });
  syncPhases(false);
  renderMainDevices();
  renderModules();
  renderWires();
  renderWireTypes();
  renderTitleBlock();
}

// ---------- data tables --------------------------------------------------------
const CONTROL_TABLES = ["transformers", "power_supplies", "dc_circuits"];
const TABLES = ["motors", "io", "distribution", ...CONTROL_TABLES];
const TABLE_EL = { motors: "#motorsTable", io: "#ioTable", distribution: "#distributionTable",
  transformers: "#transformersTable", power_supplies: "#power_suppliesTable", dc_circuits: "#dc_circuitsTable" };
const TAG_KEY = { motors: "motor_tag", io: "tag", distribution: "tag",
  transformers: "tag", power_supplies: "tag", dc_circuits: "tag" };
const EMPTY_TEXT = { motors: "motors", io: "I/O points", distribution: "distribution branches",
  transformers: "transformers", power_supplies: "power supplies", dc_circuits: "24VDC circuits" };

function optionsFor(table, col, row) {
  if (col.name === "wire_type") {
    return ["", ...S.data.wire_types.map((t) => t.name).filter(Boolean)];
  }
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
    for (const o of opts) el.add(new Option(o || (col.name === "auto" ? "(no)" : "(auto)"), o));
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
  const calc = table === "distribution" || CONTROL_TABLES.includes(table);
  const head = "<thead><tr><th>#</th>" + cols.map((c) =>
    `<th${c.hint ? ` title="${c.hint.replace(/"/g, "&quot;")}"` : ""}>${c.label}</th>`).join("") +
    (calc ? `<th title="Worked out from the loads; used where the size or rating is blank">Calculated</th>` : "") +
    "</tr></thead>";
  el.innerHTML = head + "<tbody></tbody>";
  const tb = $("tbody", el);
  if (!S.data[table].length) {
    const what = EMPTY_TEXT[table];
    tb.innerHTML = `<tr class="emptyRow"><td colspan="${cols.length + 2}">No ${what} yet. ` +
      `Click <b>+ Add row</b>, paste rows from Excel, use <b>Import list…</b>, ` +
      `or <a href="#" data-example>open the example project</a> to see how it works.</td></tr>`;
    $("[data-example]", tb).onclick = (e) => { e.preventDefault(); loadExample(); };
  }
  S.data[table].forEach((row, r) => {
    const tr = document.createElement("tr");
    const num = document.createElement("td");
    num.className = "rownum";
    num.innerHTML = `<span class="drag" draggable="true" title="Drag to move this row (or the ticked rows). ` +
      `Alt+Up / Alt+Down also moves the row you're in">⋮⋮</span><input type="checkbox" data-sel="${r}">${r + 1}`;
    tr.append(num);
    if (table === "distribution" && row.auto) tr.classList.add("autoRow");
    for (const col of cols) {
      const td = document.createElement("td");
      td.dataset.r = r;
      td.dataset.c = col.name;
      td.append(cellEditor(table, col, row, r));
      tr.append(td);
    }
    if (calc) {
      const td = document.createElement("td");
      td.className = "calc";
      td.dataset.calc = r;
      tr.append(td);
    }
    tb.append(tr);
  });
  updateHeader();
  markIssues();
  showSizing();
}

// The distribution table's Calculated column: load, rating and wire from the sizing engine.
// The control power tables get their text from the server (control.sizing_rows).
function showSizing() {
  for (const t of CONTROL_TABLES) {
    $$(`${TABLE_EL[t]} td[data-calc]`).forEach((td) => {
      const z = (S.ctrlSizing[t] || [])[+td.dataset.calc];
      td.innerHTML = z ? z.text : "";
      td.title = z ? z.title : "";
    });
  }
  $$("#distributionTable td[data-calc]").forEach((td) => {
    const z = S.sizing[+td.dataset.calc];
    const prot = (S.data.distribution[+td.dataset.calc]?.protection || "CB") === "FU" ? "FU" : "CB";
    if (z && z.group) {     // an auto group row: the branches it makes
      const n = z.group.length;
      td.innerHTML = `<b>${n} branch${n === 1 ? "" : "es"}</b> · ` +
        z.group.map((g) => `${g.tag} ${g.load || "-"}`).join(" · ");
      td.title = z.group.map((g) => `${g.tag} ${g.description}: load ${g.load || "-"}, ` +
        `${prot} ${g.rating || "?"}, ${g.wire || "?"}` + (g.rule ? ` (${g.rule})` : "")).join("\n");
      return;
    }
    if (!z || !z.load) { td.textContent = ""; td.title = ""; return; }
    td.innerHTML = `load ${z.load} · <b>${prot} ${z.rating || "?"}</b> · <b>${z.wire || "?"}</b>`;
    td.title = `Sized for ${z.design} (${z.rule})` +
      (z.max_rating ? `\nLargest protection allowed: ${z.max_rating} (430.62)` : "") +
      (z.motors.length ? `\nFeeds ${z.motors.join(", ")}` : "");
  });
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
    if (table === "distribution" && t.dataset.c === "auto") t.closest("tr").classList.toggle("autoRow", !!t.value);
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

  // Drag a row by its handle (⋮⋮) to move it; ticked rows move together.
  let drag = null;
  const clearMarks = () => $$("tr.dropAbove, tr.dropBelow, tr.dragging", el)
    .forEach((x) => x.classList.remove("dropAbove", "dropBelow", "dragging"));
  const rowOf = (tr) => +tr.querySelector("[data-sel]").dataset.sel;
  el.addEventListener("dragstart", (e) => {
    const h = e.target.closest && e.target.closest(".drag");
    if (!h) return;
    const r = rowOf(h.closest("tr"));
    const sel = selectedRows(table);
    drag = sel.includes(r) ? sel : [r];
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", String(r));
    drag.forEach((i) => $(`tbody tr:nth-child(${i + 1})`, el)?.classList.add("dragging"));
  });
  el.addEventListener("dragover", (e) => {
    if (!drag) return;
    const tr = e.target.closest("tbody tr");
    if (!tr || !tr.querySelector("[data-sel]")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    const box = tr.getBoundingClientRect();
    const below = e.clientY > box.top + box.height / 2;
    $$("tr.dropAbove, tr.dropBelow", el).forEach((x) => x.classList.remove("dropAbove", "dropBelow"));
    tr.classList.add(below ? "dropBelow" : "dropAbove");
  });
  el.addEventListener("drop", (e) => {
    if (!drag) return;
    const tr = e.target.closest("tbody tr");
    e.preventDefault();
    if (tr && tr.querySelector("[data-sel]")) {
      const at = rowOf(tr) + (tr.classList.contains("dropBelow") ? 1 : 0);
      moveRows(table, drag, at);
    }
    drag = null;
    clearMarks();
  });
  el.addEventListener("dragend", () => { drag = null; clearMarks(); });

  // Touch and pen: browsers don't start a drag from a finger, so follow the
  // pointer from the handle and mark the row under it (same rules as above).
  el.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse") return;
    const h = e.target.closest && e.target.closest(".drag");
    if (!h) return;
    e.preventDefault();
    const r = rowOf(h.closest("tr"));
    const sel = selectedRows(table);
    const rows = sel.includes(r) ? sel : [r];
    rows.forEach((i) => $(`tbody tr:nth-child(${i + 1})`, el)?.classList.add("dragging"));
    let target = null;
    const wrap = el.closest(".tablewrap");
    const move = (ev) => {
      // scroll the table when the finger nears its top or bottom edge
      if (wrap) {
        const b = wrap.getBoundingClientRect();
        if (ev.clientY < b.top + 30) wrap.scrollTop -= 12;
        else if (ev.clientY > b.bottom - 30) wrap.scrollTop += 12;
      }
      $$("tr.dropAbove, tr.dropBelow", el).forEach((x) => x.classList.remove("dropAbove", "dropBelow"));
      const tr = document.elementFromPoint(ev.clientX, ev.clientY)?.closest("tbody tr");
      target = tr && el.contains(tr) && tr.querySelector("[data-sel]") ? tr : null;
      if (!target) return;
      const box = target.getBoundingClientRect();
      target.classList.add(ev.clientY > box.top + box.height / 2 ? "dropBelow" : "dropAbove");
    };
    const up = (ev) => {
      h.removeEventListener("pointermove", move);
      h.removeEventListener("pointerup", up);
      h.removeEventListener("pointercancel", up);
      if (ev.type === "pointerup" && target) {
        const at = rowOf(target) + (target.classList.contains("dropBelow") ? 1 : 0);
        clearMarks();
        moveRows(table, rows, at);
      } else clearMarks();
    };
    h.setPointerCapture(e.pointerId);
    h.addEventListener("pointermove", move);
    h.addEventListener("pointerup", up);
    h.addEventListener("pointercancel", up);
  });

  el.addEventListener("keydown", (e) => {
    const t = e.target;
    if (t.dataset.c === undefined) return;
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
      e.preventDefault();
      const r = +t.dataset.r;
      const to = e.key === "ArrowUp" ? r - 1 : r + 2;
      if (to < 0 || to > S.data[table].length) return;
      moveRows(table, [r], to);
      focusCell(table, e.key === "ArrowUp" ? r - 1 : r + 1, t.dataset.c);
      return;
    }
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

// Move rows (indexes) so they sit just before row "at" (an index in the table as it is now).
function moveRows(table, rows, at) {
  const list = S.data[table];
  const pick = [...new Set(rows)].sort((a, b) => a - b);
  const moving = pick.map((i) => list[i]);
  const before = pick.filter((i) => i < at).length;
  const rest = list.filter((_, i) => !pick.includes(i));
  const pos = Math.max(0, Math.min(rest.length, at - before));
  const next = [...rest.slice(0, pos), ...moving, ...rest.slice(pos)];
  if (next.every((row, i) => row === list[i])) return;
  S.data[table] = next;
  renderTable(table);
  pick.forEach((_, k) => {
    const box = $(`${TABLE_EL[table]} input[data-sel="${pos + k}"]`);
    if (!box) return;
    const tr = box.closest("tr");
    if (pick.length > 1) { box.checked = true; tr.classList.add("selected"); }
    tr.classList.add("flash");
  });
  changed();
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
    } else if (table === "distribution") {
      for (const k of ["protection", "continuous", "location"]) row[k] = prev[k];
      row.tag = prev.tag ? nextTag(prev.tag) : "";
    } else if (CONTROL_TABLES.includes(table)) {
      for (const k of ["fed_from", "supply", "protection", "pri_protection", "sec_protection", "volts", "secondary"])
        if (k in prev) row[k] = prev[k];
      row.tag = prev.tag ? nextTag(prev.tag) : "";
    } else {
      row.io_type = prev.io_type;
      row.slot = prev.slot;
      row.point = /^\d+$/.test(prev.point) ? String(+prev.point + 1) : "";
    }
  }
  rows.push(row);
  renderTable(table);
  changed();
  focusCell(table, rows.length - 1,
    table === "distribution" || CONTROL_TABLES.includes(table) ? "description" : TAG_KEY[table]);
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
  const tagKey = TAG_KEY[table];
  sel.sort((a, b) => b - a).forEach((r) => {
    const copy = { ...rows[r], [tagKey]: nextTag(rows[r][tagKey]) };
    if (table === "motors") for (const k of ["drive_tag", "prot_tag"]) copy[k] = nextTag(copy[k]);
    if (table === "distribution") copy.feeds = "";   // a motor can only be fed once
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
    const out = await api("/api/validate", { data: S.data });
    S.issues = out.issues;
    S.sizing = out.sizing || [];
    S.ctrlSizing = out.control_sizing || {};
  } catch (e) {
    return toast("Couldn't check the data: " + e.message, true);
  }
  markIssues();
  showSizing();
}

function markIssues() {
  $$("td.e, td.w").forEach((td) => { td.classList.remove("e", "w"); td.title = ""; });
  $$(".form .bad, #modulesTable .bad, #wiresTable .bad, #wireTypesTable .bad").forEach((i) => { i.classList.remove("bad"); i.title = ""; });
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
      const sel = is.table === "modules" || is.table === "wire_types"
        ? `#${is.table === "modules" ? "modulesTable" : "wireTypesTable"} [data-row="${is.row}"][data-name="${is.field}"]`
        : `[data-section="${is.table}"][data-name="${is.field}"]`;
      const inp = $(sel);
      if (inp) { inp.classList.add("bad"); inp.title = is.msg; }
    }
  }
  for (const table of TABLES) {
    const box = $(`#${table}Issues`);
    const list = S.issues.filter((i) => i.table === table)
      .sort((a, b) => (a.level === b.level ? a.row - b.row : a.level === "error" ? -1 : 1));
    box.innerHTML = "";
    for (const is of list) {
      const d = document.createElement("div");
      d.className = is.level;
      const label = S.schema[table].find((c) => c.name === is.field)?.label || is.field;
      d.textContent = is.row >= 0 ? `Row ${is.row + 1} · ${label}: ${is.msg}` : is.msg;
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
  renderTable("distribution");
  for (const t of CONTROL_TABLES) renderTable(t);
  renderSheets(null);
  setDirty(false);
  updateHeader();
  validate();
}

async function save() {
  if (ONLINE) return saveOnline();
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

// Online, "Save" downloads the project file (the browser also keeps a copy).
async function saveOnline() {
  let name = S.path;
  if (!name) {
    const base = (S.data.project.name || "project").toLowerCase().replace(/[^a-z0-9]+/g, "_");
    name = await modal("Save project", "File name for the download:",
      [{ label: "Cancel", value: null }, { label: "Download", value: true, primary: true }], base);
    if (!name) return;
  }
  if (!name.endsWith(".eccad.json")) name = name.replace(/\.json$/, "") + ".eccad.json";
  downloadBytes(JSON.stringify(S.data, null, 2), name, "application/json");
  S.path = name;
  setDirty(false);
  updateHeader();
  autosave();
  toast("Downloaded " + name);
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
    for (const k of ["project", "terminals", "plc", "wires", "sections", "main_power", "dist_settings", "control_settings"]) {
      if (out.settings[k]) Object.assign(S.data[k] ||= {}, out.settings[k]);
    }
    if (out.settings.main_devices?.length) S.data.main_devices = out.settings.main_devices;
    if (out.settings.distribution?.length) S.data.distribution = out.settings.distribution;
    for (const t of CONTROL_TABLES) if (out.settings[t]?.length) S.data[t] = out.settings[t];
    if (out.settings.wire_types?.length) S.data.wire_types = out.settings.wire_types;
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
  const what = { motors: "motor", io: "I/O", distribution: "distribution", transformers: "transformer",
    power_supplies: "power supply", dc_circuits: "24VDC circuit" }[table] || table;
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
  showTab(CONTROL_TABLES.includes(table) ? "control" : table);
  toast(`Imported ${out.rows.length} ${what} rows`);
}

async function newProject() {
  if (!(await confirmDiscard())) return;
  const blank = { project: {}, terminals: {}, modules: [], motors: [], io: [], distribution: [],
    transformers: [], power_supplies: [], dc_circuits: [] };
  for (const f of S.schema.project) blank.project[f.name] = f.default;
  for (const f of S.schema.terminals) blank.terminals[f.name] = f.default;
  const out = await api("/api/open", { text: JSON.stringify(blank), new: true });
  loadData(out.data, null);
  autosave();
  showTab("project");
}

// A finished sample project, so there's something to look at straight away.
// It opens as a new, unsaved project: Save never overwrites another file with it.
async function loadExample() {
  if (!(await confirmDiscard())) return;
  try {
    const { text } = await api("/api/example");
    const out = await api("/api/open", { text, filename: "example", new: true });
    loadData(out.data, null);
    autosave();
    showTab("sheets");
    await generate();
    toast("Example project loaded. Click a device on a sheet to edit it");
  } catch (e) { toast("Couldn't load the example: " + e.message, true); }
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
  $("#outDir").textContent = !out ? "" : ONLINE
    ? "The files are kept in this browser; download them from the list."
    : "Saved to " + out.out_dir;
  if (!out) {
    list.innerHTML = '<p class="hint">Generate to see the sheets.</p>';
    $("#clickHint").hidden = true;
    $("#preview").innerHTML = "";
    $("#previewTitle").textContent = "";
    if (error) for (const line of error.split("\n")) addMessage(msgs, line);
    return;
  }
  S.sheets = out.sheets;
  $("#sheetPick").innerHTML = out.sheets.map((s) =>
    `<option value="${s.number}">${s.file.replace(".dxf", "")} · ${s.title}</option>`).join("");
  for (const s of out.sheets) {
    const b = document.createElement("button");
    b.dataset.sheet = s.number;
    b.innerHTML = `${s.file.replace(".dxf", "")}<small>${s.title}</small>`;
    b.onclick = () => showSheet(s.number);
    list.append(b);
  }
  reports.innerHTML = "<h4 class='hint'>Files</h4>";
  for (const f of [...out.sheets.map((s) => s.file), ...out.reports]) reports.append(fileLink(f));
  for (const m of out.messages) addMessage(msgs, m);
  // stay on the sheet you were looking at, e.g. after fixing a row and regenerating
  const keep = out.sheets.some((s) => s.number === S.current) ? S.current : out.sheets[0]?.number;
  showSheet(keep);
}

async function downloadPdf() {
  if (ONLINE) return printSheetsOnline();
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
      $("#reportList").append(fileLink(name));
    }
    toast("PDF saved: " + name);
  } catch (e) {
    toast("Couldn't make the PDF: " + e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Download PDF";
  }
}

function fileLink(name) {
  const a = document.createElement("a");
  a.textContent = name;
  if (ONLINE) {
    a.href = "#";
    a.onclick = (e) => {
      e.preventDefault();
      try { downloadBytes(window.ElecEngine.bytes("file_bytes", name), name); }
      catch (err) { toast("Couldn't download " + name + ": " + err.message, true); }
    };
  } else {
    a.href = "/api/file/" + encodeURIComponent(name);
  }
  return a;
}

// Online PDF: ElecCAD's own PDF writer runs in this browser (pdf_writer.py), one
// sheet at a time so the button can show progress, and the file downloads like
// any other. Works on phones and tablets too, with no print window.
async function printSheetsOnline() {
  const E = window.ElecEngine;
  const color = $("#pdfColor").value === "1";
  const btn = $("#btnPdf");
  const tick = () => new Promise((r) => setTimeout(r, 0));   // let the button repaint
  btn.disabled = true;
  try {
    const n = E.call("pdf_start", color);
    for (let i = 0; i < n; i++) {
      btn.textContent = `Making PDF ${i + 1}/${n}…`;
      await tick();
      E.call("pdf_page", i);
    }
    const name = E.call("pdf_name");
    await deliverFile(E.bytes("pdf_finish"), name, "application/pdf");
  } catch (e) {
    toast("Couldn't make the PDF: " + e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Download PDF";
  }
}

// Save a file made in the browser. Phones and tablets get the share sheet when
// they have one (Save to Files, Drive, email...), everything else a download.
async function deliverFile(bytes, name, type) {
  const file = typeof File === "function" ? new File([bytes], name, { type }) : null;
  if (TOUCH && file && navigator.canShare?.({ files: [file] })) {
    const ok = await modal("File ready", `${name} (${(bytes.length / 1e6).toFixed(1)} MB). ` +
      "Share it to save it to Files, Drive or email, or download it.",
      [{ label: "Download", value: "dl" }, { label: "Share…", value: "share", primary: true }]);
    if (ok === "share") {
      try { await navigator.share({ files: [file], title: name }); return; }
      catch (e) { if (e.name === "AbortError") return; }
    }
    if (!ok) return;
  }
  downloadBytes(bytes, name, type);
  toast("Downloaded " + name);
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
  $("#sheetPick").value = String(n);
  const i = S.sheets.findIndex((x) => x.number === n);
  $("#prevSheet").disabled = i <= 0;
  $("#nextSheet").disabled = i < 0 || i >= S.sheets.length - 1;
  const s = S.sheets.find((x) => x.number === n);
  $("#previewTitle").textContent = s ? `${s.file} · ${s.title}` : "";
  if (ONLINE) return showSheetOnline(n);
  const url = `/api/preview/${n}.svg?t=${Date.now()}`;
  showPreviewImage(n, url);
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

function showSheetOnline(n) {
  const pv = $("#preview");
  pv.innerHTML = '<p class="hint" style="padding:16px">Drawing…</p>';
  setTimeout(() => {          // let "Drawing…" paint first
    try {
      const svg = window.ElecEngine.call("preview", n, "screen");
      const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
      showPreviewImage(n, url);
      applyZoom();
    } catch (e) {
      pv.innerHTML = "";
      const box = document.createElement("pre");
      box.className = "previewError";
      box.textContent = "Couldn't draw the preview: " + e.message;
      pv.append(box);
    }
  }, 20);
}

// The sheet image, with a clickable box over each device (from hotspots.py).
// Boxes are in fractions of the paper, and the image is always the whole
// 17x11 paper, so they stay in place at any zoom.
function showPreviewImage(n, url) {
  const pv = $("#preview");
  pv.innerHTML = `<div class="sheetWrap"><img alt="sheet ${n}" src="${url}"><div class="hotspots"></div></div>`;
  $("img", pv).addEventListener("load", applyZoom);      // the sheet's own shape, once known
  const layer = $(".hotspots", pv);
  const spots = S.sheets.find((x) => x.number === n)?.hotspots || [];
  $("#clickHint").hidden = !spots.length;
  for (const h of spots) {
    const b = document.createElement("button");
    b.className = "hotspot" + (h.field === "motor_tag" && h.height > 0.4 ? " branch" : "");
    b.style.cssText = `left:${h.left * 100}%;top:${h.top * 100}%;width:${h.width * 100}%;height:${h.height * 100}%`;
    const label = S.schema[h.table].find((c) => c.name === h.field)?.label || h.field;
    const tname = { motors: "Motors", io: "I/O", distribution: "Distribution", transformers: "Transformers",
      power_supplies: "Power supplies", dc_circuits: "24VDC circuits" }[h.table] || h.table;
    b.title = `${h.tag} · ${tname} row ${h.row + 1} (${label}). Click to edit`;
    b.onclick = () => editFromSheet(h);
    layer.append(b);
  }
}

// A generated tag (e.g. CB101 when Prot. tag is blank) has no cell of its own,
// so the click goes to the column you'd most likely change for that device.
const BLANK_FALLBACK = { prot_tag: "rating", drive_tag: "drive_model" };

function editFromSheet(h) {
  const row = S.data[h.table][h.row];
  if (!row) return toast("That row is gone; generate again", true);
  const field = !row[h.field] && BLANK_FALLBACK[h.field] ? BLANK_FALLBACK[h.field] : h.field;
  showTab(CONTROL_TABLES.includes(h.table) ? "control" : h.table);
  focusCell(h.table, h.row, field);
  const tr = $(`${TABLE_EL[h.table]} td[data-r="${h.row}"]`)?.closest("tr");
  if (tr) {
    tr.classList.remove("flash");
    void tr.offsetWidth;          // restart the animation
    tr.classList.add("flash");
  }
  toast("Edit the row, then Generate again to update the sheet");
}

function applyZoom() {
  const pv = $("#preview"), wrap = $(".sheetWrap", pv);
  pv.classList.toggle("fit", S.zoom === "fit");
  if (!wrap) return zoomButtons();
  if (S.zoom === "fit") {
    // largest 17:11 box that fits the pane, so the boxes sit on the drawing
    const img = $("img", wrap);
    const ratio = img?.naturalWidth && img?.naturalHeight ? img.naturalWidth / img.naturalHeight : 17 / 11;
    const w = Math.min(pv.clientWidth, pv.clientHeight * ratio);
    wrap.style.width = w + "px";
  } else {
    wrap.style.width = pv.clientWidth * +S.zoom + "px";
  }
  zoomButtons();
}

// Pinch to zoom on a phone or tablet (and Ctrl+wheel / trackpad pinch on a
// computer). The point between the fingers stays put; one finger scrolls.
function bindPinchZoom() {
  const pv = $("#preview");
  const fitWidth = () => {
    const img = $(".sheetWrap img", pv);
    const ratio = img?.naturalWidth && img?.naturalHeight ? img.naturalWidth / img.naturalHeight : 17 / 11;
    return Math.min(pv.clientWidth, pv.clientHeight * ratio);
  };
  // set the sheet's width, keeping the drawing point under (mx, my) in place
  const zoomTo = (width, mx, my) => {
    const wrap = $(".sheetWrap", pv);
    if (!wrap) return;
    const fit = fitWidth();
    width = Math.max(fit, Math.min(width, pv.clientWidth * 8));
    const box = wrap.getBoundingClientRect();
    const fx = (mx - box.left) / box.width, fy = (my - box.top) / box.height;
    if (width <= fit * 1.02) { S.zoom = "fit"; applyZoom(); return; }
    S.zoom = String(width / pv.clientWidth);
    applyZoom();
    const nb = wrap.getBoundingClientRect();
    pv.scrollLeft += nb.left + fx * nb.width - mx;
    pv.scrollTop += nb.top + fy * nb.height - my;
  };
  let pinch = null;
  const two = (e) => {
    const [a, b] = e.touches;
    return { d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY),
             x: (a.clientX + b.clientX) / 2, y: (a.clientY + b.clientY) / 2 };
  };
  pv.addEventListener("touchstart", (e) => {
    if (e.touches.length !== 2 || !$(".sheetWrap", pv)) return;
    const t = two(e);
    pinch = { d0: t.d, w0: $(".sheetWrap", pv).getBoundingClientRect().width, x: t.x, y: t.y };
  }, { passive: true });
  pv.addEventListener("touchmove", (e) => {
    if (!pinch || e.touches.length !== 2) return;
    e.preventDefault();                    // no page zoom: zoom the sheet instead
    const t = two(e);
    pv.scrollLeft -= t.x - pinch.x;        // two-finger pan while pinching
    pv.scrollTop -= t.y - pinch.y;
    pinch.x = t.x; pinch.y = t.y;
    zoomTo(pinch.w0 * t.d / pinch.d0, t.x, t.y);
  }, { passive: false });
  pv.addEventListener("touchend", (e) => { if (e.touches.length < 2) pinch = null; });
  pv.addEventListener("wheel", (e) => {
    if (!e.ctrlKey || !$(".sheetWrap", pv)) return;
    e.preventDefault();
    const w = $(".sheetWrap", pv).getBoundingClientRect().width;
    zoomTo(w * Math.exp(-e.deltaY * 0.01), e.clientX, e.clientY);
  }, { passive: false });
}

// Step to the sheet before or after the one shown.
function stepSheet(d) {
  const i = S.sheets.findIndex((x) => x.number === S.current);
  const s = S.sheets[i + d];
  if (s) showSheet(s.number);
}

function zoomButtons() {
  $$(".zoom button[data-zoom]").forEach((b) => b.classList.toggle("active", b.dataset.zoom === S.zoom));
}

// ---------- how-to drawer ----------------------------------------------------------
function showHelp(open) {
  $("#help").hidden = !open;
  $("#helpBackdrop").hidden = !open;
  if (open) $("#helpClose").focus();
  else $("#btnHelp").focus();
}

function bindHelp() {
  $("#btnHelp").onclick = () => showHelp($("#help").hidden);
  $("#helpClose").onclick = () => showHelp(false);
  $("#helpBackdrop").onclick = () => showHelp(false);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("#help").hidden) showHelp(false);
  });
  if (CHANNEL === "dev") {
    $("#channelBadge").textContent = "DEV";
    $("#channelBadge").title = "Work-in-progress copy. Reviewers use the main link, which doesn't change.";
    $("#channelBadge").hidden = false;
    $("#helpChannel").textContent = " · development copy";
  } else if (CHANNEL === "review") {
    $("#helpChannel").textContent = " · review copy";
  }
}

// ---------- start ------------------------------------------------------------------
async function init() {
  bindHelp();     // works while the engine is still loading
  if (ONLINE) {
    $("#loading").hidden = false;
    $("#btnSave").textContent = "Save file";
    $("#btnSave").title = "Download the project as a .eccad.json file (Ctrl+S). The browser also keeps a copy automatically.";
    $("#btnDownloadProj").hidden = true;
    $("#dirty").textContent = "changes not downloaded";
    document.title = "ElecCAD online";
    try {
      await window.ElecEngine.ready;
    } catch (e) {
      $("#loadingText").textContent = "ElecCAD couldn't load: " + e.message +
        ". Check your internet connection and reload the page.";
      $("#loading").classList.add("failed");
      return;
    }
  }
  S.schema = await api("/api/schema");
  if (S.schema.version) $("#helpVersion").textContent = "v" + S.schema.version.replace(/\.0$/, "");
  const p = await api("/api/project");
  S.outDir = p.out_dir;

  $$(".tabs button[data-tab]").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  for (const t of TABLES) bindTable(t);
  $$(".toolbar button[data-act]").forEach((b) => {
    const t = b.dataset.table;
    b.onclick = { add: () => addRow(t), dup: () => duplicateRows(t), del: () => deleteRows(t) }[b.dataset.act];
  });
  $("#addModule").onclick = () => {
    const last = S.data.modules.at(-1);
    S.data.modules.push({ slot: last && /^\d+$/.test(last.slot) ? String(+last.slot + 1) : "1", catalog: "", points: last ? last.points || "16" : "16" });
    renderModules();
    changed();
  };
  $("#btnNew").onclick = newProject;
  $("#btnOpen").onclick = () => $("#fileOpen").click();
  $("#btnExample").onclick = loadExample;
  $("#addWireType").onclick = addWireType;
  $("#addMainDevice").onclick = addMainDevice;
  $("#btnTitleUpload").onclick = () => $("#fileTitle").click();
  $("#fileTitle").onchange = (e) => { if (e.target.files[0]) uploadTitleBlock(e.target.files[0]); e.target.value = ""; };
  $("#btnTitleClassic").onclick = () => {
    S.data.title_block = { style: "classic" };
    S.tbWarnings = [];
    renderTitleBlock();
    changed();
  };
  $("#btnTitleBuiltin").onclick = () => {
    S.data.title_block = {};
    S.tbWarnings = [];
    renderTitleBlock();
    changed();
  };
  $("#btnImport").onclick = () => $("#fileImport").click();
  $("#fileOpen").onchange = (e) => { if (e.target.files[0]) openFile(e.target.files[0]); e.target.value = ""; };
  $("#fileImport").onchange = (e) => { if (e.target.files[0]) importFile(e.target.files[0]); e.target.value = ""; };
  $("#btnSave").onclick = save;
  $("#btnDownloadProj").onclick = downloadProject;
  $("#btnGenerate").onclick = generate;
  $("#btnZip").onclick = () => {
    if (!ONLINE) return (location.href = "/api/download.zip");
    try { deliverFile(window.ElecEngine.bytes("zip_bytes"), window.ElecEngine.call("zip_name"), "application/zip"); }
    catch (e) { toast("Couldn't make the zip: " + e.message, true); }
  };
  $("#btnPdf").onclick = downloadPdf;
  $$(".zoom button[data-zoom]").forEach((b) => (b.onclick = () => { S.zoom = b.dataset.zoom; applyZoom(); }));
  $("#prevSheet").onclick = () => stepSheet(-1);
  $("#nextSheet").onclick = () => stepSheet(1);
  $("#sheetPick").onchange = (e) => showSheet(+e.target.value);
  bindPinchZoom();
  if (TOUCH) {
    document.body.classList.add("touch");
    $("#clickHint").textContent = "Tap a device to edit its row · pinch to zoom";
  }
  window.addEventListener("resize", applyZoom);
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); }
  });
  // The local app warns before closing with unsaved work; online, the browser
  // keeps an automatic copy, so there's nothing to lose by closing the tab.
  if (!ONLINE) window.addEventListener("beforeunload", (e) => { if (S.dirty) { e.preventDefault(); e.returnValue = ""; } });

  loadData(p.data, p.path);
  if (ONLINE) {
    $("#loading").hidden = true;
    if (p.restored) toast("Picked up where you left off");
  }
}

init().catch((e) => toast("ElecCAD couldn't start: " + e.message, true));
