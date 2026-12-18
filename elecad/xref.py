"""Cross-referencing: link parents (coils, power devices) to their contacts by tag.

This works like AutoCAD Electrical: same tag = same physical device.

  Parent  - where the device "lives":
            a relay/starter coil (CR), or, if there's no coil, a power
            device with that tag (disconnect, breaker, MCP, fuses, VFD) whose
            auxiliary contacts are drawn elsewhere.
  Child   - a contact of that device drawn somewhere else:
            NO / NC contacts on ladder sheets, and a DOL starter's main
            power contacts (children of the starter coil).

Each child gets the parent's location, and each parent gets a list of its
children, e.g. "NO 311  NC 405  PWR 102". Locations are line references
(ladder rungs) or column references (power branches); both start with the
sheet number, so 311 = sheet 3, line 11.

Runs after layout, so it reads the finished model and only fills in XREF
attributes. Nothing here touches DXF.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import ace
from .model import PlacedSymbol, Project

COILS = {"CR"}
POWER_PARENTS = {"DISC3", "CB3", "MCP3", "FU3", "VFD", "CB2", "FU2", "CB1P", "FU1P", "XFMR1"}
OTHER_PARENTS = {"PS"}          # a power supply (AC side); its DC side is a child
CHILD_KIND = {"NO": "NO", "NC": "NC", "DOL": "PWR", "PSDC": "DC"}
CHILD_PREFIX = {"PWR": "COIL ", "DC": "AC IN "}


@dataclass
class Placed:
    symbol: PlacedSymbol
    sheet: int
    ref: int


@dataclass
class XrefRow:
    tag: str
    parent: str           # symbol name of the parent, or "" if none drawn
    parent_sheet: int | None
    parent_ref: int | None
    kind: str             # NO / NC / PWR
    child_sheet: int
    child_ref: int


def _all_symbols(project: Project) -> list[Placed]:
    out = []
    for sheet in project.sheets:
        for rung in sheet.rungs:
            out += [Placed(s, sheet.number, rung.line_ref) for s in rung.symbols]
        for b in list(sheet.branches) + list(sheet.feeders) + list(sheet.columns):
            out += [Placed(s, sheet.number, b.col_ref) for s in b.symbols
                    if not s.symbol.startswith("DEST") and s.tag]
    return out


def build_xrefs(project: Project) -> tuple[list[XrefRow], list[str]]:
    """Fill XREF attributes. Returns report rows and warnings."""
    placed = _all_symbols(project)
    warnings: list[str] = []

    # Find one parent per tag. Coils win over power devices.
    parents: dict[str, Placed] = {}
    for p in placed:
        if p.symbol.symbol in COILS:
            if p.symbol.tag in parents and parents[p.symbol.tag].symbol.symbol in COILS:
                warnings.append(f"{p.symbol.tag}: coil drawn twice "
                                f"(lines {parents[p.symbol.tag].ref} and {p.ref})")
                continue
            parents[p.symbol.tag] = p
    for p in placed:
        if p.symbol.symbol in POWER_PARENTS | OTHER_PARENTS and p.symbol.tag not in parents:
            parents[p.symbol.tag] = p

    rows: list[XrefRow] = []
    children_of: dict[str, list[tuple[str, int]]] = {}
    for p in placed:
        kind = CHILD_KIND.get(p.symbol.symbol)
        if not kind:
            continue
        parent = parents.get(p.symbol.tag)
        if parent:
            # ACADE links a child to its parent only if their FAMILY matches.
            fam = ace.family_for(parent.symbol.symbol, parent.symbol.tag)
            parent.symbol.attrs["FAMILY"] = fam
            p.symbol.attrs["FAMILY"] = fam
            prefix = CHILD_PREFIX.get(kind, "")
            p.symbol.attrs["XREF"] = f"{prefix}{parent.ref}"
            children_of.setdefault(p.symbol.tag, []).append((kind, p.ref))
        rows.append(XrefRow(p.symbol.tag, parent.symbol.symbol if parent else "",
                            parent.sheet if parent else None,
                            parent.ref if parent else None,
                            kind, p.sheet, p.ref))

    for tag, parent in parents.items():
        kids = children_of.get(tag, [])
        if not kids:
            continue
        groups: dict[str, list[str]] = {}
        for kind, ref in sorted(kids, key=lambda k: k[1]):
            groups.setdefault(kind, []).append(str(ref))
        text = "  ".join(f"{k} {','.join(v)}" for k, v in groups.items())
        label = "AUX " if parent.symbol.symbol in POWER_PARENTS else ""
        parent.symbol.attrs["XREF"] = f"{label}{text}"

    return rows, warnings
