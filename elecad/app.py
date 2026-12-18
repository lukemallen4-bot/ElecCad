"""ElecCAD in your browser: a small local web app for entering project data.

    python -m elecad.app                         # start with an empty project
    python -m elecad.app myjob.eccad.json        # open a project file
    python -m elecad.app --port 8800 --no-browser

It runs only on this computer (127.0.0.1) and uses nothing beyond Python and
ezdxf. The page talks to this server through a few JSON endpoints; all the
real work (checking, generating, previews) is the same code the command line
uses, in data.py.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import data as D
from .pdf_out import pdf_problem, write_pdf
from .render import render_svg

WEB = Path(__file__).parent / "web"
EXAMPLE = Path(__file__).parent.parent / "examples" / "sample_project.eccad.json"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/logo.svg": ("logo.svg", "image/svg+xml")}


class State:
    """What the app is working on. One user, one project at a time."""

    def __init__(self, path: Path | None, out_dir: Path | None):
        self.lock = threading.Lock()
        self.path = path
        self.data = D.load_file(path) if path and path.exists() else D.empty_project()
        self.out_dir = out_dir or self._default_out()
        self.result: D.BuildResult | None = None
        self.svg: dict[int, str] = {}

    def _default_out(self) -> Path:
        if self.path:
            stem = self.path.name.removesuffix(D.FILE_SUFFIX).removesuffix(".json")
            return self.path.parent / f"{stem}_output"
        return Path.cwd() / "output"


PREVIEW_HELP = ("Sheet previews need the Pillow package. Install it with:\n"
                "    python -m pip install pillow\n"
                "then restart ElecCAD. Generating and downloading sheets still work without it.")


def preview_problem() -> str | None:
    """Why previews can't be drawn on this PC, or None if they can."""
    try:
        import PIL  # noqa: F401  (ezdxf's drawing add-on imports it)
        from ezdxf.addons.drawing import svg  # noqa: F401
    except ImportError as exc:
        return PREVIEW_HELP if "PIL" in str(exc) else f"Sheet previews aren't available: {exc}"
    return None


