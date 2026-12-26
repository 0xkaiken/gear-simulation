# Gear hardening simulator

Predicts what induction hardening does to the gear of a slewing bearing ring: how deep and how hard the teeth become, and how much the ring changes in size and shape. It runs on your own Windows computer, for internal gears, external gears and sector gears.

> [!WARNING]
> **Every result is uncalibrated, trend only.** No measured part has been loaded yet. Use it to compare designs, not to release a machining allowance.

![Hardened zone on five teeth of the example gear](docs/images/hardness.jpg)

All pictures show the example gear that comes with the program: internal gear, module 14, 68 teeth, 42CrMo4 Q+T. Its size and recipe are placeholders, not a real part.

## Start

1. [Download the ZIP](https://github.com/0xkaiken/gear-simulation/archive/refs/heads/claude/project-thread-iool9d.zip) and extract it to a new folder.
2. Install [Python](https://www.python.org/downloads/) 3.10 or newer, if it is not there yet.
3. Double-click `start_app.bat`. The first start installs the packages and needs internet access. After that the program opens in your browser.

Two finished example runs are included, so you can look at results before you calculate anything.

## What you can do

### 1. Enter the gear and the process

Set the gear, heating, quench and steel. Every setting has its meaning beside it. You can also start from a preset, or load the gear from a CAD file or a technical drawing and check the values that were read.

A sector gear is a separate arc-shaped part with teeth on its outer or inner side. Its start sizes are examples, and a calibration made with rings does not hold for it. [More about sector gears](docs/model.md#sector-gears)

![Design page](docs/images/design.jpg)

### 2. Watch the heating and the quench

The coil moves through one tooth gap after the other, and the spray follows it.

![Coil and spray moving through a tooth gap](docs/images/heating.gif)

### 3. See how deep the hardening goes

Hardness, temperature, steel structure and stress are shown on the gear, in sections and as curves. In the example, 46 of 54 mm of the root are hardened, 2.8 mm deep at mid height, and the last 8 mm stay soft.

| Section in the 3D view | Mesh used for the calculation |
|---|---|
| ![Section through a tooth gap](docs/images/section-3d.jpg) | ![Hexahedral mesh](docs/images/mesh.jpg) |

![Hardness along the tooth gap, from the scan start to the scan end](docs/images/section.png)

### 4. See how the ring changes

The change in shape is drawn 150 times larger, with the outline before hardening around it.

![Distortion of the whole gear](docs/images/distortion.jpg)

Every size change comes with a range. The range covers uncertain inputs and the mesh, but not errors of the model itself, so the true spread is wider.

![Size changes with their ranges](docs/images/ranges.jpg)

### 5. Take the result with you

- **Report** as PDF and Excel, with the source or assumption behind every calculation.
- **Dimensioned drawing** as PDF, DXF, SVG or SLDDRW.
- **Solid model** as STEP or SLDPRT, as entered or with the calculated change in shape.

![Drawing made by the program, with the hardened zone in orange](docs/images/drawing-sheet.jpg)

## Files it reads and writes

| | Without SOLIDWORKS | With SOLIDWORKS on the same computer |
|---|---|---|
| Load a gear | STL, PDF, DXF | also SLDPRT, STEP, SLDDRW |
| Save a drawing | PDF, DXF, SVG | also SLDDRW |
| Save a solid model | STEP | also SLDPRT |

Steels included: 42CrMo4 and C45, each quenched and tempered or normalized, and 50Mn normalized. Every material value can be changed, and the Evidence page names the sources.

## How long a run takes

| Mesh | Time for one ring | Raceway diameter change comes out too small by |
|---|---|---|
| 4 mm, quick look | 6 min | 7 % |
| 3 mm, everyday runs | 13 min | 4 % |
| 2.5 mm, check | 20 min | 3 % |
| 2 mm, final check | 51 min | 2 % |

Measured on 4 processor cores, without the extra runs that make the ranges. Sector gears take longer and have about three times larger mesh errors, so use 4 mm only to compare them. [More about mesh and accuracy](docs/model.md#mesh-and-accuracy)

## Main limits

- The coil is described by a skin-depth formula, not by a full electromagnetic calculation.
- The warming of the whole ring over many gaps is not included.
- The ring is calculated alone, without balls and without the second ring.

[All known limits](docs/model.md#known-limits)

## Your data stays with you

The program runs only on your computer. A CAD file or drawing that you load is read and not kept. Git ignores your runs, reports, drawings, saved designs and measured rings, so they do not end up in this repository by accident.

## Read more

- [Model, mesh and limits](docs/model.md): what is calculated and how
- [Formulas and sources](docs/formulas.md): every calculation with its formula and where it comes from
- [Calibration](docs/calibration.md): fit the model to measured rings
- [Running without the interface](docs/command-line.md): batch files and command line
- [Interface](app/README.md): pages, folders and how the ranges are made

| Folder | Content |
|---|---|
| `app/` | Interface, 3D view, reports, CAD input and output |
| `ringsim/` | Solver: heat, steel structure, stress, ring distortion, calibration |
| `tests/` | Tests against exact solutions and of the interface; run `start_app.bat` and `setup.bat` once, then `run_tests.bat` |
| `presets/`, `runs/` | Example designs and two finished runs |
