"""Check that every wire end lands on a symbol's X?TERMnn connection point.

    python tests/check_connections.py output/*.dxf

Ends that land on a rail or the 3-phase bus are allowed. Also fails if a wire
runs straight through a terminal instead of stopping at it.
"""
import re
import sys

import ezdxf

TOL = 1e-6
XTERM = re.compile(r"^X[1248]TERM\w\w$")


def check(path: str) -> list[str]:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    points, terminals = [], []
    for ins in msp.query("INSERT"):
        for a in ins.attribs:
            if XTERM.match(a.dxf.tag):
                points.append((a.dxf.insert.x, a.dxf.insert.y))
        if ins.dxf.name.startswith("EC_TERM"):
            terminals.append((ins.dxf.insert.x, ins.dxf.insert.y))
    rails_x = [l.dxf.start.x for l in msp.query("LINE[layer=='RAILS']")
               if abs(l.dxf.start.x - l.dxf.end.x) < TOL]
    bus_y = [l.dxf.start.y for l in msp.query("LINE[layer=='RAILS']")
             if abs(l.dxf.start.y - l.dxf.end.y) < TOL]

    def on_point(x, y):
        return any(abs(x - px) < TOL and abs(y - py) < TOL for px, py in points)

    problems, ends = [], 0
    for line in msp.query("LINE[layer=='WIRES']"):
        for e in (line.dxf.start, line.dxf.end):
            ends += 1
            if on_point(e.x, e.y):
                continue
            if any(abs(e.x - rx) < TOL for rx in rails_x) or any(abs(e.y - by) < TOL for by in bus_y):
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
