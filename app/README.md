# Ring hardening simulation: interface

Start: double-click `start_app.bat`. The first start installs the missing packages. The tool runs only on this computer.

1. **Design**: set the ring, heating, quench, fixture, steel and calculation, or load a preset. "Heat check only" takes about a minute; "Calculate the full ring" takes minutes and runs in the background.
2. **Result**: 3D view with heating, hardened zone and changed shape; all changes with ranges; curves.
3. **Compare**: runs side by side.
4. **Report**: PDF and Excel. Pictures taken in the 3D view can be added.
5. **Calibration**: load measured rings and fit the model. Until then every result says "uncalibrated, trend only".

## Folders
- `runs/`: one folder per run with inputs (`case.json`), results (`results.json`) and the 3D data (`view.bin`).
- `presets/`: saved designs. `rings/`: measured rings.
- `app/viewer_src/`: source of the 3D view. To rebuild: `npm install`, then `npm run build`.

## How the ranges are made
Eight inputs that matter most are varied in coarse runs. The range holds 90 % of the combined effect, plus the mesh error found on the example ring. Without those extra runs, the relative spread of the example ring is used.
Machining allowance per side of a diameter: half of the largest size change, half of the largest ovality and a quarter of the largest taper in the range, times the safety factor. Faces: the largest flatness error.

Tests: `python -m pytest tests/test_app.py`
