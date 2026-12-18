"""Wire types: the color and gauge of each kind of wire, from the project data.

Wire layers ("mode"):
    one wire layer  (default since v0.27) every wire on one ByLayer layer,
                    "layer" (WIRES unless set), the way ACE's default WIRES
                    layer works. Color and gauge are shown as callouts.
    by wire type    each wire on a layer named after its type, the way AutoCAD
                    Electrical names wire-type layers (color_gaugeAWG, e.g.
                    BLU_18AWG), the layer's color showing the wire color.
    all white       (projects saved before v0.27) = one wire layer, WIRES, no callouts.

Callouts ("callouts" on/off, "callout_format" e.g. "#{awg} AWG {color}"):
text beside the wiring giving its color and gauge. On a ladder each distinct
wire (type, color, gauge) is called out once, at its first wire; rails and
buses at their top. The color and gauge also go in the wire list either way,
so the drawing and the pull list always match what's in the field.

Wire types (key: what it covers):
    dc_pos   +24VDC: the left rail, and the +24V feed to devices and output cards
    dc_com   0VDC common: the right rail, the return from output devices, input card COM
    di       DC inputs: input device to the PLC input card
    do       DC outputs: PLC output card to the output device
    power    3-phase power: the L1/L2/L3 bus and motor branches. A motor's
             "Wire size" column overrides the gauge for its branch.
    ac_ctrl  120VAC control: a transformer's X1 side and the 120VAC rail and rungs
    ac_neu   120VAC grounded conductor: X2 and its rail
    gnd      ground bonds (transformer X2, power supply 0V)

Your own wire types (project "wire_types": [{"name", "color", "awg"}], e.g.
SAFETY 24VDC, YEL, 18) can be given to any motor or I/O row in its Wire type
column. On an I/O row it colors the rung's signal wires (device to PLC, with
its terminal); on a motor row the whole branch (the motor's Wire size column
still sets the gauge if filled). Every one of your wire types also gets its
layer in every drawing, so it's ready to draw on in AutoCAD Electrical.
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
    ("ac_ctrl", "120VAC control (hot)", "RED", "14"),
    ("ac_neu", "120VAC grounded (X2 / neutral)", "WHT", "14"),
    ("gnd", "Ground (bonds to PE)", "GRN", "14"),
]
MODES = ["one wire layer", "by wire type"]
LEGACY_MODES = ["all white"]          # still read from older projects
CALLOUTS = ["on", "off"]
CALLOUT_FORMAT = "#{awg} AWG {color}"
CALLOUT_LAYER = "WIRELBL"
# Settings that keep their case (the rest are color / gauge codes, upper case).
KEEP_CASE = ("mode", "callouts", "callout_format")


def defaults() -> dict[str, str]:
    out = {"mode": MODES[0], "layer": "WIRES", "callouts": "on",
           "callout_format": CALLOUT_FORMAT}
    for key, _, color, awg in TYPES:
        out[f"{key}_color"] = color
        out[f"{key}_awg"] = awg
    return out


def gauge_from_text(text: str) -> str:
    """'#12 AWG' -> '12', '2/0' -> '2/0', anything else -> ''."""
    m = re.search(r"(\d+/0|\d+)", text or "")
    return m.group(1) if m and m.group(1) in GAUGES else ""


def settings(project: Project) -> dict[str, str]:
    """The project's wire settings over the defaults. "all white" (before
    v0.27) reads as one WIRES layer with no callouts, so old drawings look the same."""
    w = {**defaults(), **{k: v for k, v in (project.wires or {}).items() if v}}
    if w["mode"] == "all white":
        w.update(mode="one wire layer", layer="WIRES", callouts="off")
    return w


def by_type(project: Project) -> bool:
    return settings(project)["mode"] == "by wire type"


def single_layer(project: Project) -> str:
    """The one wire layer's name (one-wire-layer mode)."""
    return (settings(project)["layer"] or "WIRES").strip().upper()


