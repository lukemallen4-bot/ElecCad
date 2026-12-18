"""Sizing engine: breaker / fuse ratings and conductor sizes from the loads.

Plain numbers and NEC tables only, no drawing code, so the checks, the
drawings and the reports all get the same answer. The rules follow the 2023
NEC (copper conductors):

  Motor full-load current  Table 430.250 by HP and voltage (430.6(A)(1)),
                           or the FLA column when the table has no entry
  Motor branch protection  Table 430.52(C)(1): inverse-time breaker 250 %,
                           time-delay fuse 175 %, non-time-delay fuse 300 %,
                           instantaneous-trip (MCP) 800 %; next size up allowed
  Feeder to motors         conductor >= 125 % of the largest motor FLC + the
                           other FLCs + other loads (430.24); protection no more
                           than the largest branch protection + the other FLCs
                           + other loads, rounded down (430.62(A), 430.63)
  Other loads              conductor and protection >= 125 % of continuous +
                           100 % of non-continuous load (210.19 / 215.2 /
                           215.3); next standard size up (240.4(B)); small
                           conductors capped at 15 / 20 / 30 A (240.4(D))
  Conductor ampacity       Table 310.16, 75 C column (or 60 C, a setting)
  Standard sizes           240.6(A)

Everything here is a suggestion: a rating or wire size typed in the project
wins, and check() says when it falls outside these rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# 240.6(A), 2023 edition (10 A added).
STANDARD_SIZES = [10, 15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100, 110, 125, 150,
                  175, 200, 225, 250, 300, 350, 400, 450, 500, 600, 700, 800, 1000, 1200,
                  1600, 2000, 2500, 3000, 4000, 5000, 6000]

# Table 310.16, copper, not more than three current-carrying conductors.
# gauge: (60 C, 75 C)
AMPACITY = {
    "14": (15, 20), "12": (20, 25), "10": (30, 35), "8": (40, 50), "6": (55, 65),
    "4": (70, 85), "3": (85, 100), "2": (95, 115), "1": (110, 130),
    "1/0": (125, 150), "2/0": (145, 175), "3/0": (165, 200), "4/0": (195, 230),
    "250": (215, 255), "300": (240, 285), "350": (260, 310), "400": (280, 335),
    "500": (320, 380), "600": (350, 420), "750": (400, 475),
}
GAUGE_ORDER = list(AMPACITY)
# 240.4(D): largest protection on small copper conductors (not motor circuits, 240.4(G)).
SMALL_CONDUCTOR_MAX = {"14": 15, "12": 20, "10": 30}
TEMPS = ["75", "60"]

# Table 430.250, three-phase squirrel-cage motors, full-load amps.
# HP: {motor volts: amps}
_V = (115, 200, 208, 230, 460, 575)
_T430_250 = {
    0.5: (4.4, 2.5, 2.4, 2.2, 1.1, 0.9),
    0.75: (6.4, 3.7, 3.5, 3.2, 1.6, 1.3),
    1: (8.4, 4.8, 4.6, 4.2, 2.1, 1.7),
    1.5: (12.0, 6.9, 6.6, 6.0, 3.0, 2.4),
    2: (13.6, 7.8, 7.5, 6.8, 3.4, 2.7),
    3: (None, 11.0, 10.6, 9.6, 4.8, 3.9),
    5: (None, 17.5, 16.7, 15.2, 7.6, 6.1),
    7.5: (None, 25.3, 24.2, 22.0, 11.0, 9.0),
    10: (None, 32.2, 30.8, 28.0, 14.0, 11.0),
    15: (None, 48.3, 46.2, 42.0, 21.0, 17.0),
    20: (None, 62.1, 59.4, 54.0, 27.0, 22.0),
    25: (None, 78.2, 74.8, 68.0, 34.0, 27.0),
    30: (None, 92.0, 88.0, 80.0, 40.0, 32.0),
    40: (None, 120.0, 114.0, 104.0, 52.0, 41.0),
    50: (None, 150.0, 143.0, 130.0, 65.0, 52.0),
    60: (None, 177.0, 169.0, 154.0, 77.0, 62.0),
    75: (None, 221.0, 211.0, 192.0, 96.0, 77.0),
    100: (None, 285.0, 273.0, 248.0, 124.0, 99.0),
    125: (None, 359.0, 343.0, 312.0, 156.0, 125.0),
    150: (None, 414.0, 396.0, 360.0, 180.0, 144.0),
    200: (None, 552.0, 528.0, 480.0, 240.0, 192.0),
    250: (None, None, None, None, 302.0, 242.0),
    300: (None, None, None, None, 361.0, 289.0),
    350: (None, None, None, None, 414.0, 336.0),
    400: (None, None, None, None, 477.0, 382.0),
    450: (None, None, None, None, 515.0, 412.0),
    500: (None, None, None, None, 590.0, 472.0),
}
# System voltage -> the motor voltage column it uses.
_MOTOR_VOLTS = {120: 115, 115: 115, 200: 200, 208: 208, 220: 230, 230: 230, 240: 230,
                440: 460, 460: 460, 480: 460, 550: 575, 575: 575, 600: 575}

# Table 430.52(C)(1): maximum branch protection, percent of motor FLC.
BRANCH_PERCENT = {"CB": 250, "MCP": 800, "FU_TD": 175, "FU_NTD": 300}
FUSE_TYPES = ["TIME-DELAY", "NON-TIME-DELAY"]


# ---- Reading values ---------------------------------------------------------

def number(text) -> float | None:
    """'15A' -> 15, '7.6' -> 7.6, '1/2' -> 0.5, '1-1/2' -> 1.5, '' -> None."""
    s = str(text or "").strip().upper()
    m = re.match(r"(\d+)\s*-\s*(\d+)/(\d+)", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    m = re.match(r"(\d+)/(\d+)", s)
    if m:
        return int(m.group(1)) / int(m.group(2))
    m = re.search(r"\d+(\.\d+)?", s)
    return float(m.group(0)) if m else None


def gauge(text) -> str:
    """'#8 AWG' -> '8', '2/0' -> '2/0', '250 KCMIL' -> '250', unknown -> ''."""
    m = re.search(r"(\d+/0|\d+)", str(text or ""))
    return m.group(1) if m and m.group(1) in AMPACITY else ""


def amps_text(a: float | None) -> str:
    return "" if a is None else f"{a:.1f}".rstrip("0").rstrip(".") + "A"


def wire_text(g: str) -> str:
    if not g:
        return ""
    return f"{g} KCMIL" if g.isdigit() and int(g) >= 250 else f"#{g} AWG"


# ---- Tables -----------------------------------------------------------------

# 240.6(A): fuses also come in 1, 3, 6 and 601 A.
FUSE_SIZES = sorted(STANDARD_SIZES + [1, 3, 6, 601])


def _sizes(protection: str = "CB") -> list[int]:
    return FUSE_SIZES if (protection or "CB").upper() == "FU" else STANDARD_SIZES


def standard_up(a: float, protection: str = "CB") -> int | None:
    """Smallest standard rating at or above a (None past the table)."""
    return next((s for s in _sizes(protection) if s >= a - 1e-9), None)


def standard_down(a: float, protection: str = "CB") -> int | None:
    """Largest standard rating at or below a (None under the smallest)."""
    below = [s for s in _sizes(protection) if s <= a + 1e-9]
    return below[-1] if below else None


def ampacity(g: str, temp: str = "75") -> int:
    return AMPACITY[g][1 if str(temp) != "60" else 0] if g in AMPACITY else 0


def table_flc(hp, volts) -> float | None:
    """Table 430.250 full-load current for a 3-phase motor, or None."""
    h, v = number(hp), number(volts)
    if h is None or v is None:
        return None
    col = _MOTOR_VOLTS.get(int(round(v)))
    row = next((r for k, r in _T430_250.items() if abs(k - h) < 1e-6), None)
    if col is None or row is None:
        return None
    return row[_V.index(col)]


def conductor(amps: float, temp: str = "75", protection: float | None = None,
              motor: bool = False) -> str:
    """Smallest copper conductor that carries amps and, for circuits that aren't
    motor circuits, is protected by the given rating (240.4(B) and (D))."""
    for g in GAUGE_ORDER:
        amp = ampacity(g, temp)
        if amp < amps - 1e-9:
            continue
        if not motor and protection:
            if g in SMALL_CONDUCTOR_MAX and protection > SMALL_CONDUCTOR_MAX[g]:
                continue
            if protection > amp and not (protection <= 800 and protection <= (standard_up(amp) or 0)):
                continue
        return g
    return ""


# ---- Motors -----------------------------------------------------------------

def motor_current(m: dict) -> tuple[float, str]:
    """(amps, where it came from) for a motor row: Table 430.250, else its FLA."""
    flc = table_flc(m.get("hp"), m.get("volts") or "480")
    if flc is not None:
        return flc, "TABLE 430.250"
    fla = number(m.get("fla"))
    return (fla or 0.0), ("FLA" if fla else "NONE")


def motor_branch_max(m: dict, fuse_type: str = "TIME-DELAY") -> float:
    """Largest branch protection allowed for a motor (Table 430.52(C)(1),
    next standard size up allowed), or the motor's own rating if typed."""
    typed = number(m.get("rating"))
    if typed:
        return typed
    flc, _ = motor_current(m)
    prot = (m.get("protection") or "CB").upper()
    key = prot if prot != "FU" else ("FU_NTD" if fuse_type == "NON-TIME-DELAY" else "FU_TD")
    limit = flc * BRANCH_PERCENT.get(key, 250) / 100
    if prot == "MCP":
        return limit                    # adjustable trip, set per its listing
    return float(standard_up(limit) or limit)


