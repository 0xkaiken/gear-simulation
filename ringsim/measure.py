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
    tipname = {"C": "C", "De": "De", "A": "A", "arc": "tip"}[ring.gear_location]
    out[tipname] = wz(np.where((row == jt) & (col >= nA) & (col <= nA + nT) & gear)[0])
    out["root"] = wz(np.where((row == jr) & ((col <= nA // 2) | (col >= nc - 1 - nA // 2)) & gear)[0])
    out["DL"] = wz(np.where(row == 0)[0])
    last = row.max()
    if ring.gear_location in ("C", "A"):
        out["Di" if ring.internal else "De"] = wz(np.where(row == last)[0])
    elif ring.gear_location == "De":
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
    low = max(0.8 * ring.module, 2.000001 * rb * (ring.gap_half_pitch - inv(a)) if s > 0 else 0.0)      # few teeth: a smaller ball would touch below the base circle
    D = round(brentq(lambda D: rb * np.tan(centre(D)) - s * D / 2 - rb * np.tan(ac), low, top), 1)
    am = centre(D); return D, am, float(np.hypot(rb, rb * np.tan(am) - s * D / 2))


def ball_shift(ring, F, zz, U):
    """Radial and circumferential move of a ball in every tooth gap, middle half of the tooth height. Each ball is pushed until it
    touches both changed flanks; small changes, exact contact normals. Gap k lies between teeth k and k + 1; the last value closes the ring."""
    s = -1 if ring.internal else 1; D, am, rc = ball(ring); ac = np.arccos(min(1.0, ring.r_base / rc)); mid = slice(len(zz) // 4, len(zz) - len(zz) // 4); d = {}
    for side, away in (("left", -1), ("right", 1)):
        nod, r, _ = F[side]; o = np.argsort(r)
        at = lambda X: np.array([[np.interp(rc, r[o], q[o]) for q in dd] for dd in X[:, mid]]).mean(1)
        d[side] = at(U[:, nod, 0]) * s * np.sin(ac) + at(U[:, nod, 1]) * away * np.cos(ac)
    R, L = d["right"], np.roll(d["left"], -1)                                 # gap k lies between teeth k and k + 1
    return D, am, rc, (R + L) / (2 * s * np.sin(am)), (R - L) / (2 * np.cos(am))


def over_balls(ring, F, zz, U):
    """Change of the dimension over (external gear) or between (internal gear) two balls."""
    s = -1 if ring.internal else 1; z = ring.teeth; D, am, rc, cr, ct = ball_shift(ring, F, zz, U)
    def dist(k):                                                             # to the ball k gaps further round
        g = 2 * np.pi * k / z; P, Q = np.array([1.0, 0.0]), np.array([np.cos(g), np.sin(g)]); e = (P - Q) / np.linalg.norm(P - Q); a, b = np.roll(cr, -k), np.roll(ct, -k)
        return cr * e[0] + ct * e[1] - a * (Q @ e) - b * (-np.sin(g) * e[0] + np.cos(g) * e[1])
    M = dist(z // 2) if z % 2 == 0 else 0.5 * (dist(z // 2) + dist(z // 2 + 1))
    return dict(ball=D, contact_radius=rc, change=M, thickness=s * M * np.sin(am) / np.cos(np.radians(ring.pressure_angle)))


def flank_changes(gm, ring, U):
    """Profile, lead and position of both flanks of every tooth."""
    F, zz = flank_lines(gm, ring); T = {}
    rp = ring.r_pitch; m = ring.module; s_ = -1 if ring.internal else 1    # flank used: tip to one module below the pitch circle
    act = lambda r: (r > min(ring.r_tip, rp - s_ * m) - 1e-6) & (r < max(ring.r_tip, rp - s_ * m) + 1e-6)
    # the form circle must stay clear of the root fillet
    for side, (nod, r, nv) in F.items():
        d = U[:, nod, 0] * nv[:, 0] + U[:, nod, 1] * nv[:, 1]         # (z, nz, nr) growth normal to the flank
        o = np.argsort(r)
        ip = np.array([[np.interp(rp, r[o], q[o]) for q in dd] for dd in d])      # (z, nz) at the pitch circle
        a = act(r); mid = slice(len(zz) // 4, len(zz) - len(zz) // 4)
        prof = d[:, mid][:, :, a].mean(1); x = (r[a] - rp) / m; fit = np.polyfit(x, prof.T, 1)
        slope = fit[0] * np.ptp(x) * (1 if not ring.internal else -1)             # change from form circle to tip
        res = prof - np.outer(fit[0], x) - fit[1][:, None]
        zc = zz - zz.mean(); g = (zz >= zz[0] + 0.1*np.ptp(zz)) & (zz <= zz[-1] - 0.1*np.ptp(zz)); g = g if g.sum() > 2 else np.ones(len(zz), bool); lf = np.polyfit(zc[g], ip[:, g].T, 1)
        T[side] = dict(profile_slope=slope, profile_form=np.ptp(res, axis=1), lead_slope=lf[0] * np.ptp(zz), lead_range=np.ptp(ip, axis=1), lead=ip, profile=prof, r=r[a])
        # circumferential position of the flank at the pitch circle, mean over the height
        ut = np.array([[np.interp(rp, r[o], q[o]) for q in dd] for dd in U[:, nod, 1]]).mean(1)
        T[side]["position"] = ut; T[side]["radial"] = np.array([[np.interp(rp, r[o], q[o]) for q in dd] for dd in U[:, nod, 0]]).mean(1)
    return F, zz, T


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
    F, zz, T = flank_changes(gm, ring, U)
    for side in ("left", "right"):
        p = T[side]["position"]; e = np.roll(p, -1) - p              # change of each single pitch
        T[side]["single_pitch"] = e; c = p - p.mean(); T[side]["cumulative_pitch"] = float(np.ptp(c))
    T["thickness"] = T["right"]["position"] - T["left"]["position"]
    T["space_width"] = np.roll(T["left"]["position"], -1) - T["right"]["position"]
    T["balls"] = over_balls(ring, F, zz, U); T["z"] = zz; M["teeth"] = T; M["angle_deg"] = np.degrees(ang)
    return M


def _least(A, W, b):
    q = A * W[:, None]; return np.linalg.lstsq(A.T @ q, q.T @ b, rcond=None)[0]


class _Arc:
    """Points of a sector gear on all its pieces at once, with their displacements in mm."""
    def __init__(self, part, u, ends):
        self.part, self.gm, self.end = part, part.gm, part.end; self.turn = part.angles(); self.last = part.N * np.pi / part.ring.teeth; self.U, self.E = u * 1e3, [e * 1e3 for e in ends]

    def __call__(self, i, w, j=None, v=None):
        """Nodes i of the tooth pitch with weights w, and nodes j of the end piece with weights v.
        Returns angle (rad), radius (mm), height (mm), displacement (n, 3) and weight of every point."""
        def at(p, i): return np.arctan2(p[0, i], p[1, i]), np.hypot(p[0, i], p[1, i]) * 1e3, p[2, i] * 1e3
        a, r, z = at(self.gm.p, i); N = len(self.turn); out = [((a + self.turn[:, None]).ravel(), np.tile(r, N), np.tile(z, N), self.U[:, i].reshape(-1, 3), np.tile(w, N))]
        if self.end is not None and j is not None:
            a, r, z = at(self.end.p, j); out += [(s * (self.last + a), r, z, e[j], v) for s, e in zip((-1, 1), self.E)]
        return [np.concatenate(q) for q in zip(*out)]

    def back(self):
        """The back surface; weights: arc length times layer height."""
        def w(m, nc):
            row = m.node2d // nc if hasattr(m, "node2d") else m.row; i = np.where(row == 0)[0]; a = np.arctan2(m.p[0, i], m.p[1, i]); w = np.zeros(len(i)); z = m.z; h = np.zeros(len(z)); h[:-1] += np.diff(z) / 2; h[1:] += np.diff(z) / 2
            for k in range(len(z)):
                q = np.where(m.layer[i] == k)[0]; q = q[np.argsort(a[q])]; d = np.diff(a[q]) / 2; w[q[:-1]] += d * h[k]; w[q[1:]] += d * h[k]
            return i, w
        return self(*w(self.gm, self.gm.info["nc"]), *(w(self.end, 0) if self.end is not None else ()))


def _rigid_modes(a, r, z):
    """Radial, circumferential and axial part (n, 3, 6) of the six rigid motions; z from the middle of the height."""
    x, y = r * np.sin(a), r * np.cos(a); o, e = 0*x, 0*x + 1; C = [np.stack(q, 1) for q in ((e, o, o), (o, e, o), (o, o, e), (o, -z, y), (z, o, -x), (-y, x, o))]; s, c = np.sin(a), np.cos(a)
    return np.stack([np.stack([q[:, 0]*s + q[:, 1]*c, q[:, 0]*c - q[:, 1]*s, q[:, 2]], 1) for q in C], -1)


def align(part, u, ends):
    """Lay the changed part on the original: the rigid motion that fits the back surface best is taken out."""
    A = _Arc(part, u, ends); a, r, z, v, w = A.back(); h = part.ring.height / 2; M = _rigid_modes(a, r, z - h); c = _least(M.reshape(-1, 6), np.repeat(w, 3), v.ravel()) / 1e3
    def off(p, turn, s=1):
        return _rigid_modes(s * (np.arctan2(p[0], p[1]) + turn), np.hypot(p[0], p[1]) * 1e3, p[2] * 1e3 - h) @ c
    return u - np.stack([off(part.gm.p, t) for t in A.turn]), [e - off(part.end.p, A.last, s) for s, e in zip((-1, 1), ends)]


def measure_sector(part, u, ends):
    """Changes of a sector gear in mm (after minus before). u, ends: displacement in m, already laid on the original by `align`."""
    gm, ring, N = part.gm, part.ring, part.N; A = _Arc(part, u, ends); S = surfaces(gm, ring); U = A.U; M = dict(sector=True, internal=ring.internal, angle_deg=np.degrees(A.turn + np.pi / ring.teeth))
    # back surface: least squares circle (radius and position free, each height may be shifted: axis tilt)
    a, r, z, v, w = A.back(); zc = z - ring.height / 2; X = np.c_[np.ones(len(a)), np.cos(a), np.sin(a), zc * np.cos(a), zc * np.sin(a)]; c = _least(X, w, v[:, 0]); q = v[:, 0] - X @ c
    lay = np.unique(np.round(z, 6)); beta = np.abs(a).max(); edge = {s: np.abs(a - s * beta) < 1e-9 for s in (-1, 1)}; mean = lambda f, i: f[i] @ w[i] / w[i].sum()
    x, y = v[:, 0] * np.sin(a) + v[:, 1] * np.cos(a), v[:, 0] * np.cos(a) - v[:, 1] * np.sin(a)
    line = np.unique(np.round(a, 9)); idx = np.searchsorted(line, np.round(a, 9)); idx = np.clip(idx, 0, len(line) - 1); W = np.bincount(idx, w); at = lambda f: np.bincount(idx, w * f) / W
    mid = float(np.interp(0.0, line, at(y))); R = ring.r_back
    M["back"] = dict(radius=float(c[0]), form=float(np.ptp(q)), chord=float(mean(x, edge[1]) - mean(x, edge[-1])), rise=float(mid - 0.5 * (mean(y, edge[1]) + mean(y, edge[-1]))),
                     size=dict(radius=R, chord=2 * R * np.sin(beta), rise=R * (1 - np.cos(beta))), angle_deg=np.degrees(line), radial=at(v[:, 0]), by_height=(lay, np.array([_least(X[z_, :3], w[z_], v[z_, 0])[0] for z_ in (np.abs(z - k) < 1e-5 for k in lay)])))
    # faces
    from .ring import face_area
    for name, h in (("upper face", 0.0), ("lower face", gm.z[-1])):
        i, wi = S[name]; tot = face_area(gm, h).sum(); j = v_ = None
        if part.end is not None: v_ = face_area(part.end, h); j = np.where(v_ > 0)[0]; v_ = v_[j] / tot
        a, r, z, d, w = A(i, wi, j, v_); X = np.c_[np.ones(len(a)), r * np.sin(a), r * np.cos(a)]; q = d[:, 2] - X @ _least(X, w, d[:, 2])
        lo, hi = r < r.min() + 0.15 * np.ptp(r), r > r.max() - 0.15 * np.ptp(r); m = lambda i: q[i] @ w[i] / w[i].sum(); body = (r - ring.r_root) * (1 if ring.internal else -1) > -1e-6      # rim only, as the teeth may end before the cut face
        tilt = {}
        for s in (-1, 1):
            e = np.abs(a - s * beta) < 1e-9; e = e & body; k = np.polyfit(r[e], q[e], 1)[0]; tilt[s] = k * ring.rim
        near = np.abs(a) < np.pi / ring.teeth + 1e-9; far = np.abs(a) > beta - np.pi / ring.teeth - 1e-9
        M[name] = dict(flatness=float(np.ptp(q)), dish=float(m(hi) - m(lo)), bow=float(m(far & body) - m(near & body)), twist=float(tilt[1] - tilt[-1]), points=(np.degrees(a), r, q))
    # teeth
    nc = gm.info["nc"]; col, row = gm.node2d % nc, gm.node2d // nc; dz = np.diff(gm.z, prepend=gm.z[0]) + np.diff(gm.z, append=gm.z[-1])
    def behind(c): i = np.where((row == 0) & (col == c))[0]; q = dz[gm.layer[i]]; return U[:, i, 0] @ (q / q.sum())      # back surface on the ray through column c
    left, b = behind(0), behind(gm.info["nA"] + gm.info["nT"] // 2); M["depth"] = dict(tip=U[:, S["tip"][0], 0] @ S["tip"][1] - b, root=U[:, S["root"][0], 0] @ S["root"][1] - 0.5 * (left + behind(nc - 1)))
    if ring.internal: M["depth"] = {k: -q for k, q in M["depth"].items()}                                       # + = more steel between the circle and the back
    F, zz, T = flank_changes(gm, ring, U)
    # profile and lead: each tooth laid on the back surface behind it, so that the bending of the part does not enter
    p = gm.p * 1e3; G = _rigid_modes(np.arctan2(p[0], p[1]), np.hypot(p[0], p[1]), p[2] - ring.height / 2); i, w = S["DL"]; H = _least(G[i].reshape(-1, 6), np.repeat(w, 3), U[:, i].reshape(N, -1).T)
    near = flank_changes(gm, ring, U - np.einsum("nck,kp->pnc", G, H))[2]
    for side in T: T[side].update({k: near[side][k] for k in ("profile_slope", "profile_form", "lead_slope", "lead_range", "lead", "profile")})
    L, Rt = ((T[k]["radial"], T[k]["position"]) for k in ("left", "right")); pitch = 2 * np.pi / ring.teeth; gap = 2 * ring.gap_half_pitch
    # straight distance between two points of the pitch circle an angle g apart: does not depend on how the part is laid
    span = lambda p, q, g: (q[1] - p[1]) * np.cos(g / 2) + (p[0] + q[0]) * np.sin(g / 2); cut = lambda p, s: (p[0][s], p[1][s])
    for side, p in (("left", L), ("right", Rt)):
        T[side]["single_pitch"] = span(cut(p, slice(None, -1)), cut(p, slice(1, None)), pitch); T[side]["cumulative_pitch"] = float(np.ptp(p[1]))
    T["thickness"] = span(L, Rt, pitch - gap); T["space_width"] = span(cut(Rt, slice(None, -1)), cut(L, slice(1, None)), gap)
    c = tuple(0.5 * (p + q) for p, q in zip(L, Rt)); T["row"] = float(span(cut(c, 0), cut(c, -1), (N - 1) * pitch))
    D, _, rc, cr, _ = ball_shift(ring, F, zz, U); T["balls"] = dict(ball=D, contact_radius=rc, change=(cr[:-1] - left[1:]) * (-1 if ring.internal else 1)); T["z"] = zz; M["teeth"] = T; return M


def table_sector(M):
    B, T = M["back"], M["teeth"]; s = B["size"]; t = T["thickness"]; b = T["balls"]; av = lambda q: float(np.mean(q))
    rows = [("Back surface: radius change", B["radius"], f"least squares circle, before {s['radius']:.2f} mm; + = the part has opened"),
            ("Back surface: deviation from its new circle", B["form"], "peak to valley"),
            ("Chord between the two ends", B["chord"], f"at the back surface, before {s['chord']:.2f} mm; + = longer"),
            ("Height of the arc", B["rise"], f"middle above the chord, at the back surface, before {s['rise']:.2f} mm; + = higher")]
    for k in ("upper face", "lower face"):
        f = M[k]; rows += [(f"Flatness of the {k}", f["flatness"], "peak to valley after levelling"), (f"Axial bow of the {k}", f["bow"], "ends minus middle, + = ends lower"),
                           (f"Axial warp of the {k}", f["dish"], "outer edge minus inner edge, + = outer edge lower")]
    rows += [("Twist of one end against the other", M["upper face"]["twist"], "upper face, over the thickness of the rim"),
             ("Tip circle to back surface: mean change", av(M["depth"]["tip"]), "+ = more steel"), ("Tip circle to back surface: range", float(np.ptp(M["depth"]["tip"])), "largest minus smallest along the arc"),
             ("Root circle to back surface: mean change", av(M["depth"]["root"]), "+ = more steel"), ("Root circle to back surface: range", float(np.ptp(M["depth"]["root"])), "largest minus smallest along the arc"),
             ("Length of the tooth row", T["row"], "straight distance from the first to the last tooth at the pitch circle, + = longer")]
    for k in ("left", "right"):
        q = T[k]; e = q["single_pitch"]
        rows += [(f"Profile slope, {k} flank: mean", av(q["profile_slope"]), "tip minus form circle, + = material added at the tip"),
                 (f"Lead slope, {k} flank: mean", av(q["lead_slope"]), "end minus start of the scan"),
                 (f"Lead range, {k} flank: largest", float(np.max(q["lead_range"])), "peak to valley along the tooth at the pitch circle"),
                 (f"Pitch, {k} flanks: mean change", av(e), "tooth to tooth, straight distance"), (f"Pitch, {k} flanks: largest change", float(e[np.abs(e - np.mean(e)).argmax()]), "the single pitch furthest from the mean"),
                 (f"Total pitch deviation, {k} flanks", q["cumulative_pitch"], "over the whole tooth row, with the part laid on its original back surface")]
    rows += [("Tooth thickness at the pitch circle: mean change", av(t), "+ = thicker"), ("Tooth thickness: first tooth", float(t[0]), "beside the gap hardened first"),
             ("Tooth thickness: last tooth", float(t[-1]), ""), ("Tooth thickness: range", float(np.ptp(t)), "thickest minus thinnest tooth, as change"),
             ("Ball in a tooth gap to back surface: mean change", av(b["change"]), f"ball of {b['ball']:g} mm, in the middle of the tooth height; + = further from the back"),
             ("Ball in a tooth gap to back surface: range", float(np.ptp(b["change"])), "largest minus smallest along the arc")]
    return rows


def table(M):
    """Rows (quantity, value in mm, note) for text and CSV output."""
    if M.get("sector"): return table_sector(M)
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
