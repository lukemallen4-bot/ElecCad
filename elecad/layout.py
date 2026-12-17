"""Layout engine: turns an I/O list into sheets, rungs, symbols and wires.

All the drafting rules live here: sheet size, rung spacing, where devices
sit, how wire numbers and line references are assigned. Nothing in this
file knows about DXF. It only fills the model in model.py.
"""
from __future__ import annotations

from collections import defaultdict

from .model import IOPoint, Motor, PlacedSymbol, Project, Rung, Sheet, Terminal, Wire
from .power_layout import build_power_sheets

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
            "motors": "10", "plc_io": "70"}


def section_starts(project: Project) -> dict[str, int]:
    sec = {**SECTIONS, **{k: v for k, v in project.sections.items() if str(v).strip()}}
    return {"motors": int(sec["motors"]), "plc_io": int(sec["plc_io"]),
            "main_power": int(sec["main_power"]), "main_sheet": sec["main_sheet"] == "yes",
            "title_page": sec["title_page"] == "yes", "sheet_index": sec["sheet_index"] == "yes"}


def build_project(project: Project, points: list[IOPoint],
                  modules: dict[int, str], motors: list[Motor] = ()) -> Project:
    """Title page and index, then power sheets, then I/O sheets grouped by
    (I/O type, slot); each section starts at its own sheet number."""
    sec = section_starts(project)
    if sec["title_page"]:
        project.sheets.append(Sheet(number=1, title="TITLE PAGE", kind="title"))
    if sec["sheet_index"]:
        project.sheets.append(Sheet(number=2, title="SHEET INDEX", kind="index"))
    if sec["main_sheet"]:
        from .main_layout import build_main_sheet
        if sec["main_power"] >= sec["motors"]:
            raise ValueError("the main power sheet must come before the motor sheets")
        project.sheets.append(build_main_sheet(project, sec["main_power"],
                                               sec["motors"] if motors else None))
    sheet_no = build_power_sheets(project, list(motors), sec["motors"],
                                  f"FROM SHEET {sec['main_power']}" if sec["main_sheet"]
                                  else "FROM MAIN DISCONNECT")
    if motors and sheet_no > sec["plc_io"]:
        raise ValueError(f"the motor sheets ({sec['motors']} to {sheet_no - 1}) run into the "
                         f"PLC/IO section at {sec['plc_io']}; move the PLC/IO start up "
                         "on the Project tab")
    sheet_no = sec["plc_io"]
    groups: dict[tuple[str, int], list[IOPoint]] = defaultdict(list)
    for p in points:
        p.address = make_address(p, project.platform)
        groups[(p.io_type, p.slot)].append(p)

    # Inputs first, then outputs; each in slot order.
    order = sorted(groups, key=lambda k: (k[0] != "DI", k[1]))
    per = GEO["rungs_per_sheet"]
    for key in order:
        io_type, slot = key
        pts = sorted(groups[key], key=lambda p: p.point)
        for start in range(0, len(pts), per):
            chunk = pts[start:start + per]
            kind = "INPUTS" if io_type == "DI" else "OUTPUTS"
            sheet = Sheet(
                number=sheet_no,
                title=f"PLC {kind} - SLOT {slot}",
                kind="io",
                io_type=io_type,
                slot=slot,
                module_catalog=modules.get(slot, ""),
            )
            for i in range(per):
                line_ref = sheet_no * 100 + i
                rung = Rung(line_ref=line_ref, y=rung_y(i))
                io = next((p for p in chunk if p.point % per == i), None)
                if io:
                    rung.io = io
                    _fill_rung(rung, io, project)
                sheet.rungs.append(rung)
            project.sheets.append(sheet)
            sheet_no += 1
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
