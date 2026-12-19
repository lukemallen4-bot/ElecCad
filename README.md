# ElecCAD v0.32

Generates electrical schematic sheets from CSV lists:
- **Motor list** -> 3-phase motor power sheets (CB/fuses/MCP -> field disconnect -> VFD or starter -> motor)
- **I/O list** -> PLC I/O ladder sheets

The output is DXF, which AutoCAD, AutoCAD Electrical, BricsCAD and others
open directly.

![Generated power sheet](docs/sheet_power.png)
![Generated input sheet](docs/sheet_inputs.png)
![Generated output sheet](docs/sheet_outputs.png)

## Use it online (nothing to install)

**https://lukemallen4-bot.github.io/ElecCad/**

Open the link in Chrome or Edge and it runs. Projects and drawings never leave
your computer: everything runs inside the browser, and there's no server or
account. It's the same program as the local app below, with the same tables,
checks, sheets and reports.

- **First visit:** it downloads about 20 MB (Python and the drawing library),
  so it can take a minute. Later visits are quicker.
- **Saving:** **Save file** downloads your project (`.eccad.json`), and
  **Open** loads one. The browser also keeps an automatic copy, so closing the
  tab doesn't lose work.
- **Output:** sheets and reports download from the Sheets tab, one at a time
  or as a zip.
- **PDF:** **Download PDF** makes one PDF of every sheet at 11x17, true scale,
  right in the browser (no print window). On a phone or tablet you can share it
  straight to Files, Drive or email.
- **Phones and tablets:** the tabs scroll, settings stack in one column, the
  tables keep the row number in view as they scroll sideways, and buttons and
  cells are sized for a finger. Drag a row by its ⋮⋮ handle to reorder it. On the
  Sheets tab, pinch to zoom, drag to pan, step through sheets with ‹ › or the
  sheet list, and tap a device to edit its row. Entering a big job is still
  easiest on a computer; checking and small edits work fine on a phone.

  ![Phone: Motors tab](docs/mobile_phone_motors.png) ![Tablet: Sheets tab](docs/mobile_tablet_sheets.png)
- **Try it:** **Example** opens a finished sample project (6 motors, 23 I/O
  points) and generates its sheets, so there's something to look at straight away.

![Online version](docs/online_sheets.png)

- **How to:** the quiet **? How to** button at the right of the top bar opens a short
  guide: a six-step quick start, what each tab is for, handy tricks, and how saving works.

  ![How to guide](docs/app_how_to.png)

### Review copy and development copy

The site publishes two copies of the app:

| Link | What it is | Changes when |
|---|---|---|
| **https://lukemallen4-bot.github.io/ElecCad/** | **Review copy**, for people trying ElecCAD and giving feedback | only when `REVIEW_VERSION` is pointed at a new tag |
| **https://lukemallen4-bot.github.io/ElecCad/dev/** | **Development copy** (orange DEV badge), the latest work | every push to `main` |

The review copy is built from the git tag named in `REVIEW_VERSION` (now `review-v0.32`),
so new work on `main` never changes what reviewers see. To give reviewers a newer
version: tag the commit (`git tag review-v0.40 && git push origin review-v0.40`), put the
tag name in `REVIEW_VERSION`, and push. Both copies run in the same browser storage, so
the dev copy keeps its own automatic copy of your work (it starts from the review
copy's the first time).

The site is rebuilt and published automatically on every push to `main`
(`.github/workflows/pages.yml` and `scripts/build_site.py --channel review|dev`).

## Browser interface (local app)

```
pip install -r requirements.txt
python -m elecad.app                              # empty project
python -m elecad.app examples/sample_project.eccad.json
```
On Windows you can double-click `eleccad.bat`, or drag a project file onto it.
It opens in your browser and runs only on your computer (127.0.0.1). It needs
Python, ezdxf and Pillow (`pip install -r requirements.txt`). Without Pillow
there are no sheet previews or PDFs. Everything else still works, and the app
tells you what to install. PDFs use ElecCAD's own PDF writer, so PyMuPDF is no
longer needed.

![Motor table with checks](docs/app_motors.png)
![Generated sheets](docs/app_sheets.png)

- **Tabs:** Project, Main power, Distribution, Motors, I/O, Terminals, Sheets.
- **Project tab:** title block (ElecCad ASG by default, the plain 11x17 one, or
  your own), job number / engineer / checked by, wire number formats, terminal
  strips, power bus (vertical by default) and ladders per sheet (2 by default).
- **I/O tab, top:** the PLC: platform (Logix or Siemens, sets auto addresses), the
  **controller** (tag, catalog number, description, slot, IP address, rack layout yes/no)
  and the **I/O cards** (slot, catalog number and 8 or 16 points), above the I/O list.
- **Motors and I/O tabs:**
  - editable tables, with dropdowns for starter, protection, mounting,
    DI/DO and device (the device list follows DI/DO)
  - paste rows straight from Excel: click a cell and press Ctrl+V; a header
    row is matched by column name
  - Enter or the arrow keys move between rows
  - **+ Add row** continues the tag/point numbering, and **Duplicate** bumps the tags
- **Checks as you type:** errors (red) block generating; warnings (amber) don't.
  Hover a cell for the reason, or click a problem in the list to jump to it.
  The checks include duplicate tags, a PLC point used twice, the wrong device
  for DI/DO, an MCP with no starter, a slot with no module, and blank HP/rating.
- **Click to edit:** click a device on a sheet preview (a breaker, VFD, motor,
  or anywhere on an I/O rung) and the app jumps to its row in the Motors or I/O
  table, with the cursor in that device's column. Fix it, press Generate, and
  you're back on the same sheet. (A generated tag like CB101 has no cell of its
  own, so a click on it goes to the rating instead.)

  ![Click a device to edit it](docs/app_click_edit.png)
