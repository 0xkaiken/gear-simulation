"""Measure the calculated ring the way an inspector would.

u: displacement of every pitch (z, n, 3) in cylindrical components (radial, circumferential, axial), m.
All results are changes, in mm (after minus before). Diameters are taken through opposite points."""
import numpy as np
from scipy.optimize import brentq
from .geometry import gap_profile


def surfaces(gm, ring):
    """Node sets by name. Each is (nodes, weights); weights are relative areas."""
    nc = gm.info["nc"]; col, row = gm.node2d % nc, gm.node2d // nc; out = {}; r = np.hypot(gm.p[0], gm.p[1]) * 1e3
    from .ring import face_area
    def wz(nodes):                                                   # weights: arc times layer height
        z = gm.z; h = np.zeros(len(z)); h[:-1] += np.diff(z) / 2; h[1:] += np.diff(z) / 2
        w = np.zeros(len(nodes)); lay = gm.layer[nodes]
        for k in np.unique(lay):
            i = np.where(lay == k)[0]; th = np.arctan2(gm.p[0, nodes[i]], gm.p[1, nodes[i]]); o = i[np.argsort(th)]
            t = np.sort(th); b = np.zeros(len(t)); b[:-1] += np.diff(t) / 2; b[1:] += np.diff(t) / 2; w[o] = b * h[k]
        return nodes, w / w.sum()
    g0, g1 = gm.info["gear_layers"]; jr, jt, nA, nT = (gm.info[k] for k in ("j_root", "j_tip", "nA", "nT")); gear = (gm.layer >= g0) & (gm.layer <= g1)
    tipname = {"C": "C", "De": "De", "A": "A"}[ring.gear_location]
    out[tipname] = wz(np.where((row == jt) & (col >= nA) & (col <= nA + nT) & gear)[0])
    out["root"] = wz(np.where((row == jr) & ((col <= nA // 2) | (col >= nc - 1 - nA // 2)) & gear)[0])
    out["DL"] = wz(np.where(row == 0)[0])
    last = row.max()
    if ring.gear_location in ("C", "A"):
        out["Di" if ring.internal else "De"] = wz(np.where(row == last)[0])
    else:
        body = np.where((np.abs(r - ring.A / 2) < 1e-3) & (gm.layer >= g1))[0]
        if len(body):
            out["A"] = wz(body)
    for name, z in (("upper face", 0.0), ("lower face", gm.z[-1])):
        a = face_area(gm, z); i = np.where(a > 0)[0]; out[name] = (i, a[i] / a[i].sum())
    return out


def _opposite(v):
    """v(theta) + v(theta + 180 deg) for pitch values v; interpolates when the tooth count is odd."""
    z = len(v); k = z // 2
    return v + (np.roll(v, -k) if z % 2 == 0 else 0.5 * (np.roll(v, -k) + np.roll(v, -k - 1)))


def flank_lines(gm, ring):
    """Rows (root to tip), nodes and the outward normal of the left and right flank of the tooth."""
    nc = gm.info["nc"]; jr, jt, nA, nT = (gm.info[k] for k in ("j_root", "j_tip", "nA", "nT"))
    full = -np.ones((len(gm.z), gm.info["n2"]), int); full[gm.layer, gm.node2d] = np.arange(gm.p.shape[1])
    g0, g1 = gm.info["gear_layers"]; rows = np.arange(jr, jt + 1); P = gm.p2d.reshape(-1, nc, 2); out = {}
    for name, c, away in (("left", nA, -1), ("right", nA + nT, 1)):
        X = P[rows, c]; th = np.arctan2(X[:, 0], X[:, 1]); r = np.hypot(X[:, 0], X[:, 1])
        dr, dt = np.gradient(r), np.gradient(th) * r; L = np.hypot(dr, dt)
        n = np.c_[-dt / L, dr / L]; n *= np.sign(n[:, 1] * away)[:, None]      # out of the tooth
        out[name] = (full[g0:g1+1][:, rows * nc + c], r * 1e3, n)
    return out, gm.z[g0:g1+1] * 1e3


def roundness(gm, U, i, w):
    """Peak-to-valley roundness deviation from the least squares circle (ISO 12181-1, 3.6.1.1) of the
    change in shape, unfiltered. One circle per height; returns the largest."""
    z = len(U); lay = gm.layer[i]; th = np.arctan2(gm.p[0, i], gm.p[1, i]); worst = 0.0
    for k in np.unique(lay):
        q = lay == k; a = (th[q][None] + np.arange(z)[:, None] * 2 * np.pi / z).ravel(); v = U[:, i[q], 0].ravel(); W = np.tile(w[q], z)
        A = np.c_[np.ones(len(a)), np.cos(a), np.sin(a)]; c = np.linalg.solve(A.T @ (A * W[:, None]), A.T @ (v * W)); worst = max(worst, float(np.ptp(v - A @ c)))
    return worst


def ball(ring):
    """Measuring ball that touches both flanks of a tooth gap at the pitch circle (with profile shift: x modules
    further out on an outer gear, further in on a bore gear, so about mid tooth), rounded to 0.1 mm.
    Returns diameter, pressure angle through the ball centre and contact radius (mm)."""
    s = -1 if ring.internal else 1; a = np.radians(ring.pressure_angle); rb = ring.r_base; inv = lambda q: np.tan(q) - q
    ac = np.arccos(min(rb / (ring.r_pitch + s * ring.profile_shift * ring.module), 1.0)) if ring.profile_shift else a
    centre = lambda D: brentq(lambda q: inv(q) - inv(a) - s * (D / (2 * rb) - ring.gap_half_pitch), 1e-6, 1.4)
    top = 2.6 * ring.module if s > 0 else min(2.6 * ring.module, 1.998 * rb * (inv(a) + ring.gap_half_pitch))
    D = round(brentq(lambda D: rb * np.tan(centre(D)) - s * D / 2 - rb * np.tan(ac), 0.8 * ring.module, top), 1)
    am = centre(D); return D, am, float(np.hypot(rb, rb * np.tan(am) - s * D / 2))


def over_balls(ring, F, zz, U):
    """Change of the dimension over (external gear) or between (internal gear) two balls, middle half of the
    tooth height. Each ball is pushed until it touches both changed flanks; small changes, exact contact normals."""
    s = -1 if ring.internal else 1; D, am, rc = ball(ring); z = ring.teeth; ac = np.arccos(min(1.0, ring.r_base / rc)); mid = slice(len(zz) // 4, len(zz) - len(zz) // 4); d = {}
    for side, away in (("left", -1), ("right", 1)):
        nod, r, _ = F[side]; o = np.argsort(r)
        at = lambda X: np.array([[np.interp(rc, r[o], q[o]) for q in dd] for dd in X[:, mid]]).mean(1)
        d[side] = at(U[:, nod, 0]) * s * np.sin(ac) + at(U[:, nod, 1]) * away * np.cos(ac)
    R, L = d["right"], np.roll(d["left"], -1)                                 # gap k lies between teeth k and k + 1
    cr, ct = (R + L) / (2 * s * np.sin(am)), (R - L) / (2 * np.cos(am))
    def dist(k):                                                             # to the ball k gaps further round
        g = 2 * np.pi * k / z; P, Q = np.array([1.0, 0.0]), np.array([np.cos(g), np.sin(g)]); e = (P - Q) / np.linalg.norm(P - Q); a, b = np.roll(cr, -k), np.roll(ct, -k)
        return cr * e[0] + ct * e[1] - a * (Q @ e) - b * (-np.sin(g) * e[0] + np.cos(g) * e[1])
    M = dist(z // 2) if z % 2 == 0 else 0.5 * (dist(z // 2) + dist(z // 2 + 1))
    return dict(ball=D, contact_radius=rc, change=M, thickness=s * M * np.sin(am) / np.cos(np.radians(ring.pressure_angle)))


def measure(gm, ring, u):
    z, n = u.shape[:2]; S = surfaces(gm, ring); U = u * 1e3; M = {"diameters": {}, "internal": ring.internal}
    ang = (np.arange(z) + 0.5) * 2 * np.pi / z
    for name in ("De", "A", "C", "root", "DL", "Di"):
        if name not in S:
            continue
        i, w = S[name]; v = U[:, i, 0] @ w; d = _opposite(v); lay = gm.layer[i]
        ends = []
        for k in (lay.min(), lay.max()):
            q = lay == k; ends.append(2 * (U[:, i[q], 0] @ (w[q] / w[q].sum())).mean())
        M["diameters"][name] = dict(mean=float(d.mean()), ovality=float(d.max() - d.min()), upper_end=float(ends[0]), lower_end=float(ends[1]),
                                    taper=float(ends[1] - ends[0]), by_angle=d, roundness=roundness(gm, U, i, w))
    for name in ("upper face", "lower face"):
        i, w = S[name]; th = np.arctan2(gm.p[0, i], gm.p[1, i]); r = np.hypot(gm.p[0, i], gm.p[1, i]) * 1e3
        a = th[None] + np.arange(z)[:, None] * 2 * np.pi / z; R = np.broadcast_to(r, a.shape); uz = U[:, i, 2]
        A = np.c_[np.ones(a.size), (R * np.sin(a)).ravel(), (R * np.cos(a)).ravel()]; W = np.tile(w, z)
        c = np.linalg.solve(A.T @ (A * W[:, None]), A.T @ (uz.ravel() * W)); q = (uz.ravel() - A @ c).reshape(a.shape)
        radial = np.unique(np.round(r, 3)); mean = lambda s: (uz[:, s] @ (w[s] / w[s].sum())).mean()
        lo, hi = r < r.min() + 0.15 * np.ptp(r), r > r.max() - 0.15 * np.ptp(r)
        M[name] = dict(flatness=float(q.max() - q.min()), dish=float(mean(hi) - mean(lo)), profile=(r, q.mean(0)))
    # teeth
    F, zz = flank_lines(gm, ring); T = {}
    rp = ring.r_pitch; lo, hi = sorted((ring.r_tip, ring.r_root)); m = ring.module
    act = lambda r: (r > min(ring.r_tip, rp - s_ * m) - 1e-6) & (r < max(ring.r_tip, rp - s_ * m) + 1e-6)
    s_ = -1 if ring.internal else 1                                  # flank used: tip to one module below the pitch circle
    # the form circle must stay clear of the root fillet
    dn = {}
    for side, (nod, r, nv) in F.items():
        d = U[:, nod, 0] * nv[:, 0] + U[:, nod, 1] * nv[:, 1]         # (z, nz, nr) growth normal to the flank
        o = np.argsort(r); dn[side] = (d, r)
        ip = np.array([[np.interp(rp, r[o], q[o]) for q in dd] for dd in d])      # (z, nz) at the pitch circle
        a = act(r); mid = slice(len(zz) // 4, len(zz) - len(zz) // 4)
        prof = d[:, mid][:, :, a].mean(1); x = (r[a] - rp) / m; fit = np.polyfit(x, prof.T, 1)
        slope = fit[0] * np.ptp(x) * (1 if not ring.internal else -1)             # change from form circle to tip
        res = prof - np.outer(fit[0], x) - fit[1][:, None]
        zc = zz - zz.mean(); g = (zz >= zz[0] + 0.1*np.ptp(zz)) & (zz <= zz[-1] - 0.1*np.ptp(zz)); g = g if g.sum() > 2 else np.ones(len(zz), bool); lf = np.polyfit(zc[g], ip[:, g].T, 1)
        T[side] = dict(profile_slope=slope, profile_form=np.ptp(res, axis=1), lead_slope=lf[0] * np.ptp(zz), lead_range=np.ptp(ip, axis=1), lead=ip, profile=prof, r=r[a])
        # circumferential position of the flank at the pitch circle, mean over the height
        ut = np.array([[np.interp(rp, r[o], q[o]) for q in dd] for dd in U[:, nod, 1]]).mean(1)
        T[side]["position"] = ut
    for side in ("left", "right"):
        p = T[side]["position"]; e = np.roll(p, -1) - p              # change of each single pitch
        T[side]["single_pitch"] = e; c = p - p.mean(); T[side]["cumulative_pitch"] = float(np.ptp(c))
    T["thickness"] = T["right"]["position"] - T["left"]["position"]
    T["space_width"] = np.roll(T["left"]["position"], -1) - T["right"]["position"]
    T["balls"] = over_balls(ring, F, zz, U); T["z"] = zz; M["teeth"] = T; M["angle_deg"] = np.degrees(ang)
    return M


def table(M):
    """Rows (quantity, value in mm, note) for text and CSV output."""
    rows = []
    names = dict(De="De, flange outer diameter", A="A, body outer diameter", C="C, tooth-tip diameter of the bore gear",
                 root="Root diameter of the gear", DL="DL, at the raceway", Di="Di, flange inner diameter")
    for k, d in M["diameters"].items():
        rows.append((f"{names[k]}: mean change", d["mean"], "")); rows.append((f"{names[k]}: ovality", d["ovality"], "largest minus smallest diameter"))
        rows.append((f"{names[k]}: taper", d["taper"], "lower end minus upper end"))
    for k in ("upper face", "lower face"):
        rows.append((f"Flatness of the {k}", M[k]["flatness"], "peak to valley after levelling")); rows.append((f"Axial warp of the {k}", M[k]["dish"], "outer edge minus inner edge, + = downwards in the drawing"))
    T = M["teeth"]
    for s in ("left", "right"):
        t = T[s]
        rows += [(f"Profile slope, {s} flank: mean", float(np.mean(t["profile_slope"])), "tip minus form circle, + = material added at the tip"),
                 (f"Lead slope, {s} flank: mean", float(np.mean(t["lead_slope"])), "end minus start of the scan"),
                 (f"Lead range, {s} flank: largest", float(np.max(t["lead_range"])), "peak to valley along the tooth at the pitch circle"),
                 (f"Single pitch deviation, {s} flanks: largest", float(np.abs(t["single_pitch"] - np.mean(t["single_pitch"])).max()), ""),
                 (f"Total pitch deviation, {s} flanks", t["cumulative_pitch"], "")]
    rows.append(("Tooth thickness at the pitch circle: mean change", float(np.mean(T["thickness"])), "+ = thicker"))
    b = T["balls"]; how = "between two balls" if M["internal"] else "over two balls"
    rows += [(f"Ball dimension, {how}: change", float(np.mean(b["change"])), f"balls of {b['ball']:g} mm, in the middle of the tooth height; includes the change in diameter"),
             (f"Ball dimension, {how}: range", float(np.ptp(b["change"])), "largest minus smallest around the ring"),
             ("Ball dimension: tooth thickness from it", float(np.mean(b["thickness"])), "as an inspector would calculate it; includes the change in diameter")]
    rows += [(f"{names[k]}: roundness deviation", d["roundness"], "ISO 12181: on the radius, from the least squares circle, unfiltered") for k, d in M["diameters"].items()]
    return rows
