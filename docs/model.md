# Model, mesh and limits

[Back to the overview](../README.md)

**Every result is uncalibrated, trend only.** No measured part has been loaded.

All formulas with their sources: [Formulas and sources](formulas.md).

## Heating, quench and hardness

- One full tooth pitch, from the middle of the heated gap to the middle of the next one, over the ring height.
- The flanks are involutes. `profile_shift` ($x$, positive = thicker teeth, on bore gears too) and `tooth_thinning` (mm of arc on the
  reference circle) change the tooth thickness; both are 0 by default. They do not move tip and root: set `addendum` and `dedendum`
  from the real tip and root diameters. Some gear programs use the opposite sign of $x$ for bore gears, so check the tooth thickness.
- Heat is placed in the steel by a skin-depth formula that depends on temperature and field strength. It is not a full
  electromagnetic coil calculation: coil shape enters through root and flank weights, coverage and coil length.
- `control: "temperature"` finds the power that holds the target peak temperature. `control: "power"` uses `coil_power`.
- Austenite on heating, ferrite, pearlite and bainite on cooling by JMAK with the additivity rule, martensite by Koistinen-Marburger.
  The largest ferrite share follows from the steel's own $A_{e3}$ and $A_{e1}$ (0.33 for 42CrMo4 instead of 0.47 from the plain iron-carbon diagram).
- Hardness by Maynier's formulas, weighted by phase fractions.

## Ring distortion

- Only the gear is heat treated: the coil heats the root and flanks of the tooth gap, up to `coverage` of the profile. Behind the teeth the
  ring only receives conducted heat; in the example ring hardening ends 2.3 mm behind the tooth base.
- Two gaps are calculated one after the other, the second next to an already hardened one. Stress model: elastic-plastic with
  isotropic hardening, transformation strain, transformation plasticity and tempering of the neighbour. The rest of the ring
  resists with its own stiffness.
- The permanent strain of these gaps is placed in every pitch in the chosen order, `sequential` or `skip`, and the $360^{\circ}$
  ring is released and measured. Diameters are the mean of opposite points; flatness is peak to valley after levelling.
- Roundness is given next to ovality: peak to valley on the radius from the least squares circle (ISO 12181-1), unfiltered, largest
  over the height. For a pure oval it is half the ovality. Tooth thickness is given twice: at the pitch circle, and as an inspector
  finds it from the dimension between (bore gear) or over (outer gear) two balls that touch the flanks at the pitch circle (with profile shift $x$: $x$ modules further towards the tip). The
  second also contains the change in diameter, so the two differ on purpose.
- `earlier_gaps` (on by default since 0.6.0) repeats the two gaps with the mean elastic stress that all gaps hardened
  before leave in the ring, before a pitch's first gap and before its second. A first pass with a third of the stress steps supplies it. Set it to false for the older, simpler way.
- `prior_hoop_stress` sets stress already in the ring from turning or rolling. `tempering` adds a furnace temper.
- `fixture_stiffness` is the axial stiffness of the clamps, spread evenly over the drawing's upper face. Single clamps at
  fixed positions are not modelled yet.

## Sector gears

A sector gear is calculated as a separate part: a plain curved plate with teeth on its outer or inner side and two free ends. It is not
a bearing ring with some teeth left out. In a case file its sizes stand in the block `"sector"` instead of `"ring"`;
`python -m ringsim.run_ring sector.json --sector` writes an example.

- Inputs: side of the teeth, module, teeth of the full circle, teeth that exist, pressure angle, tooth heights, fillet, profile shift and
  thinning as for a ring, face width, `rim` (steel behind the root circle) and `end_length` (along the pitch circle from the middle of the
  end gap to the cut face; 0 = cut through the middle of the gap). The defaults are placeholders, not a product.
- Heating, quench, hardness and the stress around a gap are calculated as for a ring. All gaps are hardened, one more than there are
  teeth. The gap that is calculated stands for one in the middle of the part; the steel on both sides of it ends free, so the part gives way
  more than a closed ring.
- The permanent strain is placed in every tooth pitch and in the half gap at each smooth end. The part made of these pieces is solved exactly
  (each piece is condensed to its cut planes and the pieces are joined), so it can bend, twist and warp freely.
- Holding during hardening: `fixture_stiffness` across the face as for a ring, `fixture_inplane` in the plane of the part, both spread evenly over the upper face;
  0 = free. The result is always the part after release.
- Results: radius of the back surface, distance between the ends, height of the arc, flatness, bow and warp of the faces, twist, tip and root
  circle to the back surface, length of the tooth row, pitch and tooth thickness with the end teeth named, profile, lead, and the position of a
  measuring ball. Pitch and thickness are straight distances and do not depend on how the part is laid down. Positions refer to the best fit
  of the back surface; profile and lead of a tooth to the back surface right behind it.
