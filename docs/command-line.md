# Running without the interface

[Back to the overview](../README.md)

The solver can be run from batch files or the command line. The interface (`start_app.bat`) does the same with a mouse.

1. Double-click `setup.bat` once. It needs Python 3.10 or newer and internet access for the packages.
2. Double-click `run_tests.bat`. It writes `test_report.txt`.
3. Double-click `run_phase1.bat` for hardened depth. It reads `case.json` and writes figures and tables to `results`.
4. Double-click `run_phase2.bat` for the ring's change in size and shape. It writes to `results_ring` and adds the
   ring settings (`setup`, `ring_mesh`) to `case.json` the first time.
5. Double-click `run_phase3.bat` for calibration. The first time it makes `rings\R1` with an empty `measurements.csv`.

`setup.bat` must be run again after an update that needs new packages. Phase 2 needs `pypardiso`, which brings Intel's MKL library.

Change any input in `case.json` with a text editor. `process_units` in that file lists units and allowed ranges.
For a sector gear, a separate arc-shaped part with teeth, the block `ring` is replaced by `sector`. This writes such a case file and calculates it:
`python -m ringsim.run_ring sector.json --sector --out results_sector`.

Set `gear_location` to `C` (internal), `De` or `A`. `material.name` can be `42CrMo4 Q+T`, `42CrMo4 normalized`,
`C45 Q+T`, `C45 normalized` or `50Mn normalized`. Any material value can be replaced under `material.overrides`.

`ringsim/fields.py` saves all 3D results of a run in one `.npz` file; its first lines describe the content.

Real dimensions, recipes and measurements stay on your computer: `case.json`, `rings/`, `runs/`, `reports/`, `drawings/` and new presets are ignored by git.