def make_handler(state: State):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):        # keep the console quiet
            pass

        # ---- helpers
        def _send(self, body: bytes, ctype: str, status: int = 200, extra=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status: int = 200):
            self._send(json.dumps(obj).encode(), "application/json", status)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(n) or b"{}")

        def _issues(self, data):
            return [vars(i) for i in D.validate(data)]

        # ---- GET
        def do_GET(self):
            path = unquote(urlparse(self.path).path)
            if path in STATIC:
                name, ctype = STATIC[path]
                return self._send((WEB / name).read_bytes(), ctype + "; charset=utf-8")
            if path == "/favicon.ico":
                return self._send(b"", "image/x-icon", 204)
            if path == "/api/schema":
                return self._json(D.schema())
            if path == "/api/project":
                with state.lock:
                    return self._json({"data": state.data,
                                       "path": str(state.path) if state.path else None,
                                       "out_dir": str(state.out_dir)})
            if path == "/api/example":
                if not EXAMPLE.exists():
                    return self._json({"error": "the example project isn't in this copy of ElecCAD"}, 404)
                return self._json({"text": EXAMPLE.read_text(encoding="utf-8")})
            if path.startswith("/api/preview/") and path.endswith(".svg"):
                return self._preview(path)
            if path == "/api/download.zip":
                return self._zip()
            if path == "/api/sheets.pdf":
                return self._pdf(urlparse(self.path).query)
            if path.startswith("/api/file/"):
                return self._file(path.removeprefix("/api/file/"))
            self._send(b"not found", "text/plain", 404)

        def _preview(self, path):
            try:
                number = int(path.removeprefix("/api/preview/").removesuffix(".svg"))
            except ValueError:
                return self._send(b"bad sheet", "text/plain", 400)
            with state.lock:
                if not state.result:
                    return self._send(b"generate first", "text/plain", 404)
                if number not in state.svg:
                    match = [p for n, _, p in state.result.sheets if n == number]
                    if not match:
                        return self._send(b"no such sheet", "text/plain", 404)
                    problem = preview_problem()
                    if problem:
                        return self._send(problem.encode(), "text/plain; charset=utf-8", 501)
                    try:
                        state.svg[number] = render_svg(match[0])
                    except Exception as exc:   # show it in the page, not just the console
                        msg = f"Couldn't draw the preview for sheet {number}: {exc}"
                        return self._send(msg.encode(), "text/plain; charset=utf-8", 500)
                svg_text = state.svg[number]
            self._send(svg_text.encode(), "image/svg+xml")

        def _outputs(self) -> list[Path]:
            if not state.result:
                return []
            return [p for _, _, p in state.result.sheets] + list(state.result.reports)

        def _pdf(self, query: str):
            color = "color=1" in query
            with state.lock:
                if not state.result:
                    return self._send(b"Generate the sheets first.", "text/plain", 404)
                problem = pdf_problem()
                if problem:
                    return self._send(problem.encode(), "text/plain; charset=utf-8", 501)
                r = state.result
                target = D.pdf_path(r.project, state.out_dir)
                try:
                    write_pdf([p for _, _, p in r.sheets], target, color=color)
                except Exception as exc:
                    msg = f"Couldn't make the PDF: {exc}"
                    return self._send(msg.encode(), "text/plain; charset=utf-8", 500)
                if target not in r.reports:
                    r.reports.append(target)
                body = target.read_bytes()
            self._send(body, "application/pdf",
                       extra={"Content-Disposition": f'attachment; filename="{target.name}"'})

        def _zip(self):
            with state.lock:
                files = self._outputs()
                name = state.result.project.drawing_prefix if state.result else "eleccad"
            if not files:
                return self._send(b"generate first", "text/plain", 404)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for f in files:
                    z.write(f, f.name)
            self._send(buf.getvalue(), "application/zip",
                       extra={"Content-Disposition": f'attachment; filename="{name}_sheets.zip"'})

        def _file(self, name):
            with state.lock:
                files = {p.name: p for p in self._outputs()}
            if name not in files:                 # only files we generated
                return self._send(b"not found", "text/plain", 404)
            self._send(files[name].read_bytes(), "application/octet-stream",
                       extra={"Content-Disposition": f'attachment; filename="{name}"'})

        # ---- POST
        def do_POST(self):
            path = urlparse(self.path).path
            try:
                body = self._body()
                handler = {
                    "/api/project": self._set_project,
                    "/api/validate": lambda b: {"issues": self._issues(b["data"]),
                                                "sizing": D.sizing_table(b["data"]),
                                                "control_sizing": D.control_sizing(b["data"])},
                    "/api/save": self._save,
                    "/api/open": self._open,
                    "/api/import": self._import,
                    "/api/titleblock": self._titleblock,
                    "/api/generate": self._generate,
                }.get(path)
                if not handler:
                    return self._json({"error": "unknown endpoint"}, 404)
                self._json(handler(body))
            except (ValueError, KeyError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, 400)

        def _set_project(self, body):
            with state.lock:
                state.data = D.normalize(body["data"])
            return {"ok": True}

        def _save(self, body):
            with state.lock:
                state.data = D.normalize(body["data"])
                if body.get("filename"):
                    name = body["filename"]
                    if not name.endswith(D.FILE_SUFFIX):
                        name = name.removesuffix(".json") + D.FILE_SUFFIX
                    state.path = (state.path.parent if state.path else Path.cwd()) / Path(name).name
                if not state.path:
                    raise ValueError("no file name yet")
                D.save_file(state.data, state.path)
                return {"path": str(state.path)}

        def _open(self, body):
            data = D.normalize(json.loads(body["text"]))
            with state.lock:
                state.data, state.result, state.svg = data, None, {}
                if body.get("new"):        # New project: forget the old file name
                    state.path = None
                    state.out_dir = state._default_out()
                elif body.get("filename"):
                    state.path = Path.cwd() / Path(body["filename"]).name
                    state.out_dir = state._default_out()
            return {"data": data, "path": str(state.path) if state.path else None}

        def _import(self, body):
            name = body["filename"].lower()
            if name.endswith(".xlsx"):
                table, rows = D.rows_from_xlsx(base64.b64decode(body["content"]))
            elif name.endswith(".toml"):
                return {"settings": D.settings_from_toml(body["content"])}
            elif name.endswith(".json"):
                return {"project": D.normalize(json.loads(body["content"]))}
            else:
                table, rows = D.rows_from_csv_text(body["content"])
            return {"table": table, "rows": rows}

        def _titleblock(self, body):
            from .titleblock import inspect
            return inspect(body["filename"], base64.b64decode(body["content"]))

        def _generate(self, body):
            with state.lock:
                state.data = D.normalize(body["data"])
                state.result = D.build(state.data, state.out_dir)
                state.svg = {}
                r = state.result
                return {
                    "out_dir": str(state.out_dir),
                    "sheets": [{"number": n, "title": t, "file": p.name, "hotspots": r.hotspots.get(n, [])}
                               for n, t, p in r.sheets],
                    "reports": [p.name for p in r.reports],
                    "messages": r.messages,
                }

    return Handler


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="elecad.app", description="ElecCAD browser interface")
    ap.add_argument("project", type=Path, nargs="?", help="project file (.eccad.json)")
    ap.add_argument("--out", type=Path, help="where sheets go (default: next to the project)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)

    state = State(args.project.resolve() if args.project else None, args.out)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    url = f"http://127.0.0.1:{args.port}/"
    print(f"ElecCAD is running at {url}  (Ctrl+C to stop)")
    for problem in (preview_problem(), pdf_problem()):
        if problem:
            print("\nNOTE: " + problem + "\n")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
