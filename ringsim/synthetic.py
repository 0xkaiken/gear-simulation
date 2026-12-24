"""Made-up measurement files for testing the calibration: the model itself is run with known values that
the fit does not get to see, and gauge errors are added. Such files are marked and can never
turn a result into a calibrated one."""
import csv, io
from pathlib import Path
import numpy as np
from .geometry import Ring
from .measured import COLUMNS, GAUGE, new_ring
from .observe import DIAMETERS, FACES, face_edges, predict


def write_ring(folder, case, s, rng, noise=1.0, core=275.0, hard=650.0, bias=1.0):
    """Write one ring folder from a run summary s. bias scales every size change: a model error on purpose."""
    f = new_ring(folder, case, kind="synthetic"); ring = Ring(**case["ring"]); lim = float(case.get("hardness_limit_HV", 550)); rows = []
    nominal = dict(De=ring.De, A=ring.A, C=ring.C, Di=ring.Di, DL=ring.DL); g = lambda k: noise * GAUGE[k] * rng.standard_normal()
    def add(q, pos, a, start, change, kind): rows.append([q, pos, "" if a is None else a, "", f"{start + g(kind):.4f}", f"{start + change + g(kind):.4f}", "mm", ""])
    for n in DIAMETERS:
        if f"{n}/ur" in s:
            for pos in (("middle",) if n == "DL" else ("upper", "lower")):
                m = [dict(group=n, position=pos, angle=a) for a in (0, 45, 90, 135)]
                for q, v in zip(m, bias * predict(s, m)): add(f"diameter {n}", pos, q["angle"], nominal[n] + 0.05 * rng.standard_normal(), v, "diameter")
    for n in FACES:
        m = [dict(group=n, position=p, radius=r, angle=a) for p, r in zip(("inner", "outer"), face_edges(ring, n)) for a in range(0, 360, 45)]
        for q, v in zip(m, bias * predict(s, m)): add(f"face {n.split()[0]}", q["position"], q["angle"], 0.02 * rng.standard_normal(), v, "face")
    m = [dict(group="pins", position="", angle=a) for a in (0, 90)]
    for q, v in zip(m, bias * predict(s, m)): add("over pins", "", q["angle"], nominal[ring.gear_location] + 5, v, "pins")
    for n in ("root", "flank"):
        depth = predict(s, [dict(group=f"depth {n}", position="middle", angle=None)])[0]; w = 0.35      # smooth fall that crosses the limit at the depth
        shift = w * np.log((hard - core) / (lim - core) - 1)
        for d in (0.3, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8):
            rows.append([f"hardness {n}", "middle", "", d, "", f"{core + (hard - core) / (1 + np.exp((d - depth) / w + shift / w)) + 8 * noise * rng.standard_normal():.0f}", "HV", ""])
    b = io.StringIO(); w = csv.writer(b, delimiter=";", lineterminator="\n"); w.writerow(COLUMNS); w.writerows([[str(c).replace(".", ",") for c in r] for r in rows])
    (f / "measurements.csv").write_text("# MADE-UP DATA for testing. Not a measured ring.\n" + b.getvalue(), encoding="utf-8-sig"); return f
