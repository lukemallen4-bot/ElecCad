"""Ladders per sheet: how the sheets after the main power sheet are paged.

With two ladders per sheet (the default), each sheet's drawing area is split
into two equal halves, side by side, and every motor, distribution, control
and I/O "page" fills one half. Line references carry on from the left ladder
into the right one, the way AutoCAD Electrical numbers a multi-ladder drawing:
sheet 11 with four branches a ladder has 1100-1103 on the left, 1104-1107 on
the right.

No CAD code here: the layout files ask a Pager where the next ladder goes,
and the DXF writer moves each ladder over by LADDER["dx"].
"""
from __future__ import annotations

from typing import NamedTuple

LADDER_CHOICES = ["2", "1"]

# Set while a build runs (geometry.fitted): the area of the first ladder and
# how far the next one is to its right. dx = 0 with one ladder a sheet.
LADDER = {"n": 1, "dx": 0.0, "area": None}


def ladders(value) -> int:
    """Ladders per sheet from a project (model or data) or a plain value."""
    if hasattr(value, "ladders"):
        value = value.ladders
    elif isinstance(value, dict):
        value = (value.get("project") or value).get("ladders", "2")
    return 1 if str(value).strip() == "1" else 2


class Page(NamedTuple):
    number: int        # sheet number
    ladder: int        # 0 = left, 1 = right
    base: int          # first line reference of this ladder


class Pager:
    """Hands out ladders in order: left then right, then the next sheet."""

    def __init__(self, first_sheet: int, per_sheet: int = 2):
        self.number, self.per, self.used, self.lines = first_sheet, per_sheet, 0, 0

    def peek(self) -> Page:
        if self.used >= self.per:
            return Page(self.number + 1, 0, (self.number + 1) * 100)
        return Page(self.number, self.used, self.number * 100 + self.lines)

    def take(self, lines: int) -> Page:
        """The next ladder; `lines` line references are used on it."""
        page = self.peek()
        if page.number != self.number:
            self.number, self.used, self.lines = page.number, 0, 0
        self.used += 1
        self.lines += lines
        return page

    def next_free(self) -> int:
        """The first sheet number not used yet."""
        return self.number + 1 if self.used else self.number


def link(here: Page, there: Page, there_line: int, word: str) -> str:
    """"FROM SHEET 10", or "FROM LINE 1103" when it's the other ladder on this sheet."""
    if there.number == here.number:
        return f"{word} LINE {there_line}"
    return f"{word} SHEET {there.number}"


def sheet_title(titles: list[str]) -> str:
    """One title for a sheet from its ladders' titles: MOTOR POWER - M101 TO M106,
    PLC INPUTS - SLOT 1, 2."""
    titles = list(dict.fromkeys(titles))
    if len(titles) == 1:
        return titles[0]
    if titles[0] == "PLC RACK LAYOUT":      # rack, then the first I/O card beside it
        rest = sheet_title(titles[1:])
        return "PLC RACK / " + (rest[4:] if rest.startswith("PLC ") else rest)
    heads = {t.split(" - ", 1)[0] for t in titles}
    if len(heads) == 1 and all(" - " in t for t in titles):
        tails = [t.split(" - ", 1)[1] for t in titles]
        if all(t.startswith("SLOT ") for t in tails):
            tails = [tails[0]] + [t[5:] for t in tails[1:]]
        return f"{heads.pop()} - " + ", ".join(tails)
    if all(" POWER - " in t for t in titles):       # 120VAC and 24VDC ladders
        return "CONTROL POWER - " + ", ".join(t.split(" - ", 1)[1] for t in titles)
    if all(t.startswith("PLC ") and " - SLOT " in t for t in titles):
        return "PLC I/O - SLOTS " + ", ".join(t.split(" - SLOT ", 1)[1] for t in titles)
    return " / ".join(titles)


def physical(sheets) -> list[tuple[int, str, list]]:
    """(number, title, ladders) per sheet, in order: the model keeps one Sheet
    per ladder, so two can share a number."""
    by: dict[int, list] = {}
    for s in sheets:
        by.setdefault(s.number, []).append(s)
    out = []
    for n in sorted(by):
        group = sorted(by[n], key=lambda s: s.ladder)
        out.append((n, sheet_title([s.title for s in group]), group))
    return out
