# Calibration against measured rings

[Back to the overview](../README.md)

**Every result is uncalibrated, trend only.** No measured part has been loaded.

The interface has a Calibration page for this. The same steps from the command line:

One folder per ring under `rings`: `case.json` holds that ring's size, steel and recipe as run, `measurements.csv` the
readings before and after hardening. Excel can edit the CSV; decimal commas and points both work. Leave out what you did not
measure. Rows that cannot be right are left out and listed with the reason.

- `python -m ringsim.run_calibrate check rings` reads the files and lists problems. It takes a second.
- `python -m ringsim.run_calibrate fit rings --out calibration.json` fits the model. Allow several hours: about 8 coarse runs
  per ring and about 5 full ones (it stops when the values settle, at the latest after 8). Finished runs are kept in `calibration_runs`, so a stopped fit goes on where it was.
- `python -m ringsim.run_ring case.json --calibration calibration.json --range` uses it on a design and adds a 90 % range.
  `--range` also works without a calibration, but then covers only uncertain inputs, not errors of the model.

Seven values can move, each within a stated prior: thermal expansion, strength of the unhardened steel, martensite volume,
transformation plasticity, peak temperature, root to flank heat, and quench strength. The report says which of them the rings
really determine. Every ring is also predicted from a fit that did not include it; that error sets the range.

The label changes to "calibrated" only with at least 3 real rings, an error of 30 % or less on rings left out, the same
mesh, and a design close to the measured ones in gear location, steel, order of gaps, module, size, height and recipe.
The limits of 3 rings, 30 %, the closeness and the priors marked "assumed" in `calibrate.py` are the developer's choice.
Pitch deviations and surface temperature can be written down but are not used in the fit.
