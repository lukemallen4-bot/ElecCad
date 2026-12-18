"""Reports generated from the same model as the drawings.

Because the drawings and the reports come from one model, they can't
disagree with each other.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .model import Project
from . import wiretypes as WT
from .terminals import all_terminals


def write_wire_list(project: Project, out_dir: Path) -> Path:
    path = out_dir / "wire_list.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["SHEET", "LINE", "WIRE NO", "FROM", "TO", "COLOR", "AWG", "WIRE TYPE"])
        for sheet in project.sheets:
            groups = [(r.line_ref, r.wires, None, r.io) for r in sheet.rungs]
            groups += [(b.col_ref, b.wires, b.motor, b.motor) for b in sheet.branches]
            groups += [(c.col_ref, c.wires, None, None) for c in sheet.columns]
            groups += [(f.col_ref, f.wires, f.dist, f.dist) for f in sheet.feeders]
            for ref, wires, motor, owner in groups:
                for wire in wires:
                    if wire.number:
                        key = WT.classify(sheet, wire)
                        own = WT.row_type(sheet, key, owner)
                        color, awg = WT.spec(project, key, motor, own)
                        w.writerow([sheet.number, ref, wire.number, wire.from_ref,
                                    wire.to_ref, color, awg, WT.label(project, key, own)])
    return path


def write_motor_schedule(project: Project, out_dir: Path) -> Path | None:
    rows = [(s, b) for s in project.sheets for b in s.branches]
    if not rows:
        return None
    path = out_dir / "motor_schedule.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["MOTOR", "DESCRIPTION", "HP", "FLA", "VOLTS", "STARTER", "DRIVE / STARTER", "MODEL",
                    "PROTECTION", "RATING", "DISCONNECT", "DISC RATING", "WIRE SIZE",
                    "SHEET", "COLUMN"])
        for sheet, b in rows:
            m = b.motor
            w.writerow([m.motor_tag, m.description, m.hp, m.fla, m.volts, m.starter, m.drive_tag,
                        m.drive_model, m.prot_tag, m.rating, m.disc_tag, m.disc_rating,
                        m.wire_size,
                        sheet.number, b.col_ref])
    return path


def write_dist_schedule(project: Project, out_dir: Path) -> Path | None:
    """Load summary: every distribution branch, what it feeds, the calculated
    sizes beside the ones drawn, and the main bus total."""
    rows = [(s, f) for s in project.sheets for f in s.feeders]
    if not rows:
        return None
    path = out_dir / "distribution_schedule.csv"
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["TAG", "DESCRIPTION", "FEEDS", "LOAD A", "SIZED FOR A", "RULE",
                    "PROTECTION", "CALC RATING", "RATING", "MAX RATING", "CALC WIRE", "WIRE",
                    "GOES TO", "SHEET", "COLUMN"])
        total = 0.0
        for sheet, f in rows:
            d = f.dist
            total += d.load
            w.writerow([d.tag, d.description, " ".join(d.feeds), f"{d.load:g}", f"{d.design:g}",
                        d.rule, d.protection, d.calc_rating, d.rating, d.max_rating,
                        d.calc_wire, d.wire_size,
                        d.to or (f"SHEET {d.to_sheet}" if d.to_sheet else ""),
                        sheet.number, f.col_ref])
        w.writerow([])
        w.writerow(["TOTAL", "all distribution branches", "", f"{total:g}"])
    return path


def write_control_schedule(project: Project, plan, out_dir: Path) -> Path | None:
    """Control power: each transformer, power supply and 24VDC circuit, with the
    calculated sizes beside the ones drawn."""
    if plan is None or not plan.sheets:
        return None
    path = out_dir / "control_power_schedule.csv"
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["TRANSFORMERS"])
        w.writerow(["TAG", "DESCRIPTION", "FED FROM", "VOLTS", "LOAD VA", "SIZED FOR VA",
                    "CALC SIZE", "SIZE", "PRI A", "SEC A", "PRIMARY", "CALC PRI", "PRI RATING",
                    "PRI MAX", "SECONDARY", "CALC SEC", "SEC RATING", "SEC MAX", "RULE", "SHEET"])
        for x in plan.xfmrs:
            w.writerow([x.tag, x.description, x.fed_from or "MAIN BUS", f"{x.primary}-{x.secondary}",
                        f"{x.load_va:g}", f"{x.design_va:g}", x.calc_va, x.va, f"{x.pri_amps:.2f}",
                        f"{x.sec_amps:.2f}", x.pri_protection, x.calc_pri, x.pri_rating, x.pri_max,
                        x.sec_protection, x.calc_sec, x.sec_rating, x.sec_max, x.rule, x.sheet])
        w.writerow([])
        w.writerow(["POWER SUPPLIES"])
        w.writerow(["TAG", "DESCRIPTION", "FED FROM", "DC VOLTS", "LOAD A", "LOAD FROM", "CALC SIZE",
                    "SIZE", "OUTPUT W", "INPUT VA", "INPUT A", "PROTECTION", "CALC RATING", "RATING",
                    "AC SHEET", "LINE", "DC SHEET"])
        for s in plan.supplies:
            w.writerow([s.tag, s.description, s.fed_from or "MAIN SUPPLY", s.volts, f"{s.load:g}",
                        s.load_from, s.calc_amps, s.rated_amps, f"{s.watts:g}", f"{s.input_va:g}",
                        f"{s.input_amps:g}", s.protection, s.calc_rating, s.rating, s.sheet, s.line,
                        s.dc_sheet])
        w.writerow([])
        w.writerow(["24VDC CIRCUITS"])
        w.writerow(["TAG", "DESCRIPTION", "SUPPLY", "LOAD A", "PROTECTION", "CALC RATING", "RATING",
                    "GOES TO", "SHEET", "LINE"])
        for c in plan.circuits:
            w.writerow([c.tag, c.description, c.supply, c.amps, c.protection, c.calc_rating,
                        c.rating, c.to, c.sheet, c.line])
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
    d = project.to_dict()
    if d.get("title_block"):          # the template itself is in the project file, not here
        d["title_block"] = {k: v for k, v in d["title_block"].items() if k != "dxf"}
    path.write_text(json.dumps(d, indent=2))
    return path


def write_xref_report(rows, out_dir: Path) -> Path | None:
    if not rows:
        return None
    path = out_dir / "xref_report.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["TAG", "CONTACT TYPE", "CONTACT SHEET", "CONTACT LINE",
                    "PARENT", "PARENT SHEET", "PARENT LINE"])
        for r in sorted(rows, key=lambda r: (r.tag, r.child_ref)):
            w.writerow([r.tag, r.kind, r.child_sheet, r.child_ref,
                        r.parent or "NOT ON DRAWINGS", r.parent_sheet or "",
                        r.parent_ref or ""])
    return path


def write_terminal_report(project: Project, out_dir: Path) -> Path | None:
    """One row per terminal, grouped by strip, in terminal order."""
    rows = all_terminals(project)
    if not rows:
        return None

    def order(r):
        _, _, t = r
        return (t.strip, int(t.number) if t.number.isdigit() else 0, t.number)

    path = out_dir / "terminal_report.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["STRIP", "TERMINAL", "WIRE NO", "PANEL SIDE", "FIELD SIDE",
                    "SHEET", "LINE"])
        for sheet, ref, t in sorted(rows, key=order):
            w.writerow([t.strip, t.number, t.wire_number, t.panel_side, t.field_side,
                        sheet, ref])
    return path
