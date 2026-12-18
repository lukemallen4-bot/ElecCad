"""DXF writer: draws a model Sheet into a DXF file AutoCAD can open.

One sheet = one DXF, the same way an AutoCAD Electrical project keeps one
drawing per sheet. This is the only file that imports ezdxf, so if the
output ever needs to change (straight to DWG, SVG for a web editor, PDF),
you add a sibling writer and leave everything else alone.
"""
from __future__ import annotations

import textwrap
from dataclasses import replace
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from .layout import GEO, supply_y
from .pages import LADDER, physical
from .power_layout import PGEO, phase_xs, vbus_transform
from .model import Project, Sheet
from . import ace
from . import wiretypes as WT
from . import titleblock as TB
from .symbols import INVISIBLE, ensure_block, ensure_dot, h_align
from . import cover

# Wiring is drawn on one wire layer (WIRES unless the project names another),
# with each wire's color and gauge as callouts on WIRELBL, or on wire-type
# layers named the ACE way (BLU_18AWG) whose color is the wire's real color
# (wiretypes.py). Every line is ByLayer. Colors are only ever used for real
# meaning, never decoration.
LAYERS = {            # name: AutoCAD color index
    "BORDER": 7,
    "TITLE": 7,
    "WIRES": 7,       # white
    "WIRENO": 2,      # yellow
    "SYMS": 7,
    "PLC": 4,         # cyan
    "LINENO": 8,
    "TERMS": 6,       # magenta
    "TEXT": 7,
    WT.CALLOUT_LAYER: 7,   # wire color / gauge callouts
}
TXT_H = 0.07
DESC_WRAP = {"DI": 32, "DO": 26}   # characters per description line


def _new_doc(project: Project | None = None):
    doc = ezdxf.new("R2013", setup=True)
    doc.units = ezdxf.units.IN
    doc.header["$INSUNITS"] = 1
    doc.header["$MEASUREMENT"] = 0
    for name, color in LAYERS.items():
        doc.layers.add(name, color=color)
    if project is not None and project.title_block.get("dxf"):
        TB.define(doc, project.title_block)        # your own title block
    else:
        _define_title_block(doc)
    _define_wire_number_blocks(doc)
    return doc


# ---- ACADE support blocks ----------------------------------------------

def _define_wire_number_blocks(doc) -> None:
    """WD_WNH / WD_WNV: ACADE wire numbers. The insertion point sits on the
    wire; the WIRENO attribute floats above it (or beside it, for vertical)."""
    h = doc.blocks.new("WD_WNH")
    h.add_attdef("WIRENO", (0, 0.03), dxfattribs={"height": TXT_H}).set_placement(
        (0, 0.03), align=TextEntityAlignment.BOTTOM_CENTER)
    v = doc.blocks.new("WD_WNV")
    v.add_attdef("WIRENO", (-0.045, 0), dxfattribs={"height": TXT_H, "rotation": 90}
                 ).set_placement((-0.045, 0), align=TextEntityAlignment.BOTTOM_CENTER)


def _wire_number(msp, number: str, x: float, y: float, vertical: bool) -> None:
    ref = msp.add_blockref("WD_WNV" if vertical else "WD_WNH", (x, y),
                           dxfattribs={"layer": "WIRENO"})
    ref.add_auto_attribs({"WIRENO": number})


def _invisible_block(doc, name: str, values: dict[str, str], visible: dict | None = None):
    if name in doc.blocks:          # a second ladder on the sheet
        return doc.blocks.get(name)
    blk = doc.blocks.new(name)
    for tag in values:
        if visible and tag in visible:
            x, y, align = visible[tag]
            blk.add_attdef(tag, (x, y), dxfattribs={"height": TXT_H}).set_placement(
                (x, y), align=align)
        else:
            blk.add_attdef(tag, (0, 0), dxfattribs={"height": 0.04, "flags": INVISIBLE})
    return blk


def _draw_wd_m(msp, project: Project, sheet: Sheet) -> None:
    """WD_M: the drawing settings block ACADE looks for (inserted at 0,0)."""
    power = sheet.kind in ("power", "dist")
    across = power and vbus_transform(project) is not None   # vertical bus
    values = {
        "SHEET": str(sheet.number),
        "SHEETDWGNAME": f"{project.drawing_prefix}-{sheet.number:03d}",
        "UNIT_SCL": "1.0",
        "RUNGHORV": "V" if power and not across else "H",   # branches off a bus
        "REFNUMS": "1",                         # line reference numbers
        "RUNGDIST": str(PGEO["branch_spacing"] if power else GEO["rung_spacing"]),
        "DLADW": str(round(GEO["right_rail_x"] - GEO["left_rail_x"], 3)),
        "RUNGINC": "1",
        "DRWRUNG": "0",
        "PH3SPACE": str(PGEO["phase_spacing"]),
        "TAGMODE": "R",
        "TAGFMT": "%F%N",
        "WIREMODE": "R",
        "WIREFMT": "%N",
        "WINC": "1",
        "WIRELAYS": "WIRES",                    # replaced with the layers used (write_sheet)
        "WIRENO_LAY": "WIRENO",
        "XREFFMT": "%N",
        "ALT_XREFFMT": "%N",                    # our references already carry the sheet
    }
    _invisible_block(msp.doc, "WD_M", values)
    msp.add_blockref("WD_M", (0, 0)).add_auto_attribs(values)


