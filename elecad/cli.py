"""Command line entry point.

    python -m elecad examples/io_list.csv --motors examples/motor_list.csv \
        --project examples/project.toml --out output
    (add --dwg to convert to DWG if the free ODA File Converter is installed)
"""
from __future__ import annotations

import argparse
import csv
import sys
import tomllib
from datetime import date
from pathlib import Path

from .dxf_out import write_sheet
from .layout import INPUT_DEVICES, OUTPUT_DEVICES, build_project
from .model import IOPoint, Motor, Project
from .reports import (write_io_report, write_motor_schedule, write_project_json,
                      write_terminal_report, write_wire_list, write_xref_report)
from .terminals import number_terminals
from .xref import build_xrefs


def load_io_list(path: Path) -> list[IOPoint]:
    points, errors = [], []
    with path.open(newline="", encoding="utf-8-sig") as f:
        for n, row in enumerate(csv.DictReader(f), start=2):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items()}
            io_type = row["io_type"].upper()
            device = row["device"].upper()
            allowed = INPUT_DEVICES if io_type == "DI" else OUTPUT_DEVICES
            if io_type not in ("DI", "DO"):
                errors.append(f"row {n}: io_type must be DI or DO, got '{io_type}'")
                continue
            loc = row.get("location", "").upper()
            if loc not in ("", "FIELD", "PANEL"):
                errors.append(f"row {n}: location must be FIELD or PANEL, got '{loc}'")
                continue
            if device not in allowed:
                errors.append(f"row {n}: device '{device}' not valid for {io_type} "
                              f"(use one of {sorted(allowed)})")
                continue
            points.append(IOPoint(
                tag=row["tag"], description=row["description"].upper(),
                io_type=io_type, device=device,
                slot=int(row["slot"]), point=int(row["point"]),
                address=row.get("address", ""),
                strip=row.get("terminal_strip", ""),
                location=loc,
            ))
    seen = {}
    for p in points:
        key = (p.io_type, p.slot, p.point)
        if key in seen:
            errors.append(f"slot {p.slot} point {p.point} used by both "
                          f"{seen[key]} and {p.tag}")
        seen[key] = p.tag
    if errors:
        sys.exit("I/O list problems:\n  " + "\n  ".join(errors))
    return points


def _disc_tag(value: str) -> str:
    """disconnect column: blank/N = none, Y/YES/X = auto tag, anything else = the tag."""
    v = value.strip()
    if v.upper() in ("", "N", "NO", "0"):
        return ""
    if v.upper() in ("Y", "YES", "X", "1", "TRUE"):
        return "AUTO"
    return v


def load_motor_list(path: Path) -> list[Motor]:
    motors, errors, warnings, seen = [], [], [], set()
    with path.open(newline="", encoding="utf-8-sig") as f:
        for n, row in enumerate(csv.DictReader(f), start=2):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items()}
            prot = row.get("protection", "CB").upper() or "CB"
            if prot not in ("CB", "FU", "MCP"):
                errors.append(f"row {n}: protection must be CB, FU or MCP, got '{prot}'")
                continue
            tag = row["motor_tag"]
            drive_tag = row.get("drive_tag", "")
            # Blank starter column: VFD if a drive tag is given, otherwise none.
            starter = row.get("starter", "").upper() or ("VFD" if drive_tag else "NONE")
            if starter not in ("VFD", "DOL", "NONE"):
                errors.append(f"row {n}: starter must be VFD, DOL or NONE, got '{starter}'")
                continue
            loc = row.get("starter_loc", "").upper() or "PANEL"
            if loc not in ("PANEL", "FIELD"):
                errors.append(f"row {n}: starter_loc must be PANEL or FIELD, got '{loc}'")
                continue
            if prot == "MCP" and starter == "NONE":
                warnings.append(f"{tag}: an MCP has no overload protection; it needs a "
                                f"listed starter or drive (starter = DOL or VFD)")
            if tag in seen:
                errors.append(f"row {n}: motor tag {tag} is listed twice")
            seen.add(tag)
            motors.append(Motor(
                motor_tag=tag, description=row.get("description", "").upper(),
                hp=row.get("hp", ""), fla=row.get("fla", ""),
                volts=row.get("volts", "480"), drive_tag=drive_tag, starter=starter,
                drive_model=row.get("drive_model", ""), protection=prot,
                rating=row.get("rating", ""), wire_size=row.get("wire_size", ""),
                prot_tag=row.get("prot_tag", ""),
                disc_tag=_disc_tag(row.get("disconnect", "")),
                disc_rating=row.get("disc_rating", ""),
                starter_loc=loc,
                strip=row.get("terminal_strip", ""),
            ))
    if errors:
        sys.exit("Motor list problems:\n  " + "\n  ".join(errors))
    for w in warnings:
        print(f"WARNING {w}")
    return motors


