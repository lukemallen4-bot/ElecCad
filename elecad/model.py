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
    strip: str = ""     # terminal strip override; blank = project default
    location: str = ""  # FIELD or PANEL; blank = default for the device type
    wire_type: str = "" # one of the project's own wire types; blank = standard


@dataclass
class Motor:
    """One row from the motor list."""
    motor_tag: str      # e.g. M101
    description: str    # e.g. "CONVEYOR 1 DRIVE"
    hp: str             # kept as text so "0.5" or "1/2" both work
    fla: str            # full load amps
    volts: str          # e.g. 480
    drive_tag: str      # VFD or starter tag, e.g. VFD101 / MS101
    drive_model: str    # e.g. 25B-D010N104 or 100-C09D10
    protection: str     # "CB" (breaker), "FU" (fuses) or "MCP" (motor circuit protector)
    rating: str         # e.g. 15A
    wire_size: str      # e.g. #12 AWG
    prot_tag: str = ""  # breaker/fuse tag; generated if blank
    starter: str = "VFD"  # "VFD", "DOL" (contactor + overload) or "NONE"
    disc_tag: str = ""    # field disconnect tag; "" = none, "AUTO" = generate (DS101)
    disc_rating: str = "" # e.g. 30A
    starter_loc: str = "PANEL"  # where the VFD/starter is mounted: PANEL or FIELD
    strip: str = ""       # power terminal strip override; blank = project default
    wire_type: str = ""   # one of the project's own wire types; blank = 3-phase power
    ps_output: str = ""   # starter "PWS" (a 3-phase power supply, not a motor): e.g. 24VDC 40A


@dataclass
class DistBranch:
    """One row from the distribution list: a breaker or fuses off the main bus,
    feeding motors (their motor sheets) or any other load. Sizes left blank are
    calculated (sizing.py) and the results kept here for drawing and reports."""
    tag: str                        # e.g. CB600; generated if blank
    description: str
    feeds: list[str] = field(default_factory=list)   # motor tags it feeds
    max_amps: str = ""              # other load amps (all of it if no motors)
    continuous: bool = True
    protection: str = "CB"          # "CB" or "FU"
    rating: str = ""                # as drawn (typed, else calculated)
    wire_size: str = ""             # as drawn (typed, else calculated)
    to: str = ""                    # where it goes; blank = its motor sheet
    location: str = "PANEL"         # PANEL or FIELD (FIELD gets a terminal)
    strip: str = ""
    wire_type: str = ""
    load: float = 0.0               # calculated: amps carried
    design: float = 0.0             # calculated: amps the conductor must carry
    calc_rating: str = ""           # calculated suggestion
    calc_wire: str = ""
    max_rating: str = ""            # 430.62 maximum (motor feeders)
    rule: str = ""
    to_sheet: int | None = None     # first motor sheet it feeds


@dataclass
class ControlXfmr:
    """A control transformer: off the 3-phase (or single-phase) power down to
    120VAC control power. Sizes left blank are calculated (sizing.py) from the
    power supplies and other loads on its secondary."""
    tag: str                        # e.g. XF3000; generated if blank
    description: str
    fed_from: str = ""              # distribution branch tag; "" = the main bus
    primary: str = ""               # volts; "" = the supply voltage
    secondary: str = "120"
    va: str = ""                    # as drawn (typed, else calculated), e.g. 500VA
    other_amps: str = ""            # other loads on the secondary, amps
    pri_protection: str = "FU"      # FU or CB
    pri_rating: str = ""            # as drawn
    sec_protection: str = "FU"      # FU, CB or NONE
    sec_rating: str = ""
    model: str = ""
    load_va: float = 0.0            # calculated: what the secondary carries
    design_va: float = 0.0          # load + spare capacity
    calc_va: str = ""
    pri_amps: float = 0.0           # rated currents at the size drawn
    sec_amps: float = 0.0
    calc_pri: str = ""
    calc_sec: str = ""
    pri_max: str = ""               # 450.3(B) maximums
    sec_max: str = ""
    rule: str = ""
    sheet: int = 0
    source: str = ""                # e.g. FROM CB603, SHEET 6
    pri_names: tuple = ("L1", "L2") # the two supply conductors it's connected to