def _draw_ladder_ref(msp, sheet: Sheet) -> None:
    """WD_MLRH / WD_MLRV: the ladder's first line reference, which tells ACADE
    where the ladder is, its first number and its rung spacing."""
    if sheet.kind in ("power", "dist"):
        cols = sheet.branches or sheet.feeders
        if not cols:
            return
        name, first = "WD_MLRV", cols[0].col_ref
        at = (PGEO["first_branch_x"], PGEO["bus_y"][0])
        visible = {"RUNGFIRST": (0, PGEO["col_ref_y"] - PGEO["bus_y"][0],
                                 TextEntityAlignment.BOTTOM_CENTER)}
        dist, count = PGEO["branch_spacing"], PGEO["branches_per_sheet"]
    else:
        name, first = "WD_MLRH", sheet.rungs[0].line_ref
        at = (GEO["left_rail_x"], GEO["first_rung_y"])
        visible = {"RUNGFIRST": (-0.3, 0, TextEntityAlignment.MIDDLE_RIGHT)}
        dist, count = GEO["rung_spacing"], len(sheet.rungs)
    values = {"RUNGFIRST": str(first), "RUNGDIST": str(dist), "RUNGCNT": str(count)}
    _invisible_block(msp.doc, name, values, visible)
    ref = msp.add_blockref(name, at, dxfattribs={"layer": "LINENO"})
    ref.add_auto_attribs(values)


def _symbol_values(s, family: str) -> dict[str, str]:
    """Attribute values for a placed symbol, using ACADE attribute names."""
    v = {"TAG1": s.tag, "TAG2": s.tag, "FAMILY": family, **s.attrs}
    if "RATING" in s.attrs:
        v["RATING1"] = s.attrs["RATING"]
    if "MODEL" in s.attrs:
        v["CAT"] = s.attrs["MODEL"]
    return v


def _insert_symbol(msp, s, extra: dict[str, str] | None = None, horizontal: bool = False):
    family = s.attrs.get("FAMILY") or ace.family_for(s.symbol, s.tag)
    name = ensure_block(msp.doc, s.symbol, family, horizontal=horizontal)
    ref = msp.add_blockref(name, (s.x, s.y), dxfattribs={"layer": "SYMS"})
    ref.add_auto_attribs({**_symbol_values(s, family), **(extra or {})})
    return ref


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
    if project.title_block.get("dxf"):
        return TB.insert(msp, project.title_block, TB.values_for(project, sheet, total))
    ref = msp.add_blockref("EC_TITLE", (0, 0), dxfattribs={"layer": "TITLE"})
    ref.add_auto_attribs({
        "PROJECT": project.name,
        "CUSTOMER": project.customer,
        "DWGNO": f"{project.drawing_prefix}-{sheet.number:03d}",
        "SHEET_DESC": sheet.title,
        "DATE": f"{project.date}  {project.drawn_by}",
        "SHEET": f"{sheet.number} OF {total}",
    })


def _wire_layer(msp, project: Project, key: str, motor=None, wire_type: str = "") -> str:
    return WT.ensure_layer(msp.doc, WT.layer_for(project, key, motor, wire_type))


CALLOUT_H = 0.05
_called_out: set[str] = set()     # callouts already on this ladder (reset per ladder)


def _callout(msp, project: Project, key: str, x: float, y: float, motor=None,
             wire_type: str = "", align=TextEntityAlignment.TOP_CENTER, once: bool = True) -> None:
    """Color / gauge callout (e.g. '#18 AWG BLU') at x, y. With once, each
    callout text goes on a ladder only once, at the first wire that has it."""
    text = WT.callout(project, key, motor, wire_type)
    if not text or (once and text in _called_out):
        return
    _called_out.add(text)
    _text(msp, text, x, y, h=CALLOUT_H, layer=WT.CALLOUT_LAYER, align=align)


def _draw_rails(msp, project: Project, sheet: Sheet) -> None:
    top, bottom = GEO["rail_top_y"], sheet.rungs[-1].y - 0.2
    lx, rx = GEO["left_rail_x"], GEO["right_rail_x"]
    pos, com = _wire_layer(msp, project, "dc_pos"), _wire_layer(msp, project, "dc_com")
    msp.add_line((lx, top), (lx, bottom), dxfattribs={"layer": pos})
    msp.add_line((rx, top), (rx, bottom), dxfattribs={"layer": com})
    _text(msp, "+24VDC", lx, top + 0.08, h=0.09, layer="TEXT",
          align=TextEntityAlignment.BOTTOM_CENTER)
    _text(msp, "0VDC", rx, top + 0.08, h=0.09, layer="TEXT",
          align=TextEntityAlignment.BOTTOM_CENTER)
    for x, key in ((lx, "dc_pos"), (rx, "dc_com")):
        _callout(msp, project, key, x, top + 0.25, align=TextEntityAlignment.BOTTOM_CENTER)

    # Supply to the card: +24V feeds output cards, inputs return to 0V.
    y = supply_y()
    if sheet.io_type == "DI":
        msp.add_line((GEO["module_right_x"], y), (rx, y), dxfattribs={"layer": com})
        ref = msp.add_blockref(ensure_block(msp.doc, "PLC_COM"), (GEO["module_right_x"], y),
                               dxfattribs={"layer": "PLC"})
        ref.add_auto_attribs({"TERM01": "COM"})
    else:
        msp.add_line((lx, y), (GEO["module_left_x"], y), dxfattribs={"layer": pos})
        ref = msp.add_blockref(ensure_block(msp.doc, "PLC_VDC"), (GEO["module_left_x"], y),
                               dxfattribs={"layer": "PLC"})
        ref.add_auto_attribs({"TERM01": "VDC"})