- **Your own title block:** Project tab > **Title block** > **Upload title block
  (DXF)**. See [Your own title block](#your-own-title-block).
- **Example:** opens a finished sample project as a new, unsaved project.
  Saving it asks for a new file name, so it never overwrites your work.
- **Sheets tab:** Generate, preview each sheet (fit / 150% / 250%), download
  any DXF or report, or everything as a zip. **Download PDF** makes one PDF of
  all sheets: 11x17 pages at true 1:1 scale, in black and white (the default,
  for printing) or color. The files are also written to
  `<project>_output/` next to the project file.
- **Files:** Save (Ctrl+S) writes `name.eccad.json`. Open loads one. Import
  list adds rows from a motor or I/O list (.csv, or .xlsx if openpyxl is
  installed), or settings from a `project.toml`. Download saves a copy.

## Command line

```
pip install -r requirements.txt
python -m elecad examples/io_list.csv --motors examples/motor_list.csv \
    --project examples/project.toml --out output
```

Either list can be left out, e.g. `python -m elecad --motors motors.csv`.
A saved project works too: `python -m elecad myjob.eccad.json`. Add `--pdf`
(or `--pdf-color`) to also write `E_sheets.pdf`, all sheets at 11x17, 1:1. To turn CSV
lists into a project file, add `--save myjob.eccad.json`.
Power sheets come first in the set, then I/O sheets.

Output:
- `E-001.dxf`, `E-002.dxf`, ... one sheet per drawing, 11x17 landscape, inches
- `wire_list.csv`: every numbered wire, from/to
- `io_report.csv`: slot, point, address, tag, description, sheet, line
- `motor_schedule.csv`: motor, HP, FLA, drive, protection, wire size, sheet, column
- `distribution_schedule.csv`: every distribution branch, what it feeds, its load, the
  calculated rating and wire beside the ones drawn, and the total
- `xref_report.csv`: every contact, its type and location, and where its coil/device is
- `terminal_report.csv`: every terminal by strip: wire number, panel side, field side, sheet, line
- `project.json`: the whole drawing model (a future editor will load this)

Add `--dwg` to also write DWG files. This needs the free
ODA File Converter installed.

## Motor list columns

| column | example | notes |
|---|---|---|
| motor_tag | M101 | |
| description | Conveyor 1 drive | under the motor, wrapped to 2 lines |
| hp / fla / volts | 5 / 7.6 / 480 | shown at the motor; HP also on the drive |
| starter | VFD / DOL / NONE / PWS | VFD drive, across-the-line starter (contactor + overload), or nothing: motor fed straight from the protection. PWS = the row is a 3-phase power supply, not a motor (see below). Blank = VFD if drive_tag is filled in, otherwise NONE |
| drive_tag | VFD101 | VFD or starter tag; blank = auto (VFD101 / MS101) |
| drive_model | 25B-D010N104 | drive, contactor or power supply catalog number |
| ps_output | 24VDC 40A | PWS rows only: the supply's DC output, written on it |
| protection | CB / FU / MCP / NONE | 3-pole breaker, 3 fuses, or motor circuit protector. NONE = fed straight off the bus, for loads a distribution branch protects (the default for PWS rows) |
| rating | 15A | |
| disconnect | Y / blank / DS-EF1 | field disconnect between the protection and the drive. Y = auto tag (DS101), blank = none, anything else is used as the tag |
| disc_rating | 30A | |
| wire_size | #12 AWG | noted beside the branch wiring |
| starter_loc | PANEL / FIELD | where the VFD/starter is mounted (blank = PANEL); decides power terminals |
| terminal_strip | | override the power strip for this branch |
| prot_tag | | blank = auto from motor number (M101 -> CB101 / FU101) |

![MDR supply on a power branch](docs/sheet_mdr_supply.png)

**3-phase power supplies (PWS).** A 480V supply, such as an MDR conveyor supply, goes on
the Motors tab with starter `PWS`: its FLA is the input current, Model and PS output are
written on it, and Mounted (PANEL / FIELD) decides the power terminals. It's drawn as a box
with L1-L3 through its internal disconnect, a ground, a PS OK contact and DC OUT, at the
drive's place in the branch. Supplies are fed from a distribution branch (list them in
its Feeds, or use an Auto group row set to PWS: 15A branches carry up to 12A of input
current) and get their own POWER SUPPLIES sheets after the branch, like motors. On a
branch they count as ordinary continuous loads (125%), not motors.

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

## Terminal strips

A terminal is placed on every wire that crosses between the **panel** and the
**field**:

- **I/O sheets:** the signal wire of each FIELD device gets a terminal (inputs on
  TB1, outputs on TB2), labelled `TB1-5` under the wire. Relay contacts and coils
  are in the panel, so they get none. If a contact is out in the field
  (e.g. a disconnect aux), set `location` to FIELD.
- **Power sheets:** breakers, MCPs and fuses are in the panel. Disconnects and
  motors are in the field, and VFDs/starters follow `starter_loc`. Any wire
  between a panel device and a field device gets a terminal on TBP, near the
  panel-side device. A field-mounted drive (e.g. ArmorPowerFlex) with a field
  disconnect needs terminals only on the L wires leaving the panel.

Terminal numbers run 1, 2, 3... per strip in drawing order, with power stretches
numbered L1-L3, then D1-D3, then T1-T3. Set `numbering = "wire"` to make each
terminal number match its wire number. Strips and numbering are set in `project.toml`:
```
[terminals]
inputs = "TB1"     # "" = no terminals
outputs = "TB2"
power = "TBP"
numbering = "sequential"   # or "wire"
```
`terminal_report.csv` lists every terminal by strip, with the wire number and
what lands on the panel side and the field side.

## Wire connection points

Every symbol carries AutoCAD Electrical-style connection attributes
(invisible), and every wire starts and ends exactly on one of them:

| attribute | meaning |
|---|---|
| `X1TERMnn` | wire comes in from the right |
| `X2TERMnn` | wire comes in from above |
| `X4TERMnn` | wire comes in from the left |
| `X8TERMnn` | wire comes in from below |
| `TERMnn` | pin number for that connection |

Pins follow common practice:
- breakers, MCPs, fuses and disconnects: 1/3/5 in, 2/4/6 out
- VFDs and starters: L1-L3 in, T1-T3 out
- motors: T1-T3
- relay coils: A1/A2
- PLC points: the point number