# ---- A distribution branch ----------------------------------------------------

@dataclass
class Sizing:
    load: float = 0.0               # amps the branch carries (sum of FLCs + other load)
    design: float = 0.0             # amps the conductor must carry
    rating: int | None = None       # suggested breaker / fuse rating
    max_rating: float | None = None # largest rating allowed (motor feeders)
    wire: str = ""                  # suggested conductor gauge
    rule: str = ""                  # which rule set it
    motors: list[str] = field(default_factory=list)
    supplies: list[str] = field(default_factory=list)   # 3-phase power supplies it feeds
    notes: list[str] = field(default_factory=list)


def is_supply(m: dict) -> bool:
    """A motor-list row that is a 3-phase power supply (starter PWS), not a motor."""
    return (m.get("starter") or "").upper() == "PWS"


def feeds_list(text: str) -> list[str]:
    """Motor tags from the Feeds column: 'M101, M102 M103' -> [...]."""
    return [t for t in re.split(r"[\s,;]+", str(text or "").strip().upper()) if t]


def size_branch(row: dict, motors: dict[str, dict], temp: str = "75",
                fuse_type: str = "TIME-DELAY") -> Sizing:
    """Size one distribution branch. row: a distribution row; motors: the motor
    rows by tag (tags the branch feeds that aren't there are skipped)."""
    s = Sizing()
    rows = [motors[t] for t in feeds_list(row.get("feeds", "")) if t in motors]
    # 3-phase power supplies (starter PWS) on the branch are ordinary loads, not motors.
    supplies = [m for m in rows if is_supply(m)]
    fed = [m for m in rows if not is_supply(m)]
    s.motors = [m["motor_tag"].upper() for m in fed]
    s.supplies = [m["motor_tag"].upper() for m in supplies]
    other = (number(row.get("max_amps")) or 0.0) + sum(number(m.get("fla")) or 0.0 for m in supplies)
    continuous = (row.get("continuous") or "YES").upper() != "NO"
    other_design = other * (1.25 if continuous else 1.0)
    prot = (row.get("protection") or "CB").upper()
    if fed:
        flcs = [motor_current(m)[0] for m in fed]
        big = max(range(len(fed)), key=lambda i: flcs[i])
        s.load = sum(flcs) + other
        s.design = 1.25 * flcs[big] + sum(flcs) - flcs[big] + other_design
        branch = [motor_branch_max(m, fuse_type) for m in fed]
        top = max(range(len(fed)), key=lambda i: branch[i])
        s.max_rating = branch[top] + sum(flcs) - flcs[top] + other
        s.rating = standard_down(s.max_rating, prot)
        if s.rating is None or s.rating < s.load:
            s.rating = standard_up(s.design, prot)
            s.notes.append(f"the 430.62 maximum ({amps_text(s.max_rating)}) is under the smallest "
                           f"standard size that carries the load; {s.rating}A suggested, check it")
        s.wire = conductor(s.design, temp, motor=True)
        s.rule = "430.24 / 430.62" if not other else "430.24 / 430.63"
    else:
        s.load = other
        s.design = other_design
        s.rating = standard_up(max(s.design, 0.01), prot) if other else None
        s.wire = conductor(s.design, temp, s.rating) if other else ""
        s.rule = ("215.2 / 240.4, 125% CONTINUOUS" if continuous else "215.2 / 240.4") if other else ""
    if s.design and not s.wire:
        s.notes.append("more than one 750 KCMIL conductor carries; use parallel sets")
    return s


