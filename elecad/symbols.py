"""Symbol library, defined as DXF block definitions.

Each symbol is drawn centered on the rung at (0, 0) and connects at
x = -0.25 and x = +0.25, so the layout engine can treat every device the
same way. Each block carries attributes named like AutoCAD Electrical's
(TAG1, DESC1, DESC2), so they're easy to edit with ATTEDIT or the
Enhanced Attribute Editor.

To add a symbol: write a draw function and add it to SYMBOLS (ladder devices)
or POWER_SYMBOLS (3-phase devices, which define their own attributes).
"""
from __future__ import annotations

from ezdxf.enums import TextEntityAlignment

from . import ace

HW = 0.25          # connection half-width
TXT_H = 0.07       # attribute text height


def _leads(blk, inner: float) -> None:
    blk.add_line((-HW, 0), (-inner, 0))
    blk.add_line((inner, 0), (HW, 0))


def _terminals(blk) -> None:
    """Two small circles used by pushbuttons, limit and selector switches."""
    _leads(blk, 0.1)
    blk.add_circle((-0.075, 0), 0.025)
    blk.add_circle((0.075, 0), 0.025)


def draw_no(blk):
    _leads(blk, 0.05)
    blk.add_line((-0.05, -0.1), (-0.05, 0.1))
    blk.add_line((0.05, -0.1), (0.05, 0.1))


def draw_nc(blk):
    draw_no(blk)
    blk.add_line((-0.1, -0.12), (0.1, 0.12))


def draw_pb_no(blk):
    _terminals(blk)
    blk.add_line((-0.12, 0.09), (0.12, 0.09))      # contact bar above
    blk.add_line((0, 0.09), (0, 0.19))              # plunger
    blk.add_line((-0.05, 0.19), (0.05, 0.19))       # button cap


def draw_pb_nc(blk):
    _terminals(blk)
    blk.add_line((-0.12, -0.035), (0.12, -0.035))   # contact bar under
    blk.add_line((0, -0.035), (0, 0.19))
    blk.add_line((-0.05, 0.19), (0.05, 0.19))


def draw_ls_no(blk):
    _terminals(blk)
    blk.add_line((-0.06, 0.02), (0.1, 0.1))         # lever
    blk.add_line((0.1, 0.1), (0.06, 0.15))          # actuator wedge
    blk.add_line((0.06, 0.15), (0.14, 0.15))


def draw_prox(blk):
    draw_no(blk)
    blk.add_lwpolyline([(0, 0.17), (0.17, 0), (0, -0.17), (-0.17, 0)], close=True)


def draw_ss(blk):
    _terminals(blk)
    blk.add_line((-0.06, 0.02), (0.075, 0.1))       # selector blade
    blk.add_line((0.0, 0.14), (0.0, 0.2))
    blk.add_line((-0.05, 0.2), (0.05, 0.2))


def draw_cr(blk):
    _leads(blk, 0.12)
    blk.add_circle((0, 0), 0.12)


def draw_lt(blk):
    _leads(blk, 0.12)
    blk.add_circle((0, 0), 0.12)
    d = 0.085
    blk.add_line((-d, -d), (d, d))
    blk.add_line((-d, d), (d, -d))


def draw_sol(blk):
    _leads(blk, 0.12)
    blk.add_lwpolyline([(-0.12, -0.08), (0.12, -0.08), (0.12, 0.08), (-0.12, 0.08)],
                       close=True)
    blk.add_line((-0.12, -0.08), (0.12, 0.08))


SYMBOLS = {
    "NO": draw_no,
    "NC": draw_nc,
    "PB_NO": draw_pb_no,
    "PB_NC": draw_pb_nc,
    "LS_NO": draw_ls_no,
    "PROX": draw_prox,
    "SS": draw_ss,
    "CR": draw_cr,
    "LT": draw_lt,
    "SOL": draw_sol,
}


# ---- Power symbols ------------------------------------------------------
# Drawn vertically. Phases sit at x = -0.25, 0, +0.25 (see power_layout.py).
# Each draws its own attribute definitions.
PX = (-0.25, 0.0, 0.25)
PX2 = (-0.125, 0.125)        # 2-pole (single-phase) devices on the main power sheet


def _tie(blk, xs, y, left=0.01, right=0.11):
    """Mechanical tie between poles, drawn as dashes so it shows in any viewer."""
    if len(xs) < 2:
        return                     # a single pole has nothing to tie
    x, end = xs[0] + left, xs[-1] + right
    while x < end:
        blk.add_line((x, y), (min(x + 0.035, end), y))
        x += 0.06


def _attdef(blk, tag, x, y, h=TXT_H, align=TextEntityAlignment.LEFT):
    a = blk.add_attdef(tag, (x, y), dxfattribs={"height": h})
    a.set_placement((x, y), align=align)


def draw_cb3(blk, xs=PX):
    """3-pole circuit breaker, connections at y = +/-0.3."""
    for x in xs:
        blk.add_line((x, 0.3), (x, 0.12))
        blk.add_arc((x - 0.02, 0), 0.12, -80, 80)        # breaker curve
        blk.add_line((x, -0.12), (x, -0.3))
    _tie(blk, xs, 0.0)
    _attdef(blk, "TAG1", -0.4, 0.05, align=TextEntityAlignment.BOTTOM_RIGHT)
    _attdef(blk, "RATING", -0.4, -0.05, align=TextEntityAlignment.TOP_RIGHT)
    _attdef(blk, "XREF", -0.4, -0.16, h=0.06, align=TextEntityAlignment.TOP_RIGHT)


