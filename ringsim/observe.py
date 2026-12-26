"""What a gauge would read on the calculated ring.

summary(o)     keeps the few fields of a run that measurements can be compared with (small, saved to disk)
predict(s, m)  gives the calculated value for every row of a measurement table
Angles are in degrees from the first hardened gap, positions in mm from the drawing's upper face."""
import numpy as np
from .measure import flank_lines, surfaces, table
from .solver import shd_along

DIAMETERS = ("De", "A", "C", "Di", "DL")
FACES = ("upper face", "lower face")
GROUPS = DIAMETERS + FACES + ("pins", "depth root", "depth flank")


def summary(o, limit=550.0):
    """Compact arrays of one run_distortion result, lengths in mm."""
    gm, ring, U = o["model"].gm, o["ring"], o["u"] * 1e3; S = surfaces(gm, ring); z = len(U); s = {"teeth": np.array(z)}; arc = ring.gear_location == "arc"      # a sector gear has no measurement table yet
    for n in () if arc else DIAMETERS:
        if n not in S:
            continue
        i, w = S[n]; lay = gm.layer[i]; k = np.unique(lay); s[f"{n}/z"] = gm.z[k] * 1e3
        s[f"{n}/ur"] = np.stack([U[:, i[lay == q], 0] @ (w[lay == q] / w[lay == q].sum()) for q in k], 1)
        s[f"{n}/size"] = np.array(2e3 * np.hypot(*gm.p[:2, i]).mean())
    for n, sign in () if arc else zip(FACES, (-1, 1)):                # + = metal stands proud of the face
        i, w = S[n]; r = np.hypot(*gm.p[:2, i]) * 1e3; e = np.linspace(r.min(), r.max() + 1e-9, 13)
        b = np.digitize(r, e) - 1; q = [k for k in range(12) if w[b == k].sum() > 0]
        s[f"{n}/r"] = np.array([r[b == k] @ w[b == k] / w[b == k].sum() for k in q])
        s[f"{n}/uz"] = sign * np.stack([U[:, i[b == k], 2] @ (w[b == k] / w[b == k].sum()) for k in q], 1)
    if not arc: s["pins"] = pin_shift(gm, ring, U)
    zz, d = shd_along(o["heat2"], limit); s["depth/z"] = zz; s["depth/root"], s["depth/flank"] = d["root"], d["flank"]
    rows = table(o["measures"]); s["table/names"] = np.array([r[0] for r in rows]); s["table/values"] = np.array([r[1] for r in rows])
    p = o["gap2"]["state"].peeq.max(); s["peeq"] = np.array(p); s["warnings"] = np.array(o["warnings"], dtype=str); return s


def pin_shift(gm, ring, U):
    """Radial move of a pin or ball that touches both flanks of a gap at the pitch circle, by gap."""
    F, _ = flank_lines(gm, ring); d = {}
    for side, (nod, r, nv) in F.items():
        o = np.argsort(r); at = lambda q: np.interp(ring.r_pitch, r[o], q[o])
        full = (U[:, nod, 0] * nv[:, 0] + U[:, nod, 1] * nv[:, 1]).mean(1)       # growth normal to the flank, mean over height
        d[side] = np.array([at(q) for q in full]); nr = at(nv[:, 0])
    # gap p lies between the right flank of tooth p-1 and the left flank of tooth p
    return (np.roll(d["right"], 1) + d["left"]) / (2 * nr)


def _around(v, deg, first):
    """Periodic linear interpolation of one value per pitch; `first` is the angle of entry 0 in pitches."""
    n = len(v); x = np.asarray(deg, float) / 360 * n - first; i = np.floor(x).astype(int); f = x - i
    return (1 - f) * v[i % n] + f * v[(i + 1) % n]


def _at(x, v, q):
    """Linear interpolation along the last axis."""
    return np.array([np.interp(q, x, row) for row in np.atleast_2d(v)])


def level(angle, radius, v):
    """Reading minus the best plane through all readings of a face: what is left after levelling the ring."""
    a = np.radians(angle); A = np.c_[np.ones(len(v)), radius * np.sin(a), radius * np.cos(a)]
    return v - A @ np.linalg.lstsq(A, v, rcond=None)[0]


def place(s, group, position):
    """Turn 'upper', 'lower', 'middle' or a number into mm along the measured surface."""
    z = s["depth/z"] if group.startswith("depth") else s[f"{group}/z"]
    if position in ("upper", "lower", "middle", ""):
        return {"upper": z[0], "lower": z[-1]}.get(position, 0.5 * (z[0] + z[-1]))
    return float(np.clip(float(position), z[0], z[-1]))


def face_edges(ring, face):
    """Radii (mm) that 'inner' and 'outer' stand for on a face: solid metal, not the teeth."""
    b = ring.DL / 2; lower = face == "lower face"
    if ring.gear_location == "C":
        return (ring.Di / 2 if lower else ring.r_root), b
    if ring.gear_location == "A":
        return b, (ring.r_root if lower else ring.De / 2)
    return b, (ring.A / 2 if lower else ring.r_root)


def predict(s, rows):
    """rows: list of dicts with group, position, angle (faces also radius). Returns the calculated change (or depth) in mm."""
    out = np.full(len(rows), np.nan); z = int(s["teeth"])
    for k, m in enumerate(rows):
        g = m["group"]
        if g in DIAMETERS:
            if f"{g}/ur" not in s:
                raise ValueError(f"This ring has no diameter {g} in the model.")
            v = _at(s[f"{g}/z"], s[f"{g}/ur"], place(s, g, m["position"])); a = m["angle"]
            out[k] = 2 * v.mean() if a is None else _around(v, a, .5) + _around(v, a + 180, .5)
        elif g == "pins":
            v = s["pins"]; a = m["angle"]; out[k] = 2 * v.mean() if a is None else _around(v, a, 0) + _around(v, a + 180, 0)
        elif g.startswith("depth"):
            out[k] = np.interp(place(s, g, m["position"]), s["depth/z"], s["depth/" + g.split()[1]])
        elif g in FACES:
            out[k] = _around(_at(s[f"{g}/r"], s[f"{g}/uz"], m["radius"]), m["angle"], .5)
        else:
            raise ValueError(f"Unknown quantity {g!r}")
    for f in FACES:                                                  # faces are compared after levelling
        i = [k for k, m in enumerate(rows) if m["group"] == f]
        if i:
            out[i] = level(np.array([rows[k]["angle"] for k in i]), np.array([rows[k]["radius"] for k in i]), out[i])
    return out
