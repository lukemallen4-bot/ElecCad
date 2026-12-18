"""Control power sheets: transformers to 120VAC, power supplies to 24VDC.

A 120VAC sheet (one per control transformer, section 30):

    L1 L2   480VAC FROM CB603, SHEET 6
     │  │
    FU3000          primary fuses (or breaker), 450.3(B)
     │  │  3000H1..
    XF3000          control transformer, VA, 480-120V
     │  │
  FU3000A │         secondary fuse on X1  ──┐ X2 bonded to ground
     │    │
   ┌─┘    └──────────────────────────────┐
  120VAC                                  N
   ├── CB3001 ── 3001 ──[ PS3001 ]────────┤   one rung per power supply
   ├── 3002                               ┤   spare rungs, numbered, for
   ...                                        your own 120VAC control

A 24VDC sheet (one per power supply):

        [ PS3001 ]  DC side of the same supply (AC IN 3001)
         +      -   0V bonded to ground
   ┌─────┘      └────────────────────────┐
  +24VDC                                0VDC
   ├── CB3101 ── 3101 ──▷ TO SHEET 70    one rung per 24VDC circuit
   ...

Ladder line references work like the I/O sheets: sheet x 100 + rung, with
the transformer (or supply) itself at sheet x 100.
"""
from __future__ import annotations

from .control import AC_RUNGS, DC_RUNGS, Plan, settings
from .layout import GEO
from .pages import Page
from .model import Column, ControlXfmr, DCCircuit, PlacedSymbol, PowerSupply, Project, Rung, Sheet, Wire
from .symbols import PX2
from . import sizing as Z

CGEO = {
    # 120VAC sheet
    "xf_x": 3.0,            # transformer column (between its two conductors)
    "feed_y": 10.1,         # incoming conductors
    "pri_y": 9.5,           # primary protection (connections +/- 0.3)
    "xf_y": 8.45,           # transformer (connections +/- 0.45)
    "sec_y": 7.4,           # secondary protection on X1
    "gnd_y": 7.4,           # X2 ground bond
    "ac_rail_y": 6.85,      # top of the 120VAC rails
    "ac_first_rung": 6.35,
    # 24VDC sheet
    "ps_y": 9.6,            # power supply DC side (outputs at -0.45)
    "dc_gnd_y": 8.95,       # 0V ground bond
    "dc_rail_y": 8.55,
    "dc_first_rung": 8.05,
    # rungs
    "rung_spacing": 0.5,
    "prot_x": 3.0,          # rung breaker / fuse (connections +/- 0.3)
    "dev_x": 6.5,           # power supply on its rung (connections +/- 0.65)
    "dest_x": 5.0,          # 24VDC circuit's destination arrow
    "gnd_dx": 0.45,         # ground symbol distance from the conductor it bonds
}
HALF, XF_HALF, PS_HALF, PS_OUT = 0.3, 0.45, 0.9, 0.45


def ac_rung_y(i: int) -> float:
    return CGEO["ac_first_rung"] - i * CGEO["rung_spacing"]


def dc_rung_y(i: int) -> float:
    return CGEO["dc_first_rung"] - i * CGEO["rung_spacing"]


def build_control_sheets(project: Project, plan: Plan) -> None:
    """Add the 120VAC and 24VDC sheets in sheet-number order."""
    sheets = [_ac_sheet(project, pg, x, sups, plan) for pg, x, sups in plan.ac_sheets]
    sheets += [_dc_sheet(project, pg, ps, circuits) for pg, ps, circuits in plan.dc_sheets]
    project.sheets += sorted(sheets, key=lambda s: (s.number, s.ladder))


def _fmt(project: Project, line: int, phase: str) -> str:
    return project.power_wire_format.format(line=line, phase=phase)


def _rails(project: Project, sheet: Sheet, top: float, first: float, count: int,
           left: tuple, right: tuple) -> tuple[float, float]:
    """Rails down both sides from top. left / right: (x where the feed comes down,
    wire type, label). Returns the rail x's. The feeds turn out to the rails."""
    lx, rx = GEO["left_rail_x"], GEO["right_rail_x"]
    bottom = first - (count - 1) * CGEO["rung_spacing"] - 0.2
    col = sheet.columns[0]
    for x0, rail_x, (_, wtype, label) in ((left[0], lx, left), (right[0], rx, right)):
        col.wires.append(Wire("", (x0, top), (rail_x, top), label, label, wtype=wtype))
        col.wires.append(Wire("", (rail_x, top), (rail_x, bottom), label, label, wtype=wtype))
    sheet.rails = (left[2], right[2])
    return lx, rx