def used(row: dict, s: Sizing) -> tuple[str, str]:
    """(rating, wire) as drawn: what was typed, else the suggestion."""
    rating = row.get("rating", "").strip() or (f"{s.rating}A" if s.rating else "")
    wire = row.get("wire_size", "").strip() or wire_text(s.wire)
    return rating.upper(), wire.upper()


def check(row: dict, s: Sizing, temp: str = "75") -> list[tuple[str, str]]:
    """(field, message) for typed values outside the rules. Blank fields use the
    suggestion, so they never get a message."""
    out = []
    t_rating, t_wire = number(row.get("rating")), gauge(row.get("wire_size"))
    if row.get("wire_size", "").strip() and not t_wire:
        out.append(("wire_size", "wire size not recognised (e.g. #8 AWG, 2/0, 250 KCMIL)"))
    if t_wire and s.design and ampacity(t_wire, temp) < s.design - 1e-9:
        out.append(("wire_size",
                    f"below code minimum: {wire_text(t_wire)} carries {ampacity(t_wire, temp)}A at "
                    f"{temp}C, this branch needs {amps_text(s.design)} ({wire_text(s.wire)})"))
    rating = t_rating or s.rating
    if t_rating and s.load:
        if s.motors and s.max_rating and t_rating > s.max_rating + 1e-9 \
                and t_rating > (s.rating or 0):
            out.append(("rating", f"above the 430.62 maximum of {amps_text(s.max_rating)}"))
        if not s.motors and t_rating < s.design - 1e-9:
            out.append(("rating", f"below code minimum: needs at least {amps_text(s.design)}"
                                  + (f" ({s.rating}A standard)" if s.rating and s.rating > s.design + 1e-9 else "")))
        elif s.motors and t_rating < s.load - 1e-9:
            out.append(("rating", f"below the {amps_text(s.load)} load; it would trip"))
    if t_wire and rating and not s.motors:
        amp = ampacity(t_wire, temp)
        cap = SMALL_CONDUCTOR_MAX.get(t_wire)
        if (cap and rating > cap) or (rating > amp and not (rating <= 800 and rating <= (standard_up(amp) or 0))):
            out.append(("wire_size", f"{wire_text(t_wire)} isn't protected by a {rating:g}A "
                                     f"{'breaker' if (row.get('protection') or 'CB') == 'CB' else 'fuse'} (240.4)"))
    return out