@dataclass
class PowerSupply:
    """A DC power supply (120VAC in, 24VDC out), drawn on its transformer's
    sheet (AC input) and on a 24VDC sheet of its own (DC output)."""
    tag: str                        # e.g. PS3001; generated if blank
    description: str
    fed_from: str = ""              # transformer tag; "" = the first transformer
    volts: str = "24"               # DC output volts
    load_amps: str = ""             # typed DC load
    rated_amps: str = ""            # as drawn (typed, else calculated)
    protection: str = "CB"          # AC input protection: CB, FU or NONE
    rating: str = ""                # as drawn
    model: str = ""
    load: float = 0.0               # calculated DC load, amps
    load_from: str = ""             # TYPED, CIRCUITS or I/O ESTIMATE
    calc_amps: str = ""
    watts: float = 0.0              # output rating at the size drawn
    input_va: float = 0.0
    input_amps: float = 0.0
    ac_volts: float = 120.0
    calc_rating: str = ""
    sheet: int = 0                  # AC sheet
    line: int = 0                   # its rung on the AC sheet
    dc_sheet: int = 0


@dataclass
class DCCircuit:
    """One protected 24VDC branch off a power supply."""
    tag: str                        # e.g. CB3101; generated if blank
    description: str
    supply: str = ""                # power supply tag; "" = the first supply
    amps: str = ""
    protection: str = "CB"          # CB or FU
    rating: str = ""                # as drawn
    to: str = ""                    # where it goes, e.g. SHEET 70 or JB-1
    calc_rating: str = ""
    sheet: int = 0
    line: int = 0


@dataclass
class Wire:
    number: str                     # wire number shown on the drawing ("" = rail)
    start: tuple[float, float]
    end: tuple[float, float]
    from_ref: str                   # e.g. PB101:2
    to_ref: str                     # e.g. SLOT1:0
    show_label: bool = True         # False on the 2nd half of a wire split by a terminal
    wtype: str = ""                 # wire type key (wiretypes.TYPES) when the sheet can't tell


@dataclass
class Terminal:
    """A terminal on a strip, where a wire crosses between panel and field."""
    strip: str                      # e.g. TB1
    x: float
    y: float
    vertical: bool                  # True on power branches, False on ladder rungs
    wire_number: str
    panel_side: str                 # what lands on the panel side, e.g. SLOT1:0
    field_side: str                 # what lands on the field side, e.g. PB100:2
    number: str = ""                # filled in by terminals.py
    key: str = ""                   # unique id; wires refer to it as "<key>" until numbered


@dataclass
class PlacedSymbol:
    symbol: str         # block name key (PB_NO, CR, ...)
    x: float
    y: float
    tag: str
    description: str
    attrs: dict[str, str] = field(default_factory=dict)   # extra block attributes


@dataclass
class Rung:
    line_ref: int                   # ladder line reference, e.g. 103
    y: float
    io: IOPoint | None = None
    symbols: list[PlacedSymbol] = field(default_factory=list)
    wires: list[Wire] = field(default_factory=list)
    terminals: list[Terminal] = field(default_factory=list)
    owner: object = None            # control sheets: the power supply or DC circuit on this rung


@dataclass
class Branch:
    """One vertical motor branch on a power sheet."""
    col_ref: int                    # column reference, e.g. 102
    x: float                        # center x of the branch
    motor: Motor
    symbols: list[PlacedSymbol] = field(default_factory=list)
    wires: list[Wire] = field(default_factory=list)
    terminals: list[Terminal] = field(default_factory=list)


@dataclass
class Feeder:
    """One distribution branch drawn on a distribution sheet."""
    col_ref: int
    x: float
    dist: DistBranch
    symbols: list[PlacedSymbol] = field(default_factory=list)
    wires: list[Wire] = field(default_factory=list)
    terminals: list[Terminal] = field(default_factory=list)


@dataclass
class Column:
    """A vertical 3-phase column on the main power sheet: the main disconnect,
    or one unbranched device (surge suppressor, test points, meter ...)."""
    col_ref: int
    x: float
    symbols: list[PlacedSymbol] = field(default_factory=list)
    wires: list[Wire] = field(default_factory=list)
    terminals: list[Terminal] = field(default_factory=list)
    side: str = "LOAD"              # LINE or LOAD side of the main disconnect
    owner: object = None            # control sheets: the transformer or power supply drawn here


