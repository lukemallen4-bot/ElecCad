"""Power sheet layout: motor list -> sheets of vertical motor branches.

Each branch hangs off a 3-phase bus across the top of the sheet:

    L1 ──●───────────
    L2 ──┼──●────────      bus
    L3 ──┼──┼──●─────
         CB / FU / MCP     protection   (TAG, rating)
         │  │  │  102L1..  wire numbers
         DISC              field disconnect (optional)
         │  │  │  102D1..
         VFD or DOL        starter      (tag, model, HP)   - left out if NONE
         │  │  │  102T1..
         (M)               motor        (tag, HP, FLA) + ground

Column references work like AutoCAD Electrical's vertical ladder:
sheet 1 branches are 100, 101, 102, 103.
"""
from __future__ import annotations

import re

from .model import Branch, Motor, PlacedSymbol, Project, Sheet, Terminal, Wire
from .pages import Pager, link

PGEO = {
    "branches_per_sheet": 4,
    "first_branch_x": 3.0,
    "branch_spacing": 3.25,
    "phase_spacing": 0.25,      # distance between L1, L2, L3 in a branch
    "bus_y": (9.75, 9.55, 9.35),
    "bus_left_x": 1.5,
    "bus_right_x": 14.8,
    "col_ref_y": 10.1,
    # Each symbol's center y; its connections are at center +/- half height.
    # Every branch keeps the same slots, so devices line up across a sheet
    # whether or not a branch has a disconnect or starter.
    "prot_y": 8.75, "prot_half_h": 0.3,
    "disc_y": 7.6, "disc_half_h": 0.3,
    "drive_y": 6.0, "drive_half_h": 0.75,
    "motor_y": 3.0, "motor_conn_dy": 0.55,
    "term_gap": 0.12,           # terminal distance from the panel-side device
    "term_half": 0.035,         # half height of a power terminal
}

def vbus_transform(project: Project):
    """For a vertical bus: maps the branch layout (bus across the top, branches
    down) onto the sheet with the bus down the left and branches across.
    (x, y) -> (x0 + bus_y - y, y0 - (x - first_branch_x)): a mirror, so L1
    stays on the outside (leftmost bus line, top line of each branch).
    None for the usual horizontal bus."""
    if getattr(project, "power_bus", "horizontal") != "vertical":
        return None
    from .cover import area_for
    from .pages import LADDER
    ax0, _, _, ay1 = LADDER["area"] or area_for(project)
    x0, y0 = ax0 + 0.75, ay1 - 0.95
    bus0, first = PGEO["bus_y"][0], PGEO["first_branch_x"]
    return lambda x, y: (x0 + (bus0 - y), y0 - (x - first))


PHASES_IN = ("L1", "L2", "L3")
PHASES_OUT = ("T1", "T2", "T3")


def phase_xs(cx: float) -> tuple[float, float, float]:
    d = PGEO["phase_spacing"]
    return (cx - d, cx, cx + d)


def _number(tag: str) -> str:
    digits = re.sub(r"\D", "", tag)
    return digits or tag


def build_power_sheets(project: Project, motors: list[Motor], pager: Pager,
                       fed_from: str = "FROM MAIN DISCONNECT") -> None:
    """Add power ladders to the project, each on the pager's next ladder."""
    per = PGEO["branches_per_sheet"]
    chunks = [motors[i:i + per] for i in range(0, len(motors), per)]
    prev = None
    for n, chunk in enumerate(chunks):
        page = pager.take(per)
        what = "POWER SUPPLIES" if all(m.starter == "PWS" for m in chunk) else "MOTOR POWER"
        sheet = Sheet(
            number=page.number, ladder=page.ladder,
            title=(f"{what} - {chunk[0].motor_tag}" if len(chunk) == 1 else
                   f"{what} - {chunk[0].motor_tag} TO {chunk[-1].motor_tag}"),
            kind="power",
            bus_from=(fed_from if prev is None else link(page, prev, prev.base + per - 1, "FROM")),
        )
        if prev is not None:
            last = project.sheets[-1]
            last.bus_to = link(prev, page, page.base, "TO")
        for i, motor in enumerate(chunk):
            cx = PGEO["first_branch_x"] + i * PGEO["branch_spacing"]
            branch = Branch(col_ref=page.base + i, x=cx, motor=motor)
            _fill_branch(branch, project)
            sheet.branches.append(branch)
        project.sheets.append(sheet)
        prev = page


PROTECTION_SYMBOL = {"CB": "CB3", "FU": "FU3", "MCP": "MCP3"}   # NONE draws nothing
STARTER_SYMBOL = {"VFD": "VFD", "DOL": "DOL"}     # NONE draws nothing
STARTER_PREFIX = {"VFD": "VFD", "DOL": "MS"}      # for auto tags