def draw_mcp3(blk):
    """3-pole motor circuit protector (magnetic-only), connections at y = +/-0.3.

    Drawn as a breaker with a magnetic trip element (small box) on each pole,
    which sets it apart from a thermal-magnetic CB at a glance.
    """
    for x in PX:
        blk.add_line((x, 0.3), (x, 0.2))
        blk.add_arc((x - 0.02, 0.08), 0.12, -80, 80)
        blk.add_line((x, -0.04), (x, -0.1))
        blk.add_lwpolyline([(x - 0.035, -0.1), (x + 0.035, -0.1), (x + 0.035, -0.2),
                            (x - 0.035, -0.2)], close=True)
        blk.add_line((x, -0.2), (x, -0.3))
    x = -0.24
    while x < 0.36:
        blk.add_line((x, 0.08), (min(x + 0.035, 0.36), 0.08))
        x += 0.06
    _attdef(blk, "TAG1", -0.4, 0.05, align=TextEntityAlignment.BOTTOM_RIGHT)
    _attdef(blk, "RATING", -0.4, -0.05, align=TextEntityAlignment.TOP_RIGHT)
    _attdef(blk, "XREF", -0.4, -0.16, h=0.06, align=TextEntityAlignment.TOP_RIGHT)


def draw_disc3(blk, field: bool = True, xs=PX):
    """3-pole field disconnect (safety switch), connections at y = +/-0.3.

    Open blades with a mechanical tie, inside a dashed box marked FIELD to
    show it's mounted out at the motor, not in the panel. The main
    disconnect (MDISC3) is the same switch without the FIELD box.
    """
    for x in xs:
        blk.add_line((x, 0.3), (x, 0.1))
        blk.add_circle((x, 0.1), 0.018)
        blk.add_line((x, -0.1), (x + 0.09, 0.08))      # open blade
        blk.add_line((x, -0.1), (x, -0.3))
    _tie(blk, xs, 0.0, left=0.05)
    if not field:
        _attdef(blk, "TAG1", -0.4, 0.05, h=0.09, align=TextEntityAlignment.BOTTOM_RIGHT)
        _attdef(blk, "RATING", -0.4, -0.05, align=TextEntityAlignment.TOP_RIGHT)
        _attdef(blk, "XREF", -0.4, -0.16, h=0.06, align=TextEntityAlignment.TOP_RIGHT)
        return
    # Dashed enclosure, drawn as segments so it shows in any viewer.
    box = [(-0.36, -0.2), (0.42, -0.2), (0.42, 0.2), (-0.36, 0.2), (-0.36, -0.2)]
    for (x0, y0), (x1, y1) in zip(box, box[1:]):
        length = abs(x1 - x0) + abs(y1 - y0)
        steps = int(length / 0.06)
        for k in range(0, steps, 1):
            t0, t1 = k / steps, min((k + 0.55) / steps, 1)
            blk.add_line((x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0),
                         (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1))
    blk.add_text("FIELD", height=0.05).set_placement(
        (0.46, -0.17), align=TextEntityAlignment.BOTTOM_LEFT)
    _attdef(blk, "TAG1", -0.42, 0.05, align=TextEntityAlignment.BOTTOM_RIGHT)
    _attdef(blk, "RATING", -0.42, -0.05, align=TextEntityAlignment.TOP_RIGHT)
    _attdef(blk, "XREF", -0.42, -0.16, h=0.06, align=TextEntityAlignment.TOP_RIGHT)


def draw_fu3(blk, xs=PX):
    """3 fuses, connections at y = +/-0.3."""
    for x in xs:
        blk.add_line((x, 0.3), (x, -0.3))
        blk.add_lwpolyline([(x - 0.04, -0.13), (x + 0.04, -0.13), (x + 0.04, 0.13),
                            (x - 0.04, 0.13)], close=True)
    _attdef(blk, "TAG1", -0.4, 0.05, align=TextEntityAlignment.BOTTOM_RIGHT)
    _attdef(blk, "RATING", -0.4, -0.05, align=TextEntityAlignment.TOP_RIGHT)
    _attdef(blk, "XREF", -0.4, -0.16, h=0.06, align=TextEntityAlignment.TOP_RIGHT)


def draw_src3(blk, xs=PX, names=("L1", "L2", "L3")):
    """Incoming power: the supply connections (L1-L3, or L1-N / L1-L2 for
    single phase) that the main disconnect's line wires start from, and a
    ground connection beside them."""
    for x, name in zip(xs, names):
        blk.add_circle((x, 0.06), 0.035)
        blk.add_line((x, 0.0), (x, 0.025))
        blk.add_text(name, height=0.07).set_placement(
            (x, 0.13), align=TextEntityAlignment.BOTTOM_CENTER)
    blk.add_circle((0.55, 0.06), 0.035)
    blk.add_text("PE", height=0.07).set_placement((0.55, 0.13), align=TextEntityAlignment.BOTTOM_CENTER)
    blk.add_line((0.55, 0.025), (0.55, -0.15))
    _ground(blk, 0.55, -0.15)
    _attdef(blk, "TAG1", -0.4, 0.06, h=0.09, align=TextEntityAlignment.MIDDLE_RIGHT)


def draw_dest(blk, xs=PX):
    """Where a distribution branch goes: an arrow on each pole (wire comes in
    from above at y = 0), with the destination, description and load under it."""
    for x in xs:
        blk.add_line((x, 0.0), (x, -0.08))
        blk.add_lwpolyline([(x - 0.045, -0.08), (x + 0.045, -0.08), (x, -0.17)], close=True)
    _attdef(blk, "DEST", 0, -0.36, h=0.08, align=TextEntityAlignment.TOP_CENTER)
    _attdef(blk, "DESC1", 0, -0.5, align=TextEntityAlignment.TOP_CENTER)
    _attdef(blk, "DESC2", 0, -0.62, align=TextEntityAlignment.TOP_CENTER)
    _attdef(blk, "AMPS", 0, -0.74, h=0.06, align=TextEntityAlignment.TOP_CENTER)


def _ground(blk, x, y):
    for w, dy in ((0.1, 0), (0.065, -0.04), (0.03, -0.08)):
        blk.add_line((x - w, y + dy), (x + w, y + dy))


