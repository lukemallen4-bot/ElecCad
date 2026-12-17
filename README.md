# ElecCAD v0.1

Generates PLC I/O schematic sheets from a CSV I/O list. The output is DXF,
which AutoCAD, AutoCAD Electrical, BricsCAD and others open directly.

![Generated input sheet](docs/sheet_inputs.png)
![Generated output sheet](docs/sheet_outputs.png)

## Run it

```
pip install -r requirements.txt
python -m elecad examples/io_list.csv --project examples/project.toml --out output
```

Output:
- `E-001.dxf`, `E-002.dxf`, ... one sheet per drawing, 11x17 landscape, inches
- `wire_list.csv`: every numbered wire, from/to
- `io_report.csv`: slot, point, address, tag, description, sheet, line
- `project.json`: the whole drawing model (a future editor will load this)

Add `--dwg` to also write DWG files. This needs the free
ODA File Converter installed.

## I/O list columns

| column | example | notes |
|---|---|---|
| tag | PB100 | |
| description | Conveyor 1 start | wrapped to 2 lines |
| io_type | DI / DO | |
| device | PB_NO | inputs: PB_NO, PB_NC, NO, NC, LS_NO, PROX, SS; outputs: CR, LT, SOL |
| slot | 1 | each slot gets its own sheet(s) |
| point | 0-15 | sets the rung, so empty points stay as blank rungs |
| address | | blank = auto (Logix `Local:1:I.Data.0` or Siemens `%I2.0`) |

## How it's built (and why)

```
CSV --> cli.py --> layout.py --> model.py --> dxf_out.py --> .dxf
                   (drafting rules)  (plain data)  (only file using ezdxf)
                                         \--> reports.py --> .csv / .json
```

- **model.py**: what the drawing *means*: sheets, rungs, devices, wires.
  It doesn't know about DXF at all.
- **layout.py**: drafting rules: sheet size, rung spacing, line references,
  wire numbers, addresses. Change a standard here once.
- **symbols.py**: the symbol library as DXF blocks with TAG1/DESC1/DESC2
  attributes. Add a symbol by writing one small draw function.
- **dxf_out.py**: draws the model into DXF. A web editor later gets a
  sibling writer (SVG) that reads the same model.
- **reports.py**: reports come from the same model, so they always match the drawings.

## Layers

BORDER, TITLE, RAILS (red), WIRES (green), WIRENO (yellow), SYMS, PLC (cyan), LINENO, TEXT

## Roadmap

- [x] v0.1: PLC I/O sheets from CSV, wire numbers, line refs, title block, wire list and I/O reports
- [ ] Motor / VFD power sheets
- [ ] Relay coil to contact cross-referencing
- [ ] Terminal strip reports
- [ ] Web-based viewer/editor reading `project.json`
