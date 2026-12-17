"""Power sheet layout: motor list -> sheets of vertical motor branches.

Each branch hangs off a 3-phase bus across the top of the sheet:

    L1 ──●───────────
    L2 ──┼──●────────      bus
    L3 ──┼──┼──●─────
         CB / FU / MCP     protection   (TAG, rating)
         │  │  │  102L1..  wire numbers
         VFD or DOL        starter      (tag, model, HP)   - left out if NONE
         │  │  │  102T1..
         (M)               motor        (tag, HP, FLA) + ground

Column references work like AutoCAD Electrical's vertical ladder:
sheet 1 branches are 100, 101, 102, 103.
"""
from __future__ import annotations

import re

from .model import Branch, Motor, PlacedSymbol, Project, Sheet, Wire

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
    "prot_y": 8.4, "prot_half_h": 0.3,
    "drive_y": 6.4, "drive_half_h": 0.75,
    "motor_y": 3.4, "motor_conn_dy": 0.55,
}

PHASES_IN = ("L1", "L2", "L3")
PHASES_OUT = ("T1", "T2", "T3")


def phase_xs(cx: float) -> tuple[float, float, float]:
    d = PGEO["phase_spacing"]
    return (cx - d, cx, cx + d)


def _number(tag: str) -> str:
    digits = re.sub(r"\D", "", tag)
    return digits or tag


def build_power_sheets(project: Project, motors: list[Motor], first_sheet: int) -> int:
    """Add power sheets to the project. Returns the next free sheet number."""
    per = PGEO["branches_per_sheet"]
    chunks = [motors[i:i + per] for i in range(0, len(motors), per)]
    sheet_no = first_sheet
    for n, chunk in enumerate(chunks):
        sheet = Sheet(
            number=sheet_no,
            title=(f"MOTOR POWER - {chunk[0].motor_tag}" if len(chunk) == 1 else
                   f"MOTOR POWER - {chunk[0].motor_tag} TO {chunk[-1].motor_tag}"),
            kind="power",
            bus_from=("FROM MAIN DISCONNECT" if n == 0 else f"FROM SHEET {sheet_no - 1}"),
            bus_to=(f"TO SHEET {sheet_no + 1}" if n < len(chunks) - 1 else ""),
        )
        for i, motor in enumerate(chunk):
            cx = PGEO["first_branch_x"] + i * PGEO["branch_spacing"]
            branch = Branch(col_ref=sheet_no * 100 + i, x=cx, motor=motor)
            _fill_branch(branch, project)
            sheet.branches.append(branch)
        project.sheets.append(sheet)
        sheet_no += 1
    return sheet_no


PROTECTION_SYMBOL = {"CB": "CB3", "FU": "FU3", "MCP": "MCP3"}
STARTER_SYMBOL = {"VFD": "VFD", "DOL": "DOL"}     # NONE draws nothing
STARTER_PREFIX = {"VFD": "VFD", "DOL": "MS"}      # for auto tags


def _fill_branch(b: Branch, project: Project) -> None:
    m, cx = b.motor, b.x
    num = _number(m.motor_tag)
    if not m.prot_tag:
        m.prot_tag = f"{m.protection}{num}"
    if m.starter != "NONE" and not m.drive_tag:
        m.drive_tag = f"{STARTER_PREFIX[m.starter]}{num}"
    xs = phase_xs(cx)

    py, ph = PGEO["prot_y"], PGEO["prot_half_h"]
    dy, dh = PGEO["drive_y"], PGEO["drive_half_h"]
    my, mc = PGEO["motor_y"], PGEO["motor_conn_dy"]

    b.symbols.append(PlacedSymbol(PROTECTION_SYMBOL[m.protection], cx, py,
                                  m.prot_tag, "", {"RATING": m.rating}))
    if m.starter in STARTER_SYMBOL:
        b.symbols.append(PlacedSymbol(STARTER_SYMBOL[m.starter], cx, dy, m.drive_tag, "",
                                      {"MODEL": m.drive_model, "HP": f"{m.hp} HP"}))
    b.symbols.append(PlacedSymbol("MOTOR3", cx, my, m.motor_tag, m.description,
                                  {"HP": f"{m.hp} HP", "FLA": f"{m.fla} FLA",
                                   "VOLTS": f"{m.volts}V"}))

    fmt = project.power_wire_format
    for x, bus_y, p_in, p_out in zip(xs, PGEO["bus_y"], PHASES_IN, PHASES_OUT):
        # Bus tap down to the protection device (part of the bus, no number).
        b.wires.append(Wire("", (x, bus_y), (x, py + ph), f"BUS:{p_in}",
                            f"{m.prot_tag}:{p_in}"))
        if m.starter == "NONE":
            # No starter: protection feeds the motor directly.
            b.wires.append(Wire(fmt.format(line=b.col_ref, phase=p_out),
                                (x, py - ph), (x, my + mc),
                                f"{m.prot_tag}:{p_out}", f"{m.motor_tag}:{p_out}"))
            continue
        # Protection -> drive input.
        b.wires.append(Wire(fmt.format(line=b.col_ref, phase=p_in),
                            (x, py - ph), (x, dy + dh),
                            f"{m.prot_tag}:{p_out}", f"{m.drive_tag}:{p_in}"))
        # Drive output -> motor.
        b.wires.append(Wire(fmt.format(line=b.col_ref, phase=p_out),
                            (x, dy - dh), (x, my + mc),
                            f"{m.drive_tag}:{p_out}", f"{m.motor_tag}:{p_out}"))
