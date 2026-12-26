"""Read the gear's values from a solid model, given as triangles in mm (from SLDPRT or STEP through SOLIDWORKS, or an STL file).

The part is cut at right angles to its axis. The number of teeth comes from the repetition around the circle, module and pressure
angle from the involute fitted to the measured flank, all other sizes from the cuts. What can't be read stays None."""
import numpy as np
from scipy.optimize import minimize_scalar

MODULES = (1, 1.125, 1.25, 1.375, 1.5, 1.75, 2, 2.25, 2.5, 2.75, 3, 3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7, 8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 25, 28, 32, 36, 40)      # ISO 54:1996
ANGLES = (20.0, 14.5, 15.0, 17.5, 22.5, 25.0, 30.0)
RAYS = 14400
inv = lambda a: np.tan(a) - a


def stl(b):
    """Triangles of an STL file, text or binary."""
    n = int.from_bytes(b[80:84], "little") if len(b) > 84 else -1
    if len(b) == 84 + 50 * n: return np.frombuffer(b, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), n, 84)["v"].astype(float)
    v = [q.split()[1:4] for q in b.decode("ascii", "replace").splitlines() if q.strip().startswith("vertex")]
    if not v or len(v) % 3: raise ValueError("This is not a readable STL file.")
    return np.array(v, float).reshape(-1, 3, 3)


def upright(V):
    """Turn the part so that its axis is z, starts at z = 0 and runs through the origin."""
    c = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]); A = np.linalg.norm(c, axis=1); V, c, A = V[A > 1e-12], c[A > 1e-12], A[A > 1e-12]; n = c / A[:, None]
    u, i = np.unique(np.round(n * np.where((n[:, :1] < 0) | ((n[:, :1] == 0) & (n[:, 1:2] < 0)), -1, 1), 3), axis=0, return_inverse=True); big = np.argsort(-np.bincount(i.ravel(), A))[:12]      # the flat ends are the largest flat faces or among them
    def fits(k): q = np.abs(n @ (e := n[np.where(i.ravel() == k, A, 0).argmax()])); return A[(q > .9999) | (q < 2e-3)].sum(), e
    ax = max((fits(k) for k in big), key=lambda q: q[0])[1]      # every face of a gear with straight teeth is parallel or square to the axis
    ax = ax * np.sign(ax[np.abs(ax).argmax()]); e = np.eye(3)[np.abs(ax).argmin()]; x = np.cross(e, ax); x /= np.linalg.norm(x); R = np.stack([x, np.cross(ax, x), ax])
    V = V @ R.T; o = V.reshape(-1, 3).mean(0); W = V - o; vol = np.einsum("ij,ij->i", W[:, 0], np.cross(W[:, 1], W[:, 2])); mid = (vol[:, None] * W.sum(1) / 4).sum(0) / vol.sum() + o
    n, A = n @ R.T, A * (np.abs(n @ ax) < 1e-3); c = mid[:2]; N = np.c_[n[:, 1], -n[:, 0]]; d = np.einsum("ij,ikj->ik", N, V[..., :2]); d = (d.max(1) + d.min(1)) / 2      # a gear with teeth on one side has its centre of mass off the axis: the normals of the round sides all meet on it
    g = np.random.default_rng(1); q = np.flatnonzero(A > 0); i, j = g.choice(q, (2, 600), p=A[q] / A[q].sum()); k = N[i, 0] * N[j, 1] - N[i, 1] * N[j, 0]; i, j, k = i[abs(k) > .02], j[abs(k) > .02], k[abs(k) > .02]; tol = 2e-4 * np.ptp(V[..., 0]) + .02
    C = np.c_[c, np.stack([d[i] * N[j, 1] - d[j] * N[i, 1], N[i, 0] * d[j] - N[j, 0] * d[i]]) / k].T; c = max(C, key=lambda c: A[q][np.abs(N[q] @ c - d[q]) < tol].sum())
    for _ in range(12): e = np.abs(N @ c - d); w = A / (e ** 2 + tol ** 2); c = np.linalg.lstsq((N * w[:, None]).T @ N, N.T @ (w * d), rcond=None)[0]
    if np.isfinite(c).all(): mid = np.r_[c, mid[2]]
    return V - [mid[0], mid[1], V[..., 2].min()], abs(vol.sum()) / 6


