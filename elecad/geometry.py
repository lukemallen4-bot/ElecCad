"""Fitting the layout to a bigger sheet.

The layout (layout.GEO, power_layout.PGEO) is drawn for an 11x17 sheet. With
a bigger title block, the positions spread out to fill its drawing area while
symbols and text stay true size, so devices keep AutoCAD Electrical's scale.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

from .layout import GEO
from .power_layout import PGEO
from .main_layout import MGEO
from .ctrl_layout import CGEO
from .pages import LADDER

# Where the 11x17 layout draws (inches): left, bottom, right, top.
SOURCE = (0.75, 1.5, 15.25, 10.5)
SNAP = 0.0625          # 1/16 in, so everything stays on a tidy grid

_GEO_X = ("left_rail_x", "right_rail_x", "in_device_x", "module_left_x",
          "module_right_x", "out_device_x", "in_term_x", "out_term_x")
_GEO_Y = ("rail_top_y", "first_rung_y")
_PGEO_X = ("first_branch_x", "bus_left_x", "bus_right_x")
_PGEO_Y = ("col_ref_y", "prot_y", "disc_y", "drive_y", "motor_y")
_MGEO_X = ("main_x", "bus_right_x", "first_dev_x")
_MGEO_Y = ("src_y", "line_prot_y", "line_dev_y", "disc_y", "fuse_y", "load_prot_y", "load_dev_y")

_CGEO_X = ("xf_x", "prot_x", "dev_x", "dest_x")
_CGEO_Y = ("feed_y", "pri_y", "xf_y", "sec_y", "gnd_y", "ac_rail_y", "ac_first_rung",
           "ps_y", "dc_gnd_y", "dc_rail_y", "dc_first_rung")

_lock = threading.RLock()     # GEO/PGEO are shared; one build at a time


def _snap(v: float) -> float:
    return round(v / SNAP) * SNAP


VBUS_BRANCH_SPACING = 2.0     # vertical bus: branches stacked down the sheet
_ALONG_BRANCH = ("col_ref_y", "prot_y", "disc_y", "drive_y", "motor_y")


LADDER_GAP = 0.5      # between the two ladders on a sheet
CARD_W = 2.0          # PLC card width, whatever the sheet size


def ladder_area(area, ladders: int):
    """(first ladder's area, distance to the next): the drawing area split
    into equal halves side by side, or the whole of it for one ladder."""
    x0, y0, x1, y1 = area
    if ladders < 2:
        return area, 0.0
    w = _snap((x1 - x0 - LADDER_GAP) / 2)
    return (x0, y0, x0 + w, y1), w + LADDER_GAP


@contextmanager
def fitted(area: tuple[float, float, float, float] | None, vertical_bus: bool = False,
           ladders: int = 1):
    """Spread the layout over `area` for the duration of a build. With two
    ladders a sheet, motor, distribution, control and I/O ladders are laid out
    in the left half (the DXF writer moves the second one over); the main power
    sheet keeps the whole area. With a vertical bus the motor branches run
    across the ladder, so they're stacked closer and their length follows its
    width."""
    with _lock:
        if not area and not vertical_bus and ladders < 2:
            yield
            return
        saved = dict(GEO), dict(PGEO), dict(MGEO), dict(CGEO), dict(LADDER)
        sx0, sy0, sx1, sy1 = SOURCE
        full = area or SOURCE
        lad, dx = ladder_area(full, ladders)
        tx0, ty0, tx1, ty1 = lad
        kx, ky = (tx1 - tx0) / (sx1 - sx0), (ty1 - ty0) / (sy1 - sy0)
        fx = lambda v: _snap(tx0 + (v - sx0) * kx)
        fy = lambda v: _snap(ty0 + (v - sy0) * ky)
        mx0, my0, mx1, my1 = full          # the main power sheet: the whole area
        mkx, mky = (mx1 - mx0) / (sx1 - sx0), (my1 - my0) / (sy1 - sy0)
        mfx = lambda v: _snap(mx0 + (v - sx0) * mkx)
        mfy = lambda v: _snap(my0 + (v - sy0) * mky)
        LADDER.update(n=ladders, dx=dx, area=lad)
        try:
            card_mid = (GEO["module_left_x"] + GEO["module_right_x"]) / 2
            for k in _GEO_X:
                GEO[k] = fx(GEO[k])
            for k in _GEO_Y:
                GEO[k] = fy(GEO[k])
            GEO["rung_spacing"] = _snap(GEO["rung_spacing"] * ky)
            card = fx(card_mid)             # the PLC card stays 2 in wide
            GEO["module_left_x"], GEO["module_right_x"] = card - CARD_W / 2, card + CARD_W / 2
            for k in _PGEO_X:
                PGEO[k] = fx(PGEO[k])
            for k in _PGEO_Y:
                PGEO[k] = fy(PGEO[k])
            top = PGEO["bus_y"][0]      # the bus keeps its own phase gaps
            PGEO["bus_y"] = tuple(round(fy(top) - (top - y), 4) for y in PGEO["bus_y"])
            PGEO["branch_spacing"] = _snap(PGEO["branch_spacing"] * kx)
            for k in _MGEO_X:
                MGEO[k] = mfx(MGEO[k])
            for k in _MGEO_Y:
                MGEO[k] = mfy(MGEO[k])
            MGEO["dev_spacing"] = _snap(MGEO["dev_spacing"] * mkx)
            for k in _CGEO_X:
                CGEO[k] = fx(CGEO[k])
            for k in _CGEO_Y:
                CGEO[k] = fy(CGEO[k])
            CGEO["rung_spacing"] = _snap(CGEO["rung_spacing"] * ky)
            for k in ("line_tap_y", "bus_y"):
                top = MGEO[k][0]
                MGEO[k] = tuple(round(mfy(top) - (top - y), 4) for y in MGEO[k])
            if vertical_bus:
                # Positions along a branch become distances across the sheet (x);
                # branches stack down it (y). power_layout.vbus_transform turns them.
                orig = saved[1]
                PGEO.update({k: orig[k] for k in orig if k not in _ALONG_BRANCH})
                bus0 = orig["bus_y"][0]
                # stretch the branch so the motor ends ~2 in from the right edge
                along = max(1.0, (tx1 - tx0 - 2.75) / (bus0 - orig["motor_y"]))
                for k in _ALONG_BRANCH:
                    PGEO[k] = round(bus0 - _snap((bus0 - orig[k]) * along), 4)
                PGEO["col_ref_y"] = orig["col_ref_y"]   # line numbers just outside the bus
                PGEO["branch_spacing"] = _snap(VBUS_BRANCH_SPACING * ky)
                first = PGEO["first_branch_x"]
                PGEO["bus_left_x"] = first - 0.6
                PGEO["bus_right_x"] = first + (PGEO["branches_per_sheet"] - 1) * \
                    PGEO["branch_spacing"] + 0.9
            yield
        finally:
            GEO.clear(); GEO.update(saved[0])
            PGEO.clear(); PGEO.update(saved[1])
            MGEO.clear(); MGEO.update(saved[2])
            CGEO.clear(); CGEO.update(saved[3])
            LADDER.clear(); LADDER.update(saved[4])
