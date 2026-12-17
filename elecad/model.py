"""Data model for ElecCAD.

WHY THIS FILE EXISTS:
Everything about a drawing lives here as plain data, with no DXF or AutoCAD
details. The generator fills this model, and the DXF writer reads it.
Later, a drawing editor (web or desktop) can read and edit the same model.
Keeping "what the drawing means" apart from "how it's drawn" is what lets
the tool keep growing without rewrites.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict


@dataclass
class IOPoint:
    """One row from the I/O list."""
    tag: str            # device tag, e.g. PB101
    description: str    # e.g. "CONVEYOR 1 START"
    io_type: str        # "DI" or "DO"
    device: str         # symbol key, e.g. PB_NO, PROX, CR
    slot: int           # PLC slot / module number
    point: int          # bit on the module, 0-15
    address: str = ""   # PLC address; generated if left blank


@dataclass
class Wire:
    number: str                     # wire number shown on the drawing ("" = rail)
    start: tuple[float, float]
    end: tuple[float, float]
    from_ref: str                   # e.g. PB101:2
    to_ref: str                     # e.g. SLOT1:0


@dataclass
class PlacedSymbol:
    symbol: str         # block name key (PB_NO, CR, ...)
    x: float
    y: float
    tag: str
    description: str


@dataclass
class Rung:
    line_ref: int                   # ladder line reference, e.g. 103
    y: float
    io: IOPoint | None = None
    symbols: list[PlacedSymbol] = field(default_factory=list)
    wires: list[Wire] = field(default_factory=list)


@dataclass
class Sheet:
    number: int
    title: str
    io_type: str                    # "DI" or "DO"
    slot: int
    module_catalog: str             # e.g. 1756-IB16
    rungs: list[Rung] = field(default_factory=list)


@dataclass
class Project:
    name: str
    customer: str
    drawing_prefix: str
    drawn_by: str
    date: str
    platform: str = "logix"         # "logix" or "siemens"; controls address format
    wire_format: str = "{line}"     # wire number format; {line} = line reference
    sheets: list[Sheet] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
