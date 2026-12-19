"""Project data: one place for the input format, validation and the build.

Both the command line (cli.py) and the web app (app.py) go through here, so
a check or a column added once shows up everywhere.

A project is plain JSON (saved as *.eccad.json):

    {
      "project":   {"name": ..., "customer": ..., "drawing_prefix": "E", ...},
      "terminals": {"inputs": "TB1", "outputs": "TB2", "power": "TBP", "numbering": "sequential"},
      "plc":       {"tag": "PLC1", "catalog": "1769-L33ER", "slot": "0", ...},
      "modules":   [{"slot": 1, "catalog": "1756-IB16"}, ...],
      "motors":    [{"motor_tag": "M101", "hp": "5", ...}, ...],
      "io":        [{"tag": "PB100", "io_type": "DI", ...}, ...]
    }

Every row value is a string, exactly as typed, so nothing is lost or
reformatted between the table, the file and the CSVs.
"""
from __future__ import annotations

import csv
import io as _io
import json
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .layout import CARD_POINTS, INPUT_DEVICES, OUTPUT_DEVICES, build_project
from .model import DistBranch, IOPoint, Motor, Project
from . import wiretypes as WT
from . import titleblock as TB
from . import main_layout as ML
from . import dist_layout as DL
from . import sizing as Z
from . import control as C
from . import pages as P
from . import autogroup as A

FILE_SUFFIX = ".eccad.json"


# ---- Schema ---------------------------------------------------------------
# What the tables and forms show. The web app builds itself from this.

def _col(name, label, kind="text", options=None, default="", hint="", width=90):
    return {"name": name, "label": label, "type": kind, "options": options or [],
            "default": default, "hint": hint, "width": width}


MOTOR_COLUMNS = [
    _col("motor_tag", "Motor", width=70, hint="e.g. M101"),
    _col("description", "Description", width=190),
    _col("hp", "HP", width=45),
    _col("fla", "FLA", width=45),
    _col("volts", "Volts", default="480", width=50),
    _col("starter", "Starter", "select", ["VFD", "DOL", "NONE", "PWS"], "VFD", width=70,
         hint="VFD, across-the-line starter (DOL), none, or PWS: the row is a 3-phase power "
              "supply (e.g. an MDR supply), not a motor. Its FLA is the input current, "
              "Model and PS output go on the supply"),
    _col("drive_tag", "Drive / starter tag", width=95, hint="blank = auto (VFD101 / MS101)"),
    _col("drive_model", "Model", width=110, hint="drive, contactor or power supply catalog no."),
    _col("ps_output", "PS output", width=80,
         hint="PWS rows only: the supply's DC output, e.g. 24VDC 40A"),
    _col("starter_loc", "Mounted", "select", ["PANEL", "FIELD"], "PANEL", width=70,
         hint="where the VFD/starter is mounted; decides power terminals"),
    _col("protection", "Protection", "select", ["CB", "FU", "MCP", "NONE"], "CB", width=70,
         hint="the branch's own breaker / fuses / MCP; NONE = fed straight off the bus "
              "(e.g. power supplies on a distribution branch, which protects them)"),
    _col("rating", "Rating", width=55),
    _col("prot_tag", "Prot. tag", width=70, hint="blank = auto (CB101 / FU101 / MCP101)"),
    _col("disconnect", "Field disc.", width=70, hint="Y = auto tag (DS101), blank = none, or a tag"),
    _col("disc_rating", "Disc. rating", width=60),
    _col("wire_size", "Wire size", width=70,
         hint="e.g. #12 AWG; blank = the 3-phase power gauge on the Project tab"),
    _col("terminal_strip", "Strip", width=55, hint="override the power strip for this branch"),
    _col("wire_type", "Wire type", "select", [], "", width=110,
         hint="one of your own wire types (Project tab); blank = 3-phase power"),
]

IO_COLUMNS = [
    _col("tag", "Tag", width=75),
    _col("description", "Description", width=230),
    _col("io_type", "Type", "select", ["DI", "DO"], "DI", width=55),
    _col("device", "Device", "select", sorted(INPUT_DEVICES) + sorted(OUTPUT_DEVICES), "",
         width=75, hint="inputs: PB_NO PB_NC NO NC LS_NO PROX SS; outputs: CR LT SOL"),
    _col("slot", "Slot", "int", width=45),
    _col("point", "Point", "int", width=45),
    _col("address", "Address", width=130, hint="blank = auto"),
    _col("location", "Location", "select", ["", "FIELD", "PANEL"], "", width=70,
         hint="blank = by device type (relay contacts/coils = PANEL)"),
    _col("terminal_strip", "Strip", width=55, hint="override the terminal strip"),
    _col("wire_type", "Wire type", "select", [], "", width=110,
         hint="one of your own wire types (Project tab) for this rung's signal wires; blank = DC input/output"),
]

PROJECT_FIELDS = [
    _col("name", "Project name", default="UNTITLED"),
    _col("customer", "Customer"),
    _col("drawing_prefix", "Drawing prefix", default="E", hint="sheets are named E-001, E-002 ..."),
    _col("drawn_by", "Drawn by"),
    _col("date", "Date", hint="blank = today"),
    _col("platform", "PLC platform", "select", ["logix", "siemens"], "logix",
         hint="sets auto-generated addresses"),
    _col("power_bus", "Power bus", "select", ["vertical", "horizontal"], "vertical",
         hint="motor and distribution sheets: vertical = L1-L3 down the left, branches across; "
              "horizontal = L1-L3 across the top, branches down"),
    _col("ladders", "Ladders per sheet", "select", P.LADDER_CHOICES, "2",
         hint="sheets after the main power sheet: 2 = two ladders side by side, "
              "each half the drawing area (title blocks wider than 11x17 only)"),
    _col("location", "Location", hint="city, state; on the title page"),
    _col("panel", "Panel", hint="e.g. CP-01"),
    _col("job_no", "Job number", hint="title block JOB#"),
    _col("engineer", "Engineer"),
    _col("checked_by", "Checked by"),
    _col("text_add", "Text size increase", default="0.03",
         hint="inches added to schematic text: tags, descriptions, wire and line numbers, "
              "labels (0 = the original 0.05-0.09 in)"),
    _col("wire_format", "I/O wire number format", default="{line}", hint="{line} = line reference"),
    _col("power_wire_format", "Power wire number format", default="{line}{phase}"),
    _col("notes", "General notes", "textarea", hint="one note per line; listed on the title page"),
]

MAIN_FIELDS = [
    _col("volts", "Supply voltage", "select", ML.VOLTS, "480", hint="volts AC"),
    _col("phases", "Phases", "select", ML.PHASES, "3",
         hint="1 phase: 120 / 277 V = L1 + N, 208 / 240 V = L1 + L2"),
    _col("hz", "Frequency", "select", ML.HERTZ, "60", hint="Hz"),
    _col("source", "Power source", default="UTILITY", hint="where the power comes from, e.g. UTILITY, MCC-1, PANEL LP-2"),
    _col("fault_current", "Available fault current", hint="e.g. 65kA"),
    _col("sccr", "Panel SCCR", hint="short-circuit current rating, e.g. 65kA"),
    _col("incoming", "Incoming conductors", hint="e.g. 3 #2 AWG + #6 GND"),
    _col("disconnect", "Main disconnect", "select", ML.DISCONNECTS, "FUSED DISCONNECT"),
    _col("disc_tag", "Disconnect tag", default="DS1"),
    _col("disc_rating", "Disconnect rating", default="100A"),
    _col("fuse_rating", "Fuse rating", hint="fused disconnect only, e.g. 100A CLASS J"),
    _col("other_fla", "Other loads (A)", hint="amps of loads that aren't motors (heaters, lights, control power) and aren't on the Distribution tab; added to the FLA"),
    _col("fla", "Panel FLA", hint="blank = sum of the motor FLAs + other loads + Distribution max amps; shown at the main disconnect"),
]

