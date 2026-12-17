"""Symbol library, defined as DXF block definitions.

Each symbol is drawn centered on the rung at (0, 0) and connects at
x = -0.25 and x = +0.25, so the layout engine can treat every device the
same way. Each block carries attributes named like AutoCAD Electrical's
(TAG1, DESC1, DESC2), so they're easy to edit with ATTEDIT or the
Enhanced Attribute Editor.

To add a symbol: write a draw function and add it to SYMBOLS.
"""
from __future__ import annotations

from ezdxf.enums import TextEntityAlignment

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


def block_name(key: str) -> str:
    return f"EC_{key}"


def define_symbols(doc) -> None:
    for key, draw in SYMBOLS.items():
        blk = doc.blocks.new(block_name(key))
        draw(blk)
        # Tag centered above the symbol, description to the right, above the wire.
        blk.add_attdef("TAG1", (0, 0.27), dxfattribs={"height": TXT_H}).set_placement(
            (0, 0.27), align=TextEntityAlignment.MIDDLE_CENTER)
        blk.add_attdef("DESC1", (0.32, 0.15), dxfattribs={"height": TXT_H})
        blk.add_attdef("DESC2", (0.32, 0.04), dxfattribs={"height": TXT_H})
