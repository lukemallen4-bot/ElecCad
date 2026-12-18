"""Layout engine: turns an I/O list into sheets, rungs, symbols and wires.

All the drafting rules live here: sheet size, rung spacing, where devices
sit, how wire numbers and line references are assigned. Nothing in this
file knows about DXF. It only fills the model in model.py.
"""
from __future__ import annotations

from collections import defaultdict

from .model import DistBranch, IOPoint, Motor, PlacedSymbol, Project, Rung, Sheet, Terminal, Wire
from .pages import Pager, ladders
from .power_layout import PGEO, build_power_sheets

# ---- Sheet geometry (inches, 11x17 / ANSI B landscape) -----------------
GEO = {
    "paper_w": 17.0,
    "paper_h": 11.0,
    "margin": 0.5,
    "left_rail_x": 1.5,
    "right_rail_x": 14.5,
    "rail_top_y": 10.15,
    "first_rung_y": 9.4,
    "rung_spacing": 0.5,
    "rungs_per_sheet": 16,
    "in_device_x": 4.0,       # input device location
    "module_left_x": 7.5,     # PLC card box
    "module_right_x": 9.5,
    "out_device_x": 12.0,     # output device location
    "in_term_x": 6.6,         # field terminal on input rungs (device -> card)
    "out_term_x": 10.9,       # field terminal on output rungs (card -> device)
    "symbol_half_w": 0.25,    # every symbol connects at +/- this distance
    "supply_y_offset": 0.35,  # +24V / 0V connection to the card, above rung 1
}

INPUT_DEVICES = {"PB_NO", "PB_NC", "NO", "NC", "LS_NO", "PROX", "SS"}
OUTPUT_DEVICES = {"CR", "LT", "SOL"}
# Where a device usually lives. Relay contacts and coils are in the panel, so
# their wires don't need field terminals. Override per row with "location".
PANEL_DEVICES = {"NO", "NC", "CR"}


def device_location(io: IOPoint) -> str:
    return io.location or ("PANEL" if io.device in PANEL_DEVICES else "FIELD")


def rung_y(index: int) -> float:
    return GEO["first_rung_y"] - index * GEO["rung_spacing"]


def last_rung_y() -> float:
    return rung_y(GEO["rungs_per_sheet"] - 1)


def supply_y() -> float:
    return GEO["first_rung_y"] + GEO["supply_y_offset"]


def make_address(io: IOPoint, platform: str) -> str:
    """Generate a PLC address when the I/O list leaves it blank."""
    if io.address:
        return io.address
    if platform == "siemens":
        prefix = "%I" if io.io_type == "DI" else "%Q"
        byte = io.slot * 2 + io.point // 8   # simple 16-point card assumption
        return f"{prefix}{byte}.{io.point % 8}"
    kind = "I" if io.io_type == "DI" else "O"
    return f"Local:{io.slot}:{kind}.Data.{io.point}"


# Sheet sections: where each kind of sheet starts. Title page and sheet index
# are sheets 1 and 2; the rest start at a number you can change.
SECTIONS = {"title_page": "yes", "sheet_index": "yes", "main_sheet": "yes", "main_power": "4",
            "distribution": "6", "motors": "10", "control": "30", "dc_power": "", "plc_io": "70"}


def section_starts(project: Project) -> dict[str, int]:
    sec = {**SECTIONS, **{k: v for k, v in project.sections.items() if str(v).strip()}}
    return {"motors": int(sec["motors"]), "plc_io": int(sec["plc_io"]),
            "main_power": int(sec["main_power"]), "main_sheet": sec["main_sheet"] == "yes",
            "distribution": int(sec["distribution"]),
            "title_page": sec["title_page"] == "yes", "sheet_index": sec["sheet_index"] == "yes"}


def _ladders_for(n: int) -> int:
    per = PGEO["branches_per_sheet"]
    return (n + per - 1) // per


CARD_POINTS = ("16", "8")       # PLC card sizes: one card per ladder