MAIN_DEVICE_COLUMNS = [
    _col("tag", "Tag", width=70, hint="blank = auto (SPD401, VTP402 ...)"),
    _col("type", "Type", "select", list(ML.DEVICE_TYPES), "SPD", width=95,
         hint="; ".join(f"{k} = {v[1]}" for k, v in ML.DEVICE_TYPES.items())),
    _col("description", "Description", width=170),
    _col("side", "Side", "select", ML.SIDES, "LOAD", width=65,
         hint="LOAD = after the main disconnect, LINE = before it (always live)"),
    _col("protection", "Protection", "select", ML.PROTECTIONS, "", width=75,
         hint="CB or FU in front of the device; blank = tapped straight off"),
    _col("rating", "Rating", width=60),
    _col("model", "Model", width=100),
]

DIST_COLUMNS = [
    _col("tag", "Tag", width=70, hint="blank = auto from the column (CB600, FU601 ...)"),
    _col("description", "Description", width=180),
    _col("feeds", "Feeds motors", width=150,
         hint="motor tags this branch feeds, e.g. M101 M102 M103; they get their own motor "
              "sheet(s), fed from this branch. Blank for a load that isn't a motor"),
    _col("auto", "Auto group", "select", A.KINDS, "", width=95,
         hint="MOTORS or XFMRS: this row splits its loads into as many branches as it takes, "
              "each loaded to no more than the loading % (Distribution settings, 80%) of its "
              "Rating. MOTORS takes the motors in Feeds, or with Feeds blank every motor not on "
              "another branch; PWS the same for 3-phase power supplies (Motors tab, starter "
              "PWS); XFMRS takes every transformer with Fed from blank. "
              "Blank = an ordinary branch"),
    _col("max_amps", "Max amps", width=60,
         hint="the load's maximum current. With motors listed it's added to them "
              "(heaters, lights, control power on the same branch); blank = motors only. "
              "On an Auto group row: the most load per branch (blank = loading % of the Rating)"),
    _col("continuous", "Continuous", "select", ["YES", "NO"], "YES", width=70,
         hint="the max amps run 3 hours or more (most panel loads): sized at 125%"),
    _col("protection", "Protection", "select", DL.PROTECTIONS, "CB", width=70,
         hint="CB = breaker, FU = fuses"),
    _col("rating", "Rating", width=60,
         hint="blank = calculated (shown in Calculated). On an Auto group row: the branch "
              "maximum, e.g. 50A (motor branches use it or the 430.62 maximum, if lower)"),
    _col("wire_size", "Wire size", width=75, hint="blank = calculated, e.g. #8 AWG"),
    _col("to", "Goes to", width=110,
         hint="where it goes, e.g. XFMR T1 or MCC-2; blank = its motor sheet"),
    _col("location", "Load at", "select", DL.LOCATIONS, "PANEL", width=80,
         hint="FIELD puts a terminal on the power strip where it leaves the panel"),
    _col("terminal_strip", "Strip", width=55, hint="override the power strip for this branch"),
    _col("wire_type", "Wire type", "select", [], "", width=110,
         hint="one of your own wire types (Project tab); blank = 3-phase power"),
]

DIST_FIELDS = [
    _col("conductor_temp", "Conductor column (C)", "select", Z.TEMPS, "75",
         hint="Table 310.16 column used to size wire: 75 C for most industrial terminals, "
              "60 C for equipment rated 60 C"),
    _col("fuse_type", "Fuse type", "select", Z.FUSE_TYPES, "TIME-DELAY",
         hint="sets the motor branch fuse maximum (430.52): time-delay 175%, non-time-delay 300%"),
    _col("auto_loading", "Auto group loading (%)", default="80",
         hint="Auto group rows fill each branch to no more than this % of its rating "
              "(80% = 40A on a 50A breaker, 12A on a 15A)"),
]

XFMR_COLUMNS = [
    _col("tag", "Tag", width=70, hint="blank = auto from the sheet (XF3000, XF3100 ...)"),
    _col("description", "Description", width=160),
    _col("fed_from", "Fed from", width=80,
         hint="the distribution branch tag it's fed from, e.g. CB603 (its amps are added to "
              "that branch); blank = tapped off the main bus with its own primary fuses"),
    _col("primary", "Primary V", width=60, hint="blank = the supply voltage (Main power tab)"),
    _col("secondary", "Secondary V", default="120", width=65),
    _col("va", "Size (VA)", width=70,
         hint="blank = calculated from its power supplies and other loads + spare, e.g. 500VA, 1.5KVA"),
    _col("other_amps", "Other 120V loads (A)", width=80,
         hint="amps on the secondary besides the power supplies: contactor coils, lights, "
              "fans, outlets"),
    _col("pri_protection", "Primary", "select", Z.CONTROL_PROTECTIONS, "FU", width=60,
         hint="primary fuses (FU) or breaker (CB)"),
    _col("pri_rating", "Pri. rating", width=60, hint="blank = calculated (450.3(B))"),
    _col("sec_protection", "Secondary", "select", Z.SEC_PROTECTIONS, "FU", width=70,
         hint="fuse or breaker on X1; NONE = primary protection only"),
    _col("sec_rating", "Sec. rating", width=60, hint="blank = calculated (450.3(B))"),
    _col("model", "Model", width=100),
]

PS_COLUMNS = [
    _col("tag", "Tag", width=70, hint="blank = auto from its line (PS3001 ...)"),
    _col("description", "Description", width=160),
    _col("fed_from", "Fed from", width=80, hint="transformer tag; blank = the first transformer"),
    _col("volts", "DC volts", default="24", width=55),
    _col("load_amps", "DC load (A)", width=70,
         hint="blank = the sum of its 24VDC circuits, or (first supply, no circuits) an "
              "estimate from the I/O list"),
    _col("rated_amps", "Size (A)", width=60,
         hint="blank = calculated: load + spare, next standard supply (60W, 120W, 240W, 480W ...)"),
    _col("protection", "AC protection", "select", Z.PS_PROTECTIONS, "CB", width=75,
         hint="breaker or fuse on its 120VAC input"),
    _col("rating", "Rating", width=55, hint="blank = calculated from the input current"),
    _col("model", "Model", width=110, hint="e.g. 1606-XLE240E"),
]

DC_COLUMNS = [
    _col("tag", "Tag", width=70, hint="blank = auto from its line (CB3101 ...)"),
    _col("description", "Description", width=180),
    _col("supply", "Supply", width=70, hint="power supply tag; blank = the first supply"),
    _col("amps", "Load (A)", width=60),
    _col("protection", "Protection", "select", Z.CONTROL_PROTECTIONS[::-1], "CB", width=70),
    _col("rating", "Rating", width=55, hint="blank = calculated (125% of the load)"),
    _col("to", "Goes to", width=110, hint="e.g. SHEET 70, PLC I/O, JB-1"),
]

CONTROL_FIELDS = [
    _col("xfmr_spare", "Transformer spare (%)", default="25",
         hint="capacity added to the load before picking the transformer size"),
    _col("ps_spare", "Power supply spare (%)", default="25"),
    _col("ps_efficiency", "Power supply efficiency (%)", default="85",
         hint="sets the supply's input VA from its output watts"),
    _col("ground_x2", "Ground X2", "select", ["yes", "no"], "yes",
         hint="bond the transformer's X2 to ground (grounded control circuit)"),
    _col("ground_0v", "Ground 0VDC", "select", ["yes", "no"], "yes",
         hint="bond each supply's 0V to ground"),
]

SECTION_FIELDS = [
    _col("title_page", "Title page (sheet 1)", "select", ["yes", "no"], "yes",
         hint="project data and general notes"),
    _col("sheet_index", "Sheet index (sheet 2)", "select", ["yes", "no"], "yes",
         hint="every sheet with its drawing number and title"),
    _col("main_sheet", "Main power sheet", "select", ["yes", "no"], "yes",
         hint="source, main disconnect and unbranched devices"),
    _col("main_power", "Main power sheet number", "int", default="4"),
    _col("distribution", "Distribution sheets start at", "int", default="6",
         hint="only drawn when the Distribution tab has branches"),
    _col("motors", "Motor sheets start at", "int", default="10"),
    _col("control", "Transformers / 120VAC sheets start at", "int", default="30",
         hint="only drawn when the Control power tab has transformers or power supplies"),
    _col("dc_power", "24VDC sheets start at", "int",
         hint="blank = right after the 120VAC sheets"),
    _col("plc_io", "PLC / IO sheets start at", "int", default="70",
         hint="line references are sheet x 100, so sheet 70 has lines 7000 to 7015"),
]

