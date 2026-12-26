"""What every calculation and every reported number rests on: standard, paper or our own assumption.

ITEMS covers the reported quantities. Entries for the solver and the calibration come from evidence_solver.json, in the same form.
Every reference was looked up before it was written here; "checked" says how much of it was read."""
import json
from pathlib import Path

GROUPS = ["Heating", "Phases and hardness", "Stress and distortion", "Reported gear values", "Reported values of the steel behind the gear", "Ranges and allowance", "Mesh and accuracy", "Calibration"]
BASIS = {"published": "Published method", "adapted": "Published, changed by us", "own assumption": "Own assumption"}
PRE = "free preview pages"; CAT = "catalogue page"
ISO18203 = dict(cite="ISO 18203:2016, Steel. Determination of the thickness of surface-hardened layers, 3.1 and 3.2 (replaced by the 2026 edition)", url="https://cdn.standards.iteh.ai/samples/61748/ab74a64bc9984dbaa3bcb83ec1615e93/ISO-18203-2016.pdf", checked=PRE)
ISO18203N = dict(cite="ISO 18203:2026, second edition", url="https://www.iso.org/standard/89021.html", checked=CAT)
ISO6507 = dict(cite="ISO 6507-1:2023, Metallic materials. Vickers hardness test, Part 1", url="https://www.iso.org/standard/83898.html", checked=CAT)
ISO1328 = dict(cite="ISO 1328-1:2013, Cylindrical gears. ISO system of flank tolerance classification, Part 1, 3.2 and 3.3", url="https://cdn.standards.iteh.ai/samples/45309/8a24a83984a54ebf8c82b6cacce453d4/ISO-1328-1-2013.pdf", checked=PRE)
ISO53 = dict(cite="ISO 53:1998, Cylindrical gears. Standard basic rack tooth profile, Table A.1", url="https://cdn.standards.iteh.ai/samples/22643/bc9977c6641d4a3b883221c74374c557/ISO-53-1998.pdf", checked=PRE)
ISO21771 = dict(cite="ISO 21771-1:2024, Cylindrical involute gears and gear pairs, Part 1: Concepts and geometry", url="https://committee.iso.org/standard/84949.html", checked=CAT)
ISO21771_2 = dict(cite="ISO 21771-2:2025, Cylindrical involute gears and gear pairs, Part 2: Calculation and measurement of tooth thickness and backlash", url="https://www.iso.org/standard/78378.html", checked="record only")
ISO12781 = dict(cite="ISO 12781-1:2011, Geometrical product specifications. Flatness, Part 1, 3.2.3", url="https://cdn.standards.iteh.ai/samples/53624/8530375d01094a6b87e8287843ab63c6/ISO-12781-1-2011.pdf", checked=PRE)
ISO12181 = dict(cite="ISO 12181-1:2011, Geometrical product specifications. Roundness, Part 1, 3.3 and 3.6", url="https://cdn.standards.iteh.ai/samples/53620/8707a715cd944f0f8d2454be731995bd/ISO-12181-1-2011.pdf", checked=PRE)
E112 = dict(cite="ASTM E112, Standard test methods for determining average grain size, Table 6 and Annex A1", url="https://mse.engin.umich.edu/internal/lab-modules/microscopy-and-microstructure-analysis/grain-size-determination", checked="copy on a university page")
NIST = dict(cite="Taylor and Kuyatt, NIST Technical Note 1297, sections 5 and 6", url="https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-6-expanded-uncertainty", checked="sections 5 and 6")
GUM = dict(cite="JCGM 100:2008, Guide to the expression of uncertainty in measurement (GUM)", url="https://bipm.org/documents/20126/2071204/JCGM_GUM-1.pdf", checked="record only")
ROACHE = dict(cite="Roache (1994), Perspective: A method for uniform reporting of grid refinement studies, Journal of Fluids Engineering", url="https://doi.org/10.1115/1.2910291", checked="record only")
NASA = dict(cite="NASA Glenn Research Center, Examining spatial (grid) convergence", url="https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html", checked="full text")
ISO683 = dict(cite="ISO 683-2:2016, Alloy steels for quenching and tempering", url="https://www.iso.org/standard/70643.html", checked=CAT)
G, B, R = GROUPS[3], GROUPS[4], GROUPS[5]


def item(group, what, formula, used_for, code, basis, sources, note=""): return dict(group=group, what=what, formula=formula, used_for=used_for, code=code, basis=basis, sources=sources, note=note)


