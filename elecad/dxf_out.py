"""DXF writer: draws a model Sheet into a DXF file AutoCAD can open.

One sheet = one DXF, the same way an AutoCAD Electrical project keeps one
drawing per sheet. This is the only file that imports ezdxf, so if the
output ever needs to change (straight to DWG, SVG for a web editor, PDF),
you add a sibling writer and leave everything else alone.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from .layout import GEO, last_rung_y, supply_y
from .model import Project, Sheet
from .symbols import block_name, define_symbols

LAYERS = {            # name: AutoCAD color index
    "BORDER": 7,
    "TITLE": 7,
    "RAILS": 1,       # red
    "WIRES": 3,       # green
    "WIRENO": 2,      # yellow
    "SYMS": 7,
    "PLC": 4,         # cyan
    "LINENO": 8,
    "TEXT": 7,
}
TXT_H = 0.07
DESC_WRAP = {"DI": 32, "DO": 26}   # characters per description line


def _new_doc():
    doc = ezdxf.new("R2013", setup=True)
    doc.units = ezdxf.units.IN
    doc.header["$INSUNITS"] = 1
    doc.header["$MEASUREMENT"] = 0
    for name, color in LAYERS.items():
        doc.layers.add(name, color=color)
    define_symbols(doc)
    _define_title_block(doc)
    return doc


def _text(msp, s, x, y, h=TXT_H, layer="TEXT", align=None):
    t = msp.add_text(s, height=h, dxfattribs={"layer": layer})
    if align:
        t.set_placement((x, y), align=align)
    else:
        t.set_placement((x, y))
    return t


def _define_title_block(doc) -> None:
    """Border + title strip as a block with editable attributes."""
    blk = doc.blocks.new("EC_TITLE")
    m, w, h = GEO["margin"], GEO["paper_w"], GEO["paper_h"]
    blk.add_lwpolyline([(m, m), (w - m, m), (w - m, h - m), (m, h - m)], close=True)

    # Title strip along the bottom right.
    x0, x1, y0, y1 = 9.5, w - m, m, 1.4
    blk.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True)
    ymid = (y0 + y1) / 2
    blk.add_line((x0, ymid), (x1, ymid))
    for x in (12.0, 14.5):
        blk.add_line((x, y0), (x, y1))

    fields = [  # (tag, label, label x, y-row)
        ("PROJECT", "PROJECT", x0, ymid), ("CUSTOMER", "CUSTOMER", 12.0, ymid),
        ("DWGNO", "DWG NO", 14.5, ymid), ("SHEET_DESC", "SHEET", x0, y0),
        ("DATE", "DATE / BY", 12.0, y0), ("SHEET", "SHEET", 14.5, y0),
    ]
    for tag, label, lx, ly in fields:
        lbl = blk.add_text(label, height=0.06)
        lbl.set_placement((lx + 0.05, ly + 0.33))
        blk.add_attdef(tag, (lx + 0.08, ly + 0.12), dxfattribs={"height": 0.11})


def _draw_title(msp, project: Project, sheet: Sheet, total: int) -> None:
    ref = msp.add_blockref("EC_TITLE", (0, 0), dxfattribs={"layer": "TITLE"})
    ref.add_auto_attribs({
        "PROJECT": project.name,
        "CUSTOMER": project.customer,
        "DWGNO": f"{project.drawing_prefix}-{sheet.number:03d}",
        "SHEET_DESC": sheet.title,
        "DATE": f"{project.date}  {project.drawn_by}",
        "SHEET": f"{sheet.number} OF {total}",
    })


def _draw_rails(msp, sheet: Sheet) -> None:
    top, bottom = GEO["rail_top_y"], last_rung_y() - 0.2
    lx, rx = GEO["left_rail_x"], GEO["right_rail_x"]
    msp.add_line((lx, top), (lx, bottom), dxfattribs={"layer": "RAILS"})
    msp.add_line((rx, top), (rx, bottom), dxfattribs={"layer": "RAILS"})
    _text(msp, "+24VDC", lx, top + 0.08, h=0.09, layer="RAILS",
          align=TextEntityAlignment.BOTTOM_CENTER)
    _text(msp, "0VDC", rx, top + 0.08, h=0.09, layer="RAILS",
          align=TextEntityAlignment.BOTTOM_CENTER)

    # Supply to the card: +24V feeds output cards, inputs return to 0V.
    y = supply_y()
    if sheet.io_type == "DI":
        msp.add_line((GEO["module_right_x"], y), (rx, y), dxfattribs={"layer": "WIRES"})
        _text(msp, "COM", GEO["module_right_x"] - 0.08, y, layer="PLC",
              align=TextEntityAlignment.MIDDLE_RIGHT)
    else:
        msp.add_line((lx, y), (GEO["module_left_x"], y), dxfattribs={"layer": "WIRES"})
        _text(msp, "VDC", GEO["module_left_x"] + 0.08, y, layer="PLC",
              align=TextEntityAlignment.MIDDLE_LEFT)


def _draw_module(msp, sheet: Sheet) -> None:
    x0, x1 = GEO["module_left_x"], GEO["module_right_x"]
    top = supply_y() + 0.15
    bottom = last_rung_y() - 0.25
    msp.add_lwpolyline([(x0, bottom), (x1, bottom), (x1, top), (x0, top)],
                       close=True, dxfattribs={"layer": "PLC"})
    label = f"SLOT {sheet.slot}"
    if sheet.module_catalog:
        label += f"   {sheet.module_catalog}"
    _text(msp, label, (x0 + x1) / 2, top + 0.08, h=0.09, layer="PLC",
          align=TextEntityAlignment.BOTTOM_CENTER)

    is_in = sheet.io_type == "DI"
    term_x = x0 if is_in else x1
    for rung in sheet.rungs:
        if not rung.io:
            continue
        y = rung.y
        msp.add_circle((term_x, y), 0.04, dxfattribs={"layer": "PLC"})
        # Point number next to the terminal, address further inside the box.
        if is_in:
            _text(msp, str(rung.io.point), x0 + 0.1, y, layer="PLC",
                  align=TextEntityAlignment.MIDDLE_LEFT)
            _text(msp, rung.io.address, x0 + 0.32, y, h=0.06, layer="PLC",
                  align=TextEntityAlignment.MIDDLE_LEFT)
        else:
            _text(msp, str(rung.io.point), x1 - 0.1, y, layer="PLC",
                  align=TextEntityAlignment.MIDDLE_RIGHT)
            _text(msp, rung.io.address, x1 - 0.32, y, h=0.06, layer="PLC",
                  align=TextEntityAlignment.MIDDLE_RIGHT)


def _draw_rungs(msp, sheet: Sheet) -> None:
    for rung in sheet.rungs:
        _text(msp, str(rung.line_ref), GEO["left_rail_x"] - 0.3, rung.y,
              layer="LINENO", align=TextEntityAlignment.MIDDLE_RIGHT)
        for w in rung.wires:
            msp.add_line(w.start, w.end, dxfattribs={"layer": "WIRES"})
            if w.number:
                # Wire numbers sit just above the wire, near the PLC terminal.
                if sheet.io_type == "DI":
                    x, align = w.end[0] - 0.3, TextEntityAlignment.BOTTOM_RIGHT
                else:
                    x, align = w.start[0] + 0.3, TextEntityAlignment.BOTTOM_LEFT
                _text(msp, w.number, x, w.start[1] + 0.03, layer="WIRENO", align=align)
        for s in rung.symbols:
            lines = textwrap.wrap(s.description, DESC_WRAP[sheet.io_type])[:2]
            lines += [""] * (2 - len(lines))
            ref = msp.add_blockref(block_name(s.symbol), (s.x, s.y),
                                   dxfattribs={"layer": "SYMS"})
            ref.add_auto_attribs({"TAG1": s.tag, "DESC1": lines[0], "DESC2": lines[1]})


def write_sheet(project: Project, sheet: Sheet, out_dir: Path) -> Path:
    doc = _new_doc()
    msp = doc.modelspace()
    _draw_title(msp, project, sheet, len(project.sheets))
    _draw_rails(msp, sheet)
    _draw_module(msp, sheet)
    _draw_rungs(msp, sheet)
    path = out_dir / f"{project.drawing_prefix}-{sheet.number:03d}.dxf"
    doc.saveas(path)
    return path
