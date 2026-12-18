"""Title pages: the title page (sheet 1) and the sheet index (sheet 2).

Both are drawn from the project data inside the sheet's drawing area: the
area above the built-in title strip on 11x17, or the area found inside your
own title block. Text scales with that area, so a bigger sheet gets a
bigger title page.
"""
from __future__ import annotations

import textwrap

from ezdxf.enums import TextEntityAlignment as A

from .model import Project, Sheet
from . import titleblock as TB

# The 11x17 drawing area: inside the border, above the built-in title strip.
AREA_11x17 = (0.75, 1.6, 16.25, 10.25)
PLATFORMS = {"logix": "ALLEN-BRADLEY LOGIX", "siemens": "SIEMENS"}


def area_for(project: Project) -> tuple[float, float, float, float]:
    return TB.area(project.title_block) or AREA_11x17


def _scale(area) -> float:
    w, h = area[2] - area[0], area[3] - area[1]
    return max(1.0, min(2.0, w / 15.5, h / 8.65))


def _t(msp, s, x, y, h, align=A.LEFT, layer="TEXT"):
    t = msp.add_text(str(s), height=h, dxfattribs={"layer": layer})
    t.set_placement((x, y), align=align)
    return t


def _box(msp, x0, y0, x1, y1, layer="TITLE"):
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                       dxfattribs={"layer": layer})


def _control_power(project: Project) -> tuple[list, list]:
    """(transformers, power supplies) drawn on the control power sheets."""
    xfmrs = [c.owner for s in project.sheets if s.kind == "ac" for c in s.columns if c.owner]
    supplies = [c.owner for s in project.sheets if s.kind == "dc" for c in s.columns if c.owner]
    return xfmrs, supplies


def _control_voltage(project: Project) -> str:
    xfmrs, supplies = _control_power(project)
    ac = sorted({f"{x.secondary}VAC" for x in xfmrs})
    dc = sorted({f"{p.volts}VDC" for p in supplies}) or ["24VDC"]
    return ", ".join(ac + dc)


def project_summary(project: Project) -> list[tuple[str, str]]:
    """What the title page lists, from the project data and the sheets drawn."""
    motors = [b.motor for s in project.sheets for b in s.branches]
    hp = 0.0
    for m in motors:
        try:
            num, _, den = m.hp.partition("/")
            hp += float(num) / float(den) if den else float(num)
        except ValueError:
            pass
    points = [r.io for s in project.sheets for r in s.rungs if r.io]
    di = sum(1 for p in points if p.io_type == "DI")
    do = len(points) - di
    slots = {}
    for s in project.sheets:
        if s.kind == "io":
            slots.setdefault(s.slot, s.module_catalog)
    drives = sum(1 for m in motors if m.starter == "VFD")
    from .main_layout import full_load_amps, main_description, settings as main_settings
    main = main_settings(project)
    has_main = any(s.kind == "main" for s in project.sheets)
    rows = [
        ("POWER SUPPLY", project.supply),
        ("POWER SOURCE", main["source"] if has_main else ""),
        ("MAIN DISCONNECT", main_description(project) if has_main else ""),
        ("FULL LOAD AMPS", full_load_amps(project)),
        ("AVAILABLE FAULT CURRENT", main["fault_current"]),
        ("PANEL SCCR", main["sccr"]),
        ("CONTROL VOLTAGE", _control_voltage(project)),
        ("PLC PLATFORM", PLATFORMS.get(project.platform, project.platform.upper())),
    ]
    plc = project.plc or {}
    if plc.get("catalog"):
        rows.append(("PLC CONTROLLER", ", ".join(x for x in (
            f"{plc.get('tag') or 'PLC1'} {plc['catalog']}", f"SLOT {plc.get('slot') or 0}", f"IP {plc['ip']}" if plc.get("ip") else "") if x)))
    xfmrs, supplies = _control_power(project)
    if xfmrs:
        rows.append(("CONTROL TRANSFORMERS", ", ".join(
            f"{x.tag} {x.va} {x.primary}-{x.secondary}V" for x in xfmrs)))
    if supplies:
        rows.append(("POWER SUPPLIES", ", ".join(
            f"{p.tag} {p.volts}VDC {p.rated_amps}".strip() for p in supplies)))
    if slots:
        rows.append(("PLC MODULES", ", ".join(
            f"SLOT {k}: {v}" if v else f"SLOT {k}" for k, v in sorted(slots.items()))))
    if motors:
        hp_txt = f"{hp:g} HP TOTAL" if hp else ""
        rows.append(("MOTORS", ", ".join(x for x in (f"{len(motors)}", hp_txt,
                                                          f"{drives} ON VFDS" if drives else "") if x)))
    if points:
        rows.append(("PLC I/O POINTS", f"{len(points)} ({di} INPUTS, {do} OUTPUTS)"))
    rows += [
        ("DRAWING SET", f"{project.drawing_prefix}-001 TO "
                        f"{project.drawing_prefix}-{max(s.number for s in project.sheets):03d}, "
                        f"{len({s.number for s in project.sheets})} SHEETS"),
        ("DRAWN BY", project.drawn_by),
        ("DATE", project.date),
    ]
    return [(k, v) for k, v in rows if v]


