"""Reports generated from the same model as the drawings.

Because the drawings and the reports come from one model, they can't
disagree with each other.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .model import Project


def write_wire_list(project: Project, out_dir: Path) -> Path:
    path = out_dir / "wire_list.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["SHEET", "LINE", "WIRE NO", "FROM", "TO"])
        for sheet in project.sheets:
            for rung in sheet.rungs:
                for wire in rung.wires:
                    if wire.number:
                        w.writerow([sheet.number, rung.line_ref, wire.number,
                                    wire.from_ref, wire.to_ref])
    return path


def write_io_report(project: Project, out_dir: Path) -> Path:
    path = out_dir / "io_report.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["SLOT", "POINT", "ADDRESS", "TAG", "DESCRIPTION", "TYPE",
                    "DEVICE", "SHEET", "LINE"])
        for sheet in project.sheets:
            for rung in sheet.rungs:
                io = rung.io
                if io:
                    w.writerow([io.slot, io.point, io.address, io.tag, io.description,
                                io.io_type, io.device, sheet.number, rung.line_ref])
    return path


def write_project_json(project: Project, out_dir: Path) -> Path:
    """The full model as JSON: what a future editor will load."""
    path = out_dir / "project.json"
    path.write_text(json.dumps(project.to_dict(), indent=2))
    return path