def _box3(label: str, ground: bool, xs=PX):
    """A 3-phase (or 2-pole) device drawn as a box with its name in it: leads
    in at the top (y = +0.55), and a ground lead out the right side if it has one."""
    def draw(blk):
        blk.add_lwpolyline([(-0.45, -0.35), (0.45, -0.35), (0.45, 0.35), (-0.45, 0.35)], close=True)
        for x in xs:
            blk.add_line((x, 0.55), (x, 0.35))
        if label:
            blk.add_text(label, height=0.1).set_placement((0, 0.08), align=TextEntityAlignment.MIDDLE_CENTER)
        if ground:
            blk.add_line((0.45, -0.2), (0.62, -0.2))
            blk.add_line((0.62, -0.2), (0.62, -0.3))
            _ground(blk, 0.62, -0.3)
        _attdef(blk, "TAG1", -0.52, 0.18, h=0.09, align=TextEntityAlignment.MIDDLE_RIGHT)
        _attdef(blk, "RATING", -0.52, 0.04, align=TextEntityAlignment.MIDDLE_RIGHT)
        _attdef(blk, "MODEL", 0, -0.14, h=0.06, align=TextEntityAlignment.MIDDLE_CENTER)
        _attdef(blk, "DESC1", 0, -0.48, align=TextEntityAlignment.MIDDLE_CENTER)
        _attdef(blk, "DESC2", 0, -0.6, align=TextEntityAlignment.MIDDLE_CENTER)
    return draw


def draw_vfd(blk):
    """Drive box: L1-L3 in at y=+0.75, T1-T3 out at y=-0.75."""
    blk.add_lwpolyline([(-0.5, -0.6), (0.5, -0.6), (0.5, 0.6), (-0.5, 0.6)], close=True)
    for x, li, ti in zip(PX, ("L1", "L2", "L3"), ("T1", "T2", "T3")):
        blk.add_line((x, 0.75), (x, 0.6))
        blk.add_line((x, -0.6), (x, -0.75))
        blk.add_text(li, height=0.055).set_placement(
            (x, 0.53), align=TextEntityAlignment.TOP_CENTER)
        blk.add_text(ti, height=0.055).set_placement(
            (x, -0.53), align=TextEntityAlignment.BOTTOM_CENTER)
    _attdef(blk, "TAG1", 0, 0.12, h=0.1, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "MODEL", 0, -0.04, h=0.06, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "HP", 0, -0.17, h=0.06, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "XREF", 0, -0.32, h=0.055, align=TextEntityAlignment.MIDDLE_CENTER)


def draw_dol(blk):
    """Across-the-line starter: contactor (3 NO) over overload heaters.

    Same footprint and connections as the VFD (y = +/-0.75), so either
    can sit in the branch without moving anything else.
    """
    blk.add_lwpolyline([(-0.5, -0.6), (0.5, -0.6), (0.5, 0.6), (-0.5, 0.6)], close=True)
    for x in PX:
        blk.add_line((x, 0.75), (x, 0.42))
        blk.add_line((x - 0.05, 0.42), (x + 0.05, 0.42))      # contactor NO contact
        blk.add_line((x - 0.05, 0.34), (x + 0.05, 0.34))
        blk.add_line((x, 0.34), (x, -0.22))
        # overload heater element (zig-zag)
        pts = [(x, -0.22), (x + 0.04, -0.26), (x - 0.04, -0.32), (x + 0.04, -0.38),
               (x - 0.04, -0.44), (x, -0.48)]
        blk.add_lwpolyline(pts)
        blk.add_line((x, -0.48), (x, -0.75))
    _attdef(blk, "TAG1", -0.56, 0.38, h=0.1, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "MODEL", -0.56, 0.22, h=0.06, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "HP", -0.56, 0.1, h=0.06, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "XREF", -0.56, -0.04, h=0.06, align=TextEntityAlignment.MIDDLE_RIGHT)
    blk.add_text("OL", height=0.06).set_placement(
        (-0.56, -0.35), align=TextEntityAlignment.MIDDLE_RIGHT)


def draw_motor3(blk):
    """3-phase motor with ground, leads connect at y = +0.55."""
    blk.add_circle((0, 0), 0.3)
    blk.add_text("M", height=0.14).set_placement(
        (0, 0.03), align=TextEntityAlignment.MIDDLE_CENTER)
    blk.add_text("3~", height=0.07).set_placement(
        (0, -0.13), align=TextEntityAlignment.MIDDLE_CENTER)
    for x, (ex, ey) in zip(PX, ((-0.2, 0.224), (0, 0.3), (0.2, 0.224))):
        blk.add_line((x, 0.55), (x, 0.4))
        blk.add_line((x, 0.4), (ex, ey))
    # Ground: lead out the right side to a ground symbol.
    blk.add_line((0.3, 0), (0.5, 0))
    blk.add_line((0.5, 0), (0.5, -0.12))
    for w, y in ((0.1, -0.12), (0.065, -0.16), (0.03, -0.2)):
        blk.add_line((0.5 - w, y), (0.5 + w, y))
    _attdef(blk, "TAG1", -0.4, 0.12, h=0.09, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "HP", -0.4, -0.01, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "FLA", -0.4, -0.12, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "VOLTS", -0.4, -0.23, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "DESC1", 0, -0.42, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "DESC2", 0, -0.54, align=TextEntityAlignment.MIDDLE_CENTER)


# ---- Control power ----------------------------------------------------------