def _ac_sheet(project: Project, page: Page, x: ControlXfmr | None,
              supplies: list[PowerSupply], plan: Plan) -> Sheet:
    g = CGEO
    cs = settings(project.control)
    col = Column(col_ref=page.base, x=g["xf_x"], side="XFMR", owner=x)
    title = f"CONTROL POWER - {x.tag}" if x else "CONTROL POWER"
    sheet = Sheet(number=page.number, ladder=page.ladder, title=title, kind="ac", columns=[col])
    xs = tuple(col.x + dx for dx in PX2)
    top = g["ac_rail_y"]
    if x is None:
        # Straight off the main supply (120 / 208 / 240 / 277 V): no transformer.
        names = plan.main_rails or ("L1", "N")
        neutral = names[1] == "N"
        col.symbols.append(PlacedSymbol("FEED2N" if neutral else "FEED2", col.x, g["feed_y"], "", "",
                                        {"SOURCE": f"{project.supply} FROM MAIN BUS"}))
        for xx, name in zip(xs, names):
            wt = "ac_neu" if name == "N" else "ac_ctrl"
            col.wires.append(Wire("", (xx, g["feed_y"]), (xx, top), f"FEED:{name}", name, wtype=wt))
        hot = f"{project.main_power.get('volts') or '120'}VAC" if neutral else names[0]
        lx, rx = _rails(project, sheet, top, g["ac_first_rung"], AC_RUNGS,
                        (xs[0], "ac_ctrl", hot), (xs[1], "ac_neu" if neutral else "ac_ctrl", names[1]))
        hot_label, neu_label, neu_type = hot, names[1], ("ac_neu" if neutral else "ac_ctrl")
    else:
        neutral = x.pri_names[1] == "N"
        col.symbols.append(PlacedSymbol("FEED2N" if neutral else "FEED2", col.x, g["feed_y"], "", "",
                                        {"SOURCE": f"{x.primary}VAC {x.source}"}))
        ptag = f"{x.pri_protection}{col.col_ref}"
        if neutral:
            col.symbols.append(PlacedSymbol(f"{x.pri_protection}1P", xs[0], g["pri_y"], ptag, "",
                                            {"RATING": x.pri_rating}))
        else:
            col.symbols.append(PlacedSymbol(f"{x.pri_protection}2", col.x, g["pri_y"], ptag, "",
                                            {"RATING": x.pri_rating}))
        col.symbols.append(PlacedSymbol("XFMR1", col.x, g["xf_y"], x.tag, x.description.upper(),
                                        {"RATING": x.va, "VOLTS": f"{x.primary}-{x.secondary}V",
                                         "MODEL": x.model}))
        h_top = g["xf_y"] + XF_HALF
        for i, (xx, name) in enumerate(zip(xs, x.pri_names)):
            n = i + 1
            if name == "N":      # the neutral isn't switched: straight to H2
                col.wires.append(Wire(_fmt(project, col.col_ref, "N"), (xx, g["feed_y"]), (xx, h_top),
                                      "FEED:N", f"{x.tag}:H2", wtype="power"))
                continue
            col.wires.append(Wire("", (xx, g["feed_y"]), (xx, g["pri_y"] + HALF), f"FEED:{name}",
                                  f"{ptag}:{2 * n - 1}", wtype="power"))
            col.wires.append(Wire(_fmt(project, col.col_ref, f"H{n}"), (xx, g["pri_y"] - HALF),
                                  (xx, h_top), f"{ptag}:{2 * n}", f"{x.tag}:H{n}", wtype="power"))
        x_bot = g["xf_y"] - XF_HALF
        hot_label, neu_label, neu_type = f"{x.secondary}VAC", "N", "ac_neu"
        if x.sec_protection != "NONE":
            stag = f"{x.sec_protection}{col.col_ref}A"
            col.symbols.append(PlacedSymbol(f"{x.sec_protection}1P", xs[0], g["sec_y"], stag, "",
                                            {"RATING": x.sec_rating}))
            col.wires.append(Wire(_fmt(project, col.col_ref, "X1"), (xs[0], x_bot),
                                  (xs[0], g["sec_y"] + HALF), f"{x.tag}:X1", f"{stag}:1",
                                  wtype="ac_ctrl"))
            col.wires.append(Wire("", (xs[0], g["sec_y"] - HALF), (xs[0], top), f"{stag}:2",
                                  hot_label, wtype="ac_ctrl"))
        else:
            col.wires.append(Wire(_fmt(project, col.col_ref, "X1"), (xs[0], x_bot), (xs[0], top),
                                  f"{x.tag}:X1", hot_label, wtype="ac_ctrl"))
        col.wires.append(Wire("", (xs[1], x_bot), (xs[1], top), f"{x.tag}:X2", neu_label,
                              wtype="ac_neu"))
        if cs["ground_x2"] == "yes":
            gx = xs[1] + g["gnd_dx"]
            col.wires.append(Wire("", (xs[1], g["gnd_y"]), (gx, g["gnd_y"]), neu_label, "PE",
                                  wtype="gnd"))
            col.symbols.append(PlacedSymbol("GND", gx, g["gnd_y"], "", "", {}))
        lx, rx = _rails(project, sheet, top, g["ac_first_rung"], AC_RUNGS,
                        (xs[0], "ac_ctrl", hot_label), (xs[1], "ac_neu", neu_label))

    for i in range(AC_RUNGS):
        line = page.base + 1 + i
        rung = Rung(line_ref=line, y=ac_rung_y(i))
        ps = next((p for p in supplies if p.line == line), None)
        if ps:
            rung.owner = ps
            _ps_rung(project, rung, ps, lx, rx, hot_label, neu_label, neu_type)
        sheet.rungs.append(rung)
    return sheet