# ---- Control power: transformers, power supplies, 24VDC circuits ----------------
#
#   Control transformer   size (VA) >= the loads on its secondary + spare capacity,
#                         next standard size up. Protection by Table 450.3(B)
#                         (transformers 1000 V and less):
#                           primary + secondary protection: primary <= 250 %,
#                           secondary <= 125 % (9 A or more, next size up allowed)
#                           or <= 167 % (under 9 A)
#                           primary only: <= 125 % (9 A or more, next size up
#                           allowed), 167 % (2 to 9 A), 300 % (under 2 A)
#                         The calculated rating is the largest standard size
#                         within the limit, so the transformer's inrush rides through.
#   Power supply          output >= DC load + spare capacity, next standard size;
#                         input = output watts / efficiency; input protection
#                         >= 125 % of the input current (check the supply's data sheet).
#   24VDC circuit         protection >= 125 % of its load (continuous).

XFMR_SIZES = [50, 75, 100, 150, 200, 250, 300, 350, 500, 750, 1000, 1500, 2000, 3000,
              5000, 7500, 10000, 15000, 25000]
PS_WATTS = [30, 60, 120, 240, 480, 960]   # 24V: 1.25, 2.5, 5, 10, 20, 40 A
# Small fuses (Class CC / midget, time-delay) and supplementary breakers.
SMALL_FUSES = [0.5, 0.6, 0.8, 1, 1.25, 1.5, 1.6, 2, 2.5, 3, 3.2, 3.5, 4, 5, 6, 6.25, 7, 8,
               10, 12, 15, 20, 25, 30, 35, 40, 45, 50, 60]