Terminals use `TAGSTRIP` + `TERM01` with a connection on each side, so a
wire through a terminal is two wires: `PB100:2 -> TB1-1` and
`TB1-1 -> SLOT1:0`. The wire list shows both.

To check every drawing:
```
python tests/check_connections.py output/*.dxf
```
It fails if any wire end doesn't land on a connection point, rail or bus,
or if a wire runs through a terminal.

## AutoCAD Electrical (ACADE) compatibility

The output follows ACADE's conventions, so the sheets can be added to an
ACADE project and saved as DWG.

**Block names** use ACADE's schematic naming. `ace.py` holds the mapping.

| char | meaning |
|---|---|
| 1 | `H` horizontal wire insertion (ladder), `V` vertical (power) |
| 2-3 | family code: CR, PB, LS, PX, SS, LT, SV, CB, FU, DS, DR, MS, MO |
| 4 | `1` parent / standalone, `2` child contact |
| 5 | contacts: `1` N.O., `2` N.C. |
| rest | `_EC...` so these never clash with ACADE's own library |

Examples: `HCR1_EC` relay coil, `HCR21_EC` / `HCR22_EC` its N.O. / N.C.
contacts, `HPB11_EC` push button N.O., `VDS1_EC3P` 3-pole disconnect,
`VMS21_EC3P` starter power contacts, `VMO1_EC3P` motor.