# The PLC controller (I/O tab, above the cards). Every field is optional: a
# project without a controller catalog number draws no rack layout.
PLC_FIELDS = [
    _col("tag", "Controller tag", default="PLC1"),
    _col("catalog", "Controller catalog no.",
         hint="e.g. 1769-L33ER, 5069-L320ER, 6ES7 515-2AM02-0AB0; blank = no controller drawn"),
    _col("description", "Description", hint="e.g. COMPACTLOGIX 5380 CONTROLLER"),
    _col("slot", "Controller slot", "int", default="0",
         hint="Logix: usually 0; Siemens S7: usually 1. No card can use this slot"),
    _col("ip", "IP address", hint="e.g. 192.168.1.10"),
    _col("rack_layout", "Rack layout", "select", ["yes", "no"], "yes",
         hint="a rack layout at the start of the PLC/IO sheets: the controller and each card "
              "in slot order, with the sheets its I/O is on"),
]

TERMINAL_FIELDS = [
    _col("inputs", "Input strip", default="TB1", hint="blank = no terminals"),
    _col("outputs", "Output strip", default="TB2"),
    _col("power", "Power strip", default="TBP"),
    _col("numbering", "Numbering", "select", ["sequential", "wire"], "sequential"),
]

SCHEMA = {
    "motors": MOTOR_COLUMNS,
    "io": IO_COLUMNS,
    "project": PROJECT_FIELDS,
    "terminals": TERMINAL_FIELDS,
    "plc": PLC_FIELDS,
    "sections": SECTION_FIELDS,
    "main_power": MAIN_FIELDS,
    "main_devices": MAIN_DEVICE_COLUMNS,
    "distribution": DIST_COLUMNS,
    "dist_settings": DIST_FIELDS,
    "transformers": XFMR_COLUMNS,
    "power_supplies": PS_COLUMNS,
    "dc_circuits": DC_COLUMNS,
    "control_settings": CONTROL_FIELDS,
    "devices": {"DI": sorted(INPUT_DEVICES), "DO": sorted(OUTPUT_DEVICES)},
    "title_block_sources": TB.SOURCES,
    "wires": {"modes": WT.MODES, "callouts": WT.CALLOUTS, "callout_format": WT.CALLOUT_FORMAT,
              "colors": list(WT.COLORS), "gauges": WT.GAUGES,
              "types": [{"key": k, "label": label} for k, label, _, _ in WT.TYPES]},
}


def schema() -> dict:
    """SCHEMA plus the built-in title block's fields (read from its DXF)."""
    from . import __version__
    return {**SCHEMA, "title_block_default": TB.describe_default(), "version": __version__}


def empty_project() -> dict:
    return {
        "project": {f["name"]: f["default"] for f in PROJECT_FIELDS},
        "terminals": {f["name"]: f["default"] for f in TERMINAL_FIELDS},
        "plc": {f["name"]: f["default"] for f in PLC_FIELDS},
        "sections": {f["name"]: f["default"] for f in SECTION_FIELDS},
        "main_power": {f["name"]: f["default"] for f in MAIN_FIELDS},
        "main_devices": [],
        "dist_settings": {f["name"]: f["default"] for f in DIST_FIELDS},
        "distribution": [],
        "control_settings": {f["name"]: f["default"] for f in CONTROL_FIELDS},
        "transformers": [],
        "power_supplies": [],
        "dc_circuits": [],
        "wires": WT.defaults(),
        "wire_types": [],
        "title_block": {},
        "modules": [],
        "motors": [],
        "io": [],
    }


def normalize(data: dict) -> dict:
    """Fill in anything missing and make every row value a string."""
    out = empty_project()
    out["project"].update({k: str(v) for k, v in data.get("project", {}).items()})
    out["terminals"].update({k: str(v) for k, v in data.get("terminals", {}).items()})
    out["plc"].update({k: str(v).strip() if k == "description" else str(v).strip().upper()
                       for k, v in (data.get("plc") or {}).items()
                       if k in out["plc"] and str(v).strip()})
    for k in ("rack_layout",):
        out["plc"][k] = out["plc"][k].lower()
    out["sections"].update({k: str(v).strip() for k, v in data.get("sections", {}).items()
                            if str(v).strip()})
    given = {k: str(v).strip() for k, v in data.get("main_power", {}).items()}
    if "volts" not in given:      # older project: take volts / phases / Hz from its supply text
        given.update(ML.parse_supply(str(data.get("project", {}).get("supply", ""))))
    out["main_power"].update(given)
    out["project"]["supply"] = ML.supply_text(
        {**ML.DEFAULTS, **{k: v for k, v in out["main_power"].items() if v}})
    out["main_devices"] = [
        {c["name"]: str(d.get(c["name"], c["default"]) or "").strip().upper()
         if c["name"] != "description" else str(d.get("description", "")).strip()
         for c in MAIN_DEVICE_COLUMNS}
        for d in data.get("main_devices", []) if any(str(v).strip() for v in d.values())]
    out["dist_settings"].update({k: str(v).strip().upper() for k, v in
                                 (data.get("dist_settings") or {}).items() if str(v).strip()})
    out["wires"].update({k: str(v).strip().upper() if k not in WT.KEEP_CASE else str(v).strip()
                         for k, v in data.get("wires", {}).items() if str(v).strip()})
    out["wire_types"] = [{"name": str(t.get("name", "")).strip().upper(),
                          "color": str(t.get("color", "")).strip().upper(),
                          "awg": str(t.get("awg", "")).strip().upper()}
                         for t in data.get("wire_types", [])]
    tb = data.get("title_block") or {}
    if tb.get("dxf"):
        out["title_block"] = {
            "file": str(tb.get("file", "")), "dxf": str(tb["dxf"]),
            "map": {str(k): str(v) for k, v in (tb.get("map") or {}).items()},
            "fixed": {str(k): str(v) for k, v in (tb.get("fixed") or {}).items()},
        }
    elif tb.get("style") == TB.CLASSIC:
        out["title_block"] = {"style": TB.CLASSIC}
    elif tb.get("map") or tb.get("fixed"):     # built-in title block, remapped
        out["title_block"] = {
            "map": {str(k): str(v) for k, v in (tb.get("map") or {}).items()},
            "fixed": {str(k): str(v) for k, v in (tb.get("fixed") or {}).items()},
        }
    out["modules"] = [{"slot": str(m.get("slot", "")), "catalog": str(m.get("catalog", "")),
                       "points": str(m.get("points", "") or "").strip()}
                      for m in data.get("modules", [])]
    out["control_settings"].update({k: str(v).strip() for k, v in
                                    (data.get("control_settings") or {}).items() if str(v).strip()})
    for table, cols in (("motors", MOTOR_COLUMNS), ("io", IO_COLUMNS),
                        ("distribution", DIST_COLUMNS), ("transformers", XFMR_COLUMNS),
                        ("power_supplies", PS_COLUMNS), ("dc_circuits", DC_COLUMNS)):
        out[table] = [{c["name"]: str(row.get(c["name"], "") or "").strip() for c in cols}
                      for row in data.get(table, [])]
    for table in ("transformers", "power_supplies", "dc_circuits"):
        for r in out[table]:
            for k, v in r.items():
                if k != "description":
                    r[k] = v.upper()
    for r in out["distribution"]:
        for k in ("tag", "feeds", "auto", "continuous", "protection", "location", "rating", "wire_size"):
            r[k] = r[k].upper()
        r["continuous"] = r["continuous"] or "YES"
        r["protection"] = r["protection"] or "CB"
        r["location"] = r["location"] or "PANEL"
    for r in out["motors"]:
        # Blanks that have a fixed meaning are written out, so the table shows
        # exactly what gets drawn. (A blank starter means VFD if there's a
        # drive tag, otherwise none.)
        r["starter"] = r["starter"].upper() or ("VFD" if r["drive_tag"] else "NONE")
        r["starter_loc"] = r["starter_loc"].upper() or "PANEL"
        r["protection"] = r["protection"].upper() or ("NONE" if r["starter"] == "PWS" else "CB")
        r["volts"] = r["volts"] or "480"
    return out


