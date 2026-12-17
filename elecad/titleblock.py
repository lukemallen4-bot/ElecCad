"""Your own title block: a DXF you upload, used as the border and title block
on every sheet instead of ElecCAD's built-in one.

The DXF can be either:
  - a title block saved on its own (WBLOCK in AutoCAD), with its fields as
    attribute definitions (ATTDEF), or
  - a drawing with the title block inserted as a block with attributes.
Either way, every attribute becomes a field ElecCAD can fill: project name,
customer, drawing number, sheet title, date, drawn by, sheet number and so on.
Fields are matched by tag name (PROJECT, CUSTOMER, DWGNO, ...) and can be
remapped, given fixed text, or left as drawn.

The template is scaled to inches if it was drawn in mm, and centred on the
17x11 sheet. Projects keep the DXF inside the project file (compressed), so
the project stays one file.
"""
from __future__ import annotations

import base64
import hashlib
import io
import re
import zlib

PAPER = (17.0, 11.0)

# What a field can be filled with: key -> label shown in the app.
SOURCES = {
    "project": "Project name",
    "customer": "Customer",
    "dwgno": "Drawing number (E-010)",
    "sheet_title": "Sheet title",
    "date": "Date",
    "drawn_by": "Drawn by",
    "sheet": "Sheet number",
    "total": "Total sheets",
    "sheet_of": "Sheet n OF m",
    "supply": "Power supply",
    "fixed": "Fixed text",
    "keep": "Leave as drawn",
}

# Tag names (letters and digits only, upper case) -> what they usually mean.
_SYNONYMS = {
    "project": ["PROJECT", "PROJ", "PROJECTNAME", "PROJNAME", "JOB", "JOBNAME", "TITLE1"],
    "customer": ["CUSTOMER", "CUST", "CLIENT", "OWNER", "COMPANY", "CUSTOMERNAME"],
    "dwgno": ["DWGNO", "DWG", "DWGNUM", "DRAWINGNO", "DRAWINGNUMBER", "DRAWINGNUM", "DWGNAME"],
    "sheet_title": ["SHEETDESC", "SHEETTITLE", "DESC", "DESCRIPTION", "DWGTITLE", "DRAWINGTITLE", "TITLE2", "TITLE"],
    "date": ["DATE", "DWGDATE", "DRAWNDATE"],
    "drawn_by": ["DRAWNBY", "DRAWN", "DRN", "DRNBY", "BY", "DESIGNER", "DRAFTER"],
    "sheet": ["SHEET", "SHT", "SHEETNO", "SHEETNUM", "SHTNO"],
    "total": ["SHEETS", "OF", "TOTAL", "TOTALSHEETS", "SHEETTOTAL", "SHTS"],
}


