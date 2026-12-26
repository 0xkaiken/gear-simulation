"""Range of every dimensional result.

Two parts:
1. Inputs: how far the uncertain model values and settings move the result (90 %), from coarse runs of this very design
   when they were made, otherwise taken over in per cent from the reference ring.
2. Mesh: five runs of the reference ring show how far each result on mesh h is from the value of an infinitely fine mesh, and how
   much the runs scatter. The range sits around that fine-mesh estimate; the scatter is an independent error. Both are shares of the
   result, so on other rings they are estimates.
Sector gears have a mesh series of their own (reference_sector.json).
With a calibration, its own error on rings left out of the fit replaces the first part, and the mesh part is already inside it."""
import json
import numpy as np
from pathlib import Path

from ringsim import __version__

REF = json.loads((Path(__file__).parent / "reference.json").read_text(encoding="utf-8"))
REF_S = json.loads((Path(__file__).parent / "reference_sector.json").read_text(encoding="utf-8"))
SAME = {"0.6.0", "0.7.0", "0.8.0"}                               # solvers that give the same mesh and the same numbers on the reference ring
CHECKED = REF["solver"] == __version__ or {REF["solver"], __version__} <= SAME                    # False until the mesh series has been repeated with this solver
NOTE = "" if CHECKED else f" The mesh error of solver {__version__} is still being checked; the value used here was measured with version {REF['solver']}."


def generic(name):
    """The same quantity on another gear position: tooth tips are C, De or A; the plain side is Di, De or A."""
    head, _, tail = name.partition(":")
    if name.startswith(("Root", "DL,", "Flat", "Axial", "Prof", "Lead", "Sing", "Total", "Tooth", "Ball")): return name
    return ("C, tooth-tip diameter of the bore gear:" if "tooth-tip" in head else "side:") + tail


def _find(table, name, loc):
    tip = {"C": "C,", "De": "De,", "A": "A,"}[loc]
    k = name if name in table and loc == "C" else ("C, tooth-tip diameter of the bore gear:" if name.startswith(tip) else "Di, flange inner diameter:") + name.partition(":")[2] if ": " in name and name[:2] in ("C,", "De", "A,", "Di") else name
    if k in table: return table[k]
    # quantities that the mesh series did not record take the shares of the closest one it did record
    if k.endswith(": roundness deviation"): return _find(table, name.replace("roundness deviation", "ovality"), loc)
    if k.startswith("Ball dimension"): return table.get("Root diameter of the gear: " + ("ovality" if k.endswith("range") else "mean change"))


def mesh_error(name, h, loc="C"):
    """(correction, scatter): share to add to a result of mesh h for an infinitely fine mesh, and its 90 % half width."""
    m = REF_S["mesh"].get(name) if loc is None else _find(REF["mesh"], name, loc)      # loc None: a sector gear
    if not m: return 0.0, 0.0
    v = sorted((float(k) ** 2, q["correction"], q["scatter"]) for k, q in m.items()); x, c, s = zip(*v)
    if h * h < x[0]: return c[0] * h * h / x[0], s[0]
    return float(np.interp(h * h, x, c)), float(np.interp(h * h, x, s))


NAMES = {"C, ": "Shoulder diameter", "De, ": "Shoulder diameter", "A, ": "Body diameter", "Di, ": "Shoulder diameter", "DL, ": "Raceway diameter (DL)", "Root d": "Tooth root diameter", "Tooth t": "Tooth thickness"}
GEAR = ("Root", "Tooth", "Ball", "Prof", "Lead", "Sing", "Total")


def describe(name, loc):
    """(name on the page, "gear" or "body"). The body is not heat treated; it only follows the teeth."""
    head, _, tail = name.partition(":"); tail = tail.strip(); tip = name.startswith(loc + ", ")
    t = "Tooth tip diameter" if tip else next((v for k, v in NAMES.items() if name.startswith(k)), head).replace("upper face", "face at the scan start").replace("lower face", "face at the scan end")
    return t + ("" if tail in ("", "mean change") else ", " + tail), "gear" if tip or name.startswith(GEAR) else "body"


SECTOR = ("Back surface: radius", "Chord", "Height of the arc", "Flatness", "Twist", "Tip circle to back surface: mean", "Root circle to back surface: mean", "Length of the tooth row", "Tooth thickness at the pitch circle")


def describe_sector(name):
    """Like describe, for a sector gear."""
    t = name.replace("upper face", "face at the scan start").replace("lower face", "face at the scan end").replace(": mean change", "").replace(": ", ", "); q = name.lower()
    return t[:1].upper() + t[1:], "gear" if any(k in q for k in ("tooth", "tip circle", "root circle", "pitch", "profile", "lead", "flank", "ball")) else "body"