# ---- Files ------------------------------------------------------------------

def load_file(path: Path) -> dict:
    return normalize(json.loads(Path(path).read_text(encoding="utf-8")))


def save_file(data: dict, path: Path) -> None:
    Path(path).write_text(json.dumps(normalize(data), indent=2), encoding="utf-8")


def rows_from_csv_text(text: str) -> tuple[str, list[dict]]:
    """Parse CSV (or tab-separated, as pasted from Excel). Returns (table, rows),
    where table is 'motors', 'io' or 'distribution', worked out from the headers."""
    text = text.lstrip("\ufeff")
    first = text.splitlines()[0] if text.strip() else ""
    delim = "\t" if first.count("\t") > first.count(",") else ","
    reader = csv.DictReader(_io.StringIO(text), delimiter=delim)
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    if "motor_tag" in headers:
        table, cols = "motors", MOTOR_COLUMNS
    elif "io_type" in headers:
        table, cols = "io", IO_COLUMNS
    elif "feeds" in headers or "max_amps" in headers:
        table, cols = "distribution", DIST_COLUMNS
    elif "secondary" in headers or "pri_rating" in headers:
        table, cols = "transformers", XFMR_COLUMNS
    elif "rated_amps" in headers or "load_amps" in headers:
        table, cols = "power_supplies", PS_COLUMNS
    elif "supply" in headers and "amps" in headers:
        table, cols = "dc_circuits", DC_COLUMNS
    else:
        raise ValueError("couldn't tell what this list is: it needs a motor_tag column "
                         "(motor list), an io_type column (I/O list), a feeds / max_amps "
                         "column (distribution list), a secondary column (transformers), a "
                         "load_amps column (power supplies) or supply + amps (24VDC circuits)")
    names = {c["name"] for c in cols}
    rows = []
    for raw in reader:
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if any(row.values()):
            rows.append({n: row.get(n, "") for n in names})
    return table, rows


def rows_from_xlsx(blob: bytes) -> tuple[str, list[dict]]:
    """First worksheet of an .xlsx, read like a CSV. Needs openpyxl."""
    try:
        import openpyxl
    except ImportError as exc:
        raise ValueError("reading .xlsx needs openpyxl (pip install openpyxl); "
                         "or save the sheet as CSV") from exc
    ws = openpyxl.load_workbook(_io.BytesIO(blob), read_only=True, data_only=True).active
    buf = _io.StringIO()
    w = csv.writer(buf)
    for r in ws.iter_rows(values_only=True):
        w.writerow(["" if v is None else v for v in r])
    return rows_from_csv_text(buf.getvalue())


def settings_from_toml(text: str) -> dict:
    """The older project.toml (title block, terminals, modules) as project data."""
    cfg = tomllib.loads(text)
    data = empty_project()
    data["project"].update({k: str(v) for k, v in cfg.get("project", {}).items()})
    data["terminals"].update({k: str(v) for k, v in cfg.get("terminals", {}).items()})
    data["plc"].update({k: str(v) for k, v in cfg.get("plc", {}).items()})
    data["sections"].update({k: str(v) for k, v in cfg.get("sections", {}).items()})
    data["main_power"].update({k: str(v) for k, v in cfg.get("main_power", {}).items()})
    data["main_devices"] = [{k: str(v) for k, v in d.items()} for d in cfg.get("main_devices", [])]
    data["dist_settings"].update({k: str(v) for k, v in cfg.get("dist_settings", {}).items()})
    data["distribution"] = [{k: str(v) for k, v in d.items()} for d in cfg.get("distribution", [])]
    data["control_settings"].update({k: str(v) for k, v in cfg.get("control_settings", {}).items()})
    for table in ("transformers", "power_supplies", "dc_circuits"):
        data[table] = [{k: str(v) for k, v in d.items()} for d in cfg.get(table, [])]
    data["wires"].update({k: str(v) for k, v in cfg.get("wires", {}).items()})
    data["wire_types"] = [{k: str(v) for k, v in t.items()} for t in cfg.get("wire_types", [])]
    data["modules"] = [{"slot": str(k), "catalog": str(v)}
                       for k, v in cfg.get("modules", {}).items()]
    return data


# ---- Validation -------------------------------------------------------------

@dataclass
class Issue:
    table: str          # "motors", "io", "project", "terminals", "wires", "wire_types", "modules", "plc"
    row: int            # row index in that table (-1 = not a row)
    field: str          # column name ("" = whole row)
    level: str          # "error" (blocks generating) or "warning"
    msg: str

    def text(self) -> str:
        where = f"{self.table} row {self.row + 1}" if self.row >= 0 else self.table
        return f"{self.level.upper()} {where}{' ' + self.field if self.field else ''}: {self.msg}"


def _is_int(v: str) -> bool:
    return bool(re.fullmatch(r"\d+", v.strip()))


def _is_number(v: str) -> bool:
    return bool(re.fullmatch(r"\d+(\.\d+)?|\d+/\d+", v.strip()))


def expanded(data: dict) -> A.Expanded:
    """Auto group rows on the Distribution tab replaced by the branches they make
    (autogroup.py); data normalized."""
    def xfmr_amps(d):
        p = C.plan(d, dist_tags(d), None, ladder_count(d))
        return [(x.tag, x.pri_amps) for x in p.xfmrs]
    return A.expand(data, xfmr_amps)


def validate(data: dict) -> list[Issue]:
    """Errors and warnings, against the rows as typed (an auto group row gets the
    messages of the branches it makes)."""
    ex = expanded(normalize(data))
    out: list[Issue] = [Issue(*i) for i in ex.issues]
    seen = set()
    for i in _validate(ex.data):
        if i.table == "distribution" and i.row >= 0:
            row = ex.data["distribution"][i.row]
            if "_group" in row:
                i = Issue(i.table, ex.origin[i.row],
                          "rating" if i.field == "description" else i.field, i.level,
                          f"{row['description'].upper()}: {i.msg}")
            else:
                i = Issue(i.table, ex.origin[i.row], i.field, i.level, i.msg)
        key = (i.table, i.row, i.field, i.msg)
        if key not in seen:
            seen.add(key)
            out.append(i)
    return out


