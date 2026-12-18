"""Distribution sheets: the main bus feeding one breaker (or set of fuses) per
branch, each sized from the branch's maximum amps (sizing.py).

    L1 ──●───────────────── FROM SHEET 4 ... TO SHEET 10
    L2 ──┼──●──────────────
    L3 ──┼──┼──●───────────
         CB600              branch breaker / fuses   (tag, rating)
         │  │  │  600L1..   load wire, labelled with its size (#8 AWG BLK)
         ▼  ▼  ▼            TO SHEET 12 / TO XFMR T1
         CONVEYORS 1-3      description
         LOAD 25A           calculated load

The branches use the motor sheets' geometry (PGEO), so a vertical bus turns
them exactly as it turns the motor branches. A branch that feeds motors sends
its bus to their own motor sheet(s), which say FROM CB600, SHEET 6.
"""
from __future__ import annotations

from .model import DistBranch, Feeder, PlacedSymbol, Project, Sheet, Terminal, Wire
from .pages import Pager, link
from .power_layout import PGEO, phase_xs
from .symbols import PX2
from . import sizing as Z

PROTECTIONS = ["CB", "FU"]
LOCATIONS = ["PANEL", "FIELD"]
DEFAULTS = {"conductor_temp": "75", "fuse_type": "TIME-DELAY"}


def settings(project: Project) -> dict[str, str]:
    return {**DEFAULTS, **{k: v for k, v in (project.distribution or {}).items() if str(v).strip()}}


def names(project: Project) -> tuple[str, ...]:
    """The bus conductors, from the main supply: L1-L3, L1-L2 or L1-N."""
    from .main_layout import conductors, settings as main_settings
    return conductors(main_settings(project))


def pole_xs(cx: float, n: int) -> tuple[float, ...]:
    return phase_xs(cx) if n == 3 else tuple(cx + dx for dx in PX2)


def dest_y() -> float:
    return PGEO["drive_y"]


def build_dist_sheets(project: Project, branches: list[DistBranch], pager: Pager,
                      fed_from: str, bus_to: int | None) -> None:
    """Add the distribution ladders. bus_to: the sheet the main bus continues on
    after the last one (motors fed straight from the main), or None."""
    per = PGEO["branches_per_sheet"]
    chunks = [branches[i:i + per] for i in range(0, len(branches), per)]
    prev = None
    for n, chunk in enumerate(chunks):
        page = pager.take(per)
        last = n == len(chunks) - 1
        sheet = Sheet(number=page.number, ladder=page.ladder, title="POWER DISTRIBUTION", kind="dist",
                      bus_from=fed_from if prev is None else link(page, prev, prev.base + per - 1, "FROM"),
                      bus_to=f"TO SHEET {bus_to}" if last and bus_to else "")
        if prev is not None:
            project.sheets[-1].bus_to = link(prev, page, page.base, "TO")
        for i, d in enumerate(chunk):
            f = Feeder(col_ref=page.base + i,
                       x=PGEO["first_branch_x"] + i * PGEO["branch_spacing"], dist=d)
            _fill_feeder(f, project)
            sheet.feeders.append(f)
        project.sheets.append(sheet)
        prev = page


def destination(d: DistBranch) -> str:
    """Where the branch goes, written under its arrows."""
    if d.to:
        return d.to.upper() if d.to.upper().startswith("TO ") else f"TO {d.to.upper()}"
    if d.to_sheet:
        return f"TO SHEET {d.to_sheet}"
    return ""


def _fill_feeder(f: Feeder, project: Project) -> None:
    d, cx = f.dist, f.x
    if not d.tag:
        d.tag = f"{d.protection}{f.col_ref}"
    conds = names(project)
    n = len(conds)
    neutral = conds[-1] == "N"
    xs = pole_xs(cx, n)
    poles = "1P" if neutral else ("3" if n == 3 else "2")
    prot_sym = f"{d.protection}{poles}"
    dest_sym = "DEST3" if n == 3 else "DEST2"
    py, ph = PGEO["prot_y"], PGEO["prot_half_h"]
    dy = dest_y()
    load_text = f"LOAD {Z.amps_text(d.load)}" if d.load else ""
    prot_x = xs[0] if neutral else cx
    f.symbols.append(PlacedSymbol(prot_sym, prot_x, py, d.tag, "", {"RATING": d.rating}))
    attrs = {"DEST": destination(d), "AMPS": load_text}
    if d.location == "FIELD":
        attrs["LOC"] = "FIELD"
    f.symbols.append(PlacedSymbol(dest_sym, cx, dy, d.tag, d.description.upper(), attrs))

    fmt = project.power_wire_format
    strip = d.strip or project.strip_power
    dest_ref = destination(d)[3:] or f"{d.tag} LOAD"
    field_term = bool(strip and d.location == "FIELD")
    ty, th = py - ph - PGEO["term_gap"], PGEO["term_half"]
    for i, (x, name) in enumerate(zip(xs, conds)):
        k = i + 1
        bus_y = PGEO["bus_y"][i]
        if name == "N":       # the neutral isn't switched: bus straight to the load
            number, top = fmt.format(line=f.col_ref, phase="N"), bus_y
            from_ref = "BUS:N"
        else:
            f.wires.append(Wire("", (x, bus_y), (x, py + ph), f"BUS:{name}", f"{d.tag}:L{k}"))
            number, top = fmt.format(line=f.col_ref, phase=f"L{k}"), py - ph
            from_ref = f"{d.tag}:T{k}"
        to_ref = f"{dest_ref}:{name}"
        if not field_term:
            f.wires.append(Wire(number, (x, top), (x, dy), from_ref, to_ref))
            continue
        # Out to the field: a terminal just under the breaker.
        key = f"T{number}"
        upper = Wire(number, (x, top), (x, ty + th), from_ref, f"<{key}>", show_label=False)
        lower = Wire(number, (x, ty - th), (x, dy), f"<{key}>", to_ref)
        f.wires += [upper, lower]
        f.terminals.append(Terminal(strip, x, ty, True, number, from_ref, to_ref, key=key))
    f.terminals.sort(key=lambda t: (-t.y, t.x))

