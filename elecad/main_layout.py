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
from .symbols import PX2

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

VOLTS = ["480", "600", "240", "208", "277", "120"]
PHASES = ["3", "1"]
HERTZ = ["60", "50"]

DEFAULTS = {
    "volts": "480",
    "phases": "3",
    "hz": "60",
    "source": "UTILITY",
    "other_fla": "",
    "fla": "",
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


def supply_text(s: dict) -> str:
    """e.g. 480VAC 3PH 60HZ, or 120VAC 1PH 60HZ."""
    return f"{s['volts']}VAC {s['phases']}PH {s['hz']}HZ"


def conductors(s: dict) -> tuple[str, ...]:
    """Names of the incoming conductors (ground is drawn separately)."""
    if s["phases"] == "3" and s["volts"] not in ("120", "277"):
        return ("L1", "L2", "L3")
    return ("L1", "N") if s["volts"] in ("120", "277") else ("L1", "L2")


def parse_supply(text: str) -> dict[str, str]:
    """Volts, phases and Hz from an older free-text supply like '480VAC 3PH 60HZ'."""
    out = {}
    m = re.search(r"(\d{3})\s*V", text.upper())
    if m and m.group(1) in VOLTS:
        out["volts"] = m.group(1)
    m = re.search(r"([13])\s*(PH|PHASE)", text.upper())
    if m:
        out["phases"] = m.group(1)
    m = re.search(r"(50|60)\s*HZ", text.upper())
    if m:
        out["hz"] = m.group(1)
    return out


def _amps(text: str) -> float:
    m = re.search(r"\d+(\.\d+)?", text or "")
    return float(m.group(0)) if m else 0.0


def full_load_amps(project: Project, motors=None) -> str:
    """Panel full-load amps at the main disconnect: what you typed, or the sum
    of the motor FLAs plus any other loads. '' when there's nothing to add."""
    s = settings(project)
    if s["fla"]:
        return s["fla"].upper() if s["fla"].upper().endswith("A") else f"{s['fla']}A"
    if motors is None:
        motors = [b.motor for sh in project.sheets for b in sh.branches]
    # Loads on distribution branches that aren't motors count too.
    other = sum(_amps(f.dist.max_amps) for sh in project.sheets for f in sh.feeders)
    # Control transformers tapped straight off the main bus (the rest are in their branch).
    other += sum(c.owner.pri_amps for sh in project.sheets if sh.kind == "ac"
                 for c in sh.columns if c.owner is not None and not c.owner.fed_from)
    total = sum(_amps(m.fla) for m in motors) + _amps(s["other_fla"]) + other
    return f"{total:g}A" if total else ""


def _digits(tag: str) -> str:
    return re.sub(r"\D", "", tag) or "1"


def source_lines(project: Project) -> list[str]:
    s = settings(project)
    lines = [f"POWER SOURCE: {s['source'].upper()}", supply_text(s)]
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
    names = conductors(s)
    poles = "3" if len(names) == 3 else "2"
    main = Column(col_ref=number * 100, x=g["main_x"], side="MAIN")
    xs = pole_xs(main.x, poles)

    # Incoming supply -> main disconnect (or breaker) -> fuses -> bus.
    src = "SRC3" if poles == "3" else ("SRC2N" if names[1] == "N" else "SRC2")
    main.symbols.append(PlacedSymbol(src, main.x, g["src_y"], "", "", {}))
    disc_tag = s["disc_tag"] or "DS1"
    # 120 / 277 V (L1 + N): only L1 is switched and protected; N runs straight through.
    neutral = names[-1] == "N"
    sw = "1P" if neutral else poles
    chain = []
    if s["disconnect"] == "CIRCUIT BREAKER":
        chain.append((f"CB{sw}", disc_tag, g["disc_y"], {"RATING": s["disc_rating"]}))
    else:
        chain.append((f"MDISC{sw}", disc_tag, g["disc_y"], {"RATING": s["disc_rating"]}))
        if s["disconnect"] == "FUSED DISCONNECT":
            chain.append((f"FU{sw}", f"FU{_digits(disc_tag)}", g["fuse_y"],
                          {"RATING": s["fuse_rating"]}))
    sym_x = xs[0] if neutral else main.x
    for sym, tag, y, attrs in chain:
        main.symbols.append(PlacedSymbol(sym, sym_x, y, tag, "", attrs))
    h = g["half"]
    for i, (x, name) in enumerate(zip(xs, names)):
        n = i + 1
        if name == "N":
            main.wires.append(Wire(fmt.format(line=main.col_ref, phase="N"),
                                   (x, g["src_y"]), (x, g["bus_y"][i]), "SOURCE:N", "BUS:N"))
            main.wires.append(Wire("", (x, g["bus_y"][i]), (g["bus_right_x"], g["bus_y"][i]),
                                   "BUS:N", "BUS"))
            continue
        main.wires.append(Wire("", (x, g["src_y"]), (x, chain[0][2] + h),
                               f"SOURCE:{name}", f"{chain[0][1]}:{name}"))
        for (_, ta, ya, _), (_, tb, yb, _) in zip(chain, chain[1:]):
            main.wires.append(Wire(fmt.format(line=main.col_ref, phase=f"D{n}"),
                                   (x, ya - h), (x, yb + h), f"{ta}:T{n}", f"{tb}:L{n}"))
        last_tag, last_y = chain[-1][1], chain[-1][2]
        main.wires.append(Wire(fmt.format(line=main.col_ref, phase=name),
                               (x, last_y - h), (x, g["bus_y"][i]),
                               f"{last_tag}:T{n}", f"BUS:{name}"))
        main.wires.append(Wire("", (x, g["bus_y"][i]), (g["bus_right_x"], g["bus_y"][i]),
                               f"BUS:{name}", "BUS"))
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
            _fill_device(col, d, tap_y, prot_y, dev_y, fmt, names)
            cols.append(col)
        if side == "LINE":
            # Taps off the incoming lines, out to the last line-side column.
            right = pole_xs(cols[-1].x, poles)[-1]
            for i, x in enumerate(xs):
                main.wires.append(Wire("", (x, tap_y[i]), (right, tap_y[i]),
                                       f"SOURCE:{names[i]}", "LINE TAP"))
        sheet.columns += cols
    return sheet


def pole_xs(cx: float, poles: str) -> tuple[float, ...]:
    return phase_xs(cx) if poles == "3" else tuple(cx + dx for dx in PX2)


def _fill_device(col: Column, d: dict, tap_y, prot_y: float, dev_y: float, fmt: str,
                 names=("L1", "L2", "L3")) -> None:
    kind = d.get("type") or "OTHER"
    symbol, _, prefix = DEVICE_TYPES.get(kind, DEVICE_TYPES["OTHER"])
    poles = "3" if len(names) == 3 else "2"
    neutral = names[-1] == "N"
    symbol = symbol[:-1] + poles
    tag = d.get("tag") or f"{prefix}{col.col_ref}"
    d["tag"] = tag
    desc = (d.get("description") or "").upper()
    chain = []
    prot = d.get("protection") or ""
    if prot in PROT_SYMBOL:
        ptag = f"{prot}{col.col_ref}"      # e.g. CB402: never clashes with the main FU1
        chain.append((PROT_SYMBOL[prot][:-1] + ("1P" if neutral else poles), ptag, prot_y,
                      MGEO["half"], {"RATING": d.get("rating", "")}))
    chain.append((symbol, tag, dev_y, None, {"MODEL": d.get("model", "")}))
    xs = pole_xs(col.x, poles)
    for sym, t, y, _, attrs in chain:
        x = xs[0] if neutral and t != tag else col.x      # 1-pole protection sits on L1
        col.symbols.append(PlacedSymbol(sym, x, y, t, desc if t == tag else "", attrs))
    for i, (x, name) in enumerate(zip(xs, names)):
        n = i + 1
        if name == "N":                 # neutral: straight from the bus to the device
            col.wires.append(Wire(fmt.format(line=col.col_ref, phase="N"), (x, tap_y[i]),
                                  (x, dev_y + MGEO["dev_conn"]), "BUS:N", f"{tag}:N"))
            continue
        _, first_tag, first_y, first_h, _ = chain[0]
        first_top = first_y + (first_h or MGEO["dev_conn"])
        number = "" if len(chain) > 1 else fmt.format(line=col.col_ref, phase=name)
        col.wires.append(Wire(number, (x, tap_y[i]), (x, first_top), f"BUS:{name}",
                              f"{first_tag}:{name}"))
        if len(chain) > 1:
            psym, ptag, py, ph, _ = chain[0]
            _, dtag, dy, _, _ = chain[1]
            col.wires.append(Wire(fmt.format(line=col.col_ref, phase=name),
                                  (x, py - ph), (x, dy + MGEO["dev_conn"]),
                                  f"{ptag}:T{n}", f"{dtag}:L{n}"))