def _norm(tag: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", tag.upper())


def suggest(tag: str) -> str:
    n = _norm(tag)
    for key, names in _SYNONYMS.items():
        if n in names:
            return key
    return "keep"


def pack(blob: bytes) -> str:
    return base64.b64encode(zlib.compress(blob, 9)).decode()


def unpack(text: str) -> bytes:
    return zlib.decompress(base64.b64decode(text))


# ---- reading the template ----------------------------------------------------

_cache: dict[str, tuple] = {}


def _load(dxf_z64: str):
    """(source doc, scale, offset, warnings), cached by content."""
    key = hashlib.sha1(dxf_z64.encode()).hexdigest()
    if key in _cache:
        return _cache[key]
    import ezdxf
    from ezdxf import bbox, recover

    blob = unpack(dxf_z64)
    if blob[:4] == b"AC10":
        raise ValueError("that's a DWG file; in AutoCAD use SAVEAS and pick DXF, then upload the DXF")
    try:
        doc, _ = recover.read(io.BytesIO(blob))
    except Exception as exc:
        raise ValueError(f"couldn't read the DXF: {exc}") from None
    msp = doc.modelspace()
    _attribs_to_attdefs(msp)
    ext = bbox.extents(msp)
    if not ext.has_data:
        raise ValueError("the DXF's model space is empty; draw or insert the title block in model space")
    w, h = ext.size.x, ext.size.y
    warnings = []
    units = doc.header.get("$INSUNITS", 0)
    s = 1.0
    if units == 4 or (units in (0, 1) and max(w, h) > 60):   # mm, or clearly too big for inches
        s = 1 / 25.4
    if w * s > PAPER[0] + 0.05 or h * s > PAPER[1] + 0.05:
        fit = min(PAPER[0] / w, PAPER[1] / h)
        warnings.append(f"the title block is {w * s:.1f} x {h * s:.1f} in, bigger than 17 x 11, "
                        "so it was scaled down to fit")
        s = fit
    ox = (PAPER[0] - w * s) / 2 - ext.extmin.x * s
    oy = (PAPER[1] - h * s) / 2 - ext.extmin.y * s
    result = (doc, s, (ox, oy), warnings, (w * s, h * s))
    _cache.clear()          # one template at a time is plenty
    _cache[key] = result
    return result


def _attribs_to_attdefs(msp) -> None:
    """A title block inserted with attributes: turn its attributes into
    attribute definitions in model space, so ElecCAD can fill them."""
    for ins in list(msp.query("INSERT")):
        for a in list(ins.attribs):
            attrs = a.dxfattribs(drop={"handle", "owner"})
            tag = attrs.pop("tag")
            text = attrs.pop("text", "")
            at = attrs.pop("insert")
            msp.add_attdef(tag, at, text=text, dxfattribs=attrs)
        ins.delete_all_attribs()


def _fields(doc) -> list[dict]:
    seen, out = set(), []
    for e in doc.modelspace().query("ATTDEF"):
        tag = e.dxf.tag
        if tag in seen or e.is_const:
            continue
        seen.add(tag)
        out.append({"tag": tag, "default": e.dxf.get("text", ""), "suggested": suggest(tag)})
    return out


def inspect(filename: str, blob: bytes) -> dict:
    """What the app shows after an upload: the fields found, size and warnings."""
    z = pack(blob)
    doc, s, _, warnings, size = _load(z)
    fields = _fields(doc)
    if not fields:
        warnings.append("no attributes found, so nothing on it will be filled in; "
                        "give its fields attribute definitions (ATTDEF) to fill them")
    return {"file": filename, "dxf": z, "fields": fields,
            "map": {f["tag"]: f["suggested"] for f in fields},
            "size": [round(size[0], 2), round(size[1], 2)], "scale": round(s, 5),
            "warnings": warnings}


# ---- putting it on a sheet ---------------------------------------------------

BLOCK = "EC_TITLE"


def define(doc, tb: dict) -> None:
    """Make the EC_TITLE block in a sheet's DXF from the uploaded template."""
    from ezdxf.addons.importer import Importer

    src, *_ = _load(tb["dxf"])
    blk = doc.blocks.new(BLOCK)
    imp = Importer(src, doc)
    imp.import_entities(src.modelspace(), blk)
    imp.finalize()


def insert(msp, tb: dict, values: dict[str, str]) -> None:
    """Insert the title block, filling each field from its mapping."""
    _, s, (ox, oy), _, _ = _load(tb["dxf"])
    mapping, fixed = tb.get("map", {}), tb.get("fixed", {})
    fill = {}
    for tag, source in mapping.items():
        if source == "fixed":
            fill[tag] = fixed.get(tag, "")
        elif source in values:
            fill[tag] = values[source]
    ref = msp.add_blockref(BLOCK, (ox, oy), dxfattribs={"layer": "TITLE", "xscale": s, "yscale": s})
    ref.add_auto_attribs(fill)       # unmapped fields keep the text they were drawn with


def values_for(project, sheet, total: int) -> dict[str, str]:
    return {
        "project": project.name,
        "customer": project.customer,
        "dwgno": f"{project.drawing_prefix}-{sheet.number:03d}",
        "sheet_title": sheet.title,
        "date": project.date,
        "drawn_by": project.drawn_by,
        "sheet": str(sheet.number),
        "total": str(total),
        "sheet_of": f"{sheet.number} OF {total}",
        "supply": project.supply,
    }
