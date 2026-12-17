"""Command line entry point.

    python -m elecad examples/io_list.csv --project examples/project.toml --out output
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
from .model import IOPoint, Project
from .reports import write_io_report, write_project_json, write_wire_list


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
            if device not in allowed:
                errors.append(f"row {n}: device '{device}' not valid for {io_type} "
                              f"(use one of {sorted(allowed)})")
                continue
            points.append(IOPoint(
                tag=row["tag"], description=row["description"].upper(),
                io_type=io_type, device=device,
                slot=int(row["slot"]), point=int(row["point"]),
                address=row.get("address", ""),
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
    )
    modules = {int(k): v for k, v in cfg.get("modules", {}).items()}
    return project, modules


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="elecad",
                                 description="Generate PLC I/O schematics as DXF.")
    ap.add_argument("io_list", type=Path, help="I/O list CSV")
    ap.add_argument("--project", type=Path, help="project.toml with title block info")
    ap.add_argument("--out", type=Path, default=Path("output"))
    ap.add_argument("--dwg", action="store_true",
                    help="also save DWG (needs the free ODA File Converter)")
    args = ap.parse_args(argv)

    project, modules = load_project(args.project)
    points = load_io_list(args.io_list)
    build_project(project, points, modules)
    args.out.mkdir(parents=True, exist_ok=True)

    for sheet in project.sheets:
        path = write_sheet(project, sheet, args.out)
        print(f"sheet {sheet.number}: {path.name}  ({sheet.title})")
        if args.dwg:
            _to_dwg(path)
    for path in (write_wire_list(project, args.out), write_io_report(project, args.out),
                 write_project_json(project, args.out)):
        print(f"report: {path.name}")


def _to_dwg(dxf_path: Path) -> None:
    try:
        from ezdxf.addons import odafc
        odafc.convert(str(dxf_path), str(dxf_path.with_suffix(".dwg")), version="R2018")
        print(f"   -> {dxf_path.with_suffix('.dwg').name}")
    except Exception as exc:  # converter not installed or failed
        print(f"   DWG conversion skipped: {exc}")