SMALL_BREAKERS = [0.5, 1, 2, 3, 4, 5, 6, 7, 8, 10, 13, 15, 16, 20, 25, 30, 35, 40, 45, 50, 60]
CONTROL_PROTECTIONS = ["FU", "CB"]
SEC_PROTECTIONS = ["FU", "CB", "NONE"]
PS_PROTECTIONS = ["CB", "FU", "NONE"]
# Rough 24VDC current per I/O point, used only when a supply's load is left
# blank and it has no circuits listed: the input current of a DC input, plus a
# sensor's own supply, or the coil / lamp on an output. A starting point only.
IO_AMPS = {"DI": 0.008, "PROX": 0.025, "CR": 0.05, "LT": 0.04, "SOL": 0.25, "DO": 0.05}


def _small(protection: str) -> list[float]:
    return SMALL_FUSES if (protection or "FU").upper() == "FU" else SMALL_BREAKERS


def small_up(a: float, protection: str = "CB") -> float | None:
    """Smallest small fuse / breaker at or above a (bigger loads use 240.6)."""
    size = next((s for s in _small(protection) if s >= a - 1e-9), None)
    return size if size is not None else standard_up(a, protection)


def small_down(a: float, protection: str = "CB") -> float | None:
    sizes = sorted(set(_small(protection) + _sizes(protection)))
    below = [s for s in sizes if s <= a + 1e-9]
    return below[-1] if below else None


def va_text(va: float | None) -> str:
    """500 -> '500VA', 1500 -> '1.5KVA'."""
    if not va:
        return ""
    if va >= 1000:
        return f"{va / 1000:g}KVA"
    return f"{va:g}VA"


def va_number(text) -> float | None:
    """'500VA' -> 500, '1.5KVA' / '1.5 kVA' -> 1500, '500' -> 500."""
    n = number(text)
    if n is None:
        return None
    return n * 1000 if "K" in str(text).upper() else n


def amps_small(a: float | None) -> str:
    return "" if a is None else f"{a:g}A"


@dataclass
class XfmrSizing:
    load_va: float = 0.0
    design_va: float = 0.0
    va: float | None = None         # suggested size
    pri_amps: float = 0.0           # rated, at the size used
    sec_amps: float = 0.0
    pri_rating: float | None = None
    pri_max: float | None = None
    sec_rating: float | None = None
    sec_max: float | None = None
    rule: str = ""
    notes: list[str] = field(default_factory=list)


