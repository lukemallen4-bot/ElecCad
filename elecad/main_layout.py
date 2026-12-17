"""Main power sheet: the power source, the main disconnect and the devices
that hang straight off the incoming power without a branch of their own
(surge suppressor, voltage test points, power meter, phase monitor ...).

    SOURCE  L1 L2 L3  PE         source details (supply, fault current, incoming)
             │  │  │
             ●──┼──┼──────────   line-side taps (only if there are line-side devices)
             │  ●──┼─────────        │  │  │
             │  │  ●─────────       [ VTP ]
           DS1 main disconnect
           FU1 main fuses (fused disconnect)
             │  │  │  400L1..
             └──┼──┼─────────────── L1  main bus, on to the motor sheets
                └──┼─────────────── L2      │  │  │
                   └─────────────── L3     CB401
                                            [ SPD ]  load-side devices

Column references: the main is sheet x 100 (400 on sheet 4); each device
column after it is 401, 402 ...
"""
from __future__ import annotations

import re

from .model import Column, PlacedSymbol, Project, Sheet, Wire
from .power_layout import PGEO, phase_xs

MGEO = {
    "main_x": 2.5,                      # main disconnect column (center phase)
    "src_y": 9.35,                      # incoming supply connections
    "line_tap_y": (8.55, 8.35, 8.15),   # line-side taps L1, L2, L3
    "line_prot_y": 7.55,                # line-side device protection
    "line_dev_y": 6.35,                 # line-side device (connects at +0.55)
    "disc_y": 7.0,                      # main disconnect or breaker
    "fuse_y": 6.0,                      # main fuses under a fused disconnect
    "bus_y": (4.9, 4.7, 4.5),           # main bus L1, L2, L3
    "bus_right_x": 14.8,
    "first_dev_x": 5.0,                 # device columns
    "dev_spacing": 2.25,
    "load_prot_y": 3.85,
    "load_dev_y": 2.65,
    "half": 0.3,                        # CB / FU / disconnect connections at +/- this
    "dev_conn": 0.55,                   # device box leads connect at +this
}
MAX_PER_SIDE = 5

DISCONNECTS = ["FUSED DISCONNECT", "CIRCUIT BREAKER", "NON-FUSED DISCONNECT"]
DEVICE_TYPES = {      # type -> (symbol, label for the app, auto tag prefix)
    "SPD": ("SPD3", "Surge protective device", "SPD"),
    "VTP": ("VTP3", "Voltage test points (e.g. GracePort)", "VTP"),
    "METER": ("METER3", "Power meter", "PM"),
    "PHASE_MON": ("PMR3", "Phase monitor relay", "PMR"),
    "OTHER": ("DEV3", "Other 3-phase device", "DEV"),
}
SIDES = ["LOAD", "LINE"]
PROTECTIONS = ["", "CB", "FU"]
PROT_SYMBOL = {"CB": "CB3", "FU": "FU3"}

DEFAULTS = {
    "source": "UTILITY",
    "fault_current": "",
    "sccr": "",
    "incoming": "",
    "disconnect": "FUSED DISCONNECT",
    "disc_tag": "DS1",
    "disc_rating": "100A",
    "fuse_rating": "",
}


def settings(project: Project) -> dict[str, str]:
    return {**DEFAULTS, **{k: v for k, v in project.main_power.items() if str(v).strip()}}


def _digits(tag: str) -> str:
    return re.sub(r"\D", "", tag) or "1"


def source_lines(project: Project) -> list[str]:
    s = settings(project)
    lines = [f"POWER SOURCE: {s['source'].upper()}", project.supply.upper()]
    if s["fault_current"]:
        lines.append(f"AVAILABLE FAULT CURRENT: {s['fault_current'].upper()}")
    if s["sccr"]:
        lines.append(f"PANEL SCCR: {s['sccr'].upper()}")
    if s["incoming"]:
        lines.append(f"INCOMING: {s['incoming'].upper()}")
    return lines


def main_description(project: Project) -> str:
    """e.g. 'DS1, 100A FUSED DISCONNECT, 100A FUSES' (title page)."""
    s = settings(project)
    text = f"{s['disc_tag']}, {s['disc_rating']} {s['disconnect']}".replace(" ,", ",").strip(", ")
    if s["disconnect"] == "FUSED DISCONNECT" and s["fuse_rating"]:
        text += f", {s['fuse_rating']} FUSES"
    return text.upper()