def about(case, src):
    """What the ranges of this run hold, in one or two sentences."""
    s = f"90 % range of uncertain inputs from {src}"
    if "sector" in case: return s + ", plus the error of the mesh. That error was measured on one example sector gear and is an estimate for other parts"
    return s + ", plus the error of the mesh"


def note(case):
    if "sector" in case: return "" if REF_S["solver"] == __version__ else NOTE.replace(REF["solver"], REF_S["solver"])
    return NOTE


def main(rows, part=None):
    """The rows worth a chart: mean size changes, flatness and warp."""
    if rows and rows[0].get("sector"): return [q for q in rows if part in (None, q["part"]) and q["name"].startswith(SECTOR)]
    return [q for q in rows if (q["name"].endswith("mean change") or q["name"].startswith(("Flat", "Axial"))) and part in (None, q["part"])]


def add(run):
    """Rows of a run with lo and hi; also says where the range comes from."""
    r, c = run["res"], run["case"]; sector = "sector" in c; loc = None if sector else c["ring"]["gear_location"]; h = c["ring_mesh"]["h"]; cal = bool(c.get("calibration")); half = r.get("half_range"); out = []
    for i, q in enumerate(r["rows"]):
        v = q["value"]; corr, sc = (0.0, 0.0) if cal else mesh_error(q["name"], h, loc); fine = v * (1 + corr)
        if half: w = half[i] * (min(max(1 + mesh_error(q["name"], 4.0, None)[0], 1.0), 1.5) / (1 + corr) if sector else 1.0)      # a sector gear answers more weakly on the coarse mesh of these runs
        else: w = abs(v) * ((None if sector else _find(REF["relative"], q["name"], loc)) or 0.35)
        w = (1 + corr) * (w*w + (sc * v) ** 2) ** .5; lo, hi = min(v, fine - w), max(v, fine + w)
        if any(k in q["name"] for k in ("ovality", "Flatness", "range", "deviation", "Lead range")): lo = max(lo, 0.0)     # peak to valley is never negative
        lab, part = describe_sector(q["name"]) if sector else describe(q["name"], loc); note = q["note"].replace("lower end minus upper end", "scan end minus scan start").replace("downwards in the drawing", "towards the scan end").replace("upper face", "face at the scan start"); out.append(dict(q, lo=lo, hi=hi, fine=fine, label=lab, part=part, note=note, sector=sector))
    src = "calibration on measured parts" if cal and c["calibration"].get("data_kind") == "real" else "calibration on made-up parts" if cal else "coarse runs of this design" if half else "an assumed 35 % of each value (this design's own range was not calculated)" if sector else "the reference gear, in per cent (this design's own range was not calculated)"
    return out, src


def rule(case):
    """How the allowance is worked out, in words."""
    if "sector" in case: return "Back surface: the largest change of the height of the arc, plus the deviation from its new circle. Teeth: the largest mean change, plus half of the largest range along the part. Faces: the largest flatness error."
    return "Diameters, per side: half of the largest size change, plus half of the largest ovality, plus a quarter of the largest taper. Faces: the largest flatness error."


def allowance(rows, margin=1.0):
    """Stock to leave for finishing: diameters per side = largest size change / 2 + half the ovality; faces = largest flatness error."""
    by = {q["name"]: q for q in rows}; out = []
    if rows and rows[0].get("sector"):
        big = lambda n: max(abs(by[n]["lo"]), abs(by[n]["hi"])); b, r = "Back surface: deviation from its new circle", "Height of the arc"; out.append(dict(place="Back surface", stock=margin * (big(r) + big(b)), side="on the surface", size=by[r]["value"], taper=None))
        for n, t in (("Tip circle", "Tooth tips"), ("Root circle", "Tooth root")): a, c = f"{n} to back surface: mean change", f"{n} to back surface: range"; out.append(dict(place=t + ", measured from the back surface", stock=margin * (big(a) + big(c) / 2), side="on the surface", size=by[a]["value"], taper=None))
    for n, q in by.items():
        if n.endswith(": mean change") and not q.get("sector") and "Tooth thickness" not in n and "Root" not in n:
            o = by.get(n.replace("mean change", "ovality"), dict(hi=0)); t = by.get(n.replace("mean change", "taper"), dict(lo=0, hi=0)); big = max(abs(q["lo"]), abs(q["hi"])); tp = max(abs(t["lo"]), abs(t["hi"]))
            out.append(dict(place=q["label"], stock=margin * (big / 2 + o["hi"] / 2 + tp / 4), side="per side", size=q["value"], taper=t.get("value", 0)))
        if n.startswith("Flatness"): out.append(dict(place=q["label"].replace("Flatness of the ", "").capitalize(), stock=margin * q["hi"], side="on the face", size=q["value"], taper=None))
    return out