def cut(V, z):
    """Pieces of line (n, 2, 2) where the plane at height z meets the part."""
    s = V[..., 2] - z; V = V[(s.min(1) < 0) & (s.max(1) >= 0)]; s = V[..., 2] - z; P = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        on = (s[:, i] < 0) != (s[:, j] < 0); t = s[:, i] / np.where(on, s[:, i] - s[:, j], 1); P.append(np.where(on[:, None], V[:, i, :2] + t[:, None] * (V[:, j, :2] - V[:, i, :2]), np.nan))
    P = np.stack(P, 1); k = np.argsort(np.isnan(P[..., 0]), axis=1, kind="stable")[:, :2]; return np.take_along_axis(P, k[..., None], 1)


def edges(L):
    """Smallest and largest radius of the cut on RAYS rays from the axis."""
    a = np.arctan2(L[..., 1], L[..., 0]); d = (a[:, 1] - a[:, 0] + np.pi) % (2 * np.pi) - np.pi; st = 2 * np.pi / RAYS; lo, hi = np.full(RAYS, np.inf), np.zeros(RAYS)
    p, q = np.where(d[:, None] >= 0, L[:, 0], L[:, 1]), np.where(d[:, None] >= 0, L[:, 1], L[:, 0]); a = np.where(d >= 0, a[:, 0], a[:, 1]); d = np.abs(d); n0 = np.ceil(a / st - .5).astype(int); m = np.floor((a + d) / st - .5).astype(int) - n0 + 1; i = np.repeat(np.arange(len(L)), np.maximum(m, 0)); k = n0[i] + np.arange(len(i)) - np.repeat(np.cumsum(np.maximum(m, 0)) - np.maximum(m, 0), np.maximum(m, 0))
    t = (k + .5) * st; e = np.c_[np.cos(t), np.sin(t)]; u = q[i] - p[i]; den = e[:, 0] * u[:, 1] - e[:, 1] * u[:, 0]; r = (p[i, 0] * u[:, 1] - p[i, 1] * u[:, 0]) / np.where(np.abs(den) < 1e-12, np.nan, den); ok = np.isfinite(r); np.minimum.at(lo, k[ok] % RAYS, r[ok]); np.maximum.at(hi, k[ok] % RAYS, r[ok]); return lo, hi