def _validate(data: dict) -> list[Issue]:
    issues: list[Issue] = []
    add = issues.append

    sec = data["sections"]
    for key in ("title_page", "sheet_index", "main_sheet"):
        if sec[key] not in ("yes", "no"):
            add(Issue("sections", -1, key, "error", "must be yes or no"))
    starts = {}
    if sec["dc_power"] and (not _is_int(sec["dc_power"]) or not 3 <= int(sec["dc_power"]) <= 999):
        add(Issue("sections", -1, "dc_power", "error", "24VDC sheets: blank or a sheet number from 3 to 999"))
    for key, label in (("main_power", "Main power sheet"), ("distribution", "Distribution sheets"),
                       ("motors", "Motor sheets"), ("control", "Transformer / 120VAC sheets"),
                       ("plc_io", "PLC / IO sheets")):
        if not _is_int(sec[key]) or not 3 <= int(sec[key]) <= 999:
            add(Issue("sections", -1, key, "error", f"{label}: a sheet number from 3 to 999"))
        else:
            starts[key] = int(sec[key])
    if sec["main_sheet"] == "yes" and "main_power" in starts and "motors" in starts \
            and starts["main_power"] >= starts["motors"]:
        add(Issue("sections", -1, "main_power", "error",
                  "the main power sheet must come before the motor sheets"))
    if data["distribution"] and "distribution" in starts and "motors" in starts:
        if starts["distribution"] >= starts["motors"]:
            add(Issue("sections", -1, "distribution", "error",
                      "distribution sheets must start before the motor sheets"))
        elif sec["main_sheet"] == "yes" and "main_power" in starts \
                and starts["main_power"] >= starts["distribution"]:
            add(Issue("sections", -1, "main_power", "error",
                      "the main power sheet must come before the distribution sheets"))
        else:
            per = 4
            need = (len(data["distribution"]) + per - 1) // per
            if starts["distribution"] + need > starts["motors"]:
                add(Issue("sections", -1, "distribution", "error",
                          f"{len(data['distribution'])} branches take {need} sheets "
                          f"({starts['distribution']} to {starts['distribution'] + need - 1}), "
                          f"into the motor sheets at {starts['motors']}"))
    if "motors" in starts and "plc_io" in starts and starts["motors"] >= starts["plc_io"]:
        add(Issue("sections", -1, "plc_io", "error",
                  "PLC / IO sheets must start after the motor sheets"))
    mp = data["main_power"]
    for key, opts in (("volts", ML.VOLTS), ("phases", ML.PHASES), ("hz", ML.HERTZ)):
        if mp[key] not in opts:
            add(Issue("main_power", -1, key, "error", "must be " + ", ".join(opts)))
    if mp["volts"] in ("120", "277") and mp["phases"] == "3":
        add(Issue("main_power", -1, "phases", "error",
                  f"{mp['volts']} V is single phase (L1 + N); pick 1 phase or another voltage"))
    if mp["phases"] == "1" and data["motors"]:
        add(Issue("main_power", -1, "phases", "warning",
                  "single-phase supply: the motor sheets still draw a 3-phase bus"))
    if mp["disconnect"] and mp["disconnect"] not in ML.DISCONNECTS:
        add(Issue("main_power", -1, "disconnect", "error", "must be " + ", ".join(ML.DISCONNECTS)))
    tags = set()
    per_side = {"LINE": 0, "LOAD": 0}
    for i, d in enumerate(data["main_devices"]):
        if d["type"] not in ML.DEVICE_TYPES:
            add(Issue("main_devices", i, "type", "error", "must be " + ", ".join(ML.DEVICE_TYPES)))
        if d["side"] not in ML.SIDES:
            add(Issue("main_devices", i, "side", "error", "must be LOAD or LINE"))
        else:
            per_side[d["side"]] += 1
            if per_side[d["side"]] > ML.MAX_PER_SIDE:
                add(Issue("main_devices", i, "side", "error",
                          f"at most {ML.MAX_PER_SIDE} devices on the {d['side']} side"))
        if d["protection"] not in ML.PROTECTIONS:
            add(Issue("main_devices", i, "protection", "error", "must be CB, FU or blank"))
        if d["tag"]:
            if d["tag"] in tags:
                add(Issue("main_devices", i, "tag", "error", "tag used twice"))
            tags.add(d["tag"])
    t = data["terminals"]
    if t["numbering"] not in ("sequential", "wire"):
        add(Issue("terminals", -1, "numbering", "error", "must be sequential or wire"))
    p = data["project"]
    for key in ("wire_format", "power_wire_format"):
        try:
            p[key].format(line=100, phase="L1")
        except (KeyError, IndexError, ValueError):
            add(Issue("project", -1, key, "error",
                      "unknown placeholder; use {line} (and {phase} for power)"))
    w = data["wires"]
    if w["mode"] not in WT.MODES + WT.LEGACY_MODES:
        add(Issue("wires", -1, "mode", "error", "must be " + " or ".join(WT.MODES)))
    if re.search(r'[<>/\\":;?*|,=`\s]', w.get("layer", "")):
        add(Issue("wires", -1, "layer", "error",
                  "a layer name can't have spaces or < > / \\ \" : ; ? * | , = `"))
    if str(w.get("callouts", "on")).lower() not in WT.CALLOUTS:
        add(Issue("wires", -1, "callouts", "error", "must be on or off"))
    try:
        w.get("callout_format", WT.CALLOUT_FORMAT).format(awg="18", color="BLU")
    except (KeyError, IndexError, ValueError):
        add(Issue("wires", -1, "callout_format", "error",
                  "unknown placeholder; use {awg} and {color}"))
    for key, label, _, _ in WT.TYPES:
        if w[f"{key}_color"] not in WT.COLORS:
            add(Issue("wires", -1, f"{key}_color", "error",
                      f"{label}: unknown color; use one of " + ", ".join(WT.COLORS)))
        if w[f"{key}_awg"] not in WT.GAUGES:
            add(Issue("wires", -1, f"{key}_awg", "error",
                      f"{label}: unknown gauge; use one of " + ", ".join(WT.GAUGES)))
    if data["title_block"].get("dxf"):
        try:
            TB._load(data["title_block"]["dxf"])
        except Exception as exc:
            add(Issue("title_block", -1, "file", "error", f"title block: {exc}"))
    if data["title_block"].get("map"):
        for tag, source in data["title_block"]["map"].items():
            if source not in TB.SOURCES:
                add(Issue("title_block", -1, tag, "error", f"field {tag}: unknown fill '{source}'"))
    names: dict[str, int] = {}
    standard = {label.upper() for _, label, _, _ in WT.TYPES}
    for i, t in enumerate(data["wire_types"]):
        if not t["name"]:
            add(Issue("wire_types", i, "name", "error", "give the wire type a name"))
        elif t["name"] in names:
            add(Issue("wire_types", i, "name", "error",
                      f"{t['name']} is also wire type {names[t['name']] + 1}"))
        elif t["name"] in standard:
            add(Issue("wire_types", i, "name", "error", "that's a standard wire type's name"))
        else:
            names[t["name"]] = i
        if t["color"] not in WT.COLORS:
            add(Issue("wire_types", i, "color", "error", "unknown color; use one of " + ", ".join(WT.COLORS)))
        if t["awg"] not in WT.GAUGES:
            add(Issue("wire_types", i, "awg", "error", "unknown gauge; use one of " + ", ".join(WT.GAUGES)))
    for table in ("motors", "io", "distribution"):
        for i, r in enumerate(data[table]):
            if r["wire_type"] and r["wire_type"].upper() not in names:
                add(Issue(table, i, "wire_type", "error",
                          f"no wire type called {r['wire_type']}; add it on the Project tab"))
    module_slots = set()
    for i, m in enumerate(data["modules"]):
        if not _is_int(m["slot"]):
            add(Issue("modules", i, "slot", "error", "slot must be a whole number"))
        else:
            module_slots.add(int(m["slot"]))
        if m["points"] not in ("",) + tuple(CARD_POINTS):
            add(Issue("modules", i, "points", "error", "must be 8 or 16"))
    plc = data["plc"]
    cpu_slot = None
    if plc["slot"] and not _is_int(plc["slot"]):
        add(Issue("plc", -1, "slot", "error", "slot must be a whole number"))
    elif plc["catalog"]:          # a controller is in the rack: no card in its slot
        cpu_slot = int(plc["slot"] or 0)
        for i, m in enumerate(data["modules"]):
            if _is_int(m["slot"]) and int(m["slot"]) == cpu_slot:
                add(Issue("modules", i, "slot", "error",
                          f"slot {cpu_slot} is the controller's ({plc['tag'] or 'PLC'})"))
    if plc["rack_layout"] not in ("yes", "no"):
        add(Issue("plc", -1, "rack_layout", "error", "must be yes or no"))
    if plc["ip"] and not re.fullmatch(r"(\d{1,3})(\.\d{1,3}){3}", plc["ip"]):
        add(Issue("plc", -1, "ip", "warning", "doesn't look like an IP address (e.g. 192.168.1.10)"))
    card_size = {int(m["slot"]): int(m["points"]) for m in data["modules"]
                 if _is_int(m["slot"]) and m["points"] in CARD_POINTS}

    # Motors
    seen: dict[str, int] = {}
    for i, r in enumerate(data["motors"]):
        tag = r["motor_tag"]
        if not tag:
            add(Issue("motors", i, "motor_tag", "error", "motor tag is required"))
        elif tag in seen:
            add(Issue("motors", i, "motor_tag", "error",
                      f"{tag} is also on row {seen[tag] + 1}"))
        else:
            seen[tag] = i
        prot = r["protection"].upper() or "CB"
        if prot not in ("CB", "FU", "MCP", "NONE"):
            add(Issue("motors", i, "protection", "error", "must be CB, FU, MCP or NONE"))
        starter = r["starter"].upper() or ("VFD" if r["drive_tag"] else "NONE")
        if starter not in ("VFD", "DOL", "NONE", "PWS"):
            add(Issue("motors", i, "starter", "error", "must be VFD, DOL, NONE or PWS"))
        pws = starter == "PWS"
        fed = any(tag in Z.feeds_list(d["feeds"]) or d.get("auto") for d in data["distribution"])
        if prot == "NONE" and not fed:
            add(Issue("motors", i, "protection", "warning",
                      "no branch protection: feed it from a distribution branch"))
        elif prot == "NONE" and not pws:
            add(Issue("motors", i, "protection", "warning",
                      "no branch protection of its own: check the distribution branch protects "
                      "this motor (430.52)"))
        if pws and not r["fla"]:
            add(Issue("motors", i, "fla", "warning",
                      "type the supply's input current (FLA) so its branch can be sized"))
        if (r["starter_loc"].upper() or "PANEL") not in ("PANEL", "FIELD"):
            add(Issue("motors", i, "starter_loc", "error", "must be PANEL or FIELD"))
        if prot == "MCP" and starter == "NONE":
            add(Issue("motors", i, "protection", "warning",
                      "an MCP has no overload protection; use a DOL starter or a VFD"))
        if starter == "NONE" and r["drive_tag"]:
            add(Issue("motors", i, "drive_tag", "warning",
                      "starter is NONE, so this tag isn't used"))
        for key in ("hp", "fla"):
            if r[key] and not _is_number(r[key]):
                add(Issue("motors", i, key, "warning", "doesn't look like a number"))
        if not r["hp"] and not pws:
            add(Issue("motors", i, "hp", "warning", "HP is blank"))
        if not r["rating"] and prot != "NONE":
            add(Issue("motors", i, "rating", "warning", "protection rating is blank"))
        if r["wire_size"] and not WT.gauge_from_text(r["wire_size"]):
            add(Issue("motors", i, "wire_size", "warning",
                      "gauge not recognised; the branch uses the 3-phase power gauge"))

    # Control power (transformers, power supplies, 24VDC circuits)
    plan = control_plan(data)
    for table, row, f, level, msg in plan.issues:
        add(Issue(table, row, f, level, msg))
    cset = data["control_settings"]
    ta = data["project"]["text_add"]
    if ta and not (_is_number(ta) and 0 <= float(ta) <= 0.25):
        add(Issue("project", -1, "text_add", "error", "must be a number of inches, 0 to 0.25"))
    for key in ("xfmr_spare", "ps_spare", "ps_efficiency"):
        if cset[key] and not _is_number(cset[key]):
            add(Issue("control_settings", -1, key, "error", "must be a number (percent)"))
    for key in ("ground_x2", "ground_0v"):
        if cset[key] not in ("yes", "no"):
            add(Issue("control_settings", -1, key, "error", "must be yes or no"))
    if plan.sheets and "control" in starts:
        last = max(plan.sheets)
        if "motors" in starts and data["motors"] and starts["control"] <= starts["motors"]:
            add(Issue("sections", -1, "control", "error",
                      "transformer / 120VAC sheets must start after the motor sheets"))
        if "plc_io" in starts and data["io"] and last >= starts["plc_io"]:
            add(Issue("sections", -1, "control", "error",
                      f"the control power sheets ({min(plan.sheets)} to {last}) run into the "
                      f"PLC / IO sheets at {starts['plc_io']}"))
    for i, r in enumerate(data["transformers"]):
        if r["pri_protection"] not in Z.CONTROL_PROTECTIONS:
            add(Issue("transformers", i, "pri_protection", "error", "must be FU or CB"))
        if r["sec_protection"] not in Z.SEC_PROTECTIONS:
            add(Issue("transformers", i, "sec_protection", "error", "must be FU, CB or NONE"))
    for i, r in enumerate(data["power_supplies"]):
        if r["protection"] not in Z.PS_PROTECTIONS:
            add(Issue("power_supplies", i, "protection", "error", "must be CB, FU or NONE"))
        if r["volts"] and not Z.number(r["volts"]):
            add(Issue("power_supplies", i, "volts", "error", "must be a voltage, e.g. 24"))
    for i, r in enumerate(data["dc_circuits"]):
        if r["protection"] not in Z.CONTROL_PROTECTIONS:
            add(Issue("dc_circuits", i, "protection", "error", "must be CB or FU"))
    dist_rows = _dist_rows(data, plan)

    # Distribution
    ds = data["dist_settings"]
    if ds["conductor_temp"] not in Z.TEMPS:
        add(Issue("dist_settings", -1, "conductor_temp", "error", "must be 75 or 60"))
    if ds["fuse_type"] not in Z.FUSE_TYPES:
        add(Issue("dist_settings", -1, "fuse_type", "error", "must be " + " or ".join(Z.FUSE_TYPES)))
    motor_rows = {r["motor_tag"].upper(): r for r in data["motors"] if r["motor_tag"]}
    fed_by: dict[str, int] = {}
    dtags: dict[str, int] = {}
    for i, r in enumerate(dist_rows):
        if r["tag"]:
            if r["tag"] in dtags:
                add(Issue("distribution", i, "tag", "error", f"also on row {dtags[r['tag']] + 1}"))
            dtags.setdefault(r["tag"], i)
        if r["protection"] not in DL.PROTECTIONS:
            add(Issue("distribution", i, "protection", "error", "must be CB or FU"))
        if r["continuous"] not in ("YES", "NO"):
            add(Issue("distribution", i, "continuous", "error", "must be YES or NO"))
        if r["location"] not in DL.LOCATIONS:
            add(Issue("distribution", i, "location", "error", "must be PANEL or FIELD"))
        for t in Z.feeds_list(r["feeds"]):
            if t not in motor_rows:
                add(Issue("distribution", i, "feeds", "error", f"no motor {t} on the Motors tab"))
            elif t in fed_by:
                add(Issue("distribution", i, "feeds", "error",
                          f"{t} is already fed from row {fed_by[t] + 1}"))
            else:
                fed_by[t] = i
        if r["max_amps"] and Z.number(r["max_amps"]) is None:
            add(Issue("distribution", i, "max_amps", "error", "must be a number of amps"))
        if r["rating"] and not Z.number(r["rating"]):
            add(Issue("distribution", i, "rating", "error", "must be a number of amps, e.g. 30A"))
        if not Z.feeds_list(r["feeds"]) and not Z.number(r["max_amps"]):
            add(Issue("distribution", i, "max_amps", "warning",
                      "no motors and no max amps: nothing to size it from"))
        s_ = _size_dist(r, motor_rows, ds, plan)
        floor = plan.dist_floor.get(r["_tag"], 0)
        if Z.number(r["rating"]) and floor and Z.number(r["rating"]) < floor - 1e-9:
            add(Issue("distribution", i, "rating", "warning",
                      f"under the {floor:g}A primary fuse of the transformer it feeds; "
                      "the branch would open first"))
        for f, msg in Z.check(r, s_, ds["conductor_temp"]):
            add(Issue("distribution", i, f, "warning", msg))
        for note in s_.notes:
            add(Issue("distribution", i, "rating", "warning", note))
        if not r["description"]:
            add(Issue("distribution", i, "description", "warning", "description is blank"))
    if data["distribution"] and data["main_power"]["phases"] == "1" and fed_by:
        add(Issue("distribution", -1, "feeds", "warning",
                  "single-phase supply: motor sheets still draw a 3-phase bus"))

    # I/O
    points: dict[tuple, int] = {}
    for i, r in enumerate(data["io"]):
        if not r["tag"]:
            add(Issue("io", i, "tag", "error", "tag is required"))
        io_type = r["io_type"].upper()
        if io_type not in ("DI", "DO"):
            add(Issue("io", i, "io_type", "error", "must be DI or DO"))
        else:
            allowed = INPUT_DEVICES if io_type == "DI" else OUTPUT_DEVICES
            if r["device"].upper() not in allowed:
                add(Issue("io", i, "device", "error",
                          f"for {io_type} use one of {', '.join(sorted(allowed))}"))
        ok = True
        for key in ("slot", "point"):
            if not _is_int(r[key]):
                add(Issue("io", i, key, "error", "must be a whole number"))
                ok = False
        if (r["location"].upper()) not in ("", "FIELD", "PANEL"):
            add(Issue("io", i, "location", "error", "must be blank, FIELD or PANEL"))
        if ok and io_type in ("DI", "DO"):
            key = (io_type, int(r["slot"]), int(r["point"]))
            if key in points:
                add(Issue("io", i, "point", "error",
                          f"slot {key[1]} point {key[2]} is also used on row {points[key] + 1}"))
            else:
                points[key] = i
            size = card_size.get(key[1], 16)
            if key[2] >= size:
                add(Issue("io", i, "point", "warning",
                          f"point {key[2]} is past the {size}-point card in slot {key[1]}; "
                          "it goes on another card's ladder"))
            if key[1] == cpu_slot:
                add(Issue("io", i, "slot", "error",
                          f"slot {key[1]} is the controller's; I/O goes on a card's slot"))
            elif module_slots and key[1] not in module_slots:
                add(Issue("io", i, "slot", "warning",
                          f"slot {key[1]} has no card catalog number (PLC, top of the I/O tab)"))
        if not r["description"]:
            add(Issue("io", i, "description", "warning", "description is blank"))
    return issues