def draw_xfmr1(blk):
    """Single-phase control transformer: H1 / H2 in at the top (y = +0.45),
    X1 / X2 out at the bottom (y = -0.45), on the 2-pole spacing (PX2)."""
    r = 0.03125
    for k in range(4):
        cx = -0.09375 + k * 2 * r
        blk.add_arc((cx, 0.1), r, 180, 360)          # primary winding
        blk.add_arc((cx, -0.1), r, 0, 180)           # secondary winding
    blk.add_line((-0.16, 0.025), (0.16, 0.025))      # core
    blk.add_line((-0.16, -0.025), (0.16, -0.025))
    for x, h, xx in ((-0.125, "H1", "X1"), (0.125, "H2", "X2")):
        blk.add_line((x, 0.45), (x, 0.1))
        blk.add_line((x, -0.1), (x, -0.45))
        side = TextEntityAlignment.MIDDLE_RIGHT if x < 0 else TextEntityAlignment.MIDDLE_LEFT
        dx = -0.03 if x < 0 else 0.03
        blk.add_text(h, height=0.05).set_placement((x + dx, 0.3), align=side)
        blk.add_text(xx, height=0.05).set_placement((x + dx, -0.3), align=side)
    _attdef(blk, "TAG1", -0.32, 0.12, h=0.09, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "RATING", -0.32, -0.01, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "VOLTS", -0.32, -0.13, h=0.06, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "MODEL", -0.32, -0.24, h=0.06, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "DESC1", 0.3, 0.06, h=0.06, align=TextEntityAlignment.MIDDLE_LEFT)
    _attdef(blk, "DESC2", 0.3, -0.06, h=0.06, align=TextEntityAlignment.MIDDLE_LEFT)


def draw_ps(blk):
    """DC power supply on a 120VAC rung: L in on the left (x = -0.9), N out on
    the right (x = +0.9), ground terminal and DC OK contact on the box, and
    its input / output / size written inside. Its DC side is drawn on the
    24VDC sheet."""
    blk.add_lwpolyline([(-0.75, -0.25), (0.75, -0.25), (0.75, 0.25), (-0.75, 0.25)], close=True)
    blk.add_line((-0.9, 0), (-0.71, 0))
    blk.add_circle((-0.68, 0), 0.03)
    blk.add_text("L", height=0.045).set_placement((-0.68, 0.05), align=TextEntityAlignment.BOTTOM_CENTER)
    blk.add_line((0.71, 0), (0.9, 0))
    blk.add_circle((0.68, 0), 0.03)
    blk.add_text("N", height=0.045).set_placement((0.68, 0.05), align=TextEntityAlignment.BOTTOM_CENTER)
    # ground terminal, lead out the bottom to a ground symbol
    blk.add_circle((-0.68, -0.16), 0.03)
    blk.add_text("GND", height=0.045).set_placement((-0.63, -0.16), align=TextEntityAlignment.MIDDLE_LEFT)
    blk.add_line((-0.68, -0.19), (-0.68, -0.33))
    _ground(blk, -0.68, -0.33)
    # DC OK contact (normally open)
    blk.add_line((0.5, -0.21), (0.5, -0.13)); blk.add_line((0.56, -0.21), (0.56, -0.13))
    blk.add_line((0.43, -0.17), (0.5, -0.17)); blk.add_line((0.56, -0.17), (0.63, -0.17))
    blk.add_text("DCOK", height=0.045).set_placement((0.4, -0.17), align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "TAG1", 0, 0.33, h=0.09, align=TextEntityAlignment.BOTTOM_CENTER)
    _attdef(blk, "MODEL", 0, 0.12, h=0.06, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "SPEC", 0, -0.01, h=0.05, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "RATING", 0.97, 0.1, align=TextEntityAlignment.LEFT)
    _attdef(blk, "DESC1", 0, -0.45, h=0.06, align=TextEntityAlignment.TOP_CENTER)
    _attdef(blk, "XREF", 0.97, -0.14, h=0.055, align=TextEntityAlignment.TOP_LEFT)


def draw_ps3(blk):
    """3-phase power supply on a power branch (e.g. an MDR conveyor supply):
    L1-L3 in at the top (y = +0.75) through its internal disconnect, ground
    lead out the right side, PS OK contact and DC OUT along the bottom."""
    blk.add_lwpolyline([(-0.55, -0.6), (0.55, -0.6), (0.55, 0.6), (-0.55, 0.6)], close=True)
    for x, name in zip(PX, ("L1", "L2", "L3")):
        blk.add_line((x, 0.75), (x, 0.54))
        blk.add_circle((x, 0.5), 0.04)
        blk.add_text(name, height=0.045).set_placement((x + 0.05, 0.53), align=TextEntityAlignment.BOTTOM_LEFT)
        blk.add_line((x, 0.46), (x, 0.38))             # internal disconnect, open
        blk.add_line((x - 0.03, 0.38), (x + 0.03, 0.38))
        blk.add_line((x, 0.18), (x + 0.08, 0.36))
        blk.add_line((x, 0.18), (x, 0.12))
    for i in range(6):                                  # the disconnect's operating link
        x0 = PX[0] + 0.04 + i * 0.09
        blk.add_line((x0, 0.27), (x0 + 0.05, 0.27))
    blk.add_text("INT. DISC.", height=0.045).set_placement((0.1, 0.0), align=TextEntityAlignment.MIDDLE_CENTER)
    # ground: lead out the right side
    blk.add_line((0.55, 0.3), (0.72, 0.3))
    blk.add_line((0.72, 0.3), (0.72, 0.2))
    _ground(blk, 0.72, 0.2)
    blk.add_text("GND", height=0.045).set_placement((0.5, 0.3), align=TextEntityAlignment.MIDDLE_RIGHT)
    # PS OK contact (normally open) and DC OUT, along the bottom
    blk.add_line((-0.13, -0.5), (-0.13, -0.42)); blk.add_line((-0.07, -0.5), (-0.07, -0.42))
    blk.add_line((-0.21, -0.46), (-0.13, -0.46)); blk.add_line((-0.07, -0.46), (0.01, -0.46))
    blk.add_text("PS OK", height=0.045).set_placement((-0.1, -0.38), align=TextEntityAlignment.BOTTOM_CENTER)
    blk.add_circle((0.4, -0.46), 0.04)
    blk.add_text("DC OUT", height=0.045).set_placement((0.4, -0.4), align=TextEntityAlignment.BOTTOM_CENTER)
    _attdef(blk, "TAG1", -0.62, 0.3, h=0.09, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "OUTPUT", -0.62, 0.16, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "FLA", -0.62, 0.03, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "MODEL", 0.15, -0.14, h=0.06, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "DESC1", 0, -0.7, align=TextEntityAlignment.MIDDLE_CENTER)
    _attdef(blk, "DESC2", 0, -0.82, align=TextEntityAlignment.MIDDLE_CENTER)