- Checks: six small parts solved this way agree with the same parts meshed in one piece (difference below $10^{-6}$); even growth is
  exact; an exact solution for bending by an uneven strain is met within 1 %.
- Left out: hub, web, bolt holes, tempering, stress from before hardening, and the different heat flow at the solid ends (they take
  the heat and hardness of a normal gap). A calibration made with rings does not hold for sector gears.

What matters in the placeholder example (module 14, 12 of 60 teeth on the outside, back radius 342.5 mm, 466 mm between the ends, arc 91 mm high;
mesh 4, uncalibrated; + = larger):

| Case | Back radius | Distance between the ends | Height of the arc |
|---|---|---|---|
| Free, gaps in sequence | +1.24 mm | +0.39 mm | −0.27 mm |
| 4 teeth | +1.25 mm | +0.06 mm | −0.06 mm |
| 24 teeth | +1.24 mm | +1.80 mm | −0.60 mm |
| Cut through the middle of the end gaps | +1.24 mm | +0.25 mm | −0.20 mm |
| Teeth on the inside (back radius 497.5 mm) | −2.11 mm | −0.47 mm | +0.55 mm |
| Every second gap first, then the rest | +1.59 mm | +0.49 mm | −0.34 mm |
| Held across the face ($10^{10}$ N/m) | +1.26 mm | +0.39 mm | −0.27 mm |
| Held across the face and in the plane ($10^{10}$ N/m each) | +2.00 mm | +0.62 mm | −0.43 mm |

The change of the back radius hardly depends on the length of the part. How the part is held in its plane and the order of the gaps matter most.

Mesh 4 gives too small a radius change here (see the next section), so read this table as a comparison between the cases. On mesh 3 the free part
reaches +1.58 mm and the part held across the face and in its plane +2.31 mm: the same effect of holding, about +0.7 mm.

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
imported before numpy; without it a run takes about twice as long). The errors come from a straight line in $h^2$
through runs with `h` 4, 3.5, 3, 2.5 and 2. A single run can lie off that line by about 9 % for the root and raceway diameters, 11 % for the
tip diameter, 16 % for the flatness of the upper face and 30 % for the lower face (90 %), on fine meshes too, most likely because the edge of the hardened zone is thinner than a cell. The hardened depth shows no trend with
`h`; it varies by about 8 %. With solver 0.5.0, the old mesh (0.4.0) and this one led to the same four mean diameters for an infinitely fine mesh within 2 %.
Halving both time steps at `h` 3 (also 0.5.0) changed the ring results by at most 1.2 % (taper of the flange diameter: 4 %, which is 0.0004 mm).

Sector gears, placeholder example (free, gaps in sequence, `h_ring` 3.5, `mesh.dt` 0.1 s, solver 0.8.0, same computer):

| `h` in mm | Nodes | Time for one part | Back radius, change | Below fine-mesh value: back radius | Flatness, upper face | Tooth thickness |
|---|---|---|---|---|---|---|
| 4 | 7,434 | 9.4 min | +1.24 mm | 24 % | 24 % | 49 % |
| 3 | 15,036 | 19.4 min | +1.58 mm | 13 % | 14 % | 28 % |
| 2.5 | 22,275 | 31.7 min | +1.46 mm | 9 % | 9 % | 19 % |
| 2 | 37,884 | 70.6 min | +1.64 mm | 6 % | 6 % | 12 % |

The errors again come from a straight line in $h^2$ through five runs (`h` 3.5: +1.51 mm, 13.4 min). They are larger than for a ring, most likely because an open part answers a
small change of the strain around a gap with bending. For an infinitely fine mesh the line gives a change of the back radius of $+1.73 \pm 0.36$ mm (90 %); a single run can lie off the line by about
21 % for the back radius and the distance between the ends, 15 % for the flatness of the upper face and 25 % for the tooth thickness. Mesh 4 is fit for comparing cases only.
On mesh 4 with quick time steps (0.25 s; 0.8 s in the stress calculation) the back radius changes by 0.1 %. These figures come from one example; for other sector gears they are an estimate.

## Known limits

- All gaps share one mean effect of the gaps before them; single gaps differ from it by a few percent. The warming of the
  whole ring over many gaps is not included; it lowers the change further, so note the ring's temperature at the end of hardening.
- Sector gears: we found no published measurement of their change of shape after gap-by-gap hardening, so not even the size of the change is confirmed.
- Bolt holes lower the stiffness of the flange. They are not meshed, so local distortion between holes is not shown.
- Balls and the second ring are left out: the ring is calculated alone.
- Creep during tempering is not included.
- Clamp stiffness is not fitted. Enter it per ring in `setup`.
- The default ring and recipe are placeholders inside published ranges.
- Sources were read as automatic summaries. Check a number against the original before relying on it.
