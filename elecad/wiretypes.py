"""Wire types: the color and gauge of each kind of wire, from the project data.

Each wire is drawn on a layer named after its type, the way AutoCAD
Electrical names wire-type layers (color_gaugeAWG, e.g. BLU_18AWG), and the
layer's color shows the wire color on screen. The color and gauge also go in
the wire list, so the drawing and the pull list always match what's in the
field. Setting "Wire colors" to "all white" puts every wire back on the
single white WIRES layer.

Wire types (key: what it covers):
    dc_pos   +24VDC: the left rail, and the +24V feed to devices and output cards
    dc_com   0VDC common: the right rail, the return from output devices, input card COM
    di       DC inputs: input device to the PLC input card
    do       DC outputs: PLC output card to the output device
    power    3-phase power: the L1/L2/L3 bus and motor branches. A motor's
             "Wire size" column overrides the gauge for its branch.
"""
from __future__ import annotations

import re

from .model import Motor, Project, Sheet, Wire

# Wire color code -> AutoCAD color index for its layer.
# BLK is dark grey so it shows on AutoCAD's black background; it prints black.
COLORS = {
    "BLK": 8, "WHT": 7, "RED": 1, "BLU": 5, "GRN": 3, "YEL": 2, "ORG": 30,
    "BRN": 34, "GRY": 9, "VIO": 6, "PNK": 221,
    "WHT-BLU": 151,      # white with blue stripe (common for DC common)
    "GRN-YEL": 82,       # ground
    "RED-WHT": 11,
}
GAUGES = ["22", "20", "18", "16", "14", "12", "10", "8", "6", "4", "3", "2", "1",
          "1/0", "2/0", "3/0", "4/0"]

# key, label, default color, default gauge
TYPES = [
    ("dc_pos", "+24VDC supply", "BLU", "16"),
    ("dc_com", "0VDC common", "WHT-BLU", "16"),
    ("di", "DC inputs (device to PLC)", "BLU", "18"),
    ("do", "DC outputs (PLC to device)", "BLU", "18"),
    ("power", "3-phase power (bus and motor branches)", "BLK", "12"),
]
MODES = ["by wire type", "all white"]


def defaults() -> dict[str, str]:
    out = {"mode": MODES[0]}
    for key, _, color, awg in TYPES:
        out[f"{key}_color"] = color
        out[f"{key}_awg"] = awg
    return out


def gauge_from_text(text: str) -> str:
    """'#12 AWG' -> '12', '2/0' -> '2/0', anything else -> ''."""
    m = re.search(r"(\d+/0|\d+)", text or "")
    return m.group(1) if m and m.group(1) in GAUGES else ""


def by_type(project: Project) -> bool:
    return (project.wires or {}).get("mode", MODES[0]) != "all white"


def spec(project: Project, key: str, motor: Motor | None = None) -> tuple[str, str]:
    """(color, gauge) for a wire type, e.g. ('BLU', '18')."""
    w = {**defaults(), **{k: v for k, v in (project.wires or {}).items() if v}}
    color, awg = w[f"{key}_color"], w[f"{key}_awg"]
    if motor is not None:
        awg = gauge_from_text(motor.wire_size) or awg
    return color, awg


def layer_name(color: str, awg: str) -> str:
    """ACE-style wire layer name. Layer names can't hold '/', so 2/0 -> 2-0."""
    return f"{color}_{awg.replace('/', '-')}AWG"


def classify(sheet: Sheet, wire: Wire | None = None, rail: str = "") -> str:
    """Which wire type a wire is. rail: '+24VDC' or '0VDC' for rails and supply lines."""
    if sheet.kind == "power":
        return "power"
    refs = rail or f"{wire.from_ref} {wire.to_ref}"
    if "+24VDC" in refs:
        return "dc_pos"
    if "0VDC" in refs:
        return "dc_com"
    return "di" if sheet.io_type == "DI" else "do"


def layer_for(project: Project, key: str, motor: Motor | None = None) -> str:
    """The layer to draw this wire type on (WIRES when wires are all white)."""
    if not by_type(project):
        return "WIRES"
    return layer_name(*spec(project, key, motor))


def ensure_layer(doc, name: str) -> str:
    if name not in doc.layers:
        color = COLORS.get(name.split("_")[0], 7)
        doc.layers.add(name, color=color)
    return name
