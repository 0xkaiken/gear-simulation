"""Read and check measured rings. One folder per ring: case.json (ring, material, recipe, setup as run)
and measurements.csv. The CSV may use ; or , or tab, and decimal points or commas, so Excel files
saved in Turkish or English both work.

Everything is compared as after minus before, at 20 C, in mm. Hardened depth is read from the
hardness points with the limit in case.json."""
import csv, io, json
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from .geometry import Ring
from .observe import DIAMETERS, FACES, face_edges, level

COLUMNS = ("quantity", "position", "angle_deg", "depth_mm", "before", "after", "unit", "gauge_sd")
ALPHA_ROOM = 11.5e-6          # 1/K near room temperature, 42CrMo4, Lucefin technical card (EN 10083-3)
# Standard uncertainty of ONE reading when the file gives none. Assumed values, not from a gauge study.
GAUGE = {"diameter": 0.010, "face": 0.005, "pins": 0.010, "depth": 0.15}
LIMITS = {"diameter": 5.0, "face": 5.0, "pins": 5.0}          # mm, a larger change is taken for a typing error
COMPARE_ONLY = ("pitch single", "pitch total", "surface temperature")


@dataclass
class Measured:
    code: str
    case: dict
    rows: list = field(default_factory=list)      # dicts: group, position, angle, y, sd
    notes: list = field(default_factory=list)     # what was corrected or cannot be seen
    skipped: list = field(default_factory=list)   # rows left out and why
    extra: list = field(default_factory=list)     # read, but not used in the fit

    @property
    def synthetic(self): return self.case.get("data_kind", "") != "real"
    @property
    def y(self): return np.array([r["y"] for r in self.rows])
    @property
    def sd(self): return np.array([r["sd"] for r in self.rows])


def template(case):
    """Empty measurement table for this ring, ready for Excel."""
    ring = Ring(**case["ring"]); g = ring.gear_location; r = [["part temperature", "", "", "", "20", "20", "C", ""]]
    names = [g, "Di" if ring.internal else "De" if g == "A" else "A"]
    for n in names:
        for pos in ("upper", "lower"):
            r += [[f"diameter {n}", pos, a, "", "", "", "mm", ""] for a in (0, 45, 90, 135)]
    r += [["diameter DL", "middle", a, "", "", "", "mm", ""] for a in (0, 45, 90, 135)]
    for f in ("upper", "lower"):
        for pos in ("inner", "outer"):
            r += [[f"face {f}", pos, a, "", "", "", "mm", ""] for a in range(0, 360, 45)]
    r += [["over pins", "", a, "", "", "", "mm", ""] for a in (0, 90)]
    for n in ("root", "flank"):
        r += [[f"hardness {n}", "middle", "", d, "", "", "HV", ""] for d in (0.3, 1, 2, 3, 4, 5, 6, 8)]
    r += [["pitch single", "", "", "", "", "", "mm", ""], ["pitch total", "", "", "", "", "", "mm", ""]]
    head = ["# One file per ring. Leave a cell empty if it was not measured. Hardness goes in the 'after' column.",
            "# Angle 0 is the first hardened gap. Positions: upper and lower mean the drawing's upper and lower side, or give mm from the upper face.",
            "# Faces: dial reading, + = metal stands proud. Read an inner and an outer circle: one circle alone cannot show axial warp.",
            "# gauge_sd: standard uncertainty of one reading in the row's unit, if you know it."]
    b = io.StringIO(); w = csv.writer(b, delimiter=";", lineterminator="\n"); w.writerow(COLUMNS); w.writerows(r)
    return "\n".join(head) + "\n" + b.getvalue()


def new_ring(folder, case, kind="real"):
    """Write case.json and an empty measurements.csv for one ring. Never overwrites."""
    f = Path(folder); f.mkdir(parents=True, exist_ok=True); m, c = f / "measurements.csv", f / "case.json"
    if m.exists() or c.exists():
        raise FileExistsError(f"{f} already holds a ring.")
    c.write_text(json.dumps(dict(case, data_kind=kind), indent=2), encoding="utf-8"); m.write_text(template(case), encoding="utf-8-sig"); return f


def number(s):
    """Number with a decimal point or comma; None when empty."""
    s = str(s).strip().replace("\u2212", "-").replace(" ", "").replace("\u00a0", "")
    if not s:
        return None
    if "," in s and "." in s:                                        # the last sign is the decimal one
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    v = float(s.replace(",", "."))
    if not np.isfinite(v):
        raise ValueError("not a finite number")
    return v


