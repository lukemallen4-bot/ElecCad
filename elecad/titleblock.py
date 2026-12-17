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

The template is scaled to inches if it was drawn in mm. One that fits 17x11
is centred on a 17x11 sheet. A bigger one sets the sheet size itself (the
drawing's workspace is the title block's real size) and PDFs and previews are
scaled to fit 11x17 paper. Projects keep the DXF inside the project file (compressed), so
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
    "location": "Location (city, state)",
    "panel": "Panel",
    "fixed": "Fixed text",
    "keep": "Leave as drawn",
}

# Tag names (letters and digits only, upper case) -> what they usually mean.
_SYNONYMS = {
    "project": ["PROJECT", "PROJ", "PROJECTNAME", "PROJNAME", "JOB", "JOBNAME", "TITLE1"],
    "customer": ["CUSTOMER", "CUST", "CLIENT", "OWNER", "COMPANY", "CUSTOMERNAME"],
    "dwgno": ["DRAWINGSET", "DWGSET", "DWGNO", "DWG", "DWGNUM", "DRAWINGNO", "DRAWINGNUMBER", "DRAWINGNUM", "DWGNAME"],
    "sheet_title": ["SHEETDESC", "SHEETTITLE", "DESC", "DESCRIPTION", "DWGTITLE", "DRAWINGTITLE", "TITLE2", "TITLE",
                    "DESCRIPTION1", "DESC1", "SHEETDESCRIPTION"],
    "date": ["DATE", "DWGDATE", "DRAWNDATE", "DATEDB", "DATEDRAWN"],
    "drawn_by": ["DRAWNBY", "DRAWN", "DRN", "DRNBY", "BY", "DESIGNER", "DRAFTER"],
    "sheet": ["SHEET", "SHT", "SHEETNO", "SHEETNUM", "SHTNO"],
    "location": ["LOCATION", "CUSTOMERLOC", "CUSTLOC", "CITY", "CITYST", "SITE", "PLANT"],
    "panel": ["PANEL", "PANELNO", "PANELNAME", "PANELID", "ENCLOSURE"],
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
    _drop_ace_settings(msp)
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
        # Bigger than 11x17: the sheet is the title block's own size.
        paper = (round(w * s, 4), round(h * s, 4))
        ox, oy = -ext.extmin.x * s, -ext.extmin.y * s
        warnings.append(f"sheets are {paper[0]:.1f} x {paper[1]:.1f} in, the size of your title "
                        "block; PDFs are scaled to fit 11 x 17 paper")
    else:
        paper = PAPER
        ox = (PAPER[0] - w * s) / 2 - ext.extmin.x * s
        oy = (PAPER[1] - h * s) / 2 - ext.extmin.y * s
    area = _free_area(msp, s, (ox, oy), paper) if paper != PAPER else None
    result = (doc, s, (ox, oy), warnings, (w * s, h * s), paper, area)
    _cache.clear()          # one template at a time is plenty
    _cache[key] = result
    return result


# AutoCAD Electrical's drawing-settings blocks. A template saved from an ACE
# drawing often carries them; ElecCAD writes its own for each sheet, so the
# template's copies are left out (two WD_M blocks would confuse ACE).
_ACE_SETTINGS = re.compile(r"^WD_(M|MLRH|MLRV|PNLM|LOC)$", re.I)


MARGIN = 0.25


def _free_area(msp, s, offset, paper):
    """Where schematics can go on a big title block (inches, sheet coordinates):
    inside its border, above the title strip and below anything along the top."""
    from ezdxf import bbox

    W, H = paper
    ox, oy = offset
    left, right, bottom, top = 0.0, W, 0.0, H
    for e in msp:
        b = bbox.extents([e])
        if not b.has_data:
            continue
        x0, y0 = b.extmin.x * s + ox, b.extmin.y * s + oy
        x1, y1 = b.extmax.x * s + ox, b.extmax.y * s + oy
        if y1 - y0 > 0.6 * H:                  # border: a frame or its side lines
            if x0 < 0.2 * W:
                left = max(left, x1 if x1 < 0.2 * W else x0)
            if x1 > 0.8 * W:
                right = min(right, x0 if x0 > 0.8 * W else x1)
        elif y1 < 0.4 * H:                     # title strip, revisions, ...
            bottom = max(bottom, y1)
        elif y0 > 0.6 * H:                     # notes along the top
            top = min(top, y0)
    area = (left + MARGIN, bottom + MARGIN, right - MARGIN, top - MARGIN)
    if area[2] - area[0] < PAPER[0] * 0.8 or area[3] - area[1] < PAPER[1] * 0.6:
        return (MARGIN, MARGIN, W - MARGIN, H - MARGIN)  # couldn't tell; use it all
    return tuple(round(v, 3) for v in area)


def area(tb: dict | None):
    """The drawing area of a big title block, or None for an 11x17 sheet."""
    if not tb or not tb.get("dxf"):
        return None
    return _load(tb["dxf"])[6]


def _drop_ace_settings(msp) -> None:
    for ins in list(msp.query("INSERT")):
        if _ACE_SETTINGS.match(ins.dxf.name):
            msp.delete_entity(ins)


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
    doc, s, _, warnings, size, paper, _area = _load(z)
    fields = _fields(doc)
    if not fields:
        warnings.append("no attributes found, so nothing on it will be filled in; "
                        "give its fields attribute definitions (ATTDEF) to fill them")
    return {"file": filename, "dxf": z, "fields": fields,
            "map": {f["tag"]: f["suggested"] for f in fields},
            "size": [round(size[0], 2), round(size[1], 2)], "scale": round(s, 5),
            "paper": list(paper), "area": list(_area) if _area else None,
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
    _, s, (ox, oy), *_ = _load(tb["dxf"])
    mapping, fixed = tb.get("map", {}), tb.get("fixed", {})
    fill = {}
    for tag, source in mapping.items():
        if source == "fixed":
            fill[tag] = fixed.get(tag, "")
        elif source in values:
            fill[tag] = values[source]
    ref = msp.add_blockref(BLOCK, (ox, oy), dxfattribs={"layer": "TITLE", "xscale": s, "yscale": s})
    ref.add_auto_attribs(fill)       # unmapped fields keep the text they were drawn with


def paper(tb: dict | None) -> tuple[float, float]:
    """The sheet size in inches: 17x11, or a bigger title block's own size."""
    if not tb or not tb.get("dxf"):
        return PAPER
    return _load(tb["dxf"])[5]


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
        "location": project.location,
        "panel": project.panel,
    }
