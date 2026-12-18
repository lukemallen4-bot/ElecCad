"""Auto group rows on the Distribution tab: one row that splits its loads into as
many branches as it takes.

    Auto group  Rating  Max amps   ->  branches
    MOTORS      50A     (blank)        each loaded to no more than 80 % of 50A = 40A
    PWS         15A     (blank)        each loaded to no more than 12A
    XFMRS       15A     (blank)        each loaded to no more than 12A

The loading % is a Distribution setting (auto_loading, 80 by default). Max amps on
the group row overrides it with a plain amp limit. Loads keep the order they
have on their own tab (Motors / Control power) and fill one branch before the
next is started, so neighbouring conveyors share a branch. A load bigger than
the limit gets a branch of its own, with a warning.

    MOTORS  the motors listed in Feeds (ranges like M101-M127 allowed), or with
            Feeds blank every motor that isn't on another row
    PWS     the same for the 3-phase power supplies (Motors tab, starter PWS):
            the motors listed in Feeds, or with Feeds blank every supply not on
            another row; sized as ordinary loads by their input FLA
    XFMRS   every control transformer with Fed from blank (Transformers table);
            those transformers are then fed from the new branches

expand() works on normalized project data and returns a copy in which every
group row is replaced by ordinary branch rows, so the rest of ElecCAD (sizing,
sheets, reports) never sees a group. Plain data, no drawing code.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import sizing as Z

KINDS = ["", "MOTORS", "PWS", "XFMRS"]
LOAD_KINDS = ("MOTORS", "PWS")       # rows of the Motors table (PWS = starter PWS)
DEFAULT_LOADING = 80.0


@dataclass
class Expanded:
    data: dict                                     # project data with group rows replaced
    count: int = 0                                 # rows on the Distribution tab, as typed
    origin: list[int] = field(default_factory=list)  # expanded row -> row on the Distribution tab
    issues: list[tuple] = field(default_factory=list)  # (table, row, field, level, msg), original rows
    groups: dict[int, list[int]] = field(default_factory=dict)  # group row -> its expanded rows


def feeds(text: str, order: list[str]) -> list[str]:
    """Feeds text -> motor tags, with ranges: 'M101-M104 M110' -> M101 M102 M103 M104 M110.
    A range runs in the Motors table's order; ends that aren't motors are kept as typed."""
    out = []
    for tok in Z.feeds_list(text):
        m = re.fullmatch(r"(.+?)-(.+)", tok)
        if m and m.group(1) in order and m.group(2) in order:
            a, b = order.index(m.group(1)), order.index(m.group(2))
            out += order[min(a, b):max(a, b) + 1]
        else:
            out.append(tok)
    return out


def pack(loads: list[tuple[str, float]], limit: float) -> list[list[tuple[str, float]]]:
    """Fill branches in order, each to no more than limit amps; a load over the
    limit gets a branch of its own."""
    bins: list[list[tuple[str, float]]] = []
    total = 0.0
    for tag, amps in loads:
        if bins and total + amps <= limit + 1e-9 and total < limit:
            bins[-1].append((tag, amps))
            total += amps
        else:
            bins.append([(tag, amps)])
            total = amps
    return bins


def _next_tag(tag: str) -> str:
    """CB610 -> CB611; a tag with no number stays the same."""
    m = re.fullmatch(r"(.*?)(\d+)(\D*)", tag)
    if not m:
        return tag
    return f"{m.group(1)}{str(int(m.group(2)) + 1).zfill(len(m.group(2)))}{m.group(3)}"


def _label(desc: str, kind: str, tags: list[str]) -> str:
    base = desc.strip() or {"MOTORS": "MOTORS", "PWS": "POWER SUPPLIES"}.get(kind, "XFMR")
    if not tags:
        return base
    if kind == "XFMRS":             # the transformer tags are written under TO already
        return base
    span = tags[0] if len(tags) == 1 else f"{tags[0]}-{tags[-1]}"
    return f"{base} {span}"


def loading(data: dict) -> float:
    n = Z.number((data.get("dist_settings") or {}).get("auto_loading"))
    return n if n and 0 < n <= 100 else DEFAULT_LOADING


def expand(data: dict, xfmr_amps=None) -> Expanded:
    """data: normalized project data. xfmr_amps(data) -> [(tag, primary amps)] for
    every transformer row (data.py works it out from the control power plan);
    only called when there is an XFMRS group."""
    rows = data["distribution"]
    order = [r["motor_tag"].upper() for r in data["motors"] if r["motor_tag"]]
    motor_rows = {r["motor_tag"].upper(): r for r in data["motors"] if r["motor_tag"]}
    ex = Expanded(data=data, count=len(rows), origin=list(range(len(rows))))
    has_range = any("-" in r["feeds"] for r in rows)
    if not any(r.get("auto") for r in rows) and not has_range:
        return ex
    issue = lambda *a: ex.issues.append(a)
    pct = loading(data)

    lists = [feeds(r["feeds"], order) for r in rows]
    taken = {t for r, l in zip(rows, lists) if r.get("auto") not in LOAD_KINDS or r["feeds"] for t in l}
    claimed: set[str] = set()
    out: list[dict] = []
    origin: list[int] = []
    xf_rows: list[tuple[int, dict, list]] = []      # (group row, new row, transformer indexes)
    xf_groups: list[tuple[int, int, float]] = []    # (group row, position in out, limit)

    for i, (r, tags) in enumerate(zip(rows, lists)):
        kind = r.get("auto", "")
        if kind not in KINDS[1:]:
            out.append({**r, "auto": "", "feeds": " ".join(tags)})
            origin.append(i)
            continue
        cap = Z.number(r["rating"])
        if not cap:
            issue("distribution", i, "rating", "error",
                  "type the branch rating for the auto group, e.g. 50A")
            continue
        typed_max = Z.number(r["max_amps"])
        limit = typed_max if typed_max else cap * pct / 100
        if typed_max and typed_max > cap + 1e-9:
            issue("distribution", i, "max_amps", "warning",
                  f"more than the {cap:g}A rating; each branch is loaded to {limit:g}A")
        if kind == "XFMRS":
            xf_groups.append((i, len(out), limit))
            continue
        pws = kind == "PWS"
        if r["feeds"]:
            pick = [t for t in tags if t in motor_rows and t not in claimed]
        else:
            pick = [t for t in order if t not in taken and t not in claimed
                    and Z.is_supply(motor_rows[t]) == pws]
        claimed.update(pick)
        if not pick:
            issue("distribution", i, "feeds", "warning",
                  "no power supplies (Motors tab, starter PWS) left to group" if pws else
                  "no motors left to group (every motor is on another branch)")
            continue
        loads = [(t, (Z.number(motor_rows[t].get("fla")) or 0.0) if Z.is_supply(motor_rows[t])
                  else Z.motor_current(motor_rows[t])[0]) for t in pick]
        for t, a in loads:
            if a > limit + 1e-9:
                issue("distribution", i, "rating", "warning",
                      f"{t} ({Z.amps_text(a)}) is more than the {Z.amps_text(limit)} branch "
                      "limit; it gets a branch of its own")
        tag = r["tag"]
        for b in pack(loads, limit):
            names = [t for t, _ in b]
            # motor branches: the typed rating or the 430.62 maximum if lower;
            # power supplies are ordinary loads, so they get the typed rating
            sized = {"rating": f"{cap:g}A"} if pws else {"rating": "", "_cap": cap}
            out.append({**r, "auto": "", "tag": tag, "feeds": " ".join(names), "max_amps": "",
                        **sized, "_group": i,
                        "description": _label(r["description"], kind, names)})
            origin.append(i)
            tag = _next_tag(tag) if tag else ""

    new = {**data, "distribution": out, "transformers": [dict(x) for x in data["transformers"]]}
    if xf_groups:
        amps = list(xfmr_amps(new) if xfmr_amps else [])
        free = [k for k, x in enumerate(new["transformers"]) if not x["fed_from"]]
        # Insert from the back so the positions still hold; the first XFMRS row takes them all.
        for n, (i, pos, limit) in reversed(list(enumerate(xf_groups))):
            r = rows[i]
            if n:
                issue("distribution", i, "auto", "warning",
                      "an earlier XFMRS group row takes every transformer")
                continue
            pick = [k for k in free if k < len(amps)]
            if not pick:
                issue("distribution", i, "auto", "warning",
                      "no transformers to group (Transformers table, Fed from blank)")
                continue
            loads = [(str(k), amps[k][1]) for k in pick]
            for k, a in loads:
                if a > limit + 1e-9:
                    issue("distribution", i, "rating", "warning",
                          f"{amps[int(k)][0]} ({Z.amps_text(a)} primary) is more than the "
                          f"{Z.amps_text(limit)} branch limit; it gets a branch of its own")
            tag = r["tag"]
            made = []
            for b in pack(loads, limit):
                ks = [int(k) for k, _ in b]
                made.append(({**r, "auto": "", "tag": tag, "feeds": "", "max_amps": "",
                              "rating": f"{Z.number(r['rating']):g}A", "_group": i,
                              "description": _label(r["description"], "XFMRS",
                                                    [amps[k][0] for k in ks])}, ks))
                tag = _next_tag(tag) if tag else ""
            out[pos:pos] = [m for m, _ in made]
            origin[pos:pos] = [i] * len(made)
            xf_rows += [(i, m, ks) for m, ks in made]
        # The new branches' tags (auto tags count columns), then point the transformers at them.
        from .data import dist_tags
        tags = dict(zip(map(id, out), (t for t, _ in dist_tags(new))))
        for i, m, ks in xf_rows:
            for k in ks:
                new["transformers"][k]["fed_from"] = tags[id(m)]
            if len(ks) > 1 and not m["to"]:
                m["to"] = ", ".join(amps[k][0] for k in ks)
    ex.data, ex.origin = new, origin
    for pos, i in enumerate(origin):
        if rows[i].get("auto") in KINDS[1:]:
            ex.groups.setdefault(i, []).append(pos)
    return ex