def read_rows(path):
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1254")                                  # Excel in Turkish Windows
    lines = [(k + 1, l) for k, l in enumerate(text.splitlines()) if l.strip(" ;,\t") and not l.lstrip('" ').startswith("#")]
    if not lines:
        raise ValueError(f"{path} is empty.")
    d = max(";\t,", key=lines[0][1].count); head = [h.strip().lower() for h in next(csv.reader([lines[0][1]], delimiter=d))]
    miss = [c for c in COLUMNS[:7] if c not in head]
    if miss:
        raise ValueError(f"{path}: the first line lacks the column(s) {', '.join(miss)}.")
    return [(n, dict(zip(head, next(csv.reader([l], delimiter=d))))) for n, l in lines[1:]]


def _group(q):
    w = q.lower().split(); up = {d.lower(): d for d in DIAMETERS}
    if len(w) == 2 and w[0] == "diameter" and w[1] in up: return up[w[1]], "diameter"
    if len(w) == 2 and w[0] == "face" and w[1] in ("upper", "lower"): return f"{w[1]} face", "face"
    if q.lower() == "over pins": return "pins", "pins"
    if len(w) == 2 and w[0] in ("hardness", "depth") and w[1] in ("root", "flank"): return f"depth {w[1]}", w[0]
    if q.lower() in COMPARE_ONLY or q.lower() == "part temperature": return q.lower(), "extra"
    return None, None


def load(folder):
    """Read, check and convert one ring. Raises ValueError when nothing usable is left."""
    f = Path(folder); case = json.loads((f / "case.json").read_text(encoding="utf-8")); ring = Ring(**case["ring"]); m = Measured(f.name, case)
    nominal = dict(De=ring.De, A=ring.A, C=ring.C, Di=ring.Di, DL=ring.DL); lim = float(case.get("hardness_limit_HV", 550)); part = [20.0, 20.0]
    todo, hard, seen = [], {}, set()
    for n, r in read_rows(f / "measurements.csv"):
        q = (r.get("quantity") or "").strip(); g, kind = _group(q); bad = lambda why: m.skipped.append(f"line {n}, {q}: {why}")
        if g is None:
            bad("unknown quantity"); continue
        try:
            before, after, ang, dep, sd = (number(r.get(k) or "") for k in ("before", "after", "angle_deg", "depth_mm", "gauge_sd"))
        except ValueError:
            bad("a cell is not a number"); continue
        unit = (r.get("unit") or "").strip().lower().replace("\u00b5", "u").replace("\u03bc", "u").replace("\u00b0", "")
        pos = (r.get("position") or "").strip().lower().replace(",", ".")
        if before is None and after is None:
            continue                                                 # an empty template row
        if kind == "extra":
            if q.lower() == "part temperature":
                part = [20.0 if v is None else v for v in (before, after)]
                if not all(0 <= t <= 60 for t in part):
                    raise ValueError(f"{f.name}: part temperature {part} C is outside 0 to 60 C.")
            else:
                m.extra.append((q, before, after))
            continue
        if kind == "hardness":
            if unit not in ("hv", ""): bad(f"unit {unit!r}, HV expected"); continue
            if after is None or dep is None or not 0 <= dep <= 50 or not 100 <= after <= 1000: bad("needs a depth of 0 to 50 mm and 100 to 1000 HV in 'after'"); continue
            hard.setdefault((g, pos or "middle"), []).append((dep, after)); continue
        scale = {"mm": 1.0, "": 1.0, "um": 1e-3}.get(unit)
        if scale is None: bad(f"unit {unit!r}, mm or um expected"); continue
        sd1 = GAUGE[kind] if sd is None else sd * scale
        if not sd1 > 0: bad("gauge_sd must be above 0"); continue
        if kind == "depth":
            if after is None or not 0 < after * scale < 50: bad("depth must be 0 to 50 mm, in 'after'"); continue
            m.rows.append(dict(group=g, position=pos or "middle", angle=None, y=after * scale, sd=sd1)); continue
        if before is None or after is None: bad("needs both a before and an after value"); continue
        before, after = before * scale, after * scale
        if ang is None and kind == "face" or ang is not None and not -360 <= ang <= 720: bad("needs an angle in degrees"); continue
        try:
            ok = pos in ("", "upper", "lower", "middle") if kind == "diameter" else pos in ("inner", "outer") if kind == "face" else True
            ok or float(pos)
        except ValueError:
            bad(f"position {pos!r} not understood"); continue
        if kind == "diameter" and abs(before - nominal[g]) > 0.02 * nominal[g]: bad(f"before value {before:g} mm is far from {nominal[g]:g} mm in case.json"); continue
        if abs(after - before) > LIMITS[kind]: bad(f"change of {after - before:+.2f} mm is too large to be real"); continue
        key = (g, pos, None if ang is None else round(ang % 360, 3))
        if key in seen: bad("the same place is listed twice; the first one is used"); continue
        seen.add(key); todo.append((n, kind, dict(group=g, position=pos or "middle", angle=ang, sd=sd1 * 2**0.5), before, after))
    if part != [20.0, 20.0]:
        m.notes.append(f"Sizes corrected from {part[0]:g} C before and {part[1]:g} C after to 20 C.")
    c = [1 + ALPHA_ROOM * (t - 20) for t in part]
    for n, kind, row, before, after in todo:
        row["y"] = after - before if kind == "face" else after / c[1] - before / c[0]; m.rows.append(row)
    for (g, pos), p in hard.items():
        d = shd(p, lim)
        if isinstance(d, str): m.skipped.append(f"{g} at {pos}: {d}")
        else: m.rows.append(dict(group=g, position=pos, angle=None, y=d[0], sd=d[1]))
    for face in FACES:                                               # rigid tilt and height carry no information
        i = [k for k, r in enumerate(m.rows) if r["group"] == face]
        if i and len(i) < 6:
            m.skipped.append(f"{face}: {len(i)} readings, at least 6 are needed for levelling"); m.rows = [r for r in m.rows if r["group"] != face]; continue
        if i and len({m.rows[k]["position"] for k in i}) < 2:
            m.notes.append(f"{face}: readings on one circle only, so axial warp cannot be seen.")
    _level_faces(m, ring); _odd_ones(m)
    if not m.rows:
        raise ValueError(f"{f.name}: no usable measurement. " + "; ".join(m.skipped[:5]))
    return m


