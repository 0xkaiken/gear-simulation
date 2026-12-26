# Model, mesh and limits

[Back to the overview](../README.md)

**Every result is uncalibrated, trend only.** No measured part has been loaded.

## Heating, quench and hardness

- One full tooth pitch, from the middle of the heated gap to the middle of the next one, over the ring height.
- The flanks are involutes. `profile_shift` (x, positive = thicker teeth, on bore gears too) and `tooth_thinning` (mm of arc on the
  reference circle) change the tooth thickness; both are 0 by default. They do not move tip and root: set `addendum` and `dedendum`
  from the real tip and root diameters. Some gear programs use the opposite sign of x for bore gears, so check the tooth thickness.
- Heat is placed in the steel by a skin-depth formula that depends on temperature and field strength. It is not a full
  electromagnetic coil calculation: coil shape enters through root and flank weights, coverage and coil length.
- `control: "temperature"` finds the power that holds the target peak temperature. `control: "power"` uses `coil_power`.
- Austenite on heating, ferrite, pearlite and bainite on cooling by JMAK with the additivity rule, martensite by Koistinen-Marburger.
  The largest ferrite share follows from the steel's own Ae3 and Ae1 (0.33 for 42CrMo4 instead of 0.47 from the plain iron-carbon diagram).
- Hardness by Maynier's formulas, weighted by phase fractions.

## Ring distortion

- Only the gear is heat treated: the coil heats the root and flanks of the tooth gap, up to `coverage` of the profile. Behind the teeth the
  ring only receives conducted heat; in the example ring hardening ends 2.3 mm behind the tooth base.
- Two gaps are calculated one after the other, the second next to an already hardened one. Stress model: elastic-plastic with
  isotropic hardening, transformation strain, transformation plasticity and tempering of the neighbour. The rest of the ring
  resists with its own stiffness.
- The permanent strain of these gaps is placed in every pitch in the chosen order, `sequential` or `skip`, and the 360 degree
  ring is released and measured. Diameters are the mean of opposite points; flatness is peak to valley after levelling.
- Roundness is given next to ovality: peak to valley on the radius from the least squares circle (ISO 12181-1), unfiltered, largest
  over the height. For a pure oval it is half the ovality. Tooth thickness is given twice: at the pitch circle, and as an inspector
  finds it from the dimension between (bore gear) or over (outer gear) two balls that touch the flanks at the pitch circle (with profile shift x: x modules further towards the tip). The
  second also contains the change in diameter, so the two differ on purpose.
- `earlier_gaps` (on by default since 0.6.0) repeats the two gaps with the mean elastic stress that all gaps hardened
  before leave in the ring, before a pitch's first gap and before its second. A first pass with a third of the stress steps supplies it. Set it to false for the older, simpler way.
- `prior_hoop_stress` sets stress already in the ring from turning or rolling. `tempering` adds a furnace temper.
- `fixture_stiffness` is the axial stiffness of the clamps, spread evenly over the drawing's upper face. Single clamps at
  fixed positions are not modelled yet.

## Mesh and accuracy

The mesh consists of hexahedra only. `mesh.h` is the edge length in mm along the tooth surface and along the scan; the cells
start 0.27 times as deep below the heated surface and grow from there. Everyday runs: 2; check: 1.5. Teeth below module 14 get
smaller cells, at most 0.3 module. `mesh.dt` is the time step in seconds.

Cell shape, eight test gears (module 6 to 16, gear on C, De or A): at least 96 % of the cells have an aspect ratio of 4 or less, the
worst below 5 (6 at `h` 1.5). At most 0.2 % of the cells have a scaled Jacobian below 0.5; they lie where the tooth gap meets a flange. Sandia's
guide calls 1 to 4 and 0.5 to 1 acceptable. `mesh.info["quality"]` gives these figures for every run.

`ring_mesh.h` sets the mesh of the ring calculation the same way.

| `h` in mm | Nodes, example ring | Time for one ring | Root diameter below fine-mesh value | Raceway diameter | Flatness, upper face | Use |
|---|---|---|---|---|---|---|
| 4 | 7,794 | 6.0 min | 9.9 % | 7.1 % | 20.4 % | quick look, comparing designs |
| 3 | 14,781 | 13.4 min | 5.6 % | 4.0 % | 11.5 % | everyday runs |
| 2.5 | 21,252 | 20.0 min | 3.9 % | 2.8 % | 8.0 % | check |
| 2 | 37,701 | 51.4 min | 2.5 % | 1.8 % | 5.1 % | final check |

Measured with solver 0.6.0. Times: 4 cores, 15 GB RAM, `h_ring` 3.5, nothing else running, without the range runs, `OPENBLAS_NUM_THREADS=1` (set by the package if it is
imported before numpy; without it a run takes about twice as long). The errors come from a straight line in `h`
squared through runs with `h` 4, 3.5, 3, 2.5 and 2. A single run can lie off that line by about 9 % for the root and raceway diameters, 11 % for the
tip diameter, 16 % for the flatness of the upper face and 30 % for the lower face (90 %), on fine meshes too, most likely because the edge of the hardened zone is thinner than a cell. The hardened depth shows no trend with
`h`; it varies by about 8 %. With solver 0.5.0, the old mesh (0.4.0) and this one led to the same four mean diameters for an infinitely fine mesh within 2 %.
Halving both time steps at `h` 3 (also 0.5.0) changed the ring results by at most 1.2 % (taper of the flange diameter: 4 %, which is 0.0004 mm).

## Known limits

- All gaps share one mean effect of the gaps before them; single gaps differ from it by a few percent. The warming of the
  whole ring over many gaps is not included; it lowers the change further, so note the ring's temperature at the end of hardening.
- Bolt holes lower the stiffness of the flange. They are not meshed, so local distortion between holes is not shown.
- Balls and the second ring are left out: the ring is calculated alone.
- Creep during tempering is not included.
- Clamp stiffness is not fitted. Enter it per ring in `setup`.
- The default ring and recipe are placeholders inside published ranges.
- Sources were read as automatic summaries. Check a number against the original before relying on it.