def _draw_module(msp, sheet: Sheet) -> None:
    x0, x1 = GEO["module_left_x"], GEO["module_right_x"]
    top = supply_y() + 0.15
    bottom = sheet.rungs[-1].y - 0.25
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
        # Point block (connection point + point number), address further inside.
        ref = msp.add_blockref(ensure_block(msp.doc, "PLC_IN" if is_in else "PLC_OUT"),
                               (term_x, y), dxfattribs={"layer": "PLC"})
        ref.add_auto_attribs({"TERM01": str(rung.io.point)})
        if is_in:
            _text(msp, rung.io.address, x0 + 0.32, y, h=0.06, layer="PLC",
                  align=TextEntityAlignment.MIDDLE_LEFT)
        else:
            _text(msp, rung.io.address, x1 - 0.32, y, h=0.06, layer="PLC",
                  align=TextEntityAlignment.MIDDLE_RIGHT)


def _vtext(msp, s, x, y, h=0.08, layer="PLC"):
    """Text up the page (rotated 90), centered on (x, y): module boxes are tall and narrow."""
    t = msp.add_text(s, height=h, dxfattribs={"layer": layer, "rotation": 90})
    t.set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER)
    return t


def _cpu_block(doc, w: float, h: float, k: float = 1.0) -> str:
    """The controller: a box with ACE-style attributes (TAG1, CAT, DESC1, DESC2 = IP)
    written up the box, so it can be edited with ATTEDIT and picked up by tag."""
    name = "PLC_CPU"
    if name in doc.blocks:      # one size a project (the second ladder reuses it)
        return name
    blk = doc.blocks.new(name)
    blk.add_lwpolyline([(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)], close=True)
    blk.add_lwpolyline([(-w / 2 + 0.04, 0.04), (w / 2 - 0.04, 0.04), (w / 2 - 0.04, h - 0.04),
                        (-w / 2 + 0.04, h - 0.04)], close=True)      # double line: the controller
    for tag, x, th in (("TAG1", -0.3 * w, 0.12), ("CAT", -0.1 * w, 0.1),
                       ("DESC1", 0.1 * w, 0.08), ("DESC2", 0.3 * w, 0.08)):
        a = blk.add_attdef(tag, (x, h / 2), dxfattribs={"height": round(th * k, 3), "rotation": 90})
        a.set_placement((x, h / 2), align=TextEntityAlignment.MIDDLE_CENTER)
    for tag in ("FAMILY", "MFG", "INST", "LOC"):
        blk.add_attdef(tag, (0, 0), dxfattribs={"height": 0.04, "flags": INVISIBLE})
    return name


