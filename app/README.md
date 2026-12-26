# Gear hardening simulator: interface

Start: double-click `start_app.bat`. The first start installs the missing packages. The tool runs only on this computer.

Only the gear is heat treated: the tooth gap down to the tooth root. The steel behind the teeth is never treated; it only moves with them.

1. **Design**: set the gear, heating, quench and steel, or load a preset. "Hardening only" gives temperature, hardness and hardened depth. "Hardening and distortion" adds the size and shape changes and runs in the background. Inputs that do nothing with the chosen settings are not shown.
2. **Result**: 3D view of the gear with hardness, heating replay and distortion. Hardening comes first, distortion has its own section.
3. **Compare**: runs side by side.
4. **Report**: PDF and Excel, with the evidence for every calculation. Pictures taken in the 3D view can be added. Every report is kept in `reports/`, also when its run is deleted; show, open or download it with one click.
5. **Calibration**: load measured parts and fit the model. Until then every result says "uncalibrated, trend only".
6. **Evidence**: the standard, paper or own assumption behind every calculation and reported number.

## Folders
- `runs/`: one folder per run with inputs (`case.json`), results (`results.json`) and the 3D data (`view.bin`).
- `presets/`: saved designs. `rings/`: measured parts.
- `app/evidence.py`, `app/evidence_solver.json`: the entries of the Evidence page.
- `app/section.py`: the section along the gear, from the scan start to the scan end, with the hardened length.
- `reports/`: saved reports. `drawings/`: drawings saved by SOLIDWORKS.
- `app/drawing.py`: the dimensioned A3 drawing, made from the entered values, as PDF, DXF and SVG.
- `app/solid.py`: the gear as a closed solid in a STEP file, as entered or with the calculated shape after hardening.
- `app/loadgear.py`, `app/readgear.py`, `app/readdraw.py`: fill the design from a solid model (SLDPRT, STEP, STL) or from the text of a technical drawing (PDF, DXF, SLDDRW). Files are read on this computer only and are not kept.
- `app/solidworks.py`: has the SOLIDWORKS of this computer write SLDDRW and SLDPRT and open SLDPRT, STEP and SLDDRW. Without SOLIDWORKS these buttons stay off.
- `app/tex.py`: how formulas, symbols and units are typeset in the pages, the PDF and Excel. `app/mkformulas.py` writes `docs/formulas.md` from it.
- `app/viewer_src/`: source of the 3D view. To rebuild: `npm install`, then `npm run build`.

## How the ranges are made
Eight inputs that matter most are varied in coarse runs. The range holds 90 % of the combined effect, plus the mesh error found on the reference gear. Without those extra runs, the relative spread of the reference gear is used. A sector gear takes the mesh error of an example sector gear (`app/reference_sector.json`), and an assumed 35 % without the extra runs.
Machining allowance per side of a diameter: half of the largest size change, half of the largest ovality and a quarter of the largest taper in the range, times the safety factor. Faces: the largest flatness error.

Tests: `python -m pytest tests/test_app.py`