def ladder_count(data: dict) -> int:
    """Ladders per sheet: the project's setting, but always one on a sheet no
    wider than 11x17 (half of one is too narrow for a ladder)."""
    n = P.ladders(data)
    if n > 1:
        try:
            if TB.paper(TB.resolve(data.get("title_block")))[0] <= TB.PAPER[0] + 0.01:
                n = 1
        except Exception:       # a bad template is reported by validate()
            n = 1
    return n


def dist_tags(data: dict) -> list[tuple[str, int]]:
    """(tag, sheet) of each distribution branch, auto tags included (as
    dist_layout names them: protection + column, e.g. CB603)."""
    sec = data["sections"]
    start = int(sec["distribution"]) if _is_int(sec["distribution"]) else 6
    per = 4
    pager = P.Pager(start, ladder_count(data))
    out = []
    for i, r in enumerate(data["distribution"]):
        if i % per == 0:
            page = pager.take(per)
        out.append((r["tag"] or f"{r['protection'] or 'CB'}{page.base + i % per}", page.number))
    return out


def control_plan(data: dict) -> C.Plan:
    """Transformers, power supplies and 24VDC circuits, placed and sized (data normalized)."""
    sec = data["sections"]
    main = int(sec["main_power"]) if sec["main_sheet"] == "yes" and _is_int(sec["main_power"]) else None
    return C.plan(data, dist_tags(data), main, ladder_count(data))