def draw_psdc(blk):
    """A power supply's DC output, on its 24VDC sheet: + and - out at the
    bottom (x = -/+0.25, y = -0.45). Same tag as the supply on the 120VAC sheet."""
    blk.add_lwpolyline([(-0.55, -0.3), (0.55, -0.3), (0.55, 0.3), (-0.55, 0.3)], close=True)
    blk.add_line((-0.55, -0.3), (0.55, 0.3))
    blk.add_text("~", height=0.1).set_placement((-0.32, 0.12), align=TextEntityAlignment.MIDDLE_CENTER)
    blk.add_text("=", height=0.1).set_placement((0.32, -0.12), align=TextEntityAlignment.MIDDLE_CENTER)
    for x, pin in ((-0.25, "+"), (0.25, "-")):
        blk.add_line((x, -0.3), (x, -0.45))
        blk.add_text(pin, height=0.07).set_placement((x + 0.04, -0.33), align=TextEntityAlignment.TOP_LEFT)
    _attdef(blk, "TAG1", -0.62, 0.16, h=0.09, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "RATING", -0.62, 0.02, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "MODEL", -0.62, -0.1, h=0.06, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "XREF", -0.62, -0.21, h=0.055, align=TextEntityAlignment.MIDDLE_RIGHT)
    _attdef(blk, "DESC1", 0.62, 0.06, h=0.06, align=TextEntityAlignment.MIDDLE_LEFT)


def draw_gnd(blk):
    """Ground (bond to PE): the wire comes in from the left at (0, 0)."""
    blk.add_line((0, 0), (0.1, 0))
    blk.add_line((0.1, 0), (0.1, -0.08))
    _ground(blk, 0.1, -0.08)


def draw_feed(blk, xs=PX2, names=("L1", "L2")):
    """Power coming in from another sheet: a small circle on each conductor,
    its name above, the wire leaving downward from (x, 0)."""
    for x, name in zip(xs, names):
        blk.add_circle((x, 0.035), 0.035)
        blk.add_text(name, height=0.06).set_placement((x, 0.1), align=TextEntityAlignment.BOTTOM_CENTER)
    _attdef(blk, "SOURCE", xs[-1] + 0.12, 0.035, h=0.08, align=TextEntityAlignment.MIDDLE_LEFT)


# ---- PLC card points --------------------------------------------------------
# Each I/O point on the card (and its COM / VDC supply) is its own small block,
# so the wire lands on a real connection point and TERM01 carries the point
# number, the way a PLC module symbol does in AutoCAD Electrical.

def draw_plc_in(blk):
    """Input point on the card's left edge: wire comes in from the left."""
    blk.add_circle((0, 0), 0.04)
    _attdef(blk, "TERM01", 0.1, 0, align=TextEntityAlignment.MIDDLE_LEFT)


def draw_plc_out(blk):
    """Output point on the card's right edge: wire leaves to the right."""
    blk.add_circle((0, 0), 0.04)
    _attdef(blk, "TERM01", -0.1, 0, align=TextEntityAlignment.MIDDLE_RIGHT)


def draw_plc_com(blk):
    """Input card common on the right edge."""
    _attdef(blk, "TERM01", -0.08, 0, align=TextEntityAlignment.MIDDLE_RIGHT)


def draw_plc_vdc(blk):
    """Output card supply on the left edge."""
    _attdef(blk, "TERM01", 0.08, 0, align=TextEntityAlignment.MIDDLE_LEFT)


# ---- Terminals ------------------------------------------------------------

def draw_term_h(blk):
    """Terminal on a horizontal (ladder) wire; label below: TB1-5."""
    blk.add_lwpolyline([(-0.04, -0.04), (0.04, -0.04), (0.04, 0.04), (-0.04, 0.04)],
                       close=True)
    blk.add_circle((0, 0), 0.018)
    # Strip name (TAGSTRIP) and terminal number (TERM01), as AutoCAD Electrical
    # keeps them; shown together as TB1-5.
    _attdef(blk, "TAGSTRIP", -0.012, -0.08, h=0.06, align=TextEntityAlignment.TOP_RIGHT)
    blk.add_text("-", height=0.06).set_placement((0, -0.08), align=TextEntityAlignment.TOP_CENTER)
    _attdef(blk, "TERM01", 0.012, -0.08, h=0.06, align=TextEntityAlignment.TOP_LEFT)


def draw_term_v(blk):
    """Terminal on a vertical (power) wire; number to the right."""
    blk.add_lwpolyline([(-0.035, -0.035), (0.035, -0.035), (0.035, 0.035),
                        (-0.035, 0.035)], close=True)
    blk.add_circle((0, 0), 0.016)
    _attdef(blk, "TERM01", 0.055, 0, h=0.05, align=TextEntityAlignment.MIDDLE_LEFT)
    a = blk.add_attdef("TAGSTRIP", (0, 0.05), dxfattribs={"height": 0.03, "flags": 1})