def teeth(r):
    """(number, height, phase, None) of the repetition in a radius around the circle, or what sector finds."""
    if not np.isfinite(r).all() or r.min() <= 0: return sector(r)
    h = np.percentile(r, 97) - np.percentile(r, 3); f = np.abs(np.fft.rfft(r - r.mean())); f[:6] = 0; z = int(f[:RAYS // 8].argmax())
    for d in (2, 3):                                      # a lower number that also repeats is the real one
        if z % d == 0 and f[z // d] > .25 * f[z]: z //= d
    whole = np.sqrt((f[z::z] ** 2).sum() / max((f ** 2).sum(), 1e-30)); return (z, h, np.angle(np.fft.rfft(r)[z]) - z * np.pi / RAYS, None) if z >= 8 and whole > .9 and h > .002 * r.mean() else sector(r)


def sector(r):
    """Like teeth, for teeth on part of the circle. The last value describes the sector: number of teeth, angles of its first and last flank, largest
    radius of the smooth part as seen by most rays (None if there is none), and the angles at which a separate piece starts and ends."""
    full = np.isfinite(r) & (r > 0); st = 2 * np.pi / RAYS
    if full.sum() < RAYS / 60: return None
    ends = None; k0 = 0
    if not full.all():                                    # a separate piece: begin in the empty space
        off = np.flatnonzero(full & ~np.roll(full, 1)); last = np.flatnonzero(full & ~np.roll(full, -1))
        if len(off) != 1: return None
        k0 = off[0]; ends = (0.0, ((last[0] - off[0]) % RAYS + 1) * st)
    q = np.roll(r, -k0); q = q[:int(round(ends[1] / st))] if ends else q; lo, hi = np.percentile(q, .3), np.percentile(q, 99.7); h = hi - lo; mid = (lo + hi) / 2
    if h < .002 * mid: return None
    if ends is None:                                      # begin in the middle of the longest stretch without a flank
        c = np.flatnonzero((q > mid) != (np.roll(q, 1) > mid))
        if len(c) < 6: return None
        g = np.diff(np.r_[c, c[0] + RAYS]); s = int(g.argmax()); k0 = int(c[s] + g[s] // 2) % RAYS; q = np.roll(r, -k0)
    up = q > mid; i = np.flatnonzero(up[1:] != up[:-1]); x = (i + (mid - q[i]) / (q[i + 1] - q[i]) + .5) * st; rise = up[i + 1]      # flanks: angle and direction
    a, b = x[rise], x[~rise]
    if min(len(a), len(b)) < 3: return None
    d = np.r_[np.diff(a), np.diff(b)]; per = np.median(d)
    if np.abs(d - per).max() > .03 * per: return None
    per = float(np.mean([np.polyfit(np.arange(len(v)), v, 1)[0] for v in (a, b)])); z = 2 * np.pi / per
    if z < 8 or abs(z - round(z)) > .12: return None
    z = round(z); top = np.array([(u + b[b > u][0]) / 2 for u in a if (b > u).any() and b[b > u][0] - u < per]); at = float(np.angle(np.exp(1j * z * top).mean()) / z)
    if ends is None and len(x) >= 2 * z: return None      # all the way round, but not a gear
    rest = np.r_[q[:max(int(x[0] / st) - int(.6 * per / st), 0)], q[int(x[-1] / st) + int(.6 * per / st):]]; smooth = float(np.median(rest)) if len(rest) > .5 * per / st else None
    return z, h, -z * (at + k0 * st), dict(rise=len(a), fall=len(b), first=bool(rise[0]), start=k0 * st, x0=float(x[0]), x1=float(x[-1]), smooth=smooth, ends=ends)


def circle(r):
    """Radius of a round side. The corners of the triangles lie on the circle and their edges inside it, by half a millimetre and more in a coarse STL
    file, so the radius at the corners counts: the middle one of the local peaks near the middle value."""
    r = r[np.isfinite(r)]
    if not len(r): return float("nan")
    m = np.median(r); q = r[(r >= np.roll(r, 1)) & (r >= np.roll(r, -1)) & (np.abs(r - m) < .007 * abs(m) + .02)]; return float(np.median(q)) if len(q) else float(m)


def neat(v):
    """Circles come from flat triangles and are a few thousandths off: take the tenth when it is that near."""
    return round(v, 1) if abs(v - round(v, 1)) < .008 else round(v, 3)


def read(V):
    """Values of the page's gear and a sentence on where each comes from: ({name: value or None}, {name: text}, [remarks])."""
    V, vol = upright(np.asarray(V, float)); H = V[..., 2].max(); n = np.cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]); A = np.linalg.norm(n, axis=1) / 2; flat = np.abs(n[:, 2]) > 1.9999 * A; h = np.round(V[flat].mean(1)[:, 2], 2); lev = [k for k in np.unique(h) if A[flat][h == k].sum() > 1e-3 * A.sum()]
    lev = np.unique(np.r_[0, lev, H]); lev = lev[np.r_[True, np.diff(lev) > .3]]; lev[-1] = H; got, why, say = {}, {}, []; slabs = []
    for a, b in zip(lev[:-1], lev[1:]):
        lo, hi = edges(cut(V, .5 * (a + b) + 1e-4 * (b - a))); slabs.append(dict(a=a, b=b, lo=lo, hi=hi, inner=teeth(lo), outer=teeth(hi)))
    cand = [(s[k][1] * (s["b"] - s["a"]), k, s) for s in slabs for k in ("inner", "outer") if s[k]]
    if not cand: raise ValueError("No gear teeth were found in this part. It must be one part with its teeth modelled, not a plain ring and not a single tooth. A sector needs at least three teeth.")
    _, side, g = max(cand, key=lambda q: q[0]); z = g[side][0]; key = "lo" if side == "inner" else "hi"; internal = side == "inner"; sg = 1 if internal else -1; i = j = slabs.index(g); like = lambda s: s[side] and s[side][0] == z and abs(s[side][1] - g[side][1]) < .1 * g[side][1]
    while i and like(slabs[i - 1]): i -= 1
    while j < len(slabs) - 1 and like(slabs[j + 1]): j += 1
    z0, z1 = slabs[i]["a"], slabs[j]["b"]; face = z1 - z0; e = [teeth(edges(cut(V, z0 + w * face))[0 if internal else 1]) for w in (.15, .85)]
    if all(e) and abs((e[1][2] - e[0][2] + np.pi) % (2 * np.pi) - np.pi) > .05: raise ValueError("The teeth are helical. This program calculates straight teeth only.")
    r = g[key]; t = (np.arange(RAYS) + .5) * 2 * np.pi / RAYS; per = 2 * np.pi / z; phase = (t + g[side][2] / z + (0 if internal else per / 2) + per / 2) % per - per / 2     # 0 in the middle of a gap: the largest radius of an internal gear, the smallest of an external one
    got["teeth"] = z; why["teeth"] = "Counted around the circle"; arc = g[side][3]; got.update(gear_arc="full", arc_teeth=None, blank=None, segment_angle=None); why.update(gear_arc="Teeth all around", arc_teeth="All teeth are there", blank="No smooth part", segment_angle="Not a separate piece")
    if arc:                                               # only the rays through the teeth measure the tooth; the ends keep half a pitch of distance
        u = (t - arc["start"]) % (2 * np.pi); on = (u > arc["x0"] - .1 * per) & (u < arc["x1"] + .1 * per); r, phase = r[on], phase[on]
    q = np.sort(r); m = max(len(r) // 200, 3); lowr, topr = np.median(q[:4 * m]), np.median(q[-4 * m:]); rt, rr = (lowr, topr) if internal else (topr, lowr); a = np.abs(phase); depth = abs(rr - rt)
    if arc:
        sm, ends = arc["smooth"], arc["ends"]; stands = (arc["first"] != internal)      # stands: the first flank belongs to a tooth that ends towards the smooth part
        n = (arc["rise"] + arc["fall"]) // 2 - (0 if stands else 1); got.update(gear_arc="segment" if ends else "partial", arc_teeth=n); why.update(teeth=f"From the pitch of the {n} teeth that are there, for the full circle", gear_arc="A separate piece, open at both ends" if ends else "Teeth on part of the ring", arc_teeth="Counted in the part")
        got["blank"] = "cleared" if stands else "solid"; why["blank"] = "Beside the end teeth the steel is turned away" if stands else "Beside the end teeth the steel is left standing"
        if sm is not None:
            why["blank"] += f", diameter {2 * sm:.2f} mm"; want = rr if stands else rt
            if abs(sm - want) > .05 * depth: say.append(f"The smooth part has diameter {2 * sm:.1f} mm. The program calculates it at the {'root' if stands else 'tip'} circle, {2 * want:.1f} mm.")
        if ends: got["segment_angle"] = round(float(np.degrees(ends[1])), 2); why["segment_angle"] = "Measured between the two ends"
        for s in slabs: s["lo"], s["hi"] = (np.where(np.isfinite(s["lo"]) & (s["hi"] > 0), v, np.nan) for v in (s["lo"], s["hi"]))
    w = (np.abs(phase) < per / 2) & (np.abs(r - rt) > .12 * depth) & (np.abs(r - rr) > .42 * depth); best = None
    if w.sum() > 30:
        def misfit(rb):                                   # involute: angle of the flank against radius
            f = -sg * inv(np.arccos(np.clip(rb / r[w], -1, 1))); c = np.median(a[w] - f); return np.sqrt(np.mean((r[w] * (a[w] - f - c)) ** 2)), rb, c
        top = r[w].min(); R = np.linspace(.80, .9999, 400) * top; k = min(range(400), key=lambda i: misfit(R[i])[0]); best = misfit(minimize_scalar(lambda q: misfit(q)[0], bounds=(R[max(k - 1, 0)], R[min(k + 1, 399)]), method="bounded", options=dict(xatol=1e-5)).x)
    fit = []
    if best and best[0] < .02 * depth:
        for al in ANGLES:
            for mod in MODULES:
                rp = mod * z / 2; miss = abs(rp * np.cos(np.radians(al)) / best[1] - 1); ha, hf = -sg * (rt - rp) / mod, sg * (rr - rp) / mod
                if miss < .004 and .35 < ha < 2.05 and .2 < hf < 1.95: fit.append((5 * miss + .02 * abs(ha - 1) + .02 * abs(hf - 1.25) + (0 if al == 20 else .004), mod, al, ha, hf))
    if fit:
        _, mod, al, ha, hf = min(fit); rp = mod * z / 2; got.update(module=float(mod), pressure_angle=al, addendum=round(ha, 3), dedendum=round(hf, 3)); why.update(module=f"Involute fitted to the flank within {best[0]:.3f} mm, next standard module (ISO 54)", pressure_angle="From the same involute", addendum=f"From the tip diameter {2 * rt:.2f} mm", dedendum=f"From the root diameter {2 * rr:.2f} mm")
        half = float(best[2] - sg * inv(np.arccos(best[1] / rp))); d = 2 * rp * half - np.pi * mod / 2
        x, thin, t = split(-d, mod, al, ha, hf); wide = f"Tooth thickness on the reference circle {np.pi * mod / 2 - d:.2f} mm, {abs(d):.2f} mm {'less' if d > 0 else 'more'} than half a pitch"; got.update(profile_shift=x, tooth_thinning=thin); why.update(profile_shift=wide if x or thin else "The teeth are as thick as the gaps", tooth_thinning=t)
        if x and thin: say.append(f"The teeth are {abs(d):.2f} mm {'thinner' if d > 0 else 'thicker'} than half a pitch. The program divided this into a profile shift of {x:+.3f} × module, read from the tip and root diameters, and a thinning of {thin:.2f} mm. The thickness is measured; the division is an estimate. Compare it with the data of your gear program.")
        rho = fillet(internal, mod, z, al, ha, hf, phase, r, -d / (2 * mod * np.tan(np.radians(al)))); got["fillet"] = rho[0]; why["fillet"] = f"Fits the measured root within {rho[1]:.2f} mm" if rho[0] else "The root of the model has another shape"
    else: say.append("The flanks do not follow a standard involute. Module and pressure angle must be entered by hand."); why.update({k: "Not read from the flanks" for k in FLANK}); got.update({k: None for k in FLANK})
    got["face"] = round(face, 3); why["face"] = "Length of the teeth along the axis"; back = g["hi"] if internal else g["lo"]; back = back[np.isfinite(back) & (back > 0)]; bk = circle(back); wall = sg * (bk - rr); got["wall"] = round(wall, 3) if wall > 0 else None; why["wall"] = f"From the root to the {'outer' if internal else 'inner'} side, diameter {2 * bk:.2f} mm"
    thin = min((sg * (circle(s["hi" if internal else "lo"]) - rr) for s in slabs[i:j + 1]), default=wall)
    if wall - thin > .5: say.append(f"The steel behind the teeth is not equally thick. The thickness in the main cut is used; the thinnest is {thin:.1f} mm.")
    def shoulder(S):
        """Thickness and radius of the steel beside the teeth that covers the gap."""
        th, rad = 0.0, None
        for s in S:
            v = circle(s[key])
            if not np.isfinite(v) or sg * (rr - v) < .15 * depth: break
            th += s["b"] - s["a"]; rad = v if rad is None or sg * (rad - v) > 0 else rad
        return th, rad
    if arc and arc["ends"]: return piece(got, why, say, arc, internal, z, rt)
    if arc: raise ValueError(f"This ring has only {got['arc_teeth']} teeth on part of its circle. The program calculates gears with teeth all the way round, and sector gears that are a separate piece.")
    for k in ("gear_arc", "arc_teeth", "blank", "segment_angle"): got.pop(k); why.pop(k)
    ends = [shoulder(slabs[:i][::-1]), shoulder(slabs[j + 1:])]; have = [q for q in ends if q[1] is not None]
    if len(have) == 1:
        th, rad = have[0]; got["shoulder"] = round(th, 3); why["shoulder"] = "Steel beside the teeth at one end"; past = sg * (rt - rad)
        if past > 0: got["kind"] = "C" if internal else "A"; got["depth"] = neat(past); why["depth"] = f"The shoulder reaches diameter {2 * rad:.2f} mm"
        else: got["kind"] = "C" if internal else "De"; got["depth"] = None if internal else neat(sg * (rad - rr) * -1); why["depth"] = "The shoulder ends below the tooth tips"
    else:
        got.update(kind="C" if internal else "A", shoulder=None, depth=None); why.update(shoulder="No shoulder beside the teeth" if not have else "Steel on both ends of the teeth", depth="No single shoulder"); say.append("The program calculates a gear with one shoulder beside the teeth. " + ("This part has none: enter the smallest one allowed, or the real one if it is missing in the model." if not have else "This part has one at each end: enter the one at the scan end."))
        if not internal and not have:
            beside = [s for s in (slabs[i - 1] if i else None, slabs[j + 1] if j < len(slabs) - 1 else None) if s]
            if len(beside) == 1 and np.nanmedian(beside[0]["hi"]) < rr: s = beside[0]; v = circle(s["hi"]); got.update(kind="De", shoulder=round(s["b"] - s["a"], 3), depth=neat(rr - v)); why.update(shoulder="Body beside the toothed flange", depth=f"The body has diameter {2 * v:.2f} mm"); say.pop()
    why["kind"] = "Teeth on the inside" if internal else "Teeth on the outside"; return {k: v if v is None or isinstance(v, (str, int)) else float(v) for k, v in got.items()}, why, say


def piece(got, why, say, arc, internal, z, rt):
    """Values of a separate sector gear, from the ones read so far and the place of its ends."""
    n, per, mod = got["arc_teeth"], 2 * np.pi / z, got["module"]; rp = mod * z / 2 if mod else rt; low = .6 * np.pi * (mod or 2 * rt / z); L = arc["ends"][1]; one = rp * (L - n * per) / 2; skew = abs(arc["x0"] - (L - arc["x1"])) * rp
    kind = "SI" if internal else "SO"; out = {k: got[k] for k in ("teeth", *FLANK, "face", "wall")}; why = {k: why.get(k, "") for k in out}; out.update(kind=kind, arc_teeth=n, end_length=round(max(one, 0.0), 3)); why.update(kind="A separate piece with teeth on the " + ("inside" if internal else "outside"), arc_teeth="Counted in the part", teeth=f"From the pitch of the {n} teeth that are there, for the full circle", end_length=f"The part spans {np.degrees(L):.2f}° from end to end, its {n} teeth {np.degrees(n * per):.2f}°")
    say = [t for t in say if not t.startswith("The smooth part has")]
    if one < .3 * np.pi * (mod or 1): out["end_length"] = 0.0; why["end_length"] = "Cut through the middle of the outermost gaps" if abs(one) < .05 * np.pi * (mod or 1) else f"The cut lies {abs(one):.1f} mm beside the middle of the outermost gaps; taken as 0"
    elif one < low: out["end_length"] = round(float(np.ceil(low * 10) / 10), 1); say.append(f"The smooth ends are {one:.1f} mm long. The shortest that the program calculates is {out['end_length']:g} mm, so this value was used.")
    if one > .3 * np.pi * (mod or 1) and got["blank"] == "cleared": say.append("The smooth ends of this part are turned down below the tooth tips. The program calculates ends that reach up to the tips, so its ends are stiffer than the real ones.")
    if skew > .02 * rp * per: say.append(f"The two ends are not equally long; they differ by {skew:.1f} mm. The program uses the mean for both.")
    return {k: v if v is None or isinstance(v, (str, int)) else float(v) for k, v in out.items()}, why, say


FLANK = ("module", "pressure_angle", "addendum", "dedendum", "fillet", "profile_shift", "tooth_thinning")


def split(more, mod, al, ha, hf):
    """Profile shift, thinning and a sentence, from the thickness beyond half a pitch (mm). Only their sum can be measured; tip and root of a
    standard tooth (1 and 1.25 modules, ISO 53) tell how much of it is profile shift."""
    k = 2 * mod * np.tan(np.radians(al)); a, b = ha - 1, 1.25 - hf
    if abs(more) < .004 * mod: return 0.0, 0.0, "None measured"
    if abs(a - b) < .03 or abs(b) < .01: x = b
    elif abs(a) < .01: x = a
    else: x = more / k                                                    # tip and root say nothing: the whole difference as a shift
    thin = k * x - more
    if abs(thin) < .004 * mod or not 0 < thin <= .2 * mod: return round(float(more / k), 3), 0.0, "All of the difference fits a profile shift"
    return round(float(x), 3) if abs(x) >= .01 else 0.0, round(float(thin if abs(x) >= .01 else -more), 3), "The part of the thickness that the profile shift does not explain"


def fillet(internal, mod, z, al, ha, hf, phase, r, shift=0.0):
    """Root radius (x module) whose outline fits the measured root best, and the misfit in mm; None when none fits."""
    from ringsim.geometry import Ring, gap_profile
    rp = mod * z / 2; s = -1 if internal else 1; tip = rp + s * ha * mod; X = np.c_[r * np.sin(np.abs(phase)), r * np.cos(phase)]; low = np.abs(r - (rp - s * hf * mod)) < .45 * (ha + hf) * mod; X = X[low]; best = (None, 1e9)
    from scipy.spatial import cKDTree
    for f in np.arange(.10, .61, .01):
        try: x, y, *_, rho = gap_profile(Ring(gear_location="C" if internal else "A", C=2 * tip if internal else 1, A=2 * tip, module=mod, teeth=z, pressure_angle=al, addendum=ha, dedendum=hf, fillet=float(f), profile_shift=shift), 400)
        except Exception: continue
        e = float(np.sqrt((cKDTree(np.c_[x, y]).query(X)[0] ** 2).mean()))
        if e < best[1] - 1e-4: best = (round(float(rho / mod), 3), e)
    return best if best[1] < .03 * mod else (None, best[1])
