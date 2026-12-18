"""The online version's Python side. Runs inside the browser (Pyodide).

browser.js calls these functions; they take and return plain strings/bytes,
and do the same work as the local server's endpoints in app.py, using the
same data.py and render.py. Files live in the browser's in-memory file
system and are handed back to the page for download.
"""
from __future__ import annotations

import base64
import io
import json
import zipfile
from pathlib import Path

from . import data as D
from .render import render_svg

OUT = Path("/work/out")
_last: D.BuildResult | None = None
_svg: dict[tuple[int, str], str] = {}


def setup(font_dir: str) -> str:
    """Register the bundled font so sheet text can be drawn (browsers have no
    system fonts for ezdxf to find)."""
    from ezdxf.fonts import fonts
    fonts.font_manager.scan_folder(Path(font_dir))
    import ezdxf
    return ezdxf.__version__


def schema() -> str:
    return json.dumps(D.schema())


def empty() -> str:
    return json.dumps(D.empty_project())


def normalize(data_json: str) -> str:
    return json.dumps(D.normalize(json.loads(data_json)))


def validate(data_json: str) -> str:
    data = json.loads(data_json)
    return json.dumps({"issues": [vars(i) for i in D.validate(data)],
                       "sizing": D.sizing_table(data),
                       "control_sizing": D.control_sizing(data)})


def title_block(filename: str, content_b64: str) -> str:
    """Read an uploaded title block DXF: same answer as app.py's /api/titleblock."""
    from .titleblock import inspect
    return json.dumps(inspect(filename, base64.b64decode(content_b64)))


def import_file(filename: str, content: str) -> str:
    """content is text, or base64 for .xlsx. Same answers as app.py's /api/import."""
    name = filename.lower()
    if name.endswith(".xlsx"):
        table, rows = D.rows_from_xlsx(base64.b64decode(content))
    elif name.endswith(".toml"):
        return json.dumps({"settings": D.settings_from_toml(content)})
    elif name.endswith(".json"):
        return json.dumps({"project": D.normalize(json.loads(content))})
    else:
        table, rows = D.rows_from_csv_text(content)
    return json.dumps({"table": table, "rows": rows})


def generate(data_json: str) -> str:
    global _last, _svg
    _last = D.build(json.loads(data_json), OUT)
    _svg = {}
    return json.dumps({
        "out_dir": "in your browser",
        "sheets": [{"number": n, "title": t, "file": p.name, "hotspots": _last.hotspots.get(n, [])}
                   for n, t, p in _last.sheets],
        "reports": [p.name for p in _last.reports],
        "messages": _last.messages,
    })


def preview(number: int, mode: str = "screen") -> str:
    if not _last:
        raise ValueError("generate first")
    key = (int(number), mode)
    if key not in _svg:
        match = [p for n, _, p in _last.sheets if n == int(number)]
        if not match:
            raise ValueError(f"no sheet {number}")
        _svg[key] = render_svg(match[0], mode)
    return _svg[key]


def sheet_numbers() -> str:
    return json.dumps([n for n, _, _ in _last.sheets] if _last else [])


def _outputs() -> dict[str, Path]:
    if not _last:
        return {}
    return {p.name: p for p in [p for _, _, p in _last.sheets] + list(_last.reports)}


def file_bytes(name: str) -> bytes:
    files = _outputs()
    if name not in files:
        raise ValueError(f"no file {name}")
    return files[name].read_bytes()


def zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in _outputs().items():
            z.write(path, name)
    return buf.getvalue()


def zip_name() -> str:
    return f"{_last.project.drawing_prefix}_sheets.zip" if _last else "sheets.zip"



# The PDF is made one sheet at a time so the page can show progress:
# pdf_start(color) -> number of pages, pdf_page(i) for each, then pdf_finish().
_pdf: dict = {}


def pdf_start(color: bool = False) -> int:
    if not _last:
        raise ValueError("generate first")
    from .pdf_writer import PdfDocument
    _pdf.clear()
    _pdf.update(doc=PdfDocument(title=pdf_name()[:-4]), color=bool(color))
    return len(_last.sheets)


def pdf_page(index: int) -> None:
    from .pdf_out import _add_page
    _add_page(_pdf["doc"], _last.sheets[int(index)][2], _pdf["color"], (17.0, 11.0))


def pdf_finish() -> bytes:
    data = _pdf["doc"].tobytes()
    _pdf.clear()
    return data


def pdf_name() -> str:
    return f"{_last.project.drawing_prefix}_sheets.pdf" if _last else "sheets.pdf"
