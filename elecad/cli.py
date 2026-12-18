"""Command line entry point.

    python -m elecad myproject.eccad.json --out output
    python -m elecad examples/io_list.csv --motors examples/motor_list.csv \\
        --project examples/project.toml --out output
    python -m elecad io.csv --motors motors.csv --project p.toml --save myproject.eccad.json

(add --pdf or --pdf-color for one PDF of all sheets;
 add --dwg to convert to DWG if the free ODA File Converter is installed;
 for the browser interface, run: python -m elecad.app)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import data as D


def gather(args) -> dict:
    """Combine a project file, CSV lists and a project.toml into project data."""
    project = D.empty_project()
    files = list(args.inputs) + ([args.motors] if args.motors else [])
    if args.project:
        project.update({k: v for k, v in D.settings_from_toml(args.project.read_text()).items()
                        if k in ("project", "terminals", "sections", "main_power", "main_devices", "dist_settings", "distribution", "control_settings", "transformers", "power_supplies", "dc_circuits", "wires", "wire_types", "plc", "modules")})
    for f in files:
        name = f.name.lower()
        if name.endswith(".json"):
            loaded = D.load_file(f)
            for key in ("project", "terminals", "sections", "main_power", "main_devices", "dist_settings", "distribution", "control_settings", "transformers", "power_supplies", "dc_circuits", "wires", "wire_types", "title_block", "plc", "modules"):
                project[key] = loaded[key]
            project["motors"] += loaded["motors"]
            project["io"] += loaded["io"]
        elif name.endswith(".toml"):
            settings = D.settings_from_toml(f.read_text())
            for key in ("project", "terminals", "sections", "main_power", "main_devices", "dist_settings", "distribution", "control_settings", "transformers", "power_supplies", "dc_circuits", "wires", "wire_types", "title_block", "plc", "modules"):
                project[key] = settings[key]
        else:
            blob = f.read_bytes()
            table, rows = (D.rows_from_xlsx(blob) if name.endswith(".xlsx")
                           else D.rows_from_csv_text(blob.decode("utf-8-sig")))
            project[table] += rows
    return D.normalize(project)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="elecad",
                                 description="Generate electrical schematics as DXF.")
    ap.add_argument("inputs", type=Path, nargs="*",
                    help="project file (.eccad.json), I/O or motor list (.csv/.xlsx), "
                         "or project.toml")
    ap.add_argument("--motors", type=Path, help="motor list CSV (makes power sheets)")
    ap.add_argument("--project", type=Path, help="project.toml with title block info")
    ap.add_argument("--out", type=Path, default=Path("output"))
    ap.add_argument("--save", type=Path, help="also save everything as one project file")
    ap.add_argument("--pdf", action="store_true",
                    help="also make one PDF of all sheets, black and white (needs pymupdf)")
    ap.add_argument("--pdf-color", action="store_true", help="same, in color")
    ap.add_argument("--dwg", action="store_true",
                    help="also save DWG (needs the free ODA File Converter)")
    args = ap.parse_args(argv)
    if not args.inputs and not args.motors:
        ap.error("give a project file, an I/O list, a --motors list, or both lists")

    try:
        project = gather(args)
    except ValueError as exc:
        sys.exit(str(exc))
    if args.save:
        D.save_file(project, args.save)
        print(f"saved project: {args.save}")
    try:
        pdf = "color" if args.pdf_color else ("bw" if args.pdf else None)
        result = D.build(project, args.out, dwg=args.dwg, pdf=pdf)
    except ValueError as exc:
        sys.exit(f"Can't generate:\n{exc}")
    for msg in result.messages:
        print(msg)
    for number, title, path in result.sheets:
        print(f"sheet {number}: {path.name}  ({title})")
    for path in result.reports:
        print(f"report: {path.name}")
