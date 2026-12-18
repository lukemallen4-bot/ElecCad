"""Check that every wire end lands on a symbol's X?TERMnn connection point.

    python tests/check_connections.py output/*.dxf

A wire end may also land on another wire (a rung meeting a rail, or a branch
tapping the 3-phase bus). Also fails if a wire runs straight through a
terminal instead of stopping at it, or if any wiring is off a wire layer or
has its own color instead of ByLayer. Wire layers are the one wire layer named
in WD_M WIRELAYS (WIRES by default, white) or ACE wire-type layers like
BLU_18AWG, whose color must match the wire color, and every one used must be
listed in WD_M WIRELAYS.
"""
import re
import sys

import ezdxf

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from elecad.wiretypes import COLORS  # noqa: E402

TOL = 1e-6
XTERM = re.compile(r"^X[1248]TERM\w\w$")
WIRE_LAYER = re.compile(r"^[A-Z]+(-[A-Z]+)?_\d+(-0)?AWG$")


def check(path: str) -> list[str]:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    points, terminals = [], []
    for ins in msp.query("INSERT"):
        for a in ins.attribs:
            if XTERM.match(a.dxf.tag):
                points.append((a.dxf.insert.x, a.dxf.insert.y))
        if ins.dxf.name in ("HT0EC", "VT0EC"):
            terminals.append((ins.dxf.insert.x, ins.dxf.insert.y))
    listed = {a.dxf.text for r in msp.query('INSERT[name=="WD_M"]') for a in r.attribs
              if a.dxf.tag == "WIRELAYS"}
    listed = set(",".join(listed).split(","))
    single = {n for n in listed if n and not WIRE_LAYER.match(n)}   # the one wire layer

    def is_wire_layer(name):
        return name in single or name == "WIRES" or WIRE_LAYER.match(name) is not None

    wires = [e for e in msp.query("LINE") if is_wire_layer(e.dxf.layer)]
    problems = []
    for e in msp.query("LINE"):
        if e.dxf.layer != "PLC" and not is_wire_layer(e.dxf.layer):
            problems.append(f"line on layer {e.dxf.layer} - wiring must be on a wire layer")
    for w in wires:
        if w.dxf.color != 256:          # 256 = ByLayer
            problems.append(f"wire with its own color {w.dxf.color} (should be ByLayer)")
    if "WIRES" in doc.layers and doc.layers.get("WIRES").color != 7:
        problems.append("WIRES layer is not white (7)")
    used = {w.dxf.layer for w in wires}
    for name in used - {"WIRES"} - single:
        color = name.split("_")[0]
        if COLORS.get(color) != doc.layers.get(name).color:
            problems.append(f"layer {name} color {doc.layers.get(name).color} doesn't match {color}")
    if used - listed:
        problems.append(f"wire layers missing from WD_M WIRELAYS: {sorted(used - listed)}")

    def on_other_wire(x, y, me):
        for w in wires:
            if w is me:
                continue
            s, e = w.dxf.start, w.dxf.end
            if abs(s.x - e.x) < TOL and abs(x - s.x) < TOL and min(s.y, e.y) - TOL <= y <= max(s.y, e.y) + TOL:
                return True
            if abs(s.y - e.y) < TOL and abs(y - s.y) < TOL and min(s.x, e.x) - TOL <= x <= max(s.x, e.x) + TOL:
                return True
        return False

    def on_point(x, y):
        return any(abs(x - px) < TOL and abs(y - py) < TOL for px, py in points)

    # A rail or bus is a wire that other wires tap into; its own ends may be
    # open (top/bottom of a rail, bus continuing to the next sheet).
    def _on_line(x, y, w):
        s, e = w.dxf.start, w.dxf.end
        if abs(s.x - e.x) < TOL:
            return abs(x - s.x) < TOL and min(s.y, e.y) - TOL <= y <= max(s.y, e.y) + TOL
        if abs(s.y - e.y) < TOL:
            return abs(y - s.y) < TOL and min(s.x, e.x) - TOL <= x <= max(s.x, e.x) + TOL
        return False

    rails = [w for w in wires
             if any(_on_line(p.x, p.y, w) for o in wires if o is not w
                    for p in (o.dxf.start, o.dxf.end))]

    ends = 0
    for line in wires:
        for e in (line.dxf.start, line.dxf.end):
            ends += 1
            if on_point(e.x, e.y) or on_other_wire(e.x, e.y, line):
                continue
            if any(line is r for r in rails):
                continue
            problems.append(f"wire end at ({e.x:.3f}, {e.y:.3f}) is not on a connection point")
        s, e = line.dxf.start, line.dxf.end
        for tx, ty in terminals:
            inside_h = abs(s.y - ty) < TOL and abs(e.y - ty) < TOL and min(s.x, e.x) < tx < max(s.x, e.x)
            inside_v = abs(s.x - tx) < TOL and abs(e.x - tx) < TOL and min(s.y, e.y) < ty < max(s.y, e.y)
            if inside_h or inside_v:
                problems.append(f"wire runs through terminal at ({tx:.3f}, {ty:.3f})")
    print(f"{path}: {ends} wire ends, {len(points)} connection points, "
          f"{len(terminals)} terminals, {len(problems)} problems")
    return problems


if __name__ == "__main__":
    bad = [p for f in sys.argv[1:] for p in check(f)]
    for p in bad:
        print("  " + p)
    sys.exit(1 if bad else 0)