def _fill_branch(b: Branch, project: Project) -> None:
    """Build the branch as a chain of devices, top to bottom, then wire it.

    Each link is (symbol, tag, center_y, half_height, attributes). Wires run
    from the bottom of each link to the top of the next. To add a new kind of
    device (line reactor, contactor, etc.), add one link here.
    """
    m, cx = b.motor, b.x
    num = _number(m.motor_tag)
    pws = m.starter == "PWS"     # a 3-phase power supply: the last device, no motor
    if m.protection in PROTECTION_SYMBOL and not m.prot_tag:
        m.prot_tag = f"{m.protection}{num}"
    if m.starter in STARTER_SYMBOL and not m.drive_tag:
        m.drive_tag = f"{STARTER_PREFIX[m.starter]}{num}"
    if m.disc_tag == "AUTO":
        m.disc_tag = f"DS{num}"

    # Where each device is mounted decides where terminals go.
    locs = {"BUS": "PANEL", m.motor_tag: m.starter_loc if pws else "FIELD"}
    chain = []
    if m.protection in PROTECTION_SYMBOL:
        locs[m.prot_tag] = "PANEL"
        chain.append((PROTECTION_SYMBOL[m.protection], m.prot_tag, PGEO["prot_y"],
                      PGEO["prot_half_h"], {"RATING": m.rating}))
    if m.disc_tag:
        chain.append(("DISC3", m.disc_tag, PGEO["disc_y"], PGEO["disc_half_h"],
                      {"RATING": m.disc_rating}))
        locs[m.disc_tag] = "FIELD"
    if m.starter in STARTER_SYMBOL:
        chain.append((STARTER_SYMBOL[m.starter], m.drive_tag, PGEO["drive_y"],
                      PGEO["drive_half_h"], {"MODEL": m.drive_model, "HP": f"{m.hp} HP"}))
        locs[m.drive_tag] = m.starter_loc

    for sym, tag, y, _, attrs in chain:
        b.symbols.append(PlacedSymbol(sym, cx, y, tag, "", attrs))
    for sym in b.symbols:
        if locs.get(sym.tag) == "FIELD":
            sym.attrs["LOC"] = "FIELD"
    strip = m.strip or project.strip_power
    if pws:
        attrs = {"OUTPUT": m.ps_output.upper(), "FLA": f"{m.fla} FLA" if m.fla else "",
                 "MODEL": m.drive_model}
        if m.starter_loc == "FIELD":
            attrs["LOC"] = "FIELD"
        b.symbols.append(PlacedSymbol("PS3", cx, PGEO["drive_y"], m.motor_tag, m.description, attrs))
        last = ("PS3", m.motor_tag, PGEO["drive_y"] + PGEO["drive_half_h"], 0.0)
    else:
        b.symbols.append(PlacedSymbol("MOTOR3", cx, PGEO["motor_y"], m.motor_tag,
                                      m.description,
                                      {"HP": f"{m.hp} HP", "FLA": f"{m.fla} FLA",
                                       "VOLTS": f"{m.volts}V", "LOC": "FIELD"}))
        last = ("MOTOR3", m.motor_tag, PGEO["motor_y"] + PGEO["motor_conn_dy"], 0.0)

    # Wire number suffix per segment: into the motor = T, out of the
    # protection = L, out of the disconnect = D.
    fmt = project.power_wire_format
    for i, (x, bus_y) in enumerate(zip(phase_xs(cx), PGEO["bus_y"])):
        n = i + 1
        stops = [("BUS", "BUS", bus_y, 0.0)] + [(sym, tag, y, h) for sym, tag, y, h, _ in chain]
        stops.append(last)
        for (sym_a, tag_a, ya, ha), (sym_b, tag_b, yb, hb) in zip(stops, stops[1:]):
            if sym_b == "MOTOR3":
                suffix = "T"
            elif sym_a == "DISC3":
                suffix = "D"
            else:
                suffix = "L"
            to_term = f"T{n}" if sym_b == "MOTOR3" else f"L{n}"
            top, bottom = ya - ha, yb + hb
            from_ref, to_ref = f"{tag_a}:{'L' if sym_a == 'BUS' else 'T'}{n}", f"{tag_b}:{to_term}"
            if sym_a == "BUS" and sym_b in PROTECTION_SYMBOL.values():
                # the tap off the bus into the branch protection: no wire number
                b.wires.append(Wire("", (x, top), (x, bottom), from_ref, to_ref))
                continue
            number = fmt.format(line=b.col_ref, phase=f"{suffix}{n}")
            if not (strip and locs[tag_a] != locs[tag_b]):
                b.wires.append(Wire(number, (x, top), (x, bottom), from_ref, to_ref))
                continue
            # Wire crosses panel <-> field: a terminal near the panel-side device,
            # and the wire becomes two wires that land on the terminal's
            # connection points.
            key = f"T{number}"
            if locs[tag_a] == "PANEL":
                ty = top - PGEO["term_gap"]
                panel, field_ref = from_ref, to_ref
            else:
                ty = bottom + PGEO["term_gap"]
                panel, field_ref = to_ref, from_ref
            th = PGEO["term_half"]
            upper = Wire(number, (x, top), (x, ty + th), from_ref, f"<{key}>")
            lower = Wire(number, (x, ty - th), (x, bottom), f"<{key}>", to_ref)
            # Label only the longer half, so the number stays clear of the terminal.
            short = upper if (top - ty) < (ty - bottom) else lower
            short.show_label = False
            b.wires += [upper, lower]
            b.terminals.append(Terminal(strip, x, ty, True, number, panel, field_ref,
                                        key=key))
    # Number terminals stretch by stretch (L1-L3, then D1-D3, then T1-T3).
    b.terminals.sort(key=lambda t: (-t.y, t.x))