def load_project(path: Path | None) -> tuple[Project, dict[int, str]]:
    cfg = tomllib.loads(path.read_text()) if path else {}
    p = cfg.get("project", {})
    project = Project(
        name=p.get("name", "UNTITLED"),
        customer=p.get("customer", ""),
        drawing_prefix=p.get("drawing_prefix", "E"),
        drawn_by=p.get("drawn_by", ""),
        date=p.get("date", date.today().isoformat()),
        platform=p.get("platform", "logix"),
        wire_format=p.get("wire_format", "{line}"),
        power_wire_format=p.get("power_wire_format", "{line}{phase}"),
        supply=p.get("supply", "480VAC 3PH 60HZ"),
    )
    t = cfg.get("terminals", {})
    project.strip_inputs = t.get("inputs", project.strip_inputs)
    project.strip_outputs = t.get("outputs", project.strip_outputs)
    project.strip_power = t.get("power", project.strip_power)
    project.terminal_numbering = t.get("numbering", project.terminal_numbering)
    if project.terminal_numbering not in ("sequential", "wire"):
        sys.exit("project.toml: [terminals] numbering must be 'sequential' or 'wire'")
    modules = {int(k): v for k, v in cfg.get("modules", {}).items()}
    return project, modules


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="elecad",
                                 description="Generate PLC I/O schematics as DXF.")
    ap.add_argument("io_list", type=Path, nargs="?", help="I/O list CSV")
    ap.add_argument("--motors", type=Path, help="motor list CSV (makes power sheets)")
    ap.add_argument("--project", type=Path, help="project.toml with title block info")
    ap.add_argument("--out", type=Path, default=Path("output"))
    ap.add_argument("--dwg", action="store_true",
                    help="also save DWG (needs the free ODA File Converter)")
    args = ap.parse_args(argv)
    if not args.io_list and not args.motors:
        ap.error("give an I/O list, a --motors list, or both")

    project, modules = load_project(args.project)
    points = load_io_list(args.io_list) if args.io_list else []
    motors = load_motor_list(args.motors) if args.motors else []
    build_project(project, points, modules, motors)
    xrefs, xref_warnings = build_xrefs(project)
    for w in xref_warnings + number_terminals(project):
        print(f"WARNING {w}")
    orphans = sorted({r.tag for r in xrefs if not r.parent})
    if orphans:
        print(f"note: contacts with no coil/device on these drawings: {', '.join(orphans)}")
    args.out.mkdir(parents=True, exist_ok=True)

    for sheet in project.sheets:
        path = write_sheet(project, sheet, args.out)
        print(f"sheet {sheet.number}: {path.name}  ({sheet.title})")
        if args.dwg:
            _to_dwg(path)
    for path in (write_wire_list(project, args.out), write_io_report(project, args.out),
                 write_motor_schedule(project, args.out), write_xref_report(xrefs, args.out),
                 write_terminal_report(project, args.out),
                 write_project_json(project, args.out)):
        if path:
            print(f"report: {path.name}")


def _to_dwg(dxf_path: Path) -> None:
    try:
        from ezdxf.addons import odafc
        odafc.convert(str(dxf_path), str(dxf_path.with_suffix(".dwg")), version="R2018")
        print(f"   -> {dxf_path.with_suffix('.dwg').name}")
    except Exception as exc:  # converter not installed or failed
        print(f"   DWG conversion skipped: {exc}")