POWER_SYMBOLS = {
    "CB3": draw_cb3,
    "FU3": draw_fu3,
    "MCP3": draw_mcp3,
    "DISC3": draw_disc3,
    "MDISC3": lambda blk: draw_disc3(blk, field=False),
    "SRC3": draw_src3,
    "SPD3": _box3("SPD", True),
    "VTP3": _box3("VTP", False),
    "METER3": _box3("PM", True),
    "PMR3": _box3("PMR", False),
    "DEV3": _box3("", True),
    # 1-pole versions: L1 of a 120 / 277 V supply (the neutral isn't switched)
    "DEST3": draw_dest,
    "DEST2": lambda blk: draw_dest(blk, PX2),
    "CB1P": lambda blk: draw_cb3(blk, (0.0,)),
    "FU1P": lambda blk: draw_fu3(blk, (0.0,)),
    "MDISC1P": lambda blk: draw_disc3(blk, field=False, xs=(0.0,)),
    # 2-pole versions for a single-phase supply
    "CB2": lambda blk: draw_cb3(blk, PX2),
    "FU2": lambda blk: draw_fu3(blk, PX2),
    "MDISC2": lambda blk: draw_disc3(blk, field=False, xs=PX2),
    "SRC2": lambda blk: draw_src3(blk, PX2, ("L1", "L2")),
    "SRC2N": lambda blk: draw_src3(blk, PX2, ("L1", "N")),
    "SPD2": _box3("SPD", True, PX2),
    "VTP2": _box3("VTP", False, PX2),
    "METER2": _box3("PM", True, PX2),
    "PMR2": _box3("PMR", False, PX2),
    "DEV2": _box3("", True, PX2),
    "VFD": draw_vfd,
    "DOL": draw_dol,
    "TERM_H": draw_term_h,
    "PLC_IN": draw_plc_in,
    "PLC_OUT": draw_plc_out,
    "PLC_COM": draw_plc_com,
    "PLC_VDC": draw_plc_vdc,
    "TERM_V": draw_term_v,
    "MOTOR3": draw_motor3,
    "XFMR1": draw_xfmr1,
    "PS": draw_ps,
    "PS3": draw_ps3,
    "PSDC": draw_psdc,
    "GND": draw_gnd,
    "FEED2": draw_feed,
    "FEED2N": lambda blk: draw_feed(blk, PX2, ("L1", "N")),
    "DEST1": lambda blk: draw_dest(blk, (0.0,)),
}


# ---- Wire connection points (AutoCAD Electrical style) -------------------
# Each point is an invisible X?TERMnn attribute; wires end exactly on its
# insertion point. The digit says which way the wire comes in:
#   1 = from the right, 2 = from above, 4 = from the left, 8 = from below.
# A matching invisible TERMnn attribute holds the pin number.
# Entries: (direction, nn, x, y, pin)

def _ladder(pin_a="1", pin_b="2"):
    return [(4, 1, -HW, 0.0, pin_a), (1, 2, HW, 0.0, pin_b)]


def _three_pole(top_pins, bottom_pins, top_y, bottom_y, start=1):
    pts = []
    for i, x in enumerate(PX):
        pts.append((2, start + 2 * i, x, top_y, top_pins[i]))
        pts.append((8, start + 2 * i + 1, x, bottom_y, bottom_pins[i]))
    return pts


CONNECTIONS = {
    **{k: _ladder() for k in ("NO", "NC", "PB_NO", "PB_NC", "LS_NO", "PROX", "SS")},
    "CR": _ladder("A1", "A2"),
    "LT": _ladder("X1", "X2"),
    "SOL": _ladder(),
    # Breakers, MCPs, fuses, disconnects: line 1/3/5 on top, load 2/4/6 below.
    **{k: _three_pole(("1", "3", "5"), ("2", "4", "6"), 0.3, -0.3)
       for k in ("CB3", "MCP3", "FU3", "DISC3", "MDISC3")},
    **{k: [(2, i + 1, x, 0.55, pin) for i, (x, pin) in enumerate(zip(PX, ("L1", "L2", "L3")))]
       for k in ("SPD3", "VTP3", "METER3", "PMR3", "DEV3")},
    "SRC3": [(8, i + 1, x, 0.0, pin) for i, (x, pin) in enumerate(zip(PX, ("L1", "L2", "L3")))],
    **{k: [(2, 1, 0.0, 0.3, "1"), (8, 2, 0.0, -0.3, "2")] for k in ("CB1P", "FU1P", "MDISC1P")},
    **{k: [(2, i + 1, x, 0.3, pin) for i, (x, pin) in enumerate(zip(PX2, ("1", "3")))] +
          [(8, i + 3, x, -0.3, pin) for i, (x, pin) in enumerate(zip(PX2, ("2", "4")))]
       for k in ("CB2", "FU2", "MDISC2")},
    **{k: [(2, i + 1, x, 0.55, pin) for i, (x, pin) in enumerate(zip(PX2, ("L1", "L2")))]
       for k in ("SPD2", "VTP2", "METER2", "PMR2", "DEV2")},
    "SRC2": [(8, i + 1, x, 0.0, pin) for i, (x, pin) in enumerate(zip(PX2, ("L1", "L2")))],
    "DEST3": [(2, i + 1, x, 0.0, pin) for i, (x, pin) in enumerate(zip(PX, ("L1", "L2", "L3")))],
    "DEST2": [(2, i + 1, x, 0.0, pin) for i, (x, pin) in enumerate(zip(PX2, ("1", "2")))],
    "SRC2N": [(8, i + 1, x, 0.0, pin) for i, (x, pin) in enumerate(zip(PX2, ("L1", "N")))],
    "VFD": _three_pole(("L1", "L2", "L3"), ("T1", "T2", "T3"), 0.75, -0.75),
    "DOL": _three_pole(("L1", "L2", "L3"), ("T1", "T2", "T3"), 0.75, -0.75),
    "MOTOR3": [(2, i + 1, x, 0.55, pin) for i, (x, pin) in enumerate(zip(PX, ("T1", "T2", "T3")))],
    "PS3": [(2, i + 1, x, 0.75, pin) for i, (x, pin) in enumerate(zip(PX, ("L1", "L2", "L3")))],
    "XFMR1": [(2, 1, -0.125, 0.45, "H1"), (2, 2, 0.125, 0.45, "H2"),
              (8, 3, -0.125, -0.45, "X1"), (8, 4, 0.125, -0.45, "X2")],
    "PS": [(4, 1, -0.9, 0.0, "L"), (1, 2, 0.9, 0.0, "N")],
    "PSDC": [(8, 1, -0.25, -0.45, "+"), (8, 2, 0.25, -0.45, "-")],
    "GND": [(4, 1, 0.0, 0.0, "PE")],
    "FEED2": [(8, i + 1, x, 0.0, pin) for i, (x, pin) in enumerate(zip(PX2, ("L1", "L2")))],
    "FEED2N": [(8, i + 1, x, 0.0, pin) for i, (x, pin) in enumerate(zip(PX2, ("L1", "N")))],
    "DEST1": [(2, 1, 0.0, 0.0, "1")],
}
# Terminals: one TERM01 (the visible number) with a connection on each side.
# PLC points: TERM01 is visible (the point number), so only X?TERM01 is added.
PLC_CONNECTIONS = {"PLC_IN": 4, "PLC_OUT": 1, "PLC_COM": 1, "PLC_VDC": 4}
TERMINAL_CONNECTIONS = {
    **{k: [(d, 1, 0.0, 0.0)] for k, d in PLC_CONNECTIONS.items()},
    "TERM_H": [(4, 1, -0.04, 0.0), (1, 1, 0.04, 0.0)],
    "TERM_V": [(2, 1, 0.0, 0.035), (8, 1, 0.0, -0.035)],
}

