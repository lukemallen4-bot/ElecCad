"""Control power: control transformers, DC power supplies and 24VDC circuits.

Plans the sheets they go on, gives blank tags their ACE-style names, and sizes
everything from the loads (sizing.py), bottom up:

    24VDC circuits  ->  power supply load  ->  power supply input VA
    power supplies + other 120V loads  ->  transformer VA  ->  its primary amps
    transformer primary amps  ->  the distribution branch it's fed from

Sheets (section "control", sheet 30 by default):
    one 120VAC sheet per transformer: primary protection, transformer,
        secondary protection, the 120VAC rails and one rung per power supply
        (or, with no transformer, one sheet fed straight from a 120 / 240 V main)
    one 24VDC sheet per power supply: its output, the +24VDC / 0VDC rails and
        one rung per 24VDC circuit; they follow the 120VAC sheets unless
        "24VDC sheets start at" says where

Plain data in, model objects out: no drawing code here, so the checks, the
drawings and the reports all get the same answer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .model import ControlXfmr, DCCircuit, PowerSupply
from .pages import Pager, ladders
from . import sizing as Z

DEFAULTS = {"xfmr_spare": "25", "ps_spare": "25", "ps_efficiency": "85",
            "ground_x2": "yes", "ground_0v": "yes"}
AC_RUNGS = 10          # rungs on a 120VAC sheet, under the transformer
DC_RUNGS = 13          # rungs on a 24VDC sheet, under the supply
MAIN_FED_VOLTS = ("120", "208", "240", "277")   # supplies can run straight off these


def settings(values: dict | None) -> dict[str, str]:
    return {**DEFAULTS, **{k: str(v).strip() for k, v in (values or {}).items() if str(v).strip()}}


def rung_step(n: int, rungs: int) -> int:
    """Every other rung while they fit (room for tags and descriptions), else every rung."""
    return 2 if n <= (rungs + 1) // 2 else 1


def _pct(text: str, default: float) -> float:
    n = Z.number(text)
    return default if n is None else n


@dataclass
class Plan:
    xfmrs: list[ControlXfmr] = field(default_factory=list)
    supplies: list[PowerSupply] = field(default_factory=list)
    circuits: list[DCCircuit] = field(default_factory=list)
    ac_sheets: list[tuple] = field(default_factory=list)   # (page, xfmr or None, [supplies])
    dc_sheets: list[tuple] = field(default_factory=list)   # (page, supply, [circuits])
    dist_amps: dict[str, float] = field(default_factory=dict)   # branch tag -> transformer amps
    dist_floor: dict[str, float] = field(default_factory=dict)  # branch tag -> its transformer's primary fuse
    main_amps: float = 0.0          # transformers straight off the main bus
    main_rails: tuple = ()          # with no transformer: the supply conductors used
    issues: list[tuple] = field(default_factory=list)   # (table, row, field, level, msg)

    @property
    def sheets(self) -> list[int]:
        return [pg.number for pg, *_ in self.ac_sheets] + [pg.number for pg, *_ in self.dc_sheets]


def plan(data: dict, dist_tags: list[tuple[str, int]], main_sheet: int | None,
         n_ladders: int | None = None) -> Plan:
    """data: normalized project data. dist_tags: (tag, sheet) of each
    distribution branch, auto tags included. main_sheet: the main power sheet
    number, or None if it isn't drawn."""
    p = Plan()
    issue = lambda *a: p.issues.append(a)
    rows_x, rows_p, rows_c = data["transformers"], data["power_supplies"], data["dc_circuits"]
    if not (rows_x or rows_p or rows_c):
        return p
    cs = settings(data.get("control_settings"))
    sec = data["sections"]
    start = int(sec["control"]) if str(sec.get("control", "")).isdigit() else 30
    mp = data["main_power"]
    main_names = ("L1", "N") if mp["volts"] in ("120", "277") else ("L1", "L2")
    branch_sheet = {t: s for t, s in dist_tags}
    n = n_ladders or ladders(data)
    pager = Pager(start, n)

    # Transformers, one ladder each.
    for i, r in enumerate(rows_x):
        page = pager.take(AC_RUNGS + 1)
        sheet = page.number
        x = ControlXfmr(
            tag=r["tag"] or f"XF{page.base}", description=r["description"],
            fed_from=r["fed_from"], primary=r["primary"] or mp["volts"],
            secondary=r["secondary"] or "120", other_amps=r["other_amps"],
            pri_protection=r["pri_protection"] or "FU", sec_protection=r["sec_protection"] or "FU",
            model=r["model"], sheet=sheet, pri_names=main_names)
        if x.fed_from:
            if x.fed_from in branch_sheet:
                x.source = f"FROM {x.fed_from}, SHEET {branch_sheet[x.fed_from]}"
            else:
                issue("transformers", i, "fed_from", "error",
                      f"no distribution branch {x.fed_from} (Distribution tab); branches: "
                      + ", ".join(t for t, _ in dist_tags))
        else:
            x.source = "FROM MAIN BUS" + (f", SHEET {main_sheet}" if main_sheet else "")
        p.xfmrs.append(x)
        p.ac_sheets.append((page, x, []))
    xtags = {x.tag: k for k, x in enumerate(p.xfmrs)}
    if len(xtags) < len(p.xfmrs):
        seen = set()
        for i, x in enumerate(p.xfmrs):
            if x.tag in seen:
                issue("transformers", i, "tag", "error", "tag used twice")
            seen.add(x.tag)

    if rows_p and not p.xfmrs:
        # No transformer: the supplies run straight off the main supply.
        p.ac_sheets.append((pager.take(AC_RUNGS + 1), None, []))
        p.main_rails = main_names
        if mp["volts"] not in MAIN_FED_VOLTS:
            issue("power_supplies", -1, "fed_from", "error",
                  f"the supply is {mp['volts']}V: add a control transformer to feed the power "
                  "supplies (120VAC)")

    # Power supplies, a rung each on their transformer's sheet (every other
    # rung while they fit, so each has room for its tag and description).
    groups = []
    for i, r in enumerate(rows_p):
        k = 0
        if r["fed_from"]:
            if r["fed_from"] in xtags:
                k = xtags[r["fed_from"]]
            else:
                issue("power_supplies", i, "fed_from", "error",
                      f"no transformer {r['fed_from']} (Transformers table)")
        groups.append(k)
    for i, (r, k) in enumerate(zip(rows_p, groups)):
        page, x, on = p.ac_sheets[k]
        sheet = page.number
        line = page.base + 1 + len(on) * rung_step(groups.count(k), AC_RUNGS)
        ps = PowerSupply(tag=r["tag"] or f"PS{line}", description=r["description"],
                         fed_from=x.tag if x else "", volts=r["volts"] or "24",
                         load_amps=r["load_amps"], protection=r["protection"] or "CB",
                         model=r["model"], sheet=sheet, line=line,
                         ac_volts=(Z.number(x.secondary) if x else Z.number(mp["volts"])) or 120.0)
        if len(on) >= AC_RUNGS:
            issue("power_supplies", i, "fed_from", "error",
                  f"at most {AC_RUNGS} power supplies on one transformer")
        on.append(ps)
        p.supplies.append(ps)
    ptags = {}
    for i, ps in enumerate(p.supplies):
        if ps.tag in ptags:
            issue("power_supplies", i, "tag", "error", f"also on row {ptags[ps.tag] + 1}")
        ptags.setdefault(ps.tag, i)

    # 24VDC ladders, one per supply: after the 120VAC ones, or from their own start.
    after = pager.next_free()
    if str(sec.get("dc_power", "")).isdigit():
        pager = Pager(int(sec["dc_power"]), n)
    for ps in p.supplies:
        page = pager.take(DC_RUNGS + 1)
        ps.dc_sheet = page.number
        p.dc_sheets.append((page, ps, []))
    ac_nums = {pg.number for pg, *_ in p.ac_sheets}
    dc_nums = [pg.number for pg, *_ in p.dc_sheets]
    if str(sec.get("dc_power", "")).isdigit() and ac_nums & set(dc_nums):
        issue("sections", -1, "dc_power", "error",
              f"24VDC sheets ({dc_nums[0]} to {dc_nums[-1]}) overlap the 120VAC sheets "
              f"({start} to {after - 1})")

    # 24VDC circuits, a rung each on their supply's sheet.
    groups = []
    for i, r in enumerate(rows_c):
        k = 0
        if r["supply"] and r["supply"] not in ptags:
            issue("dc_circuits", i, "supply", "error", f"no power supply {r['supply']}")
        elif r["supply"]:
            k = ptags[r["supply"]]
        groups.append(k)
    for i, (r, k) in enumerate(zip(rows_c, groups)):
        if not p.supplies:
            issue("dc_circuits", i, "supply", "error", "add a power supply first")
            continue
        page, ps, on = p.dc_sheets[k]
        sheet = page.number
        line = page.base + 1 + len(on) * rung_step(groups.count(k), DC_RUNGS)
        prot = r["protection"] or "CB"
        c = DCCircuit(tag=r["tag"] or f"{prot}{line}", description=r["description"],
                      supply=ps.tag, amps=r["amps"], protection=prot, to=r["to"],
                      sheet=sheet, line=line)
        amps = Z.number(r["amps"])
        calc = Z.size_dc_circuit(amps or 0, prot)
        c.calc_rating = Z.amps_small(calc) if calc else ""
        c.rating = (r["rating"] or c.calc_rating).upper()
        if r["amps"] and amps is None:
            issue("dc_circuits", i, "amps", "error", "must be a number of amps")
        elif not amps:
            issue("dc_circuits", i, "amps", "warning", "no load amps: nothing to size it from")
        typed = Z.number(r["rating"])
        if r["rating"] and not typed:
            issue("dc_circuits", i, "rating", "error", "must be a number of amps, e.g. 4A")
        elif typed and amps and typed < amps - 1e-9:
            issue("dc_circuits", i, "rating", "warning", f"below the {Z.amps_text(amps)} load; it would trip")
        if len(on) >= DC_RUNGS:
            issue("dc_circuits", i, "supply", "error", f"at most {DC_RUNGS} circuits on one supply")
        on.append(c)
        p.circuits.append(c)

    # Size the supplies: typed load, else their circuits, else the I/O list (first one only).
    spare, eff = _pct(cs["ps_spare"], 25), _pct(cs["ps_efficiency"], 85)
    io_used = False
    for (i, r), (_, ps, circuits) in zip(enumerate(rows_p), p.dc_sheets):
        typed_load = Z.number(r["load_amps"])
        if r["load_amps"] and typed_load is None:
            issue("power_supplies", i, "load_amps", "error", "must be a number of amps")
        if typed_load:
            ps.load, ps.load_from = typed_load, "TYPED"
        elif circuits:
            ps.load = sum(Z.number(c.amps) or 0 for c in circuits)
            ps.load_from = "CIRCUITS"
        elif data["io"] and not io_used:
            ps.load, ps.load_from = Z.io_estimate(data["io"]), "I/O ESTIMATE"
            io_used = True
            issue("power_supplies", i, "load_amps", "warning",
                  f"load estimated from the I/O list ({Z.amps_text(ps.load)}); type the real "
                  "DC load or list its 24VDC circuits")
        else:
            issue("power_supplies", i, "load_amps", "warning",
                  "no load: type its DC load or list its 24VDC circuits")
        volts = Z.number(ps.volts) or 24
        typed_amps = Z.number(r["rated_amps"])
        if r["rated_amps"] and not typed_amps:
            issue("power_supplies", i, "rated_amps", "error", "must be a number of amps, e.g. 10A")
        s = Z.size_supply(ps.load, volts, ps.ac_volts, spare, eff, typed_amps, ps.protection)
        ps.calc_amps = Z.amps_small(s.amps) if s.amps else ""
        ps.rated_amps = (r["rated_amps"] or ps.calc_amps).upper()
        if ps.rated_amps and not ps.rated_amps.endswith("A"):
            ps.rated_amps += "A"
        ps.watts = (typed_amps or s.amps or 0) * volts
        ps.input_va, ps.input_amps = round(s.input_va, 1), round(s.input_amps, 2)
        ps.calc_rating = Z.amps_small(s.rating) if s.rating else ""
        ps.rating = "" if ps.protection == "NONE" else (r["rating"] or ps.calc_rating).upper()
        for note in s.notes:
            issue("power_supplies", i, "rated_amps", "warning", note)
        if typed_amps and s.design and typed_amps < s.design - 1e-9:
            issue("power_supplies", i, "rated_amps", "warning",
                  f"under the {Z.amps_text(s.design)} needed (load {Z.amps_text(ps.load)} + "
                  f"{spare:g}% spare)")
        typed_rating = Z.number(r["rating"])
        if r["rating"] and not typed_rating:
            issue("power_supplies", i, "rating", "error", "must be a number of amps, e.g. 6A")
        elif typed_rating and s.input_amps and typed_rating < s.input_amps - 1e-9:
            issue("power_supplies", i, "rating", "warning",
                  f"below the {Z.amps_text(s.input_amps)} input current; it would trip")

    # Size the transformers from what's on their secondary.
    xspare = _pct(cs["xfmr_spare"], 25)
    for (i, r), (sheet, x, on) in zip(enumerate(rows_x), p.ac_sheets):
        vp, vs = Z.number(x.primary), Z.number(x.secondary)
        if not vp:
            issue("transformers", i, "primary", "error", "must be a voltage, e.g. 480")
        if not vs:
            issue("transformers", i, "secondary", "error", "must be a voltage, e.g. 120")
        other = Z.number(r["other_amps"])
        if r["other_amps"] and other is None:
            issue("transformers", i, "other_amps", "error", "must be a number of amps")
        x.load_va = round(sum(ps.input_va for ps in on) + (other or 0) * (vs or 0), 1)
        typed_va = Z.va_number(r["va"])
        if r["va"] and not typed_va:
            issue("transformers", i, "va", "error", "must be a size, e.g. 500VA or 1.5KVA")
        s = Z.size_transformer(x.load_va, vp or 0, vs or 0, xspare, typed_va,
                               x.pri_protection, x.sec_protection)
        x.design_va = round(s.design_va, 1)
        x.calc_va = Z.va_text(s.va)
        x.va = Z.va_text(typed_va) if typed_va else x.calc_va
        x.pri_amps, x.sec_amps = round(s.pri_amps, 3), round(s.sec_amps, 3)
        x.calc_pri = Z.amps_small(s.pri_rating) if s.pri_rating else ""
        x.calc_sec = Z.amps_small(s.sec_rating) if s.sec_rating else ""
        x.pri_max = Z.amps_text(s.pri_max) if s.pri_max else ""
        x.sec_max = Z.amps_text(s.sec_max) if s.sec_max else ""
        x.rule = s.rule
        x.pri_rating = (r["pri_rating"] or x.calc_pri).upper()
        x.sec_rating = "" if x.sec_protection == "NONE" else (r["sec_rating"] or x.calc_sec).upper()
        if not x.load_va:
            issue("transformers", i, "va", "warning",
                  "no load: add power supplies fed from it, or other 120V loads")
        for note in s.notes:
            issue("transformers", i, "va", "warning", note)
        for k in ("pri_rating", "sec_rating"):
            if r[k] and not Z.number(r[k]):
                issue("transformers", i, k, "error", "must be a number of amps, e.g. 3A")
        for f, msg in Z.check_transformer(typed_va, Z.number(r["pri_rating"]),
                                          Z.number(r["sec_rating"]), s):
            issue("transformers", i, f, "warning", msg)
        sec_typed = Z.number(r["sec_rating"])
        if sec_typed and vs and x.load_va and sec_typed < x.load_va / vs - 1e-9:
            issue("transformers", i, "sec_rating", "warning",
                  f"below the {Z.amps_text(x.load_va / vs)} load; it would trip")
        if x.fed_from:
            p.dist_amps[x.fed_from] = p.dist_amps.get(x.fed_from, 0) + x.pri_amps
            p.dist_floor[x.fed_from] = max(p.dist_floor.get(x.fed_from, 0),
                                           Z.number(x.pri_rating) or 0)
        else:
            p.main_amps += x.pri_amps
    return p


