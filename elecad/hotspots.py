"""Clickable areas on a sheet preview, so clicking a device opens its row.

Each hotspot is a box on the sheet, in fractions of the 17x11 paper measured
from the top-left corner (what the page needs to lay boxes over the preview),
plus the table row it came from:

    {"table": "motors", "row": 0, "field": "drive_tag", "tag": "VFD101",
     "left": 0.14, "top": 0.38, "width": 0.06, "height": 0.14}

I/O sheets get one box per rung (click anywhere on the rung). Power sheets get
one box per motor branch (distribution sheets: per branch), with a box per device on top of it, so a click on
the breaker opens the breaker's column and a click elsewhere opens the motor.
Device boxes come from the symbols' real extents in the DXF.
"""
from __future__ import annotations

from pathlib import Path

from .layout import GEO
from .model import Sheet
from .power_layout import PGEO

PAPER = (GEO["paper_w"], GEO["paper_h"])

# Power symbol -> the motor-list column it comes from.
POWER_FIELD = {"MOTOR3": "motor_tag", "PS3": "motor_tag", "VFD": "drive_tag", "DOL": "drive_tag",
               "CB3": "prot_tag", "MCP3": "prot_tag", "FU3": "prot_tag",
               "DISC3": "disconnect"}


def _box(x0: float, y0: float, x1: float, y1: float, pad: float = 0.0,
         paper: tuple[float, float] = PAPER) -> dict:
    pw, ph = paper
    x0, x1 = min(x0, x1) - pad, max(x0, x1) + pad
    y0, y1 = min(y0, y1) - pad, max(y0, y1) + pad
    return {"left": round(x0 / pw, 5), "top": round((ph - y1) / ph, 5),
            "width": round((x1 - x0) / pw, 5), "height": round((y1 - y0) / ph, 5)}


def _read(dxf_path: Path):
    """(insertion point -> symbol extents, paper size) from a sheet's DXF."""
    import ezdxf
    from ezdxf import bbox

    from .render import paper_size

    doc = ezdxf.readfile(dxf_path)
    out = {}
    for ref in doc.modelspace().query('INSERT[layer=="SYMS"]'):
        ext = bbox.extents([ref])
        if ext.has_data:
            key = (round(ref.dxf.insert.x, 3), round(ref.dxf.insert.y, 3))
            out[key] = (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)
    return out, paper_size(doc)


def sheet_hotspots(sheet: Sheet, dxf_path: Path, row_of: dict[int, int],
                   turn=None, dx: float = 0.0) -> list[dict]:
    """row_of maps id(model object) -> its row in the motors or I/O table.
    turn: power_layout.vbus_transform for a vertical bus (branches across).
    dx: how far this ladder was moved right (the second ladder on a sheet)."""
    spots = _sheet_hotspots(sheet, dxf_path, row_of, turn, dx)
    if dx:
        _, paper = _read(dxf_path)
        for s in spots:
            s["left"] = round(s["left"] + dx / paper[0], 5)
    return spots


def _sheet_hotspots(sheet: Sheet, dxf_path: Path, row_of: dict[int, int],
                    turn, dx: float) -> list[dict]:
    T = turn or (lambda x, y: (x, y))
    spots: list[dict] = []
    ext, paper = _read(dxf_path)
    if dx:      # look symbols up where the ladder was drawn before it was moved
        ext = {(round(x - dx, 3), y): (e[0] - dx, e[1], e[2] - dx, e[3])
               for (x, y), e in ext.items()}
    if sheet.kind == "power":
        half = PGEO["branch_spacing"] / 2 - 0.05
        y0 = PGEO["bus_y"][-1] - 0.1
        bottom = PGEO["motor_y"] - 0.9
        for b in sheet.branches:
            row = row_of.get(id(b.motor))
            if row is None:
                continue
            spots.append({"table": "motors", "row": row, "field": "motor_tag",
                          "tag": b.motor.motor_tag,
                          **_box(*T(b.x - half, bottom), *T(b.x + half, y0), paper=paper)})
            for s in b.symbols:
                x, y = T(s.x, s.y)
                e = ext.get((round(x, 3), round(y, 3)))
                if not e:
                    continue
                spots.append({"table": "motors", "row": row,
                              "field": POWER_FIELD.get(s.symbol, "motor_tag"), "tag": s.tag,
                              **_box(*e, pad=0.04, paper=paper)})
    elif sheet.kind == "dist":
        half = PGEO["branch_spacing"] / 2 - 0.05
        y0 = PGEO["bus_y"][-1] - 0.1
        bottom = PGEO["drive_y"] - 0.9
        for f in sheet.feeders:
            row = row_of.get(id(f.dist))
            if row is None:
                continue
            spots.append({"table": "distribution", "row": row, "field": "description",
                          "tag": f.dist.tag,
                          **_box(*T(f.x - half, bottom), *T(f.x + half, y0), paper=paper)})
            for s in f.symbols:
                x, y = T(s.x, s.y)
                e = ext.get((round(x, 3), round(y, 3)))
                if e:
                    spots.append({"table": "distribution", "row": row,
                                  "field": "to" if s.symbol.startswith("DEST") else "rating",
                                  "tag": s.tag, **_box(*e, pad=0.04, paper=paper)})
    elif sheet.kind in ("ac", "dc"):
        from .ctrl_layout import CGEO
        from .model import ControlXfmr, DCCircuit, PowerSupply
        table = {ControlXfmr: "transformers", PowerSupply: "power_supplies", DCCircuit: "dc_circuits"}
        field = {"XFMR1": "va", "PS": "rated_amps", "PSDC": "rated_amps", "DEST1": "to",
                 "CB1P": "rating", "FU1P": "rating"}
        half = CGEO["rung_spacing"] / 2
        col = sheet.columns[0]
        owners = []
        if col.owner is not None and id(col.owner) in row_of:
            ys = [s.y for s in col.symbols]
            owners.append((col.owner, col.symbols,
                           _box(col.x - 1.4, min(ys) - 0.5, col.x + 1.6, max(ys) + 0.3, paper=paper)))
        for r in sheet.rungs:
            if r.owner is not None and id(r.owner) in row_of:
                owners.append((r.owner, r.symbols,
                               _box(GEO["left_rail_x"], r.y - half, GEO["right_rail_x"], r.y + half,
                                    paper=paper)))
        for owner, symbols, box in owners:
            t, row = table[type(owner)], row_of[id(owner)]
            spots.append({"table": t, "row": row, "field": "description", "tag": owner.tag, **box})
            for s in symbols:
                e = ext.get((round(s.x, 3), round(s.y, 3)))
                if not e or not s.tag:
                    continue
                f = field.get(s.symbol, "tag")
                if t == "transformers" and s.symbol in ("FU2", "CB2", "FU1P", "CB1P"):
                    f = "sec_rating" if s.tag.endswith("A") else "pri_rating"
                spots.append({"table": t, "row": row, "field": f, "tag": s.tag,
                              **_box(*e, pad=0.04, paper=paper)})
    else:
        half = GEO["rung_spacing"] / 2
        for r in sheet.rungs:
            row = row_of.get(id(r.io)) if r.io else None
            if row is None:
                continue
            spots.append({"table": "io", "row": row, "field": "tag", "tag": r.io.tag,
                          **_box(GEO["left_rail_x"], r.y - half, GEO["right_rail_x"], r.y + half,
                                 paper=paper)})
    return spots