def build_main_sheet(project: Project, number: int, to_sheet: int | None) -> Sheet:
    s = settings(project)
    sheet = Sheet(number=number, title="MAIN POWER", kind="main",
                  bus_from="", bus_to=f"TO SHEET {to_sheet}" if to_sheet else "")
    fmt = project.power_wire_format
    g = MGEO
    main = Column(col_ref=number * 100, x=g["main_x"], side="MAIN")
    xs = phase_xs(main.x)

    # Incoming supply -> main disconnect (or breaker) -> fuses -> bus.
    main.symbols.append(PlacedSymbol("SRC3", main.x, g["src_y"], "", "", {}))
    disc_tag = s["disc_tag"] or "DS1"
    chain = []
    if s["disconnect"] == "CIRCUIT BREAKER":
        chain.append(("CB3", disc_tag, g["disc_y"], {"RATING": s["disc_rating"]}))
    else:
        chain.append(("MDISC3", disc_tag, g["disc_y"], {"RATING": s["disc_rating"]}))
        if s["disconnect"] == "FUSED DISCONNECT":
            chain.append(("FU3", f"FU{_digits(disc_tag)}", g["fuse_y"],
                          {"RATING": s["fuse_rating"]}))
    for sym, tag, y, attrs in chain:
        main.symbols.append(PlacedSymbol(sym, main.x, y, tag, "", attrs))
    h = g["half"]
    for i, x in enumerate(xs):
        n = i + 1
        main.wires.append(Wire("", (x, g["src_y"]), (x, chain[0][2] + h),
                               f"SOURCE:L{n}", f"{chain[0][1]}:L{n}"))
        for (_, ta, ya, _), (_, tb, yb, _) in zip(chain, chain[1:]):
            main.wires.append(Wire(fmt.format(line=main.col_ref, phase=f"D{n}"),
                                   (x, ya - h), (x, yb + h), f"{ta}:T{n}", f"{tb}:L{n}"))
        last_tag, last_y = chain[-1][1], chain[-1][2]
        main.wires.append(Wire(fmt.format(line=main.col_ref, phase=f"L{n}"),
                               (x, last_y - h), (x, g["bus_y"][i]),
                               f"{last_tag}:T{n}", f"BUS:L{n}"))
        main.wires.append(Wire("", (x, g["bus_y"][i]), (g["bus_right_x"], g["bus_y"][i]),
                               f"BUS:L{n}", "BUS"))
    sheet.columns.append(main)

    # Unbranched devices, line side then load side, each in its own column.
    ref = main.col_ref + 1
    for side in ("LINE", "LOAD"):
        devices = [d for d in project.main_devices if (d.get("side") or "LOAD") == side]
        if not devices:
            continue
        tap_y = g["line_tap_y"] if side == "LINE" else g["bus_y"]
        prot_y = g["line_prot_y"] if side == "LINE" else g["load_prot_y"]
        dev_y = g["line_dev_y"] if side == "LINE" else g["load_dev_y"]
        cols = []
        for i, d in enumerate(devices[:MAX_PER_SIDE]):
            col = Column(col_ref=ref, x=g["first_dev_x"] + i * g["dev_spacing"], side=side)
            ref += 1
            _fill_device(col, d, tap_y, prot_y, dev_y, fmt)
            cols.append(col)
        if side == "LINE":
            # Taps off the incoming lines, out to the last line-side column.
            right = cols[-1].x + 0.25
            for i, x in enumerate(xs):
                main.wires.append(Wire("", (x, tap_y[i]), (right, tap_y[i]),
                                       f"SOURCE:L{i + 1}", "LINE TAP"))
        sheet.columns += cols
    return sheet


def _fill_device(col: Column, d: dict, tap_y, prot_y: float, dev_y: float, fmt: str) -> None:
    kind = d.get("type") or "OTHER"
    symbol, _, prefix = DEVICE_TYPES.get(kind, DEVICE_TYPES["OTHER"])
    tag = d.get("tag") or f"{prefix}{col.col_ref}"
    d["tag"] = tag
    desc = (d.get("description") or "").upper()
    chain = []
    prot = d.get("protection") or ""
    if prot in PROT_SYMBOL:
        ptag = f"{prot}{col.col_ref}"      # e.g. CB402: never clashes with the main FU1
        chain.append((PROT_SYMBOL[prot], ptag, prot_y, MGEO["half"], {"RATING": d.get("rating", "")}))
    chain.append((symbol, tag, dev_y, None, {"MODEL": d.get("model", "")}))
    for sym, t, y, _, attrs in chain:
        col.symbols.append(PlacedSymbol(sym, col.x, y, t, desc if t == tag else "", attrs))
    for i, x in enumerate(phase_xs(col.x)):
        n = i + 1
        _, first_tag, first_y, first_h, _ = chain[0]
        first_top = first_y + (first_h or MGEO["dev_conn"])
        number = "" if len(chain) > 1 else fmt.format(line=col.col_ref, phase=f"L{n}")
        col.wires.append(Wire(number, (x, tap_y[i]), (x, first_top), f"BUS:L{n}",
                              f"{first_tag}:L{n}"))
        if len(chain) > 1:
            psym, ptag, py, ph, _ = chain[0]
            _, dtag, dy, _, _ = chain[1]
            col.wires.append(Wire(fmt.format(line=col.col_ref, phase=f"L{n}"),
                                  (x, py - ph), (x, dy + MGEO["dev_conn"]),
                                  f"{ptag}:T{n}", f"{dtag}:L{n}"))
