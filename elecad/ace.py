"""AutoCAD Electrical (ACADE) conventions: block names, families and roles.

Block names follow ACADE's schematic naming convention:

    char 1     H = horizontal wire insertion (ladder rungs), V = vertical (power)
    chars 2-3  family code (CR control relay, PB push button, DS disconnect ...)
    char 4     1 = parent / standalone, 2 = child contact
    char 5     contacts only: 1 = N.O., 2 = N.C.
    rest       free; we use "_EC..." so our blocks never clash with ACADE's library

    e.g. HCR1_EC   relay coil          HCR21_EC  relay N.O. contact
         HPB11_EC  push button N.O.    VDS1_EC3P 3-pole disconnect

Families matter for cross-referencing: a child links to a parent with the
same tag, and ACADE checks that their FAMILY attributes match. So a starter's
aux contact is HMS21_EC (family MS), not a CR contact.

Other ACADE names used:
    HT0EC / VT0EC     terminals (T0 = wire number does not change through it)
    PLCIO...          stand-alone PLC I/O points
    WD_WNH / WD_WNV   wire numbers (WIRENO attribute, insertion point on the wire)
    WD_M              drawing settings block
    WD_MLRH / WD_MLRV ladder master line reference block
    WDDOT             wire junction dot
"""
from __future__ import annotations

import re

# Family codes from the ACADE symbol library.
FAMILY_CODES = {
    "AM", "AN", "BA", "BV", "CA", "CB", "CN", "CR", "DB", "DI", "DN", "DR", "DS",
    "DV", "EN", "FL", "FM", "FS", "FT", "FU", "GV", "LR", "LS", "LT", "LV", "MO",
    "MS", "OL", "PB", "PC", "PE", "PG", "PM", "PS", "PW", "PX", "RE", "SP", "SS",
    "SU", "SV", "SW", "TC", "TD", "TG", "TS", "VM", "VR", "XF",
}

# key: (orientation, fixed family or None = from tag/parent, role, contact digit, suffix)
SPEC = {
    "PB_NO":  ("H", "PB", "parent", "1", "_EC"),
    "PB_NC":  ("H", "PB", "parent", "2", "_EC"),
    "LS_NO":  ("H", "LS", "parent", "1", "_EC"),
    "PROX":   ("H", "PX", "parent", "1", "_EC"),
    "SS":     ("H", "SS", "parent", "1", "_EC"),
    "NO":     ("H", None, "child", "1", "_EC"),
    "NC":     ("H", None, "child", "2", "_EC"),
    "CR":     ("H", None, "parent", "", "_EC"),
    "LT":     ("H", "LT", "parent", "", "_EC"),
    "SOL":    ("H", "SV", "parent", "", "_EC"),
    "CB3":    ("V", "CB", "parent", "", "_EC3P"),
    "MCP3":   ("V", "CB", "parent", "", "_ECMCP"),
    "FU3":    ("V", "FU", "parent", "", "_EC3P"),
    "DISC3":  ("V", "DS", "parent", "", "_EC3P"),
    "VFD":    ("V", "DR", "parent", "", "_EC"),
    "DOL":    ("V", None, "child", "1", "_EC3P"),   # starter power contacts + OL
    "MOTOR3": ("V", "MO", "parent", "", "_EC3P"),
    "MDISC3": ("V", "DS", "parent", "", "_ECM"),     # main disconnect (panel)
    "SPD3":   ("V", "SU", "parent", "", "_EC3P"),    # surge protective device
    "VTP3":   ("V", "VM", "parent", "", "_ECVTP"),   # voltage test points
    "METER3": ("V", "PM", "parent", "", "_EC3P"),    # power meter
    "PMR3":   ("V", "VR", "parent", "", "_EC3P"),    # phase monitor relay
    "DEV3":   ("V", None, "parent", "", "_ECDEV"),   # anything else, family from tag
    # 1-pole (L1 of a 120 / 277 V supply)
    "CB1P":    ("V", "CB", "parent", "", "_EC1P"),
    "FU1P":    ("V", "FU", "parent", "", "_EC1P"),
    "MDISC1P": ("V", "DS", "parent", "", "_ECM1P"),
    # 2-pole (single-phase) versions
    "CB2":    ("V", "CB", "parent", "", "_EC2P"),
    "FU2":    ("V", "FU", "parent", "", "_EC2P"),
    "MDISC2": ("V", "DS", "parent", "", "_ECM2P"),
    "SPD2":   ("V", "SU", "parent", "", "_EC2P"),
    "VTP2":   ("V", "VM", "parent", "", "_ECVTP2"),
    "METER2": ("V", "PM", "parent", "", "_EC2P"),
    "PMR2":   ("V", "VR", "parent", "", "_EC2P"),
    "DEV2":   ("V", None, "parent", "", "_ECDEV2"),
    # control power
    "XFMR1":  ("V", "XF", "parent", "", "_EC1P"),    # control transformer
    "PS":     ("H", "PS", "parent", "", "_EC"),      # power supply, AC input on a rung
    "PSDC":   ("V", "PS", "child", "", "_ECDC"),
    "PS3":    ("V", "PS", "parent", "", "_EC3P"),    # 3-phase supply on a power branch     # the same supply's DC output
}

SPECIAL_NAMES = {
    "TERM_H": "HT0EC",
    "TERM_V": "VT0EC",
    "PLC_IN": "PLCIOI_EC",
    "PLC_OUT": "PLCIOO_EC",
    "PLC_COM": "PLCIOCOM_EC",
    "PLC_VDC": "PLCIOVDC_EC",
    "SRC3": "SRC3_EC",
    "SRC2": "SRC2_EC",
    "SRC2N": "SRC2N_EC",
    "DEST3": "DEST3_EC",        # where a distribution branch goes (TO SHEET 12)
    "DEST2": "DEST2_EC",
    "DEST1": "DEST1_EC",        # where a 24VDC circuit goes
    "GND": "GND_EC",            # ground bond
    "FEED2": "FEED2_EC",        # power in from another sheet (L1, L2)
    "FEED2N": "FEED2N_EC",      # (L1, N)
}

# Default family when it has to come from the tag and the tag doesn't say.
TAG_DEFAULT = {"CR": "CR", "NO": "CR", "NC": "CR", "DOL": "MS", "DEV3": "DV", "DEV2": "DV"}


def family_from_tag(tag: str, default: str) -> str:
    letters = re.match(r"[A-Za-z]*", tag).group(0).upper()
    if letters in FAMILY_CODES:
        return letters
    if letters == "M":          # common starter tag, e.g. M101
        return "MS"
    return default


def family_for(key: str, tag: str) -> str:
    spec = SPEC.get(key)
    if not spec:
        return ""
    return spec[1] or family_from_tag(tag, TAG_DEFAULT.get(key, "CR"))


def role(key: str) -> str:
    """'parent', 'child', or '' for terminals, PLC points and other blocks."""
    spec = SPEC.get(key)
    return spec[2] if spec else ""


def block_name(key: str, family: str = "") -> str:
    if key in SPECIAL_NAMES:
        return SPECIAL_NAMES[key]
    orient, fixed, r, contact, suffix = SPEC[key]
    fam = fixed or family or TAG_DEFAULT.get(key, "CR")
    return f"{orient}{fam}{'1' if r == 'parent' else '2'}{contact}{suffix}"