def draw_title_page(msp, project: Project, sheet: Sheet) -> None:
    x0, y0, x1, y1 = area = area_for(project)
    k = _scale(area)
    cx = (x0 + x1) / 2
    y = y1 - 1.0 * k
    _t(msp, project.name.upper(), cx, y, 0.42 * k, A.BOTTOM_CENTER)
    y -= 0.55 * k
    if project.customer:
        _t(msp, project.customer.upper(), cx, y, 0.26 * k, A.BOTTOM_CENTER)
        y -= 0.4 * k
    if project.location:
        _t(msp, project.location.upper(), cx, y, 0.18 * k, A.BOTTOM_CENTER)
        y -= 0.35 * k
    sub = "ELECTRICAL SCHEMATICS" + (f"  -  {project.panel.upper()}" if project.panel else "")
    y -= 0.15 * k
    _t(msp, sub, cx, y, 0.2 * k, A.BOTTOM_CENTER)
    y -= 0.3 * k
    msp.add_line((cx - 4.0 * k, y), (cx + 4.0 * k, y), dxfattribs={"layer": "TITLE"})

    # Project data table, centred.
    rows = project_summary(project)
    rh, lw, vw = 0.3 * k, 2.8 * k, 6.0 * k
    tx = cx - (lw + vw) / 2
    ty = y - 0.45 * k
    _t(msp, "PROJECT DATA", tx, ty + 0.1 * k, 0.14 * k)
    top = ty
    for label, value in rows:
        ty -= rh
        _t(msp, label, tx + 0.1 * k, ty + 0.1 * k, 0.11 * k)
        _t(msp, textwrap.shorten(str(value).upper(), int(vw / (0.11 * k * 0.95)), placeholder="..."),
           tx + lw + 0.1 * k, ty + 0.1 * k, 0.11 * k)
        msp.add_line((tx, ty), (tx + lw + vw, ty), dxfattribs={"layer": "TITLE"})
    _box(msp, tx, ty, tx + lw + vw, top)
    msp.add_line((tx + lw, ty), (tx + lw, top), dxfattribs={"layer": "TITLE"})

    # General notes, numbered, below the table.
    notes = [n.strip() for n in project.notes.replace("\\n", "\n").splitlines() if n.strip()]
    if notes:
        ny = ty - 0.6 * k
        _t(msp, "GENERAL NOTES", tx, ny, 0.14 * k)
        h = 0.1 * k
        width = int((lw + vw) / (h * 0.9))
        for i, note in enumerate(notes, 1):
            lines = textwrap.wrap(note.upper(), width - 4) or [""]
            for j, line in enumerate(lines):
                ny -= h * 1.8
                if ny < y0:
                    return
                _t(msp, f"{i}." if j == 0 else "", tx + 0.05 * k, ny, h)
                _t(msp, line, tx + 0.4 * k, ny, h)


def draw_index(msp, project: Project, sheet: Sheet) -> None:
    """Every sheet in the set: sheet number, drawing number and title, in
    as many columns as it takes to fit the drawing area."""
    x0, y0, x1, y1 = area = area_for(project)
    k = _scale(area)
    _t(msp, "SHEET INDEX", (x0 + x1) / 2, y1 - 0.6 * k, 0.3 * k, A.BOTTOM_CENTER)
    from types import SimpleNamespace
    from .pages import physical
    sheets = [SimpleNamespace(number=n, title=t) for n, t, _ in physical(project.sheets)]
    rh, h = 0.26 * k, 0.11 * k
    top = y1 - 1.1 * k
    per_col = max(1, int((top - y0 - rh) / rh))
    ncols = -(-len(sheets) // per_col)
    gap = 0.4 * k
    colw = min(7.0 * k, (x1 - x0 - gap * (ncols - 1)) / ncols)
    total = ncols * colw + gap * (ncols - 1)
    left = (x0 + x1 - total) / 2
    w_sheet, w_dwg = 0.8 * k, 1.2 * k
    chars = int((colw - w_sheet - w_dwg - 0.2 * k) / (h * 0.9))
    for c in range(ncols):
        cx = left + c * (colw + gap)
        chunk = sheets[c * per_col:(c + 1) * per_col]
        y = top
        for label, dx in (("SHEET", 0), ("DWG NO", w_sheet), ("TITLE", w_sheet + w_dwg)):
            _t(msp, label, cx + dx + 0.08 * k, y - rh + 0.08 * k, h)
        y -= rh
        msp.add_line((cx, y), (cx + colw, y), dxfattribs={"layer": "TITLE"})
        for s in chunk:
            y -= rh
            _t(msp, s.number, cx + 0.08 * k, y + 0.08 * k, h)
            _t(msp, f"{project.drawing_prefix}-{s.number:03d}", cx + w_sheet + 0.08 * k, y + 0.08 * k, h)
            _t(msp, textwrap.shorten(s.title.upper(), max(10, chars), placeholder="..."),
               cx + w_sheet + w_dwg + 0.08 * k, y + 0.08 * k, h)
            msp.add_line((cx, y), (cx + colw, y), dxfattribs={"layer": "TITLE"})
        _box(msp, cx, y, cx + colw, top)
        for dx in (w_sheet, w_sheet + w_dwg):
            msp.add_line((cx + dx, y), (cx + dx, top), dxfattribs={"layer": "TITLE"})