def sizing_rows(p: Plan) -> dict[str, list[dict]]:
    """What the app shows in each control table's Calculated column."""
    xs = [{"text": f"load {Z.va_text(round(x.load_va))} · <b>{x.calc_va or '?'}</b> · "
                   f"pri {x.pri_protection} <b>{x.calc_pri or '?'}</b>" +
                   (f" · sec {x.sec_protection} <b>{x.calc_sec or '?'}</b>" if x.sec_protection != "NONE" else ""),
           "title": f"Sized for {Z.va_text(round(x.design_va))} (load + spare)\n"
                    f"Rated {Z.amps_text(x.pri_amps)} primary, {Z.amps_text(x.sec_amps)} secondary\n"
                    f"{x.rule}: max {x.pri_max or '-'} primary, {x.sec_max or '-'} secondary"}
          if x.load_va else {"text": "", "title": ""} for x in p.xfmrs]
    ps = [{"text": f"load {Z.amps_text(s.load)} · <b>{s.calc_amps or '?'}</b> · in "
                   f"{Z.amps_text(s.input_amps)}" +
                   (f" · {s.protection} <b>{s.calc_rating}</b>" if s.calc_rating else ""),
           "title": f"Load from: {s.load_from.lower()}\n{s.watts:g}W output, "
                    f"{s.input_va:g}VA input at {s.ac_volts:g}VAC"}
          if s.load else {"text": "", "title": ""} for s in p.supplies]
    cs = [{"text": f"<b>{c.protection} {c.calc_rating}</b>" if c.calc_rating else "",
           "title": f"125% of {c.amps}A" if c.calc_rating else ""} for c in p.circuits]
    return {"transformers": xs, "power_supplies": ps, "dc_circuits": cs}