def callouts_on(project: Project) -> bool:
    return str(settings(project)["callouts"]).lower() != "off"


def callout(project: Project, key: str, motor: Motor | None = None,
            wire_type: str = "") -> str:
    """Callout text for a wire, e.g. '#18 AWG BLU' ('' with callouts off)."""
    if not callouts_on(project):
        return ""
    color, awg = spec(project, key, motor, wire_type)
    try:
        return settings(project)["callout_format"].format(awg=awg, color=color).strip()
    except (KeyError, IndexError, ValueError):
        return CALLOUT_FORMAT.format(awg=awg, color=color)


def custom(project: Project, name: str) -> dict | None:
    """One of the project's own wire types, by name (None if there's no such type)."""
    for t in project.wire_types or []:
        if t.get("name") == name:
            return t
    return None


def spec(project: Project, key: str, motor: Motor | None = None,
         wire_type: str = "") -> tuple[str, str]:
    """(color, gauge) for a wire, e.g. ('BLU', '18').

    key: the standard wire type; wire_type: the row's own wire type, if it has one."""
    w = settings(project)
    color, awg = w[f"{key}_color"], w[f"{key}_awg"]
    own = custom(project, wire_type) if wire_type else None
    if own:
        color, awg = own["color"], own["awg"]
    if motor is not None:
        awg = gauge_from_text(motor.wire_size) or awg
    return color, awg


def row_type(sheet: Sheet, key: str, owner) -> str:
    """The row's own wire type, where it applies to a wire of standard type key.
    Rails and supply lines (+24VDC / 0VDC) are shared, so they keep the standard type."""
    if owner is None or key in ("dc_pos", "dc_com"):
        return ""
    return getattr(owner, "wire_type", "") or ""


def label(project: Project, key: str, wire_type: str = "") -> str:
    """Name of the wire type for the wire list."""
    if wire_type and custom(project, wire_type):
        return wire_type
    return next(lbl for k, lbl, _, _ in TYPES if k == key)


def layer_name(color: str, awg: str) -> str:
    """ACE-style wire layer name. Layer names can't hold '/', so 2/0 -> 2-0."""
    return f"{color}_{awg.replace('/', '-')}AWG"


def classify(sheet: Sheet, wire: Wire | None = None, rail: str = "") -> str:
    """Which wire type a wire is. rail: '+24VDC' or '0VDC' for rails and supply lines."""
    if wire is not None and wire.wtype:
        return wire.wtype
    if sheet.kind == "ac":
        return "ac_ctrl"
    if sheet.kind in ("power", "main", "dist"):
        return "power"
    refs = rail or f"{wire.from_ref} {wire.to_ref}"
    if "+24VDC" in refs:
        return "dc_pos"
    if "0VDC" in refs:
        return "dc_com"
    return "di" if sheet.io_type == "DI" else "do"


def layer_for(project: Project, key: str, motor: Motor | None = None,
              wire_type: str = "") -> str:
    """The layer to draw this wire on (the one wire layer unless by wire type)."""
    if not by_type(project):
        return single_layer(project)
    return layer_name(*spec(project, key, motor, wire_type))


def custom_layers(project: Project) -> list[str]:
    """Layers for all of the project's own wire types (made in every drawing)."""
    if not by_type(project):
        return []
    return sorted({layer_name(t["color"], t["awg"]) for t in project.wire_types or []
                   if t.get("color") in COLORS and t.get("awg") in GAUGES})


def wire_layers(project: Project) -> set[str]:
    """Every layer name wiring can be on in this project (for WD_M WIRELAYS)."""
    return {single_layer(project)} if not by_type(project) else set()


def ensure_layer(doc, name: str) -> str:
    if name not in doc.layers:
        color = COLORS.get(name.split("_")[0], 7) if name.endswith("AWG") else 7
        doc.layers.add(name, color=color)
    return name