ITEMS = [
    item(G, "Gear tooth shape", "addendum 1 m, dedendum 1.25 m, root fillet 0.38 m, pressure angle 20° (start values)", "Geometry of the gear, 3D view", "geometry.py", "published", [ISO53, ISO21771], "Start values are those of basic rack type A. All of them can be changed on the Design page."),
    item(G, "Hardened depth", "distance from the surface to the hardness limit, measured at right angles to the surface", "Depth at the root and on the flank, depth map", "solver.py", "adapted", [ISO18203, ISO18203N], "For surface hardening (SHD) the standard sets the limit at usually 0.80 times the minimum surface hardness. The program starts with 550 HV, which is the standard's limit for case hardening (CHD). Set the limit on your drawing's terms on the Design page. The 2026 text was not read."),
    item(G, "Hardened length", "length of the root surface at or above the hardness limit, straight line between two mesh layers", "Section along the gear, drawing, 3D view", "section.py: zone", "own assumption", [], "Our own definition: no standard's rule for the length was used. Each end is known to about the distance of the mesh layers."),
    item(G, "Hardness scale", "", "All hardness values", "metallurgy.py", "published", [ISO6507], "The values are calculated, not measured. The standard describes how a real part would be tested."),
    item(G, "Grain size number", "G = -3.2877 - 6.6439 log10(d in mm)", "Overheating warning", "metallurgy.py: astm", "adapted", [E112], "The standard's formula uses the mean intercept length. The program puts its calculated grain size in its place."),
    item(G, "Single pitch deviation", "f_p = max |f_pi|", "Result page, report", "measure.py: measure", "adapted", [ISO1328], "Only the change caused by hardening is given, less the mean change of all pitches. It is taken at the reference circle as the mean over the tooth length; the standard measures at one measuring diameter."),
    item(G, "Total pitch deviation", "largest minus smallest position error of the flanks over all teeth", "Result page, report", "measure.py: measure", "adapted", [ISO1328], "Same idea as F_p in the standard. Its exact definition is not in the preview pages we could read."),
    item(G, "Profile slope and lead slope", "straight line fitted to the change of the flank", "Result page, report", "measure.py: measure", "adapted", [ISO1328], "The evaluation lengths are our own: the profile runs from the tip to one module past the reference circle, the lead is fitted over the middle 80 % of the tooth. They differ from the standard's lengths, so do not compare them directly with a tolerance class."),
    item(G, "Tip and root diameter, mean tooth thickness", "mean change over all teeth; diameters through opposite points", "Result page, report", "measure.py: measure", "own assumption", [], "Plain geometry, not a measuring method of a standard."),
    item(G, "Dimension over or between two balls", "both balls touch the two flanks of their gap near the reference circle; tooth thickness calculated from the ball dimension", "Distortion tables, report", "measure.py: over_balls", "adapted", [ISO21771_2], "Only the change caused by hardening is given, in the middle of the tooth height. The program chooses the ball size. The standard's text was not read."),
    item(B, "Flatness", "largest minus smallest height above the least squares plane", "Distortion section", "measure.py: measure", "adapted", [ISO12781], "The plane is fitted with each point weighted by its area. The definition of the least squares plane is not in the preview pages we could read."),
    item(B, "Roundness", "peak to valley from the least squares circle, on the radius", "Distortion tables, report", "measure.py: roundness", "adapted", [ISO12181], "Unfiltered change of shape at each height; the largest value is given. The standard measures a real surface through a filter."),
    item(B, "Ovality", "largest minus smallest diameter", "Distortion tables, machining allowance", "measure.py: measure", "own assumption", [], "Measured across the diameter. The roundness of ISO 12181 is given beside it."),
    item(B, "Taper and axial warp", "difference between both ends, or between outer and inner edge", "Distortion section", "measure.py: measure", "own assumption", [], "Our own definitions, written beside each value."),
    item(B, "Shape of a sector gear", "radius of the back surface: least squares circle through its points; distance between the ends and height of the arc: from the same points", "Distortion section of a sector gear, solid model", "sector.py", "own assumption", [], "A sector gear is a separate arc-shaped part. It has no closed ring that holds its shape, so the hardened teeth can bend it open or closed. No standard for the distortion of sector gears was found. The change is given for the free part after hardening."),
    item(R, "Range for a sector gear", "coarse runs of the same design, plus the mesh part of an example sector gear", "Ranges of a sector gear", "ranges.py: add", "own assumption", [], "The error of the mesh comes from five runs of one example sector gear (module 14, 12 of 60 teeth, outside) and is carried over to other parts in per cent. It is about twice as large as for a full ring."),
    item(R, "90 % range of a result", "half width = square root of the sum of the squared parts", "All ranges on the pages and in the report", "ranges.py: add", "adapted", [NIST, GUM], "The parts are added as the guide describes. How far each input may vary is partly our own estimate, and the parts are treated as independent."),
    item(R, "Mesh part of the range", "f(0) = f1 + (f1 - f2) / (r^p - 1)", "Ranges, estimate for a very fine mesh", "ranges.py: mesh_error", "adapted", [ROACHE, NASA], "The order p = 2 is assumed, not measured. The correction comes from runs of the reference gear and is carried over to other gears in per cent."),
    item(R, "Machining allowance", "largest size change / 2 + ovality / 2 + taper / 4", "Machining allowance table", "ranges.py: allowance", "own assumption", [], "No standard was used. Check it against your own practice before cutting metal."),
    item("Phases and hardness", "Steel grades", "", "Choice of steel", "materials.json", "published", [ISO683], "Covers alloy grades such as 42CrMo4. The sources of the property values are listed below for the chosen steel."),
]


def items():
    """All entries in page order. Solver entries that name the same calculation replace ours."""
    f = Path(__file__).parent / "evidence_solver.json"; more = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    names = {q["what"].lower() for q in more}; out = more + [q for q in ITEMS if q["what"].lower() not in names]
    return sorted(out, key=lambda q: GROUPS.index(q["group"]) if q["group"] in GROUPS else 99)


def missing(): return not (Path(__file__).parent / "evidence_solver.json").exists()


def rows():
    """One row per entry and source, for tables, Excel and the PDF."""
    out = []
    for q in items():
        for s in q["sources"] or [dict(cite="None", url="", checked="")]:
            out.append({"Group": q["group"], "Calculation": q["what"], "Formula": q["formula"], "Used for": q["used_for"], "Basis": BASIS[q["basis"]], "Source": s["cite"], "Link": s["url"], "Read": s["checked"], "Remark": q["note"], "Code": q["code"]})
    return out