def _dist_rows(data: dict, plan: C.Plan) -> list[dict]:
    """Distribution rows with the amps of the transformers they feed added to Max amps."""
    rows = []
    for (tag, _), r in zip(dist_tags(data), data["distribution"]):
        extra = plan.dist_amps.get(tag)
        r = {**r, "_tag": tag}
        if extra:
            r["max_amps"] = f"{round((Z.number(r['max_amps']) or 0) + extra, 2):g}"
        rows.append(r)
    return rows


def _size_dist(row: dict, motors: dict, ds: dict, plan: C.Plan) -> Z.Sizing:
    """Size a distribution branch. A branch feeding a control transformer is kept
    at least as big as the transformer's primary fuse, so the transformer's
    inrush blows its own fuse, not the branch's."""
    s = Z.size_branch(row, motors, ds["conductor_temp"], ds["fuse_type"])
    floor = plan.dist_floor.get(row.get("_tag", ""))
    if floor and s.rating and s.rating < floor - 1e-9:
        s.rating = Z.standard_up(floor, row.get("protection") or "CB")
        s.wire = Z.conductor(s.design, ds["conductor_temp"], s.rating) or s.wire
        s.rule += ", >= XFMR PRIMARY"
    cap = row.get("_cap")
    if cap and s.rating and s.rating > cap + 1e-9:     # auto group: its rating is the most
        s.rating = Z.standard_down(cap, row.get("protection") or "CB") or s.rating
        s.rule += f", AUTO GROUP MAX {cap:g}A"
    elif cap and s.rating and s.rating < cap - 1e-9:
        s.rule += f", 430.62 MAX UNDER {cap:g}A"
    return s


def control_sizing(data: dict) -> dict[str, list[dict]]:
    """Calculated values for the control power tables (app's Calculated column)."""
    return C.sizing_rows(control_plan(expanded(normalize(data)).data))


def sizing_table(data: dict) -> list[dict]:
    """Calculated values for each distribution row, for the app's Calculated column.
    An auto group row gets "group": one entry per branch it makes."""
    ex = expanded(normalize(data))
    data = ex.data
    ds = data["dist_settings"]
    motors = {r["motor_tag"].upper(): r for r in data["motors"] if r["motor_tag"]}
    rows = []
    plan = control_plan(data)
    for (tag, _), r in zip(dist_tags(data), _dist_rows(data, plan)):
        s = _size_dist(r, motors, ds, plan)
        rows.append({"tag": tag, "description": r["description"].upper(),
                     "load": Z.amps_text(s.load) if s.load else "",
                     "design": Z.amps_text(s.design) if s.design else "",
                     # a group's branches show what's drawn (its typed rating may win)
                     "rating": (Z.used(r, s)[0] if "_group" in r else
                                f"{s.rating}A" if s.rating else ""),
                     "max_rating": Z.amps_text(s.max_rating) if s.max_rating else "",
                     "wire": Z.wire_text(s.wire), "rule": s.rule, "motors": s.motors + s.supplies})
    out: list[dict] = [{} for _ in range(ex.count)]
    for pos, i in enumerate(ex.origin):
        if i in ex.groups:
            out[i].setdefault("group", []).append(rows[pos])
        else:
            out[i] = rows[pos]
    return out



def has_errors(issues: list[Issue]) -> bool:
    return any(i.level == "error" for i in issues)


# ---- Conversion to the drawing model ---------------------------------------

def _disc_tag(value: str) -> str:
    """disconnect column: blank/N = none, Y/YES/X = auto tag, anything else = the tag."""
    v = value.strip()
    if v.upper() in ("", "N", "NO", "0"):
        return ""
    if v.upper() in ("Y", "YES", "X", "1", "TRUE"):
        return "AUTO"
    return v


def to_dist(data: dict, plan: C.Plan | None = None) -> list[DistBranch]:
    """Distribution rows -> DistBranch, with sizes worked out (data normalized)."""
    ds = data["dist_settings"]
    motors = {r["motor_tag"].upper(): r for r in data["motors"] if r["motor_tag"]}
    plan = plan or control_plan(data)
    fed = {x.fed_from: x for x in plan.xfmrs if x.fed_from}
    out = []
    for (tag, _), r in zip(dist_tags(data), _dist_rows(data, plan)):
        if not r["to"] and tag in fed and not Z.feeds_list(r["feeds"]):
            r = {**r, "to": f"{fed[tag].tag}, SHEET {fed[tag].sheet}"}
        s = _size_dist(r, motors, ds, plan)
        rating, wire = Z.used(r, s)
        out.append(DistBranch(
            tag=r["tag"], description=r["description"], feeds=s.motors + s.supplies,
            max_amps=r["max_amps"], continuous=r["continuous"] != "NO",
            protection=r["protection"] or "CB", rating=rating, wire_size=wire,
            to=r["to"], location=r["location"] or "PANEL", strip=r["terminal_strip"],
            wire_type=r["wire_type"].upper(), load=round(s.load, 2), design=round(s.design, 2),
            calc_rating=f"{s.rating}A" if s.rating else "", calc_wire=Z.wire_text(s.wire),
            max_rating=Z.amps_text(s.max_rating) if s.max_rating else "", rule=s.rule))
    return out


