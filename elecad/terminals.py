"""Terminal numbering and lookup.

Layout places terminals wherever a wire crosses between panel and field.
This pass numbers them, after every sheet exists, so numbering follows
drawing order (sheet, then line/column, then phase):

  sequential - 1, 2, 3 ... per strip (default)
  wire       - terminal number = wire number (common in some panel shops)
"""
from __future__ import annotations

from .model import Project, Terminal


def all_terminals(project: Project) -> list[tuple[int, int, Terminal]]:
    """(sheet, line/column ref, terminal) in drawing order."""
    out = []
    for sheet in project.sheets:
        for rung in sheet.rungs:
            out += [(sheet.number, rung.line_ref, t) for t in rung.terminals]
        for b in list(sheet.branches) + list(sheet.feeders):
            out += [(sheet.number, b.col_ref, t) for t in b.terminals]
    return out


def number_terminals(project: Project) -> list[str]:
    """Assign terminal numbers. Returns warnings."""
    warnings: list[str] = []
    counters: dict[str, int] = {}
    used: dict[tuple[str, str], str] = {}
    for _, _, t in all_terminals(project):
        if project.terminal_numbering == "wire":
            t.number = t.wire_number
        else:
            counters[t.strip] = counters.get(t.strip, 0) + 1
            t.number = str(counters[t.strip])
        key = (t.strip, t.number)
        if key in used:
            warnings.append(f"{t.strip}-{t.number} used twice ({used[key]} and {t.wire_number})")
        used[key] = t.wire_number
    _fill_wire_refs(project)
    return warnings


def _fill_wire_refs(project: Project) -> None:
    """Wires split at a terminal point to it as "<key>" until it has a number."""
    names = {f"<{t.key}>": f"{t.strip}-{t.number}"
             for _, _, t in all_terminals(project) if t.key}
    for sheet in project.sheets:
        for group in [r.wires for r in sheet.rungs] + [b.wires for b in sheet.branches] + [f.wires for f in sheet.feeders]:
            for w in group:
                w.from_ref = names.get(w.from_ref, w.from_ref)
                w.to_ref = names.get(w.to_ref, w.to_ref)
