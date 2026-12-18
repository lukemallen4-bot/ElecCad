"""PLC rack layout: the controller and its I/O cards in slot order.

Drawn as the first ladder of the PLC/IO section when the I/O tab names a
controller catalog number (and Rack layout is yes). Each card lists the
sheets its I/O is drawn on, so the layout doubles as an index to the I/O
sheets. No CAD code here: this only fills Sheet.rack; dxf_out.py draws it.
"""
from __future__ import annotations

from .model import Project, RackSlot, Sheet

RGEO = {
    "slot_w": 0.9,          # one module, inches: at least this wide ...
    "slot_w_max": 2.0,      # ... and at most this (wider ladders, fewer slots)
    "slot_h": 3.2,          # at least this tall
    "gap_y": 0.9,           # between rows when the rack wraps
    "top_pad": 1.1,         # heading above the first row
}


def wants_rack(project: Project) -> bool:
    plc = project.plc or {}
    return bool(plc.get("catalog")) and (plc.get("rack_layout") or "yes") == "yes"


def cpu_slot(project: Project) -> int | None:
    plc = project.plc or {}
    if not plc.get("catalog"):
        return None
    try:
        return int(plc.get("slot") or 0)
    except ValueError:
        return None


def rack_sheet(project: Project, page) -> Sheet:
    return Sheet(number=page.number, ladder=page.ladder, kind="rack", title="PLC RACK LAYOUT")


def fill_rack(project: Project, sheet: Sheet, modules: dict[int, tuple[str, int]]) -> None:
    """The controller, then every card: from the card list and from the I/O
    sheets already built (a slot with I/O but no catalog still gets a box)."""
    plc = project.plc
    slots: dict[int, RackSlot] = {}
    cpu = cpu_slot(project)
    if cpu is not None:
        slots[cpu] = RackSlot(slot=cpu, kind="CPU", catalog=plc.get("catalog", ""),
                              tag=plc.get("tag") or "PLC1",
                              description=(plc.get("description") or "").upper(),
                              ip=plc.get("ip", ""))
    for slot, (catalog, size) in modules.items():
        if slot not in slots:
            slots[slot] = RackSlot(slot=slot, kind="", catalog=catalog, points=size)
    for s in project.sheets:
        if s.kind != "io" or s.slot == cpu:
            continue
        r = slots.setdefault(s.slot, RackSlot(slot=s.slot, kind="", catalog=s.module_catalog,
                                               points=len(s.rungs)))
        r.kind = r.kind or s.io_type
        r.points = r.points or len(s.rungs)
        if s.number not in r.sheets:
            r.sheets.append(s.number)
    sheet.rack = [slots[k] for k in sorted(slots)]