@dataclass
class RackSlot:
    """One slot on the PLC rack layout: the controller or an I/O card."""
    slot: int
    kind: str                       # "CPU", "DI", "DO" or "" (a card with no I/O listed)
    catalog: str = ""               # e.g. 1769-L33ER, 1756-IB16
    points: int = 0                 # cards: 8 or 16
    tag: str = ""                   # controller: e.g. PLC1
    description: str = ""           # controller: e.g. COMPACTLOGIX 5380
    ip: str = ""                    # controller: IP address
    sheets: list[int] = field(default_factory=list)   # cards: sheets its I/O is drawn on


@dataclass
class Sheet:
    number: int
    title: str
    kind: str = "io"                # "io" (PLC I/O ladder), "power" (motor branches),
                                    # "main" (main power), "dist" (distribution),
                                    # "ac" (transformer + 120VAC), "dc" (24VDC supply),
                                    # "rack" (PLC rack layout),
                                    # "title" (title page) or
                                    # "index" (sheet index)
    io_type: str = ""               # I/O sheets: "DI" or "DO"
    slot: int = 0                   # I/O sheets: PLC slot
    module_catalog: str = ""        # I/O sheets: e.g. 1756-IB16
    rungs: list[Rung] = field(default_factory=list)
    branches: list[Branch] = field(default_factory=list)
    bus_from: str = ""              # power sheets: where the bus comes from
    bus_to: str = ""                # power sheets: where the bus continues
    columns: list[Column] = field(default_factory=list)   # main power sheet
    feeders: list[Feeder] = field(default_factory=list)   # distribution sheets
    rails: tuple = ()               # control sheets: rail labels, e.g. ("120VAC", "N")
    ladder: int = 0                 # which ladder on the sheet: 0 left, 1 right (pages.py)
    rack: list[RackSlot] = field(default_factory=list)    # PLC rack layout: slots in order


@dataclass
class Project:
    name: str
    customer: str
    drawing_prefix: str
    drawn_by: str
    date: str
    platform: str = "logix"         # "logix" or "siemens"; controls address format
    plc: dict = field(default_factory=dict)   # the controller: tag, catalog, slot, ip ... (I/O tab)
    wire_format: str = "{line}"     # wire number format; {line} = line reference
    power_wire_format: str = "{line}{phase}"   # e.g. 102L1, 102T1
    supply: str = "480VAC 3PH 60HZ"
    power_bus: str = "vertical"     # motor / distribution sheets: "vertical" bus (branches across)
                                    # or "horizontal" (bus across the top, branches down)
    ladders: int = 2                # ladders per sheet after the main power sheet (pages.py)
    text_add: float = 0.0           # inches added to every schematic text height (dxf_out.py)
    location: str = ""              # e.g. CITY, ST
    panel: str = ""                 # e.g. CP-01
    notes: str = ""                 # general notes for the title page, one per line
    job_no: str = ""                # title block fields (optional)
    engineer: str = ""
    checked_by: str = ""
    sections: dict = field(default_factory=dict)   # sheet sections (layout.SECTIONS)
    main_power: dict = field(default_factory=dict)  # source and main disconnect (main_layout.py)
    main_devices: list[dict] = field(default_factory=list)  # unbranched devices on the main sheet
    distribution: dict = field(default_factory=dict)  # sizing settings (dist_layout.py)
    control: dict = field(default_factory=dict)       # control power settings (control.py)
    strip_inputs: str = "TB1"       # default terminal strips ("" = no terminals)
    strip_outputs: str = "TB2"
    strip_power: str = "TBP"
    terminal_numbering: str = "sequential"   # "sequential" or "wire"
    wires: dict[str, str] = field(default_factory=dict)   # wire colors/gauges (wiretypes.py)
    wire_types: list[dict] = field(default_factory=list)  # your own wire types (wiretypes.py)
    title_block: dict = field(default_factory=dict)       # your own title block (titleblock.py)
    sheets: list[Sheet] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