def build_project(project: Project, points: list[IOPoint],
                  modules: dict[int, tuple[str, int]], motors: list[Motor] = (),
                  dist: list[DistBranch] = (), control=None) -> Project:
    """Title page and index, main power, distribution, motor power sheets, then
    I/O sheets grouped by (I/O type, slot); each section starts at its own
    sheet number. Motors fed by a distribution branch get their own motor
    sheet(s), whose bus comes from that branch."""
    sec = section_starts(project)
    motors, dist = list(motors), list(dist)
    if sec["title_page"]:
        project.sheets.append(Sheet(number=1, title="TITLE PAGE", kind="title"))
    if sec["sheet_index"]:
        project.sheets.append(Sheet(number=2, title="SHEET INDEX", kind="index"))

    # Which motors hang off which bus: the main bus first, then each branch.
    fed = {t: d for d in dist for t in d.feeds}
    groups: list[tuple[DistBranch | None, list[Motor]]] = [(None, [m for m in motors
                                                                   if m.motor_tag.upper() not in fed])]
    groups += [(d, [m for m in motors if fed.get(m.motor_tag.upper()) is d]) for d in dist]
    groups = [(d, ms) for d, ms in groups if ms]
    n_ladders = ladders(project)
    per = PGEO["branches_per_sheet"]
    plan = Pager(sec["motors"], n_ladders)   # where each group's motor ladders start
    for d, ms in groups:
        first = plan.peek()
        for _ in range(_ladders_for(len(ms))):
            plan.take(per)
        if d is not None:
            d.to_sheet = first.number
    main_bus_motors = bool(groups and groups[0][0] is None)

    main_from = f"FROM SHEET {sec['main_power']}" if sec["main_sheet"] else "FROM MAIN DISCONNECT"
    if sec["main_sheet"]:
        from .main_layout import build_main_sheet
        if sec["main_power"] >= (sec["distribution"] if dist else sec["motors"]):
            raise ValueError("the main power sheet must come before the "
                             + ("distribution" if dist else "motor") + " sheets")
        to = sec["distribution"] if dist else (sec["motors"] if motors else None)
        project.sheets.append(build_main_sheet(project, sec["main_power"], to))
    if dist:
        from .dist_layout import build_dist_sheets
        pager = Pager(sec["distribution"], n_ladders)
        build_dist_sheets(project, dist, pager, main_from,
                          sec["motors"] if main_bus_motors else None)
        end = pager.next_free()
        if end > sec["motors"]:
            raise ValueError(f"the distribution sheets ({sec['distribution']} to {end - 1}) run "
                             f"into the motor sheets at {sec['motors']}; move the motor start "
                             "up on the Project tab")
        main_from = f"FROM SHEET {end - 1}"
    pager = Pager(sec["motors"], n_ladders)
    for d, ms in groups:
        src = main_from if d is None else \
            f"FROM {d.tag}, SHEET {next(s.number for s in project.sheets for f in s.feeders if f.dist is d)}"
        build_power_sheets(project, ms, pager, src)
    sheet_no = pager.next_free()
    if motors and sheet_no > sec["plc_io"]:
        raise ValueError(f"the motor sheets ({sec['motors']} to {sheet_no - 1}) run into the "
                         f"PLC/IO section at {sec['plc_io']}; move the PLC/IO start up "
                         "on the Project tab")
    if control is not None and control.sheets:
        # Transformers / 120VAC and 24VDC sheets (control.py plans them).
        from .ctrl_layout import build_control_sheets
        first = min(control.sheets)
        if motors and sheet_no > first:
            raise ValueError(f"the motor sheets ({sec['motors']} to {sheet_no - 1}) run into the "
                             f"control power sheets at {first}; move the control start on the "
                             "Sheets tab")
        if points and max(control.sheets) >= sec["plc_io"]:
            raise ValueError(f"the control power sheets ({first} to {max(control.sheets)}) run "
                             f"into the PLC/IO section at {sec['plc_io']}")
        build_control_sheets(project, control)
    pager = Pager(sec["plc_io"], n_ladders)
    from .plc_layout import fill_rack, rack_sheet, wants_rack
    rack = None
    if wants_rack(project):     # the controller and its cards, first in the PLC/IO section
        rack = rack_sheet(project, pager.take(0))
        project.sheets.append(rack)
    groups: dict[tuple[str, int], list[IOPoint]] = defaultdict(list)
    for p in points:
        p.address = make_address(p, project.platform)
        groups[(p.io_type, p.slot)].append(p)

    # Inputs first, then outputs; each in slot order. One card (8 or 16 points)
    # a ladder.
    order = sorted(groups, key=lambda k: (k[0] != "DI", k[1]))
    for key in order:
        io_type, slot = key
        catalog, size = modules.get(slot, ("", 16))
        by_card: dict[int, list[IOPoint]] = defaultdict(list)
        for p in groups[key]:
            by_card[p.point // size].append(p)
        for card in sorted(by_card):
            page = pager.take(size)
            kind = "INPUTS" if io_type == "DI" else "OUTPUTS"
            sheet = Sheet(
                number=page.number, ladder=page.ladder,
                title=f"PLC {kind} - SLOT {slot}",
                kind="io",
                io_type=io_type,
                slot=slot,
                module_catalog=catalog,
            )
            for i in range(size):
                rung = Rung(line_ref=page.base + i, y=rung_y(i))
                io = next((p for p in by_card[card] if p.point % size == i), None)
                if io:
                    rung.io = io
                    _fill_rung(rung, io, project)
                sheet.rungs.append(rung)
            project.sheets.append(sheet)
    if rack is not None:
        fill_rack(project, rack, modules)
    return project


TERM_HW = 0.04   # half width of a ladder terminal: wires stop at its edges


def _fill_rung(rung: Rung, io: IOPoint, project: Project) -> None:
    y = rung.y
    hw = GEO["symbol_half_w"]
    wire_no = project.wire_format.format(line=rung.line_ref)
    card_ref = f"SLOT{io.slot}:{io.point}"
    field = device_location(io) == "FIELD"
    loc = {"LOC": "FIELD" if field else ""}

    if io.io_type == "DI":
        # +24V rail -> input device -> [terminal] -> PLC input
        dx = GEO["in_device_x"]
        rung.symbols.append(PlacedSymbol(io.device, dx, y, io.tag, io.description, dict(loc)))
        rung.wires.append(Wire("", (GEO["left_rail_x"], y), (dx - hw, y),
                               "+24VDC", f"{io.tag}:1"))
        dev_ref, dev_x = f"{io.tag}:2", dx + hw
        strip = io.strip or project.strip_inputs
        if strip and field:
            tx, key = GEO["in_term_x"], f"T{rung.line_ref}"
            rung.wires.append(Wire(wire_no, (dev_x, y), (tx - TERM_HW, y),
                                   dev_ref, f"<{key}>", show_label=False))
            rung.wires.append(Wire(wire_no, (tx + TERM_HW, y), (GEO["module_left_x"], y),
                                   f"<{key}>", card_ref))
            rung.terminals.append(Terminal(strip, tx, y, False, wire_no, card_ref,
                                           dev_ref, key=key))
        else:
            rung.wires.append(Wire(wire_no, (dev_x, y), (GEO["module_left_x"], y),
                                   dev_ref, card_ref))
    else:
        # PLC output -> [terminal] -> output device -> 0V rail
        dx = GEO["out_device_x"]
        rung.symbols.append(PlacedSymbol(io.device, dx, y, io.tag, io.description, dict(loc)))
        dev_ref, dev_x = f"{io.tag}:A1", dx - hw
        strip = io.strip or project.strip_outputs
        if strip and field:
            tx, key = GEO["out_term_x"], f"T{rung.line_ref}"
            rung.wires.append(Wire(wire_no, (GEO["module_right_x"], y), (tx - TERM_HW, y),
                                   card_ref, f"<{key}>"))
            rung.wires.append(Wire(wire_no, (tx + TERM_HW, y), (dev_x, y),
                                   f"<{key}>", dev_ref, show_label=False))
            rung.terminals.append(Terminal(strip, tx, y, False, wire_no, card_ref,
                                           dev_ref, key=key))
        else:
            rung.wires.append(Wire(wire_no, (GEO["module_right_x"], y), (dev_x, y),
                                   card_ref, dev_ref))
        rung.wires.append(Wire("", (dx + hw, y), (GEO["right_rail_x"], y),
                               f"{io.tag}:A2", "0VDC"))