INVISIBLE = 1   # ATTDEF flag


_H_DIRECTION = {2: 4, 8: 1, 4: 2, 1: 8}    # from above -> from the left, ...


def _add_connections(blk, key: str, horizontal: bool = False) -> None:
    def at(d, x, y):
        return (_H_DIRECTION[d], *h_point(x, y)) if horizontal else (d, x, y)

    for d0, n, x0, y0, pin in CONNECTIONS.get(key, []):
        d, x, y = at(d0, x0, y0)
        blk.add_attdef(f"X{d}TERM{n:02d}", (x, y), text="",
                       dxfattribs={"height": 0.03, "flags": INVISIBLE})
        blk.add_attdef(f"TERM{n:02d}", (x, y), text=pin,
                       dxfattribs={"height": 0.03, "flags": INVISIBLE})
    for d0, n, x0, y0 in TERMINAL_CONNECTIONS.get(key, []):
        d, x, y = at(d0, x0, y0)
        blk.add_attdef(f"X{d}TERM{n:02d}", (x, y), text="",
                       dxfattribs={"height": 0.03, "flags": INVISIBLE})


def connection_points(key: str) -> list[tuple[float, float]]:
    """Block-relative wire connection points for a symbol (used by tests/editor)."""
    return ([(x, y) for _, _, x, y, _ in CONNECTIONS.get(key, [])] +
            [(x, y) for _, _, x, y in TERMINAL_CONNECTIONS.get(key, [])])


def _invisible(blk, tag, default=""):
    blk.add_attdef(tag, (0, 0), text=default, dxfattribs={"height": 0.04, "flags": INVISIBLE})


# ---- Horizontal versions of the power symbols ------------------------------
# For a vertical bus the branches run across the sheet, so each power symbol
# is needed lying on its side: line side on the left, load side on the right,
# L1 on top. Rather than draw every symbol twice, the vertical drawing is
# mirrored across the diagonal, (x, y) -> (-y, -x), and its text is kept
# upright: labels that sat left of the symbol stack above it, labels under it
# go to its right, and pin labels follow their pins.

def h_point(x: float, y: float) -> tuple[float, float]:
    return (-y, -x)


# A text's alignment after the mirror (text that ran right now runs down ...).
_H_ALIGN = {
    TextEntityAlignment.MIDDLE_LEFT: TextEntityAlignment.TOP_CENTER,
    TextEntityAlignment.MIDDLE_RIGHT: TextEntityAlignment.BOTTOM_CENTER,
    TextEntityAlignment.TOP_CENTER: TextEntityAlignment.MIDDLE_LEFT,
    TextEntityAlignment.BOTTOM_CENTER: TextEntityAlignment.MIDDLE_RIGHT,
    TextEntityAlignment.MIDDLE_CENTER: TextEntityAlignment.MIDDLE_CENTER,
    TextEntityAlignment.TOP_LEFT: TextEntityAlignment.TOP_LEFT,
    TextEntityAlignment.BOTTOM_LEFT: TextEntityAlignment.TOP_RIGHT,
    TextEntityAlignment.LEFT: TextEntityAlignment.TOP_RIGHT,
    TextEntityAlignment.TOP_RIGHT: TextEntityAlignment.BOTTOM_LEFT,
    TextEntityAlignment.BOTTOM_RIGHT: TextEntityAlignment.BOTTOM_RIGHT,
}


def h_align(align):
    return _H_ALIGN.get(align, TextEntityAlignment.MIDDLE_CENTER)


class _HText:
    def __init__(self, owner, kind, text_or_tag, at, dxfattribs):
        self.owner, self.kind, self.value, self.at = owner, kind, text_or_tag, at
        self.attribs = dict(dxfattribs or {})
        self.align = TextEntityAlignment.LEFT
        owner.texts.append(self)

    def set_placement(self, at, align=None):
        self.at = (at[0], at[1])
        if align is not None:
            self.align = align
        return self