def size_transformer(load_va: float, primary_v: float, secondary_v: float,
                     spare: float = 25, typed_va: float | None = None,
                     pri_prot: str = "FU", sec_prot: str = "FU") -> XfmrSizing:
    s = XfmrSizing(load_va=load_va, design_va=load_va * (1 + spare / 100))
    s.va = next((v for v in XFMR_SIZES if v >= s.design_va - 1e-9), None) if load_va else None
    if load_va and s.va is None:
        s.notes.append(f"{va_text(s.design_va)} is past the largest control transformer size; "
                       "split the loads")
    va = typed_va or s.va
    if not va or not primary_v or not secondary_v:
        return s
    s.pri_amps, s.sec_amps = va / primary_v, va / secondary_v
    ip, is_ = s.pri_amps, s.sec_amps
    if (sec_prot or "FU").upper() != "NONE":
        s.pri_max = 2.5 * ip
        s.pri_rating = small_down(s.pri_max, pri_prot)
        if is_ >= 9:
            s.sec_max = float(small_up(1.25 * is_, sec_prot) or 1.25 * is_)
            s.sec_rating = s.sec_max
            s.rule = "450.3(B): PRI 250%, SEC 125%"
        else:
            s.sec_max = 1.67 * is_
            s.sec_rating = small_down(s.sec_max, sec_prot)
            s.rule = "450.3(B): PRI 250%, SEC 167%"
    else:
        if ip >= 9:
            s.pri_max = float(small_up(1.25 * ip, pri_prot) or 1.25 * ip)
            s.pri_rating = s.pri_max
            s.rule = "450.3(B): PRI ONLY 125%"
        else:
            pct = 1.67 if ip >= 2 else 3.0
            s.pri_max = pct * ip
            s.pri_rating = small_down(s.pri_max, pri_prot)
            s.rule = f"450.3(B): PRI ONLY {pct * 100:.0f}%"
    if s.pri_rating is None:
        s.notes.append("no standard primary fuse / breaker that small; check the transformer")
    if s.sec_rating is not None and load_va and s.sec_rating < load_va / secondary_v - 1e-9:
        s.notes.append("the secondary protection is under the load; use a bigger transformer")
    return s


def check_transformer(typed_va: float | None, pri: float | None, sec: float | None,
                      s: XfmrSizing) -> list[tuple[str, str]]:
    out = []
    if typed_va and s.design_va and typed_va < s.design_va - 1e-9:
        out.append(("va", f"under the {va_text(round(s.design_va))} needed "
                          f"(load {va_text(round(s.load_va))} + spare)"))
    if pri and s.pri_max and pri > s.pri_max + 1e-9:
        out.append(("pri_rating", f"above the 450.3(B) maximum of {amps_text(s.pri_max)}"))
    if sec and s.sec_max and sec > s.sec_max + 1e-9:
        out.append(("sec_rating", f"above the 450.3(B) maximum of {amps_text(s.sec_max)}"))
    return out


@dataclass
class PSSizing:
    load: float = 0.0               # DC amps
    design: float = 0.0             # with spare capacity
    watts: float | None = None      # suggested size, watts
    amps: float | None = None       # suggested size, amps at its volts
    input_va: float = 0.0           # at the size used
    input_amps: float = 0.0
    rating: float | None = None     # suggested input protection
    notes: list[str] = field(default_factory=list)


def size_supply(load: float, volts: float, ac_volts: float, spare: float = 25,
                efficiency: float = 85, typed_amps: float | None = None,
                protection: str = "CB") -> PSSizing:
    s = PSSizing(load=load, design=load * (1 + spare / 100))
    if load and volts:
        need = s.design * volts
        s.watts = next((w for w in PS_WATTS if w >= need - 1e-9), None)
        if s.watts is None:
            s.notes.append(f"{need:.0f}W is more than one {PS_WATTS[-1]}W supply; "
                           "split the loads over two supplies")
        else:
            s.amps = round(s.watts / volts, 2)
    watts = (typed_amps * volts) if typed_amps else s.watts
    if watts and ac_volts:
        s.input_va = watts / max(efficiency, 1) * 100
        s.input_amps = s.input_va / ac_volts
        if (protection or "CB").upper() != "NONE":
            s.rating = small_up(1.25 * s.input_amps, protection)
    return s


def size_dc_circuit(amps: float, protection: str = "CB") -> float | None:
    return small_up(1.25 * amps, protection) if amps else None


def io_estimate(rows: list[dict]) -> float:
    """Rough 24VDC load of an I/O list (see IO_AMPS)."""
    total = 0.0
    for r in rows:
        dev = (r.get("device") or "").upper()
        if (r.get("io_type") or "").upper() == "DI":
            total += IO_AMPS["DI"] + (IO_AMPS["PROX"] if dev == "PROX" else 0)
        elif (r.get("io_type") or "").upper() == "DO":
            total += IO_AMPS.get(dev, IO_AMPS["DO"])
    return round(total, 3)