**Parents and children.** Parents carry `TAG1`. Children carry `TAG2` (the
parent's tag) and `FAMILY`, which matches the parent's family, so ACADE can
link them. A starter's aux contact is `HMS21_EC` (family MS), and a disconnect
aux is `HDS21_EC` (family DS). `TAG1`'s default value is the family code, as
ACADE expects. Components also have `LOC` (FIELD for field devices), `INST`,
`MFG`, `CAT` (the drive/contactor catalog number), `ASSYCODE`, `DESC1-3`,
`RATING1` and `XREF`.

**Other ACADE blocks:**

| block | used for |
|---|---|
| `WD_M` | drawing settings at 0,0: `WIRELAYS` = the wire layers: the one wire layer (`WIRES` by default), or with wire-type layers those used on that sheet (e.g. `BLU_16AWG,BLU_18AWG,WHT-BLU_16AWG`), `WIRENO_LAY = WIRENO`, reference-based tags/wires, rung spacing, ladder direction |
| `WD_MLRH` / `WD_MLRV` | ladder master line reference (first line/column number, rung spacing, rung count) |
| `WD_WNH` / `WD_WNV` | wire numbers (`WIRENO`), inserted on the wire |
| `HT0EC` / `VT0EC` | terminals (`TAGSTRIP`, `TERM01`); `T0` means the wire number carries through |
| `PLCIOI_EC`, `PLCIOO_EC`, ... | PLC I/O points |
| `WDDOT` | junction dots |

### Testing in ACADE

1. Add the DXFs to a new ACADE project and open one.
2. If ACADE offers to update the `WD_M` block, accept. Then check Drawing
   Properties > Layers to confirm the wire layer (`WIRES`, or the wire-type
   layers like `BLU_18AWG` when wires are drawn by wire type) is a wire layer.
3. Hover or use Edit Component on a relay contact. It should show its
   parent coil. Run Cross-Reference > Update to see if ACADE agrees with the
   generated `XREF`s.
4. Schematic > Revise Ladder > Cancel makes ACADE reread the ladders.
5. Run Wire Numbers in "fixed" mode, or check one with Edit Wire Number.
6. Save as DWG.

The pieces with the most guesswork are the `WD_MLRH`/`WD_MLRV`
attributes (only `RUNGFIRST`, `RUNGDIST` and `RUNGCNT` are set) and the
combined starter block (contactor + overload in one, where ACADE would
usually have separate MS and OL symbols).

## Cross-referencing

As in AutoCAD Electrical, **the same tag means the same device**. After the
sheets are laid out, `xref.py` links each device to its contacts:

| parent (where the device lives) | children (its contacts drawn elsewhere) |
|---|---|
| relay/starter coil (`CR` on an output) | `NO` / `NC` contacts with the same tag; a `DOL` starter's power contacts |
| disconnect, breaker, MCP, fuses or VFD on a power sheet (when no coil has that tag) | `NO` / `NC` aux contacts with the same tag |

- **Under each contact:** the parent's location, e.g. `400`, or `COIL 406`
  on a starter.
- **At each parent:** its contacts, e.g. `NO 311` at a coil, `PWR 102  NO 313`
  at a starter coil, or `AUX NO 310` at a disconnect.

Locations are line or column references, and they begin with the sheet
number: 311 = sheet 3, line 11.

To cross-reference something, give it the same tag in the lists. For example,
a disconnect aux contact on a PLC input:
```
DS101,VFD101 field disconnect aux - on,DI,NO,1,10,
```
Contacts whose coil isn't on these drawings get a note when you run the tool
and show as `NOT ON DRAWINGS` in `xref_report.csv`.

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
| location | FIELD / PANEL | blank = by device: PB, SS, PROX, LS, LT, SOL are FIELD; NO, NC, CR (relay contacts/coils) are PANEL |
| terminal_strip | | override the strip for this point |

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
- **terminals.py**: numbers the terminals once all sheets exist.
- **xref.py**: cross-referencing. Runs on the finished model and fills in the
  XREF attributes. Nothing here touches DXF.
- **data.py**: the input side: column definitions (the app builds its tables
  from these), the `.eccad.json` project format, CSV/XLSX import, all input
  checks, and the one `build()` that the command line and the app both call.
- **pdf_out.py**: the PDF drawing set (ezdxf drawing add-on + pdf_writer.py).
- **pdf_writer.py**: a small pure-Python vector PDF writer for ezdxf's drawing add-on
  (lines, curves, filled text outlines, images). Same output locally and in the browser.
- **render.py**: draws a sheet as SVG, for previews and for printing.
- **webapi.py** + **web/browser.js**: the online version. Pyodide (Python
  compiled for the browser) runs the same `data.py` / `render.py` code in the
  page. `scripts/build_site.py` bundles the code, the ezdxf wheel and the
  DejaVu Sans font (`site/fonts`, free license) into `_site/`.
- **app.py** + **web/**: the local browser interface (standard-library HTTP
  server, plain HTML/JS, no extra installs).
- **reports.py**: reports come from the same model, so they always match the drawings.

## Layers

BORDER, TITLE, WIRES (white; the one wire layer, renameable) or wire-type layers (e.g. BLU_18AWG), WIRELBL (wire color/gauge callouts), WIRENO (yellow), SYMS, PLC (cyan), LINENO, TERMS (magenta), TEXT

### Wire colors and sizes

Since v0.27 every wire is drawn on **one wire layer** by default, `WIRES`
(white, ByLayer), the way AutoCAD Electrical's own default works, and each
wire's color and gauge is written beside it as a **callout** (e.g.
`#18 AWG BLU`, on layer `WIRELBL`). Callouts are kept clean: on a ladder each
kind of wire (type, color and gauge) is called out once, at its first wire, and
the rails and buses at their top; every motor and distribution branch gets its
own. Project tab, **Wire colors & sizes**:

| setting | project file (`"wires"`) | default |
|---|---|---|
| Wire layers | `mode`: `one wire layer` or `by wire type` | one wire layer |
| Wire layer name | `layer` | WIRES |
| Color / gauge callouts | `callouts`: `on` or `off` | on |
| Callout format | `callout_format`, with `{awg}` and `{color}` | `#{awg} AWG {color}` |

For gauge-only callouts use `#{awg} AWG`. With callouts off, a branch still
shows the Wire size typed on its row.

**By wire type** (the only choice before v0.27, and what older saved projects
keep) puts each wire on a wire-type layer named the way AutoCAD Electrical names
them, `COLOR_GAUGEAWG` (e.g. `BLU_18AWG`, `WHT-BLU_16AWG`, `BLK_12AWG`), and
the layer's color is the wire's real color. Every line is ByLayer either way.
The wire list (`wire_list.csv`) has COLOR and AWG columns from the same
settings in both modes, so the drawing and the pull list always agree.

![Wire colors and sizes on the Project tab](docs/app_wire_colors.png)
![Output sheet with DC outputs set to RED 16 AWG](docs/app_wire_colors_sheet.png)

Set them on the Project tab under **Wire colors & sizes** (or `"wires"` in the
project file, `[wires]` in project.toml):

| wire type | covers | default |
|---|---|---|
| +24VDC supply | left rail, +24V feed to input devices and output cards | BLU 16 AWG |
| 0VDC common | right rail, return from output devices, input card COM | WHT-BLU 16 AWG |
| DC inputs | input device to the PLC input | BLU 18 AWG |
| DC outputs | PLC output to the output device | BLU 18 AWG |
| 3-phase power | L1/L2/L3 bus and motor branches | BLK 12 AWG |

A motor's **Wire size** column (e.g. `#14 AWG`) overrides the 3-phase power
gauge for that branch, and the branch is labelled with size and color
(`#14 AWG BLK`). Colors: BLK, WHT, RED, BLU, GRN, YEL, ORG, BRN, GRY, VIO, PNK,
WHT-BLU, GRN-YEL, RED-WHT. On AutoCAD's black background BLK shows as dark grey,
and it prints black.

![Your own wire types](docs/app_wire_types.png)

**Your own wire types.** Add as many as you need under **Your wire types** on
the Project tab (**+ Add wire type**): a name, a color and an AWG, e.g.
`SAFETY 24VDC` YEL 18, `120VAC CONTROL` RED 14, `XFMR SECONDARY` BLK 12,
`GROUND` GRN-YEL 12. In the project file they're `"wire_types": [{"name",
"color", "awg"}]` (`[[wire_types]]` in project.toml). Then:

- pick one in a motor or I/O row's **Wire type** column. On an I/O row it
  colors that rung's signal wires (device, terminal, PLC point); the shared
  +24VDC/0VDC rails stay standard. On a motor row it colors the whole branch
  (the motor's Wire size column still sets the gauge if it's filled in).
- with wires by wire type, every one of your wire types gets its layer (e.g. `YEL_18AWG`) in every
  drawing and is listed in `WD_M` `WIRELAYS`, so it's ready to draw on in
  AutoCAD Electrical even where the generator doesn't use it yet.
- the wire list's **WIRE TYPE** column shows which type each wire is.
- renaming a wire type updates the rows that use it; removing one that's in
  use asks first and puts those rows back on the standard type.

Wire types that share a color and gauge share a layer, the same as in ACE,
where a wire type is its color and size. The example project has one:
`SAFETY 24VDC` on the emergency stop reset (PB102).

Projects saved with the old **all white** setting open as one `WIRES` layer
with callouts off, so they draw exactly as before. Colors are only ever used for real meaning,
never decoration. `tests/check_connections.py` fails if any wiring is off a wire
layer (the one wire layer named in `WD_M` `WIRELAYS`, or a wire-type layer), has its own color, sits on a layer whose color doesn't match its name, or
isn't listed in `WD_M` `WIRELAYS`.

## PLC controller and rack layout

![PLC controller and I/O cards on the I/O tab](docs/app_plc.png)

The top of the I/O tab sets up the PLC: platform, the controller and the I/O cards.
Every field is optional. Enter a **controller catalog number** (e.g. 1769-L33ER,
1756-L83E, 6ES7 515-2AM02-0AB0) and the PLC/IO sheets start with a rack layout:

![PLC rack layout](docs/sheet_rack.png)

- The controller is a `PLC_CPU` block with TAG1 (tag), CAT (catalog), DESC1
  (description) and DESC2 (IP) attributes; each card shows its catalog number,
  its points and type, and the sheets its I/O is drawn on (SH 70).
- It takes the first ladder of the PLC/IO section, so with two ladders a sheet the
  first card sits beside it. Turn it off with **Rack layout = no**.
- **Controller slot** (Logix usually 0, Siemens S7 usually 1): no card or I/O row
  can use it. The title page lists the controller.
- More slots than fit across the ladder wrap onto a second row.

## Title page, sheet index and sheet sections

![Title page](docs/app_title_page.png)

Every drawing set starts with two sheets built from the project data:

- **Sheet 1, title page:** project name, customer, location, panel, then a
  project data table (power supply, control voltage, PLC platform, controller
  and modules, motor count and total HP, I/O point counts, drawing set range,
  drawn by, date) and your **General notes**, numbered. Location, panel and
  notes are on the Project tab.
- **Sheet 2, sheet index:** every sheet with its number, drawing number and
  title. It adds columns when the list gets long.

The other sheets start at fixed numbers, so one section can grow without
renumbering the rest (Project tab > **Sheet sections**):

| Section | Starts at |
|---|---|
| Title page, sheet index | 1, 2 (each can be turned off) |
| Distribution sheets | 6 (only when there are branches) |
| Motor power sheets | 10 |
| Transformers / 120VAC control | 30 (only with transformers or power supplies) |
| 24VDC power supplies | right after the 120VAC sheets, or a number you set |
| PLC / IO sheets | 70 |

Line and column references stay sheet x 100 + line, so sheet 70 has lines
7000 to 7015 and wire numbers built from `{line}` become 4 digits. If the
motor sheets run into the PLC/IO start, ElecCAD stops and says so. Both pages
draw inside your own title block too, and its Location and Panel fields can
be mapped (CUSTOMER_LOC and PANEL are matched automatically).

## Vertical or horizontal bus

Project tab, **Power bus**. *vertical* (the default since v0.24) runs
L1-L3 down the left with each motor or distribution branch running across,
as most schematics are drawn today. *horizontal* runs L1-L3 across the top
of each sheet with the branches hanging down. Projects saved before v0.24
keep the bus they were saved with; change it here. The power symbols (breaker, MCP, fuses,
disconnect, VFD, starter, motor, terminals) then use their horizontal
blocks (HCB1_EC3P, HDS1_EC3P, HDR1_EC, HMO1_EC3P, HT0EC_PWR ...), with the same connection points
turned to the left/right, WD_MLRH as the ladder reference and WD_M's
RUNGHORV set to H. Line numbers sit left of the bus, wire numbers above
each wire. The main power sheet keeps its own layout for now.

## Text size

Project tab, **Text size increase** (0.03 in by default). Schematic text is
drawn at true size: tags, descriptions, ratings, wire and line numbers
0.07 in, rail and card labels 0.09 in, bus notes 0.08 in, wire sizes and PLC
addresses 0.06 in, labels inside symbols 0.05 in. The setting adds to all of
them (0.07 becomes 0.10). I/O descriptions wrap sooner to make room, and a
catalog number inside a VFD or starter box gets taller but no longer. The
title block, title page and sheet index keep their own sizes. 0 gives the
original sizes.

## Two ladders per sheet

![Motor sheet with two ladders](docs/sheet_two_ladders.png)
![I/O sheet with two cards](docs/sheet_two_cards.png)

Project tab, **Ladders per sheet** (2 by default). Every sheet after the
main power sheet (distribution, motors, control power, PLC I/O) splits its
drawing area into two equal halves side by side, with a ladder in each.
The main power sheet, title page and index keep the whole sheet.

- **Line references carry on** from the left ladder into the right one, as
  AutoCAD Electrical numbers a multi-ladder drawing: sheet 10 with four
  branches a ladder has 1000-1003 on the left and 1004-1007 on the right.
  Each ladder has its own WD_MLRH / WD_MLRV.
- **The bus continues** from one ladder to the next: TO LINE 1004 /
  FROM LINE 1003 on the same sheet, TO SHEET 11 / FROM SHEET 10 across sheets.
- **One PLC card a ladder:** each card is drawn 2 in wide. Set its size on
  the I/O tab > I/O cards > **Points** (16 or 8). An 8-point card gets
  an 8-rung ladder; points past the card's size go on a ladder of their own
  (with a warning).
- **Sheet titles** join the two ladders' titles: MOTOR POWER - M101 TO M104,
  M105; PLC I/O - SLOTS 1, 2; CONTROL POWER - XF3000, PS3001.
- **Auto tags follow the line numbers**, so a distribution branch tagged
  automatically moves (FU700 on one ladder a sheet is FU604 on two). A
  transformer's *Fed from* that names the old tag gets an error listing the
  branch tags there are now.
- **1** keeps one ladder a sheet. The plain 11x17 title block always has one:
  half of it is too narrow for a ladder.

## Main power sheet

![Main power sheet](docs/app_main_power.png)

Sheet 4 shows where the power comes in and everything before the branches
(**Main power** tab):

- **Supply:** voltage (120, 208, 240, 277, 480, 600), 1 or 3 phase, 50 or
  60 Hz. Single phase draws two conductors. At 120 / 277 V (L1 + N) only L1
  is switched and protected (1-pole disconnect, breaker or fuse) and the
  neutral runs straight through. At 208 / 240 V (L1 + L2) both are, 2-pole.
- **Power source:** source (utility, MCC, upstream panel), supply, available
  fault current, panel SCCR and incoming conductors, written beside the
  incoming L1 / L2 / L3 / PE connections.
- **Main disconnect:** fused disconnect (switch DS1 over fuses FU1), circuit
  breaker, or non-fused disconnect, with tag and ratings. Its load side becomes
  the main bus, which continues to the distribution sheets ("TO SHEET 6"), or
  straight to the motor sheets ("TO SHEET 10") when there are no branches. **FLA** is written at the disconnect: the sum of
  the motor FLAs plus **Other loads**, or the **Panel FLA** you type.
- **Unbranched devices:** surge protective device (SPD), voltage test points
  (VTP, e.g. GracePort), power meter (PM), phase monitor relay (PMR) or any
  other 3-phase device, each in its own column with an optional breaker or
  fuses. **LOAD** side hangs off the main bus; **LINE** side taps the incoming
  lines ahead of the disconnect (always live). Up to 5 per side. Columns are
  numbered from the sheet (401, 402 ...), and so are their wires (402L1).

The title page lists the power source, main disconnect, fault current and
SCCR. Turn the sheet off or move it under **Sheet sections**.

## Distribution sheets (auto-sized branches)

![Distribution sheet](docs/sheet_distribution.png)

The **Distribution** tab lists the branches off the main bus: one breaker (CB) or set
of fuses (FU) each. They're drawn from sheet 6 (Project tab > **Sheet sections**),
four per sheet, with the horizontal or the vertical bus like the motor sheets. The main
power sheet's bus then goes TO SHEET 6.

| column | example | notes |
|---|---|---|
| Tag | | blank = from the column reference (CB600, FU602 ...) |
| Description | Conveyors 1-3 | under the branch |
| Feeds motors | M101 M102 M103 | motors on this branch. They move to their own motor sheet(s), whose bus says FROM CB600, SHEET 6, and the branch says TO SHEET 11. Ranges work: M101-M110 |
| Auto group | MOTORS / XFMRS | blank = an ordinary branch. See [Auto group rows](#auto-group-rows) |
| Max amps | 16 | the load's maximum current. With motors listed it's added to them (heaters, lights on the same branch) |
| Continuous | YES / NO | YES (3 hours or more, most panel loads) sizes at 125% |
| Protection | CB / FU | |
| Rating, Wire size | blank | blank = calculated. A value you type is drawn, with a warning if it's outside the code |
| Goes to | XFMR T1 | written under the branch (TO XFMR T1); blank = its motor sheet |
| Load at | PANEL / FIELD | FIELD puts terminals on the power strip where the branch leaves the panel |
| Strip, Wire type | | as on the motor list |

**How it sizes** (`elecad/sizing.py`, 2023 NEC, copper; the Calculated column shows the
result as you type, and hovering it shows the rule):

- **Motor current:** Table 430.250 by HP and volts (480 V uses the 460 V column), or the
  FLA when the table has no entry.
- **Branch feeding motors:** wire at least 125% of the largest motor + the others + other
  load (430.24). Protection no more than the largest motor's branch protection + the other
  motors' currents + other load, rounded down to a standard size (430.62(A), 430.63). The
  motor's branch protection is its Rating if typed, else Table 430.52 (breaker 250%,
  time-delay fuse 175%, non-time-delay 300%, MCP 800%).
- **Other loads:** wire and protection at 125% of continuous + 100% of non-continuous load,
  next standard size up (215.2, 240.4(B)), #14 / #12 / #10 held to 15 / 20 / 30 A (240.4(D)).
- **Wire:** Table 310.16, 75 C column (60 C is a setting on the Distribution tab, with the
  fuse type). Standard ratings from 240.6(A), including 10 A; fuses also 1, 3, 6 A.

### Auto group rows

![Auto group rows](docs/app_auto_group.png)

One row can stand for as many branches as its loads need, so a 27-motor job doesn't
need 27 motor tags typed into branches by hand. Set **Auto group** to:

- **MOTORS:** the motors in Feeds motors (M101-M127 works), or with Feeds blank every
  motor that isn't on another row.
- **PWS:** the same for the 3-phase power supplies (Motors tab, starter PWS), sized as
  ordinary loads by their input FLA. 15A branches carry up to 12A.
- **XFMRS:** every control transformer whose Fed from is blank (Control power tab).
  Each transformer is then fed from the branch it lands on (FROM CB600, SHEET 6).

Type the branch **Rating** (the most each branch gets, e.g. 50A). Each branch is filled
to no more than the **Auto group loading** (Distribution settings, 80% by default) of it:
50A branches carry up to 40A of motor full-load current, 15A branches up to 12A of
transformer primary current. Loads keep their order on the Motors / Control power tab and
fill one branch before the next starts, so neighbouring conveyors share a branch. Max amps
on a group row overrides the 80% with a plain limit. A single load bigger than the limit
gets a branch of its own, with a warning.

Motor branches use the Rating you typed, or the 430.62 maximum if that's lower (a
short branch of small motors). Transformer branches use the Rating you typed, with a
warning if it's under a transformer's primary fuse. The Calculated column lists the
branches a group makes (hover for the motors, rating and wire on each), and their tags
and descriptions (CONVEYORS M101-M107) carry onto the sheets. The other columns
(protection, continuous, load at, strip, wire type, wire size) are copied to each
branch. Change the motors and the branches redo themselves on the next generate.

**Order:** branches are drawn in the table's order. Drag a row by its handle (&#8942;&#8942;
left of the row number) to move it, for example the transformer group above the motors.
Ticked rows move together, and Alt+Up / Alt+Down moves the row you're typing in. This
works on every table.

Branch loads that aren't motors are added to the panel FLA at the main disconnect. Motors not on any branch stay on the main
bus (the bus on the last distribution sheet goes TO SHEET 10). Single-phase supplies draw
2-pole branches, or a 1-pole breaker on L1 with the neutral straight through at 120 / 277 V.

## Control power: transformers and 24VDC supplies

![120VAC control power sheet](docs/sheet_control_power.png)

The **Control power** tab takes the 3-phase (or single-phase) power down to 120VAC with
control transformers, then to 24VDC with power supplies. All three tables are optional;
a project without them draws exactly as before.

- **Transformers:** one 120VAC sheet each from sheet 30 (Project tab > Sheet sections):
  incoming conductors, primary fuses (or breaker), the transformer, a fuse or breaker on
  X1, X2 bonded to ground, then the 120VAC and N rails as a ladder with numbered rungs.
  Each power supply fed from it gets a rung (breaker, wire number, supply); the spare
  rungs are numbered for your own 120VAC control.
- **Power supplies:** a 24VDC sheet each, right after the 120VAC sheets (or where
  "24VDC sheets start at" says): the supply's DC side (same tag, cross-referenced AC IN
  3001 / DC 3100), 0V bonded to ground, the +24VDC and 0VDC rails, and one rung per
  24VDC circuit.
- **24VDC circuits:** a breaker or fuse each off the +24VDC rail, with where it goes
  (TO SHEET 70, TO JB-1) and its load.

| Transformers | example | notes |
|---|---|---|
| Fed from | FU604 | the distribution branch tag (auto tags count). That branch gets the transformer's primary current added and says TO XF3000, SHEET 30. Blank = tapped off the main bus (its amps go in the panel FLA) |
| Primary V / Secondary V | blank / 120 | blank primary = the supply voltage; 120 / 277 V supplies connect L1-N |
| Size (VA) | blank | blank = calculated |
| Other 120V loads (A) | 2 | contactor coils, lights, fans, outlets on the secondary |
| Primary, Secondary | FU / CB / NONE | NONE on the secondary = primary-only protection |

| Power supplies | example | notes |
|---|---|---|
| Fed from | XF3000 | blank = the first transformer (or a 120 / 208 / 240 / 277 V main with no transformer) |
| DC load (A) | blank | blank = the sum of its 24VDC circuits; with no circuits, the first supply gets an estimate from the I/O list (flagged with a warning) |
| Size (A), Rating | blank | blank = calculated |

**How it sizes** (the Calculated columns show it as you type; hover for the rule):

- **Power supply:** load + spare (25%, a setting), next size up (60, 120, 240, 480, 960 W);
  input VA = output watts / efficiency (85%, a setting); input breaker or fuse at 125% of
  the input current. Check the supply's data sheet for its recommended input protection.
- **Transformer:** the supplies' input VA + other loads, + spare (25%), next standard size
  (50 VA to 25 kVA). Protection by NEC Table 450.3(B): with secondary protection, primary
  up to 250% and secondary up to 125% (9 A or more, next size up allowed) or 167% (under
  9 A); primary only, 125% / 167% / 300%. The calculated rating is the largest standard
  size within the limit, so the inrush rides through.
- **Distribution branch feeding a transformer:** its primary current is added to the
  branch, and the branch is kept at least as big as the transformer's primary fuse.
- **24VDC circuit:** 125% of its load, next small fuse / breaker size.

New wire types for these sheets (Project tab > Wire colors): **120VAC control** (RED 14),
**120VAC grounded** (WHT 14) and **Ground** (GRN 14). `control_power_schedule.csv` lists
every transformer, supply and circuit with the calculated sizes beside the ones drawn.

![24VDC power sheet](docs/sheet_24vdc.png)

## Title block

### The built-in ElecCad ASG title block

![Title page in the ElecCad ASG border](docs/sheet_title_asg.png)
![Motor sheet in the ElecCad ASG border](docs/sheet_power_asg.png)

Every sheet uses the ElecCad ASG border and title block unless you pick another:
29.1 x 20 in at full size, zones 0-9 / A-F, the ElecCad ASG logo, and an AutoCAD
Electrical title block (its WD_TB attributes). The DXF is
`elecad/templates/eleccad_asg_title_block.dxf`. Its fields are filled like this,
following ACE's WD_TB mapping, and can be changed on the Project tab:

| Field | Filled with |
|---|---|
| TITLE#1 / #2 / #3 | project name / customer / location |
| TITLE#4 | sheet title |
| DWG# / CAD# | drawing number (E-011) / sheet file name (E-011.dxf) |
| SH# OF SHTS | sheet number OF last sheet number (11 OF 71) |
| DATE, DRAWNBY | date, drawn by |
| JOB#, ENGINEER, CHKDBY | Job number, Engineer, Checked by (new, optional Project fields) |
| SCALE | left as drawn (No Scale) |

**Use the plain 11x17 title block** (Project tab > Title block) switches to
ElecCAD's original small one. Projects saved before v0.23 with no title block of
their own get the ElecCad ASG one; pick the plain one to keep the old look.

### Your own title block

![Title block upload and field matching](docs/app_title_block.png)

Upload your company's border and title block as a DXF and every sheet uses it
instead of the built-in one. In AutoCAD, open the title block and SAVEAS DXF, or
WBLOCK the title block block to a DXF. DWG files can't be read; the app says so.

- **Fields:** every attribute in it (ATTDEF, or the attributes of an inserted
  title block) becomes a field. Common tags are matched automatically: PROJECT,
  CUSTOMER / CLIENT, DWGNO / DWG_NO, SHEET / SHT, OF / SHEETS, DATE, DRAWN_BY,
  TITLE / DESCRIPTION / DESCRIPTION_1 (sheet title), DRAWING_SET (drawing
  number), DATE_DB (date). Change any of them in the table: project
  name, customer, drawing number, sheet title, date, drawn by, sheet number,
  total sheets, "n OF m", power supply, fixed text (e.g. a revision letter), or
  leave as drawn.
- **Size:** drawn in mm (or clearly too big for inches) is converted to inches.
  One that fits 17 x 11 is centred on a 17 x 11 sheet. A bigger one (e.g.
  29.7 x 18.9 in) keeps its real size: the DXF workspace is the title block's
  size, so ACE symbols stay 1:1. The schematic spreads out to fill the area
  inside the border and above the title strip (found automatically); symbols
  and text stay true size. PDFs and previews scale the whole sheet to fit
  11 x 17 paper.
- **AutoCAD Electrical settings:** a template saved from an ACE drawing often
  includes its WD_M block. ElecCAD leaves that out (each sheet gets its own
  WD_M) and doesn't list its settings as fields.
- **Storage:** the DXF goes inside the project file, compressed, so the project
  is still one file. `project.json` lists the field mapping but not the DXF.
- **Use the ElecCad ASG title block** switches back to the built-in one.
- **Drawing area:** on a big title block, the area is inside the border and
  above any title strip in it. A title block down the right side, outside the
  border (like the ElecCad ASG one), is left out automatically.

On a 17 x 11 title block the drawing area doesn't move yet, so a tall title
strip or a strip down the right side can overlap the rails or bus. Check the
preview; a drawing-area setting comes with the sheet sections in the plan.

## Roadmap

- [x] v0.1: PLC I/O sheets from CSV, wire numbers, line refs, title block, wire list and I/O reports
- [x] v0.2: Motor / VFD power sheets, motor schedule
- [x] v0.3: MCP protection; DOL starter or no starter per branch
- [x] v0.4: Field disconnect per branch
- [x] v0.5: Coil/contact cross-referencing, incl. disconnect aux contacts to PLC inputs
  and starter coils to their power contacts
- [x] v0.6: Terminal strips (panel/field aware) and terminal report
- [x] v0.7: X?TERMnn / TERMnn connection points on all symbols; wires split at terminals;
  PLC card points as connectable blocks; connection checker
- [x] v0.8: ACADE conventions: H/V family block names, TAG1/TAG2/FAMILY parent-child
  attributes, WD_M, WD_MLRH/V, WD_WNH/V wire numbers, HT0/VT0 terminals, PLCIO points, WDDOT
- [ ] Verify in ACADE and adjust (MLR attributes, separate OL symbol)
- [x] v0.9: Browser interface: editable tables, live checks, Excel paste, import, previews, project files
- [x] v0.10: PDF drawing set (11x17, 1:1, black & white or color) from the app or `--pdf`
- [x] v0.11: Online version on GitHub Pages: runs in the browser, nothing to install
- [x] v0.12: Example project button; click a device on a sheet to edit its row
- [x] v0.13: Wire-type layers (ACE style, e.g. BLU_18AWG) with color and AWG per wire type;
  color and AWG in the wire list; motor wire size sets its branch gauge
- [x] v0.14: Your own wire types (name, color, AWG), assignable per motor or I/O row
- [x] v0.15: Your own title block uploaded as a DXF, fields filled on every sheet
- [x] v0.16: Big title blocks at full size (workspace at the title block's size,
  layout spread to fill it, devices 1:1), PDF and previews fitted to 11x17
- [x] v0.17: Title page and sheet index from the project data; sheet sections
  (motors at 10, PLC/IO at 70)
- [x] v0.18: Main power sheet: power source details, main disconnect, and
  unbranched devices (SPD, voltage test points, meter, phase monitor) on the
  line or load side
- [x] v0.19: Supply voltage / phase / Hz on the Main power tab (single-phase
  main sheets), panel FLA at the main disconnect
- [x] v0.20: Vertical bus option for motor sheets (L1-L3 down the left,
  branches across, horizontal power symbols)
- [x] v0.21: Distribution sheets from sheet 6: one breaker or fuse set per branch off
  the main bus, rating and wire auto-sized from the branch's max amps (NEC 2023 sizing
  engine), motors fed per branch on their own motor sheets, distribution schedule
- [x] v0.22: Control power: control transformers (120VAC sheets from sheet 30) and 24VDC
  power supplies (a 24VDC sheet each) with their circuits, sized from the loads
  (NEC 450.3(B)), linked to the distribution branch that feeds them
- [x] v0.23: ElecCad ASG border and title block (with logo) is the default on every
  sheet, filled from project data (ACE WD_TB fields); plain 11x17 still selectable;
  new optional Job number / Engineer / Checked by fields
- [x] v0.24: Two ladders per sheet after the main power sheet (setting), vertical bus by
  default for motor and distribution sheets, PLC cards 2 in wide with 8 or 16 points
  (one card a ladder)
- [x] v0.25: Text size increase setting (Project tab, +0.03 in by default): schematic text
  0.05-0.09 in becomes 0.08-0.12 in; catalog numbers inside device boxes keep their length
- [x] v0.26: ElecCad ASG logo in the app's top bar and loading screen (elecad/web/logo.svg,
  made from the logo DXF and recoloured for the dark theme)
- [x] v0.27: One wire layer (WIRES, ByLayer) by default with wire color/gauge callouts
  (on/off and format on the Project tab); per-color wire-type layers kept as an option.
  The command line now also reads a saved project's transformers and power supplies
- [x] v0.28: Auto group rows on the Distribution tab: one row splits the motors (or the
  control transformers) into as many branches as it takes, each loaded to 80% of the
  branch rating at most (setting); Feeds ranges (M101-M127); drag-and-drop row order
  (and Alt+Up / Alt+Down) on every table
- [x] v0.29: 3-phase power supplies (Motors tab, starter PWS: e.g. 480V MDR supplies) on
  their own power sheets, fed from a distribution branch, with a PWS auto group (15A branch,
  12A max); protection NONE for loads a distribution branch protects; the 120VAC supply
  symbol now shows its ground, DC OK contact and "120VAC, 24VDC, 240W" inside
- [x] v0.30: PLC setup moved to the top of the I/O tab, with the **controller** (tag, catalog
  no., description, slot, IP). With a controller catalog number the PLC/IO section starts
  with a **PLC rack layout** ladder: controller (PLC_CPU block, TAG1/CAT/DESC1/DESC2) and
  every card in slot order with its catalog no., points and the sheets its I/O is on. No
  card or I/O row may use the controller's slot. Title page lists the controller
- [x] v0.31: Phones and tablets: responsive layout (scrolling tabs, one-column settings,
  sticky row numbers, finger-sized controls), touch drag to reorder rows, pinch-zoom sheet
  viewer with ‹ › and a sheet picker, and a real **Download PDF** online (ElecCAD's own PDF
  writer, replaces the print window; share sheet on phones). The local app and `--pdf` use
  the same writer, so PyMuPDF (AGPL) is no longer needed, and PDF pages now line up exactly
  with the previews
- [x] v0.32: **? How to** guide in the top bar; review copy frozen at the site root (git tag
  in `REVIEW_VERSION`) and the development copy at `/dev/`, with its own automatic copy;
  phone layout fix for settings cards wider than the screen
- [ ] Auto-size the motor branches themselves (protection and wire on the motor sheets)
- [ ] 120VAC control circuits (E-stop strings, contactor coils) and safety at sheet 50
- [ ] Edit on the sheet itself (move, add, delete devices) and regenerate automatically
- [ ] Field device power/common terminals (+24V, 0V) and terminal strip layout sheets
- [ ] Control sheets (E-stop strings, relay logic) using the same cross-referencing
- [ ] Web-based viewer/editor reading `project.json`
- [ ] User profiles (later, once ElecCad is sold): each customer sets up a profile, alone or
  with help, that stores their own symbol blocks and title sheet so every project starts from
  their preferences