class _HBlock:
    """Stands in for a block while a vertical symbol draws itself, writing
    the mirrored geometry into the real (horizontal) block."""

    def __init__(self, blk):
        self.blk, self.texts = blk, []
        self.xs, self.ys = [], []

    def _pt(self, p):
        q = h_point(p[0], p[1])
        self.xs.append(q[0]); self.ys.append(q[1])
        return q

    def add_line(self, a, b, dxfattribs=None):
        return self.blk.add_line(self._pt(a), self._pt(b), dxfattribs=dxfattribs)

    def add_circle(self, c, r, dxfattribs=None):
        q = self._pt(c)
        self.xs += [q[0] - r, q[0] + r]; self.ys += [q[1] - r, q[1] + r]
        return self.blk.add_circle(q, r, dxfattribs=dxfattribs)

    def add_arc(self, c, r, start, end, dxfattribs=None):
        # the mirror reverses direction, so the old end becomes the new start
        return self.blk.add_arc(self._pt(c), r, -(90 + end), -(90 + start), dxfattribs=dxfattribs)

    def add_lwpolyline(self, pts, close=False, dxfattribs=None):
        return self.blk.add_lwpolyline([self._pt(p) for p in pts], close=close,
                                       dxfattribs=dxfattribs)

    def add_text(self, text, height=TXT_H, dxfattribs=None):
        return _HText(self, "text", text, (0, 0), {**(dxfattribs or {}), "height": height})

    def add_attdef(self, tag, insert=(0, 0), text="", dxfattribs=None):
        t = _HText(self, "attdef", tag, (insert[0], insert[1]), dxfattribs)
        t.attribs.setdefault("height", TXT_H)
        t.default = text
        return t

    def finish(self):
        top = max(self.ys, default=0.3)
        right = max(self.xs, default=0.3)
        above = [t for t in self.texts if t.at[0] <= -0.3]
        beside = [t for t in self.texts if t.kind == "attdef" and t.at[0] > -0.3 and t.at[1] <= -0.35 and abs(t.at[0]) < 0.35]
        for t in self.texts:
            if t in above:
                i = above.index(t)
                at, align = (0.0, top + 0.06 + (len(above) - 1 - i) * 0.12), TextEntityAlignment.BOTTOM_CENTER
            elif t in beside:
                i = beside.index(t)
                at, align = (right + 0.1, 0.05 - i * 0.12), TextEntityAlignment.MIDDLE_LEFT
            elif t.align == TextEntityAlignment.MIDDLE_CENTER:
                at, align = t.at, t.align       # names inside a box keep their stack
            else:
                at, align = h_point(*t.at), h_align(t.align)
            if t.kind == "text":
                e = self.blk.add_text(t.value, height=t.attribs.pop("height"), dxfattribs=t.attribs)
            else:
                e = self.blk.add_attdef(t.value, at, text=getattr(t, "default", ""),
                                        dxfattribs=t.attribs)
            e.set_placement(at, align=align)


def h_name(name: str) -> str:
    """Block name of the horizontal version: VCB1_EC3P -> HCB1_EC3P."""
    if name.startswith("VT0"):          # HT0EC is the ladder terminal already
        return "H" + name[1:] + "_PWR"
    if name.startswith("V"):
        return "H" + name[1:]
    return name + "_H"


def ensure_block(doc, key: str, family: str = "", horizontal: bool = False) -> str:
    """Define the block for a symbol (once per drawing) and return its ACADE name.

    Contacts and coils are defined per family (HCR21_EC, HMS21_EC ...), so the
    same drawing function can produce several blocks. horizontal: the power
    symbol lying on its side, for branches that run across the sheet.
    """
    name = ace.block_name(key, family)
    if horizontal and key in POWER_SYMBOLS:
        name = h_name(name)
        if name in doc.blocks:
            return name
        blk = doc.blocks.new(name)
        proxy = _HBlock(blk)
        POWER_SYMBOLS[key](proxy)
        proxy.finish()
        _add_connections(blk, key, horizontal=True)
        _ace_attributes(blk, key, family or ace.family_for(key, ""))
        return name
    if name in doc.blocks:
        return name
    blk = doc.blocks.new(name)
    if key in SYMBOLS:
        SYMBOLS[key](blk)
        # Tag centered above the symbol, description to the right, above the wire.
        blk.add_attdef("TAG1", (0, 0.27), dxfattribs={"height": TXT_H}).set_placement(
            (0, 0.27), align=TextEntityAlignment.MIDDLE_CENTER)
        blk.add_attdef("DESC1", (0.32, 0.15), dxfattribs={"height": TXT_H})
        blk.add_attdef("DESC2", (0.32, 0.04), dxfattribs={"height": TXT_H})
        # Cross-reference text, below the wire (filled in by xref.py).
        _attdef(blk, "XREF", 0.32, -0.05, h=0.06, align=TextEntityAlignment.TOP_LEFT)
    else:
        POWER_SYMBOLS[key](blk)
    _add_connections(blk, key)
    _ace_attributes(blk, key, family or ace.family_for(key, ""))
    return name


def _ace_attributes(blk, key: str, family: str) -> None:
    """Rename/add attributes so the block reads as an ACADE parent or child."""
    r = ace.role(key)
    if not r:
        return
    tags = {a.dxf.tag for a in blk.attdefs()}
    for a in blk.attdefs():
        if a.dxf.tag == "TAG1":
            if r == "child":
                a.dxf.tag = "TAG2"          # children carry the parent's tag on TAG2
            a.dxf.text = family             # default value = family code (%F)
        elif a.dxf.tag == "RATING":
            a.dxf.tag = "RATING1"
    _invisible(blk, "FAMILY", family)
    extra = ["LOC", "INST", "DESC3"] + (["MFG", "CAT", "ASSYCODE"] if r == "parent" else [])
    for tag in extra + ["DESC1", "DESC2"]:
        if tag not in tags:
            _invisible(blk, tag)


def ensure_dot(doc) -> str:
    """ACADE wire junction dot."""
    if "WDDOT" not in doc.blocks:
        blk = doc.blocks.new("WDDOT")
        hatch = blk.add_hatch()
        hatch.paths.add_edge_path().add_arc((0, 0), 0.035, 0, 360)
    return "WDDOT"