def _ps_rung(project: Project, rung: Rung, ps: PowerSupply, lx: float, rx: float,
             hot: str, neu: str, neu_type: str) -> None:
    g, y = CGEO, rung.y
    dev_l = g["dev_x"] - PS_HALF
    if ps.protection != "NONE":
        ptag = f"{ps.protection}{rung.line_ref}"
        px = g["prot_x"]
        rung.symbols.append(PlacedSymbol(f"{ps.protection}1P", px, y, ptag, "", {"RATING": ps.rating}))
        rung.wires.append(Wire("", (lx, y), (px - HALF, y), hot, f"{ptag}:1", wtype="ac_ctrl"))
        rung.wires.append(Wire(project.wire_format.format(line=rung.line_ref), (px + HALF, y),
                               (dev_l, y), f"{ptag}:2", f"{ps.tag}:L", wtype="ac_ctrl"))
    else:
        rung.wires.append(Wire("", (lx, y), (dev_l, y), hot, f"{ps.tag}:L", wtype="ac_ctrl"))
    rung.symbols.append(PlacedSymbol("PS", g["dev_x"], y, ps.tag, ps.description.upper(),
                                     {"RATING": f"{ps.volts}VDC {ps.rated_amps}".strip(),
                                      "MODEL": ps.model, "SPEC": _ps_spec(ps)}))
    rung.wires.append(Wire("", (g["dev_x"] + PS_HALF, y), (rx, y), f"{ps.tag}:N", neu, wtype=neu_type))


def _ps_spec(ps: PowerSupply) -> str:
    """Inside the supply's box, e.g. 120VAC, 24VDC, 240W."""
    parts = [f"{ps.ac_volts:g}VAC" if ps.ac_volts else "", f"{ps.volts}VDC",
             f"{ps.watts:g}W" if ps.watts else ""]
    return ", ".join(p for p in parts if p)


def _dc_sheet(project: Project, page: Page, ps: PowerSupply, circuits: list[DCCircuit]) -> Sheet:
    g = CGEO
    cs = settings(project.control)
    col = Column(col_ref=page.base, x=g["xf_x"], side="PS", owner=ps)
    sheet = Sheet(number=page.number, ladder=page.ladder, title=f"{ps.volts}VDC POWER - {ps.tag}",
                  kind="dc", columns=[col])
    pos, com = f"+{ps.volts}VDC", "0VDC"
    col.symbols.append(PlacedSymbol("PSDC", col.x, g["ps_y"], ps.tag, ps.description.upper(),
                                    {"RATING": f"{ps.volts}VDC {ps.rated_amps}".strip(),
                                     "MODEL": ps.model}))
    out_y, top = g["ps_y"] - PS_OUT, g["dc_rail_y"]
    xp, xm = col.x - 0.25, col.x + 0.25
    col.wires.append(Wire("", (xp, out_y), (xp, top), f"{ps.tag}:+", pos, wtype="dc_pos"))
    col.wires.append(Wire("", (xm, out_y), (xm, top), f"{ps.tag}:-", com, wtype="dc_com"))
    if cs["ground_0v"] == "yes":
        gx = xm + g["gnd_dx"]
        col.wires.append(Wire("", (xm, g["dc_gnd_y"]), (gx, g["dc_gnd_y"]), com, "PE", wtype="gnd"))
        col.symbols.append(PlacedSymbol("GND", gx, g["dc_gnd_y"], "", "", {}))
    lx, _ = _rails(project, sheet, top, g["dc_first_rung"], DC_RUNGS,
                   (xp, "dc_pos", pos), (xm, "dc_com", com))
    for i in range(DC_RUNGS):
        line = page.base + 1 + i
        rung = Rung(line_ref=line, y=dc_rung_y(i))
        c = next((c for c in circuits if c.line == line), None)
        if c:
            rung.owner = c
            y, px = rung.y, g["prot_x"]
            rung.symbols.append(PlacedSymbol(f"{c.protection}1P", px, y, c.tag, "", {"RATING": c.rating}))
            rung.wires.append(Wire("", (lx, y), (px - HALF, y), pos, f"{c.tag}:1", wtype="dc_pos"))
            dest = c.to.upper()
            if dest and not dest.startswith("TO "):
                dest = f"TO {dest}"
            amps = Z.number(c.amps)
            rung.wires.append(Wire(project.wire_format.format(line=line), (px + HALF, y),
                                   (g["dest_x"], y), f"{c.tag}:2", dest[3:] or c.description.upper(),
                                   wtype="dc_pos"))
            rung.symbols.append(PlacedSymbol("DEST1", g["dest_x"], y, c.tag, c.description.upper(),
                                             {"DEST": "  ".join(t for t in (dest, f"({Z.amps_text(amps)})" if amps else "") if t)}))
        sheet.rungs.append(rung)
    return sheet