def _level_faces(m, ring):
    for face in FACES:
        i = [k for k, r in enumerate(m.rows) if r["group"] == face]
        for k in i:
            q = m.rows[k]["position"]; m.rows[k]["radius"] = float(dict(zip(("inner", "outer"), face_edges(ring, face))).get(q) or q)
        if i:
            v = level(np.array([m.rows[k]["angle"] for k in i]), np.array([m.rows[k]["radius"] for k in i]), np.array([m.rows[k]["y"] for k in i]))
            for k, x in zip(i, v): m.rows[k]["y"] = float(x)


def _odd_ones(m):
    """Point out single diameter readings that disagree with their neighbours; they stay in unless far off."""
    out = []
    for g in DIAMETERS + ("pins",):
        for pos in {r["position"] for r in m.rows if r["group"] == g}:
            i = [k for k, r in enumerate(m.rows) if r["group"] == g and r["position"] == pos]
            if len(i) < 4: continue
            y = np.array([m.rows[k]["y"] for k in i]); d = np.abs(y - np.median(y)); s = max(1.483 * np.median(d), m.rows[i[0]]["sd"], 0.01)
            for k, e in zip(i, d):
                if e > 8 * s: out.append(k); m.skipped.append(f"{g} at {pos}, {m.rows[k]['angle']} degrees: change {m.rows[k]['y']:+.3f} mm disagrees with the other angles (median {np.median(y):+.3f} mm)")
    m.rows = [r for k, r in enumerate(m.rows) if k not in out]


def shd(points, limit):
    """Hardened depth and its standard uncertainty from (depth, HV) points, or a reason why not."""
    p = np.array(sorted(points)); d, h = p[:, 0], p[:, 1]
    if len(p) < 3: return "fewer than 3 hardness points"
    if h[0] < limit: return f"hardness starts below {limit:.0f} HV"
    b = np.where(h < limit)[0]
    if not len(b): return f"hardness never falls to {limit:.0f} HV; measure deeper"
    i = b[0]; gap = d[i] - d[i-1]
    return float(d[i-1] + (h[i-1] - limit) / (h[i-1] - h[i]) * gap), float(np.hypot(GAUGE["depth"], 0.25 * gap))


def load_all(folder):
    """All rings below a folder, in name order."""
    f = Path(folder); d = sorted(p.parent for p in f.glob("*/measurements.csv"))
    if not d: raise ValueError(f"No ring folders with a measurements.csv in {f}.")
    return [load(p) for p in d]