def to_models(data: dict) -> tuple[Project, dict[int, str], list[IOPoint], list[Motor]]:
    """Turn checked project data into model objects. Call validate() first."""
    data = normalize(data)
    p, t = data["project"], data["terminals"]
    project = Project(
        name=p["name"] or "UNTITLED", customer=p["customer"],
        drawing_prefix=p["drawing_prefix"] or "E", drawn_by=p["drawn_by"],
        date=p["date"] or date.today().isoformat(), platform=p["platform"] or "logix",
        wire_format=p["wire_format"] or "{line}",
        power_wire_format=p["power_wire_format"] or "{line}{phase}",
        supply=ML.supply_text({**ML.DEFAULTS, **{k: v for k, v in data["main_power"].items() if v}}),
        location=p["location"], power_bus=p["power_bus"] or "vertical",
        ladders=ladder_count(data),
        text_add=float(p["text_add"]) if _is_number(p["text_add"]) else 0.03, panel=p["panel"], notes=p["notes"],
        job_no=p["job_no"], engineer=p["engineer"], checked_by=p["checked_by"],
        sections=dict(data["sections"]),
        main_power=dict(data["main_power"]),
        main_devices=[dict(d) for d in data["main_devices"]],
        distribution=dict(data["dist_settings"]),
        control=C.settings(data["control_settings"]),
        strip_inputs=t["inputs"], strip_outputs=t["outputs"], strip_power=t["power"],
        terminal_numbering=t["numbering"] or "sequential",
        wires=dict(data["wires"]),
        wire_types=[dict(t) for t in data["wire_types"]],
        title_block=TB.resolve(data["title_block"]),
        plc=dict(data["plc"]),
    )
    modules = {int(m["slot"]): (m["catalog"], int(m["points"] or 16))
               for m in data["modules"] if _is_int(m["slot"])}
    points = [IOPoint(
        tag=r["tag"], description=r["description"].upper(), io_type=r["io_type"].upper(),
        device=r["device"].upper(), slot=int(r["slot"]), point=int(r["point"]),
        address=r["address"], strip=r["terminal_strip"], location=r["location"].upper(),
        wire_type=r["wire_type"].upper(),
    ) for r in data["io"]]
    motors = []
    for r in data["motors"]:
        starter = r["starter"].upper() or ("VFD" if r["drive_tag"] else "NONE")
        motors.append(Motor(
            motor_tag=r["motor_tag"], description=r["description"].upper(),
            hp=r["hp"], fla=r["fla"], volts=r["volts"] or "480",
            drive_tag=r["drive_tag"] if starter != "NONE" else "", starter=starter,
            drive_model=r["drive_model"], protection=r["protection"].upper() or "CB",
            ps_output=r["ps_output"],
            rating=r["rating"], wire_size=r["wire_size"], prot_tag=r["prot_tag"],
            disc_tag=_disc_tag(r["disconnect"]), disc_rating=r["disc_rating"],
            starter_loc=r["starter_loc"].upper() or "PANEL", strip=r["terminal_strip"],
            wire_type=r["wire_type"].upper(),
        ))
    return project, modules, points, motors


# ---- Build ---------------------------------------------------------------------

@dataclass
class BuildResult:
    project: Project
    sheets: list[tuple[int, str, Path]] = field(default_factory=list)   # (number, title, dxf)
    reports: list[Path] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    hotspots: dict[int, list[dict]] = field(default_factory=dict)   # sheet number -> clickable boxes


def build(data: dict, out_dir: Path, dwg: bool = False, pdf: str | None = None) -> BuildResult:
    """Generate every sheet and report. Raises ValueError if the data has errors.

    pdf: None (no PDF), "bw" (black and white) or "color" - one PDF of all sheets.
    A title block bigger than 11x17 spreads the layout over its drawing area.
    """
    from .geometry import fitted

    try:
        area = TB.area(TB.resolve(data.get("title_block")))
    except Exception:          # a bad template is reported by validate()
        area = None
    pj = normalize(data)["project"]
    with fitted(area, pj["power_bus"] == "vertical", ladder_count(normalize(data))):
        return _build(data, out_dir, dwg, pdf)


def _build(data: dict, out_dir: Path, dwg: bool, pdf: str | None) -> BuildResult:
    from .dxf_out import write_sheet
    from .hotspots import sheet_hotspots
    from .power_layout import vbus_transform
    from .reports import (write_control_schedule, write_dist_schedule, write_io_report, write_motor_schedule, write_project_json,
                          write_terminal_report, write_wire_list, write_xref_report)
    from .terminals import number_terminals
    from .xref import build_xrefs

    issues = validate(data)
    if has_errors(issues):
        raise ValueError("\n".join(i.text() for i in issues if i.level == "error"))
    ex = expanded(normalize(data))
    data = ex.data
    project, modules, points, motors = to_models(data)
    plan = control_plan(data)
    dist = to_dist(data, plan)
    if not points and not motors and not dist and not plan.sheets:
        raise ValueError("nothing to draw: add motors, distribution branches, transformers, "
                         "power supplies or I/O points")
    build_project(project, points, modules, motors, dist, plan)
    xrefs, warnings = build_xrefs(project)
    result = BuildResult(project)
    result.messages += [i.text() for i in issues] + [f"WARNING {w}" for w in warnings]
    result.messages += [f"WARNING {w}" for w in number_terminals(project)]
    orphans = sorted({r.tag for r in xrefs if not r.parent})
    if orphans:
        result.messages.append("note: contacts with no coil/device on these drawings: "
                               + ", ".join(orphans))

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Clear old sheets for this prefix, so a shorter project leaves no stale ones.
    for old in out_dir.glob(f"{project.drawing_prefix}-[0-9][0-9][0-9].d[xw][fg]"):
        old.unlink()
    stale_pdf = pdf_path(project, out_dir)
    if stale_pdf.exists():            # an old PDF would no longer match the sheets
        stale_pdf.unlink()
    row_of = {id(m): i for i, m in enumerate(motors)} | {id(p): i for i, p in enumerate(points)} \
        | {id(d): ex.origin[i] for i, d in enumerate(dist)} \
        | {id(o): i for objs in (plan.xfmrs, plan.supplies, plan.circuits) for i, o in enumerate(objs)}
    from .pages import LADDER, physical
    for number, title, ladders in physical(project.sheets):
        path = write_sheet(project, (number, title, ladders), out_dir)
        result.sheets.append((number, title, path))
        try:
            result.hotspots[number] = [h for lad in ladders for h in sheet_hotspots(
                lad, path, row_of, vbus_transform(project), LADDER["dx"] * lad.ladder)]
        except Exception:     # click-to-edit is a convenience; never block a build
            result.hotspots[number] = []
        if dwg:
            result.messages.append(_to_dwg(path))
    for path in (write_wire_list(project, out_dir), write_io_report(project, out_dir),
                 write_motor_schedule(project, out_dir), write_dist_schedule(project, out_dir),
                 write_control_schedule(project, plan, out_dir), write_xref_report(xrefs, out_dir),
                 write_terminal_report(project, out_dir), write_project_json(project, out_dir)):
        if path:
            result.reports.append(path)
    if pdf:
        from .pdf_out import write_pdf
        try:
            result.reports.append(write_pdf([p for _, _, p in result.sheets],
                                            pdf_path(project, out_dir), color=(pdf == "color")))
        except RuntimeError as exc:
            result.messages.append(f"WARNING PDF not made: {exc}")
    return result


def pdf_path(project: Project, out_dir: Path) -> Path:
    return Path(out_dir) / f"{project.drawing_prefix}_sheets.pdf"


def _to_dwg(dxf_path: Path) -> str:
    try:
        from ezdxf.addons import odafc
        odafc.convert(str(dxf_path), str(dxf_path.with_suffix(".dwg")), version="R2018")
        return f"saved {dxf_path.with_suffix('.dwg').name}"
    except Exception as exc:  # converter not installed or failed
        return f"DWG conversion skipped: {exc}"
