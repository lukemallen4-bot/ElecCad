// ElecCAD online: runs the ElecCAD Python code in the browser with Pyodide.
// Only loaded by the online (GitHub Pages) build. Nothing is sent to a server:
// projects, sheets and reports stay in this browser and are downloaded from it.
//
// Loads, in order: Pyodide (Python for the browser, from its CDN), ezdxf's
// dependencies (also from the Pyodide CDN), the ezdxf wheel and the ElecCAD
// code bundled with this site, and a font for drawing sheet text.

window.ELECCAD_ONLINE = true;

const PYODIDE_VERSION = "314.0.8";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const ASSETS = window.ELECCAD_ASSETS;   // file names written by scripts/build_site.py

const Engine = {
  py: null,
  api: null,
  ready: null,

  status(msg) {
    const el = document.getElementById("loadingText");
    if (el) el.textContent = msg;
  },

  async start() {
    const t0 = performance.now();
    this.status("Loading Python…");
    await loadScript(PYODIDE_URL + "pyodide.js");
    const py = await loadPyodide({ indexURL: PYODIDE_URL });
    this.status("Loading drawing libraries…");
    await py.loadPackage(["numpy", "pillow", "fonttools", "pyparsing", "typing-extensions"]);
    await py.loadPackage(new URL(ASSETS.ezdxf, location.href).href);
    this.status("Loading ElecCAD…");
    const [code, font] = await Promise.all([fetchBytes(ASSETS.code), fetchBytes(ASSETS.font)]);
    py.unpackArchive(code, "zip", { extractDir: "/home/pyodide" });
    py.FS.mkdirTree("/fonts");
    py.FS.writeFile("/fonts/DejaVuSans.ttf", font);
    py.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
    this.api = py.pyimport("elecad.webapi");
    this.api.setup("/fonts");
    this.py = py;
    console.log(`ElecCAD engine ready in ${((performance.now() - t0) / 1000).toFixed(1)} s`);
  },

  // Python errors come back as JS errors; keep just the last line for the user.
  call(fn, ...args) {
    try {
      return this.api[fn](...args);
    } catch (e) {
      const lines = String(e.message || e).trim().split("\n");
      throw new Error(lines.at(-1).replace(/^\w+Error: /, ""));
    }
  },

  json(fn, ...args) {
    return JSON.parse(this.call(fn, ...args));
  },

  bytes(fn, ...args) {
    const proxy = this.call(fn, ...args);
    const out = proxy.toJs();
    proxy.destroy?.();
    return out;
  },
};

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error("couldn't load " + src));
    document.head.append(s);
  });
}

async function fetchBytes(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`couldn't load ${url} (${res.status})`);
  return new Uint8Array(await res.arrayBuffer());
}

Engine.ready = Engine.start();
window.ElecEngine = Engine;