def _draw_rack(msp, project: Project, sheet: Sheet) -> None:
    """PLC rack layout: one box a slot, controller first, wrapping onto more rows
    if the ladder is too narrow. Each card shows its catalog number, its points
    and the sheets its I/O is drawn on."""
    from .plc_layout import RGEO
    x0, x1 = GEO["left_rail_x"], GEO["right_rail_x"]
    # Sized to the ladder: room for at least 6 slots a row, as tall as
    # half the ladder; text grows with the boxes (k).
    from .layout import last_rung_y
    tall = GEO["rail_top_y"] - last_rung_y()
    w = round(min(RGEO["slot_w_max"], max(RGEO["slot_w"], (x1 - x0) / max(len(sheet.rack), 6))), 2)
    per_row = max(1, int((x1 - x0) // w))
    rows = -(-len(sheet.rack) // per_row)
    h = round(max(RGEO["slot_h"], min(w * 3.6, tall * 0.5,
                                      (tall - RGEO["top_pad"]) / rows - RGEO["gap_y"])), 2)
    k = min(w / RGEO["slot_w"], 1.6)
    plc = project.plc or {}
    top = GEO["rail_top_y"]
    head = " ".join(x for x in (plc.get("tag") or "PLC1", plc.get("catalog", "")) if x)
    if plc.get("ip"):
        head += f"   IP {plc['ip']}"
    _text(msp, "PLC RACK LAYOUT", x0, top, h=round(0.16 * k, 3), layer="PLC", align=TextEntityAlignment.TOP_LEFT)
    _text(msp, head, x0, top - 0.28 * k, h=round(0.1 * k, 3), layer="PLC", align=TextEntityAlignment.TOP_LEFT)
    _text(msp, f"PLATFORM: {'SIEMENS S7' if project.platform == 'siemens' else 'ROCKWELL LOGIX'}",
          x0, top - 0.48 * k, h=round(0.08 * k, 3), layer="PLC", align=TextEntityAlignment.TOP_LEFT)
    for i, r in enumerate(sheet.rack):
        row, col = divmod(i, per_row)
        cx = x0 + (col + 0.5) * w
        by = top - RGEO["top_pad"] * k - h - row * (h + RGEO["gap_y"])
        _text(msp, f"SLOT {r.slot}", cx, by + h + 0.08, h=round(0.1 * k, 3), layer="PLC",
              align=TextEntityAlignment.BOTTOM_CENTER)
        if r.kind == "CPU":
            ref = msp.add_blockref(_cpu_block(msp.doc, w, h, k), (cx, by), dxfattribs={"layer": "PLC"})
            ref.add_auto_attribs({"TAG1": r.tag, "CAT": r.catalog, "DESC1": r.description,
                                  "DESC2": f"IP {r.ip}" if r.ip else "", "FAMILY": "PLC",
                                  "MFG": "SIEMENS" if project.platform == "siemens" else "AB",
                                  "INST": "", "LOC": ""})
            _text(msp, "CONTROLLER", cx, by - 0.08, h=round(0.08 * k, 3), layer="PLC",
                  align=TextEntityAlignment.TOP_CENTER)
            continue
        msp.add_lwpolyline([(cx - w / 2, by), (cx + w / 2, by), (cx + w / 2, by + h),
                            (cx - w / 2, by + h)], close=True, dxfattribs={"layer": "PLC"})
        what = {"DI": "INPUT", "DO": "OUTPUT"}.get(r.kind, "")
        kind = " ".join(x for x in (f"{r.points} PT" if r.points else "", what) if x)
        _vtext(msp, r.catalog or "(NO CATALOG NO.)", cx - 0.15 * w, by + h / 2, h=round(0.1 * k, 3))
        if kind:
            _vtext(msp, kind, cx + 0.15 * w, by + h / 2, h=round(0.08 * k, 3))
        if r.sheets:
            _text(msp, "SH " + ",".join(str(n) for n in r.sheets), cx, by - 0.08, h=round(0.08 * k, 3),
                  layer="PLC", align=TextEntityAlignment.TOP_CENTER)


def _draw_rungs(msp, project: Project, sheet: Sheet) -> None:
    for i, rung in enumerate(sheet.rungs):
        if i:   # the first line reference is the WD_MLRH block itself
            _text(msp, str(rung.line_ref), GEO["left_rail_x"] - 0.3, rung.y,
                  layer="LINENO", align=TextEntityAlignment.MIDDLE_RIGHT)
        for w in rung.wires:
            key = WT.classify(sheet, w)
            layer = _wire_layer(msp, project, key, wire_type=WT.row_type(sheet, key, rung.io))
            msp.add_line(w.start, w.end, dxfattribs={"layer": layer})
            if w.number and w.show_label:
                # Wire number block on the wire, near the PLC card.
                x = w.end[0] - 0.45 if sheet.io_type == "DI" else w.start[0] + 0.45
                _wire_number(msp, w.number, x, w.start[1], vertical=False)
                # Callout under the wire, clear of the terminal and its label.
                if sheet.io_type == "DI":
                    cx, align = w.end[0] - 1.0, TextEntityAlignment.TOP_RIGHT
                else:
                    cx, align = w.start[0] + 0.08, TextEntityAlignment.TOP_LEFT
                _callout(msp, project, key, cx, w.start[1] - 0.04,
                         wire_type=WT.row_type(sheet, key, rung.io), align=align)
        _draw_terminals(msp, rung.terminals)
        for s in rung.symbols:
            wrap = int(DESC_WRAP[sheet.io_type] * TXT_H / (TXT_H + project.text_add))
            lines = textwrap.wrap(s.description, wrap)[:2]
            lines += [""] * (2 - len(lines))
            _insert_symbol(msp, s, {"DESC1": lines[0], "DESC2": lines[1]})


def _draw_terminals(msp, terminals, horizontal: bool = False) -> None:
    """Terminal blocks. Ladder terminals are labelled TB1-5; on power branches
    each terminal shows its number and the strip name is written once per group."""
    groups_seen = set()
    for t in terminals:
        if t.vertical:
            ref = msp.add_blockref(ensure_block(msp.doc, "TERM_V", horizontal=horizontal),
                                   (t.x, t.y),
                                   dxfattribs={"layer": "TERMS"})
            ref.add_auto_attribs({"TERM01": t.number, "TAGSTRIP": t.strip})
            if t.y not in groups_seen:          # strip name left of the first phase
                groups_seen.add(t.y)
                _text(msp, t.strip, t.x - 0.08, t.y, h=0.05, layer="TERMS",
                      align=TextEntityAlignment.MIDDLE_RIGHT)
        else:
            ref = msp.add_blockref(ensure_block(msp.doc, "TERM_H"), (t.x, t.y),
                                   dxfattribs={"layer": "TERMS"})
            ref.add_auto_attribs({"TERM01": t.number, "TAGSTRIP": t.strip})


# ---- Power sheets -------------------------------------------------------

def _dot(msp, x, y, layer="WIRES"):
    """ACADE junction dot (WDDOT block)."""
    msp.add_blockref(ensure_dot(msp.doc), (x, y), dxfattribs={"layer": layer})


def _draw_bus(msp, project: Project, sheet: Sheet, names=("L1", "L2", "L3")) -> None:
    x0, x1 = PGEO["bus_left_x"], PGEO["bus_right_x"]
    bus = _wire_layer(msp, project, "power")
    for y, name in zip(PGEO["bus_y"], names):
        msp.add_line((x0, y), (x1, y), dxfattribs={"layer": bus})
        _text(msp, name, x0 - 0.08, y, layer="TEXT", align=TextEntityAlignment.MIDDLE_RIGHT)
    top = PGEO["bus_y"][0] + 0.12
    _text(msp, f"{project.supply}  {sheet.bus_from}", x0, top, h=0.08, layer="TEXT")
    _callout(msp, project, "power", x0, top + 0.14, align=TextEntityAlignment.BOTTOM_LEFT)
    if sheet.bus_to:
        _text(msp, sheet.bus_to, x1, PGEO["bus_y"][len(names) - 1] - 0.12, h=0.08, layer="TEXT",
              align=TextEntityAlignment.TOP_RIGHT)


def _draw_branches(msp, project: Project, sheet: Sheet, horizontal: bool = False) -> None:
    for i, b in enumerate(sheet.branches):
        if i:   # the first column reference is the WD_MLRV block itself
            _text(msp, str(b.col_ref), b.x, PGEO["col_ref_y"], layer="LINENO",
                  align=TextEntityAlignment.BOTTOM_CENTER)
        layer = _wire_layer(msp, project, "power", b.motor, b.motor.wire_type)
        for x, y in zip(phase_xs(b.x), PGEO["bus_y"]):
            _dot(msp, x, y, layer)
        # e.g. "#12 AWG BLK"; callouts off: the motor's Wire size as typed
        size = WT.callout(project, "power", b.motor, b.motor.wire_type) or b.motor.wire_size
        wire_size_done = False
        for w in b.wires:
            msp.add_line(w.start, w.end, dxfattribs={"layer": layer})
            if not (w.number and w.show_label):
                continue
            # Vertical wire: number reads up the wire, just left of it.
            mid_y = (w.start[1] + w.end[1]) / 2
            _wire_number(msp, w.number, w.start[0], mid_y, vertical=True)
            if not wire_size_done and size:
                _text(msp, size, b.x + 0.38, mid_y, h=0.06,
                      layer=WT.CALLOUT_LAYER, align=TextEntityAlignment.MIDDLE_LEFT)
                wire_size_done = True
        _draw_terminals(msp, b.terminals, horizontal)
        for s in b.symbols:
            extra = {}
            if s.description:
                lines = textwrap.wrap(s.description, 22)[:2] + ["", ""]
                extra = {"DESC1": lines[0], "DESC2": lines[1]}
            _insert_symbol(msp, s, extra, horizontal)


def _draw_vertical_bus(msp, project: Project, sheet: Sheet, T, names=("L1", "L2", "L3")) -> None:
    """L1-L3 down the left of the sheet, drawn where vbus_transform puts them."""
    bus = _wire_layer(msp, project, "power")
    (xa, top), (_, bottom) = T(PGEO["bus_left_x"], 0), T(PGEO["bus_right_x"], 0)
    xs = [T(0, y)[0] for y in PGEO["bus_y"][:len(names)]]
    for x, name in zip(xs, names):
        msp.add_line((x, top), (x, bottom), dxfattribs={"layer": bus})
        _text(msp, name, x, top + 0.08, layer="TEXT", align=TextEntityAlignment.BOTTOM_CENTER)
    _text(msp, project.supply, xs[0] - 0.1, top + 0.42, h=0.08, layer="TEXT",
          align=TextEntityAlignment.BOTTOM_LEFT)
    _text(msp, sheet.bus_from, xs[0] - 0.1, top + 0.28, h=0.08, layer="TEXT",
          align=TextEntityAlignment.BOTTOM_LEFT)
    if sheet.bus_to:
        _text(msp, sheet.bus_to, xs[0] - 0.1, bottom - 0.12, h=0.08, layer="TEXT",
              align=TextEntityAlignment.TOP_LEFT)
    _callout(msp, project, "power", xs[0] - 0.1, bottom - (0.28 if sheet.bus_to else 0.12),
             align=TextEntityAlignment.TOP_LEFT)


def _turn(msp, entities, T) -> None:
    """Move what was drawn for a horizontal bus onto the vertical-bus sheet.
    Symbols were already inserted as their horizontal blocks; here they, the
    wires, dots, wire numbers and texts are moved, and text kept upright."""
    for e in entities:
        kind = e.dxftype()
        if kind == "LINE":
            e.dxf.start = T(e.dxf.start.x, e.dxf.start.y)
            e.dxf.end = T(e.dxf.end.x, e.dxf.end.y)
        elif kind == "TEXT":
            align, p1, p2 = e.get_placement()
            e.dxf.rotation = 0
            e.set_placement(T(p1.x, p1.y), align=h_align(align))
        elif kind == "INSERT":
            at = T(e.dxf.insert.x, e.dxf.insert.y)
            values = {a.dxf.tag: a.dxf.text for a in e.attribs}
            name, layer = e.dxf.name, e.dxf.layer
            if name == "WD_WNV":
                name = "WD_WNH"
            msp.delete_entity(e)
            ref = msp.add_blockref(name, at, dxfattribs={"layer": layer})
            if values:
                ref.add_auto_attribs(values)


def _draw_vertical_ladder_ref(msp, sheet: Sheet, T) -> None:
    """WD_MLRH for branches running across: first line number left of the bus."""
    cols = sheet.branches or sheet.feeders
    if not cols:
        return
    at = T(PGEO["first_branch_x"], PGEO["bus_y"][0])
    dx = PGEO["bus_y"][0] - PGEO["col_ref_y"]
    values = {"RUNGFIRST": str(cols[0].col_ref),
              "RUNGDIST": str(PGEO["branch_spacing"]),
              "RUNGCNT": str(PGEO["branches_per_sheet"])}
    _invisible_block(msp.doc, "WD_MLRH", values,
                     {"RUNGFIRST": (dx, 0, TextEntityAlignment.MIDDLE_RIGHT)})
    msp.add_blockref("WD_MLRH", at, dxfattribs={"layer": "LINENO"}).add_auto_attribs(values)


def _draw_feeders(msp, project: Project, sheet: Sheet, horizontal: bool = False) -> None:
    """Distribution branches, drawn like motor branches: dot on the bus,
    breaker / fuses, the load wire with its size, the destination arrows."""
    from .dist_layout import names, pole_xs
    conds = names(project)
    for i, f in enumerate(sheet.feeders):
        d = f.dist
        if i:
            _text(msp, str(f.col_ref), f.x, PGEO["col_ref_y"], layer="LINENO",
                  align=TextEntityAlignment.BOTTOM_CENTER)
        layer = _wire_layer(msp, project, "power", d, d.wire_type)
        for x, y in zip(pole_xs(f.x, len(conds)), PGEO["bus_y"]):
            _dot(msp, x, y, layer)
        size = d.wire_size
        if size and WT.callouts_on(project):     # e.g. "#8 AWG BLK" (sized: always noted)
            size = WT.callout(project, "power", d, d.wire_type)
        size_done = False
        for w in f.wires:
            msp.add_line(w.start, w.end, dxfattribs={"layer": layer})
            if not (w.number and w.show_label):
                continue
            mid_y = (w.start[1] + w.end[1]) / 2
            _wire_number(msp, w.number, w.start[0], mid_y, vertical=True)
            if not size_done and size:
                _text(msp, size, f.x + 0.38, mid_y, h=0.06, layer=WT.CALLOUT_LAYER,
                      align=TextEntityAlignment.MIDDLE_LEFT)
                size_done = True
        _draw_terminals(msp, f.terminals, horizontal)
        for s in f.symbols:
            extra = {}
            if s.description:
                lines = textwrap.wrap(s.description, 18)[:2] + ["", ""]
                extra = {"DESC1": lines[0], "DESC2": lines[1]}
            _insert_symbol(msp, s, extra, horizontal)


def _draw_main(msp, project: Project, sheet: Sheet) -> None:
    """Main power sheet: source, main disconnect, bus and unbranched devices."""
    from .main_layout import MGEO, conductors, full_load_amps, pole_xs, settings, source_lines
    g = MGEO
    s = settings(project)
    names = conductors(s)
    poles = "3" if len(names) == 3 else "2"
    layer = _wire_layer(msp, project, "power")
    main = sheet.columns[0]
    # Source details beside the incoming connections.
    y = g["src_y"] + 0.45
    for i, line in enumerate(source_lines(project)):
        _text(msp, line, main.x + 0.95, y - i * 0.17, h=0.1 if i == 0 else 0.08,
              layer="TEXT", align=TextEntityAlignment.MIDDLE_LEFT)
    # Bus names and where it goes.
    for y, name in zip(g["bus_y"], names):
        _text(msp, name, g["bus_right_x"] + 0.08, y, layer="TEXT",
              align=TextEntityAlignment.MIDDLE_LEFT)
    _callout(msp, project, "power", g["bus_right_x"], g["bus_y"][0] + 0.12,
             align=TextEntityAlignment.BOTTOM_RIGHT)
    # Panel full-load amps at the main disconnect.
    fla = full_load_amps(project)
    if fla:
        _text(msp, f"FLA: {fla}", main.x - 0.6, g["disc_y"] - 0.2, h=0.08, layer="TEXT",
              align=TextEntityAlignment.TOP_RIGHT)
    if sheet.bus_to:
        _text(msp, f"{project.supply}  {sheet.bus_to}", g["bus_right_x"], g["bus_y"][-1] - 0.12,
              h=0.08, layer="TEXT", align=TextEntityAlignment.TOP_RIGHT)
    for col in sheet.columns:
        if col is not main:
            top = (g["line_tap_y"] if col.side == "LINE" else g["bus_y"])
            _text(msp, str(col.col_ref), col.x, top[0] + 0.15, layer="LINENO",
                  align=TextEntityAlignment.BOTTOM_CENTER)
            for x, y in zip(pole_xs(col.x, poles), top):
                _dot(msp, x, y, layer)
        for w in col.wires:
            msp.add_line(w.start, w.end, dxfattribs={"layer": layer})
            if w.number and w.show_label and w.start[0] == w.end[0]:
                y = (w.start[1] + w.end[1]) / 2
                if w.to_ref.endswith(":N") or w.to_ref == "BUS:N":
                    # the neutral runs past the L1 breaker / fuse: label it near its lower end
                    y = min(y, min(w.start[1], w.end[1]) + 0.45)
                _wire_number(msp, w.number, w.start[0], y, vertical=True)
        for s in col.symbols:
            extra = {}
            if s.description:
                lines = textwrap.wrap(s.description, 22)[:2] + ["", ""]
                extra = {"DESC1": lines[0], "DESC2": lines[1]}
            _insert_symbol(msp, s, extra)
    # Junction dots where the line-side taps leave the incoming lines.
    if any(c.side == "LINE" for c in sheet.columns):
        for x, y in zip(pole_xs(main.x, poles), g["line_tap_y"]):
            _dot(msp, x, y, layer)


def _draw_control(msp, project: Project, sheet: Sheet) -> None:
    """120VAC (transformer) and 24VDC (power supply) sheets: the top column, the
    rails with their labels, then the rungs like an I/O sheet."""
    from .ctrl_layout import CGEO
    from .xref import CHILD_KIND
    col = sheet.columns[0]
    rungs = sheet.rungs
    # Ladder reference: first line number at the first rung, like the I/O sheets.
    values = {"RUNGFIRST": str(rungs[0].line_ref), "RUNGDIST": str(CGEO["rung_spacing"]),
              "RUNGCNT": str(len(rungs))}
    _invisible_block(msp.doc, "WD_MLRH", values,
                     {"RUNGFIRST": (-0.3, 0, TextEntityAlignment.MIDDLE_RIGHT)})
    msp.add_blockref("WD_MLRH", (GEO["left_rail_x"], rungs[0].y),
                     dxfattribs={"layer": "LINENO"}).add_auto_attribs(values)
    top_sym = max(col.symbols, key=lambda s: s.y)
    if sheet.kind == "dc":        # above the supply
        _text(msp, str(col.col_ref), col.x, top_sym.y + 0.42, layer="LINENO",
              align=TextEntityAlignment.BOTTOM_CENTER)
    else:                         # left of the incoming conductors
        _text(msp, str(col.col_ref), col.x - 0.75, top_sym.y, layer="LINENO",
              align=TextEntityAlignment.MIDDLE_RIGHT)

    def wires(group):
        for w in group:
            key = WT.classify(sheet, w)
            msp.add_line(w.start, w.end, dxfattribs={"layer": _wire_layer(msp, project, key)})
            if w.to_ref == "PE":                     # ground bond tapped off a conductor
                _dot(msp, *w.start, _wire_layer(msp, project, key))
            if not (w.number and w.show_label):
                continue
            if w.start[0] == w.end[0]:
                y = (w.start[1] + w.end[1]) / 2
                _wire_number(msp, w.number, w.start[0], y, vertical=True)
                _callout(msp, project, key, w.start[0] + 0.32, y,   # clear of a 2nd conductor
                         align=TextEntityAlignment.MIDDLE_LEFT)
            else:
                x = (w.start[0] + w.end[0]) / 2
                _wire_number(msp, w.number, x, w.start[1], vertical=False)
                _callout(msp, project, key, x, w.start[1] - 0.04)

    wires(col.wires)
    # Rail labels above the rails.
    for x, label in zip((GEO["left_rail_x"], GEO["right_rail_x"]), sheet.rails):
        top = max(max(w.start[1], w.end[1]) for w in col.wires if w.start[0] == w.end[0] == x)
        _text(msp, label, x, top + 0.08, h=0.09, align=TextEntityAlignment.BOTTOM_CENTER)
        rail = next(w for w in col.wires if w.start[0] == w.end[0] == x)
        _callout(msp, project, WT.classify(sheet, rail), x, top + 0.25,
                 align=TextEntityAlignment.BOTTOM_CENTER)
    for s in col.symbols:
        extra = {}
        if s.description:
            lines = textwrap.wrap(s.description, 24)[:2] + ["", ""]
            extra = {"DESC1": lines[0], "DESC2": lines[1]}
        _insert_symbol(msp, s, extra)
    for i, rung in enumerate(rungs):
        if i:
            _text(msp, str(rung.line_ref), GEO["left_rail_x"] - 0.3, rung.y,
                  layer="LINENO", align=TextEntityAlignment.MIDDLE_RIGHT)
        wires(rung.wires)
        for s in rung.symbols:
            extra = {}
            if s.description:
                width = 40 if s.symbol == "DEST1" else 30
                lines = textwrap.wrap(s.description, width)[:2] + ["", ""]
                extra = {"DESC1": lines[0], "DESC2": lines[1]}
            _insert_symbol(msp, s, extra, horizontal=s.symbol in ("CB1P", "FU1P", "DEST1"))


def _set_wire_layers(msp, extra=()) -> None:
    """Tell ACE (WD_M's WIRELAYS) which layers are wire layers: those used on
    this sheet plus extra (the one wire layer, or the project's own wire types)."""
    extra = set(extra)
    layers = sorted({e.dxf.layer for e in msp.query("LINE")
                     if e.dxf.layer in extra or e.dxf.layer.endswith("AWG")} | extra)
    for ref in msp.query('INSERT[name=="WD_M"]'):
        for a in ref.attribs:
            if a.dxf.tag == "WIRELAYS":
                a.dxf.text = ",".join(layers) or "WIRES"


def _draw_ladder(msp, project: Project, sheet: Sheet) -> None:
    """Everything on the sheet but the title block and WD_M, for one ladder."""
    _called_out.clear()
    if sheet.kind in ("title", "index"):
        # Drawn inside a block, so ACE never mistakes the table lines for wires.
        name = "EC_TITLE_PAGE" if sheet.kind == "title" else "EC_SHEET_INDEX"
        blk = msp.doc.blocks.new(name)
        (cover.draw_title_page if sheet.kind == "title" else cover.draw_index)(blk, project, sheet)
        msp.add_blockref(name, (0, 0), dxfattribs={"layer": "TITLE"})
        return
    if sheet.kind == "rack":       # no rungs: no line references
        _draw_rack(msp, project, sheet)
        return
    if sheet.kind in ("power", "dist") and vbus_transform(project):
        _draw_vertical_ladder_ref(msp, sheet, vbus_transform(project))
    elif sheet.kind not in ("main", "ac", "dc"):
        _draw_ladder_ref(msp, sheet)
    if sheet.kind == "main":
        _draw_main(msp, project, sheet)
    elif sheet.kind in ("ac", "dc"):
        _draw_control(msp, project, sheet)
    elif sheet.kind == "power" and vbus_transform(project):
        T = vbus_transform(project)
        before = {e.dxf.handle for e in msp}
        _draw_branches(msp, project, sheet, horizontal=True)
        _turn(msp, [e for e in list(msp) if e.dxf.handle not in before], T)
        _draw_vertical_bus(msp, project, sheet, T)
    elif sheet.kind == "power":
        _draw_bus(msp, project, sheet)
        _draw_branches(msp, project, sheet)
    elif sheet.kind == "dist" and vbus_transform(project):
        from .dist_layout import names
        T = vbus_transform(project)
        before = {e.dxf.handle for e in msp}
        _draw_feeders(msp, project, sheet, horizontal=True)
        _turn(msp, [e for e in list(msp) if e.dxf.handle not in before], T)
        _draw_vertical_bus(msp, project, sheet, T, names(project))
    elif sheet.kind == "dist":
        from .dist_layout import names
        _draw_bus(msp, project, sheet, names(project))
        _draw_feeders(msp, project, sheet)
    else:
        _draw_rails(msp, project, sheet)
        _draw_module(msp, sheet)
        _draw_rungs(msp, project, sheet)


SMALL_TEXT = (0.045, 0.095)     # the schematic text sizes the setting grows (0.05-0.09 in)
NARROW = {"MODEL", "CAT", "SPEC"}   # catalog numbers and ratings written inside a device box


def _grow_text(msp, add: float) -> None:
    """Project text_add: every schematic text, attribute and wire / line number
    of 0.05-0.09 in gets `add` inches taller, in model space and in the symbol
    blocks it uses. The title block, title page and index keep their sizes."""
    lo, hi = SMALL_TEXT

    def grow(e):
        if e.dxftype() in ("TEXT", "ATTRIB", "ATTDEF") and lo <= e.dxf.height <= hi:
            h = e.dxf.height
            e.dxf.height = round(h + add, 4)
            if e.dxftype() != "TEXT" and e.dxf.tag in NARROW:
                # inside a device box: taller, but no longer, so it still fits
                e.dxf.width = round(e.dxf.get("width", 1.0) * h / (h + add), 3)

    done = set()
    for e in msp:
        if e.dxf.layer == "TITLE":
            continue
        grow(e)
        if e.dxftype() == "INSERT":
            for a in e.attribs:
                grow(a)
            name = e.dxf.name
            if name not in done and not name.startswith("EC_"):
                done.add(name)
                for b in msp.doc.blocks.get(name):
                    grow(b)


def write_sheet(project: Project, sheet, out_dir: Path) -> Path:
    """One sheet: a Sheet, or (number, title, ladders) from pages.physical for a
    sheet with two ladders side by side."""
    if isinstance(sheet, Sheet):
        number, title, ladders = sheet.number, sheet.title, [sheet]
    else:
        number, title, ladders = sheet
    doc = _new_doc(project)
    # The sheet size, for previews, PDFs and AutoCAD's drawing limits.
    w, h = TB.paper(project.title_block)
    doc.modelspace().reset_limits((0, 0), (w, h))
    doc.header.custom_vars.append("ELECCAD_PAPER", f"{w:g}x{h:g}")
    msp = doc.modelspace()
    total = len({s.number for s in project.sheets})
    head = ladders[0] if title == ladders[0].title else replace(ladders[0], title=title)
    _draw_title(msp, project, head, total)
    _draw_wd_m(msp, project, ladders[0])
    for lad in ladders:
        before = {e.dxf.handle for e in msp}
        _draw_ladder(msp, project, lad)
        dx = LADDER["dx"] * lad.ladder
        if dx:          # the second ladder: drawn like the first, then moved over
            for e in [e for e in msp if e.dxf.handle not in before]:
                e.translate(dx, 0, 0)
    if project.text_add:
        _grow_text(msp, project.text_add)
    for name in WT.custom_layers(project):      # ready to draw on in ACE
        WT.ensure_layer(doc, name)
    _set_wire_layers(msp, set(WT.custom_layers(project)) | WT.wire_layers(project))
    path = out_dir / f"{project.drawing_prefix}-{number:03d}.dxf"
    doc.saveas(path)
    return path
