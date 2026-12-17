# ElecCAD v0.4

Generates electrical schematic sheets from CSV lists:
- **Motor list** -> 3-phase motor power sheets (CB/fuses/MCP -> field disconnect -> VFD or starter -> motor)
- **I/O list** -> PLC I/O ladder sheets

The output is DXF, which AutoCAD, AutoCAD Electrical, BricsCAD and others
open directly.

![Generated power sheet](docs/sheet_power.png)
![Generated input sheet](docs/sheet_inputs.png)
![Generated output sheet](docs/sheet_outputs.png)

## Run it

```
pip install -r requirements.txt
python -m elecad examples/io_list.csv --motors examples/motor_list.csv \
    --project examples/project.toml --out output
```

Either list can be left out, e.g. `python -m elecad --motors motors.csv`.
Power sheets come first in the set, then I/O sheets.

Output:
- `E-001.dxf`, `E-002.dxf`, ... one sheet per drawing, 11x17 landscape, inches
- `wire_list.csv`: every numbered wire, from/to
- `io_report.csv`: slot, point, address, tag, description, sheet, line
- `motor_schedule.csv`: motor, HP, FLA, drive, protection, wire size, sheet, column
- `project.json`: the whole drawing model (a future editor will load this)

Add `--dwg` to also write DWG files. This needs the free
ODA File Converter installed.

## Motor list columns

| column | example | notes |
|---|---|---|
| motor_tag | M101 | |
| description | Conveyor 1 drive | under the motor, wrapped to 2 lines |
| hp / fla / volts | 5 / 7.6 / 480 | shown at the motor; HP also on the drive |
| starter | VFD / DOL / NONE | VFD drive, across-the-line starter (contactor + overload), or nothing: motor fed straight from the protection. Blank = VFD if drive_tag is filled in, otherwise NONE |
| drive_tag | VFD101 | VFD or starter tag; blank = auto (VFD101 / MS101) |
| drive_model | 25B-D010N104 | drive or contactor catalog number |
| protection | CB / FU / MCP | 3-pole breaker, 3 fuses, or motor circuit protector |
| rating | 15A | |
| disconnect | Y / blank / DS-EF1 | field disconnect between the protection and the drive. Y = auto tag (DS101), blank = none, anything else is used as the tag |
| disc_rating | 30A | |
| wire_size | #12 AWG | noted beside the branch wiring |
| prot_tag | | blank = auto from motor number (M101 -> CB101 / FU101) |

An MCP is magnetic-only, so it has no overload protection. If a branch
has `protection = MCP` and `starter = NONE`, the tool prints a warning.

Power sheets hold 4 branches each. Column references follow the sheet
(sheet 1: 100-103), and wire numbers are `{column}{phase}`: 100L1-100L3 on
the line side, 100T1-100T3 into the motor. With a field disconnect, its load
side becomes 100D1-100D3. Each wire is named for the stretch it's on:
- out of the protection: `L`
- out of the disconnect: `D`
- into the motor: `T`

For example, protection -> disconnect -> motor gives 100L1 and 100T1.

Every branch keeps the same slots for each device, so protection, disconnects,
drives and motors line up across the sheet even when a branch skips one.

### Adding a new device to a branch

Branches are built as a chain in `power_layout._fill_branch`:
protection -> [disconnect] -> [starter] -> motor. To add a device (line
reactor, output filter, etc.), you:
1. draw its symbol in `symbols.py` and add it to `POWER_SYMBOLS`
2. give it a slot (`*_y`, `*_half_h`) in `PGEO`
3. add a CSV column and a field on `Motor`
4. add one link to the chain

The wiring and wire numbers between links are handled for you. You can change the
format with `power_wire_format` in `project.toml`.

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
- **layout.py**: drafting rules for I/O sheets: sheet size, rung spacing, line
  references, wire numbers, addresses. Change a standard here once.
- **power_layout.py**: drafting rules for power sheets: bus, branch spacing,
  column references, power wire numbers.
- **symbols.py**: the symbol library as DXF blocks with TAG1/DESC1/DESC2
  attributes (power symbols also have RATING, MODEL, HP, FLA and VOLTS).
  Add a symbol by writing one small draw function.
- **dxf_out.py**: draws the model into DXF. A web editor later gets a
  sibling writer (SVG) that reads the same model.
- **reports.py**: reports come from the same model, so they always match the drawings.

## Layers

BORDER, TITLE, RAILS (red), WIRES (green), WIRENO (yellow), SYMS, PLC (cyan), LINENO, TEXT

## Roadmap

- [x] v0.1: PLC I/O sheets from CSV, wire numbers, line refs, title block, wire list and I/O reports
- [x] v0.2: Motor / VFD power sheets, motor schedule
- [x] v0.3: MCP protection; DOL starter or no starter per branch
- [x] v0.4: Field disconnect per branch
- [ ] Disconnect aux contact to a PLC input (cross-referenced to the I/O sheets)
- [ ] Relay coil to contact cross-referencing
- [ ] Terminal strip reports
- [ ] Web-based viewer/editor reading `project.json`
