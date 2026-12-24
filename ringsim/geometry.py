"""Tooth-gap geometry and structured hexahedral mesh.

The model covers one tooth pitch, from the centre of the heated gap (gap A) to
the centre of the next gap (gap B), so the unheated flank of the neighbouring
tooth is included. z = 0 is the drawing's top face (on the fixture).
Lengths are in mm here and are converted to m in the mesh object.
"""
from dataclasses import dataclass, asdict
import numpy as np
from scipy.optimize import brentq

LOCATIONS = ("C", "De", "A")


@dataclass
class Ring:
    """Ring and gear dimensions in mm. Defaults are PLACEHOLDERS, not a product."""
    gear_location: str = "C"     # C: internal, De: flange OD, A: body OD
    De: float = 1200.0
    Le: float = 1170.0           # bolt circles are stored for phase 2
    A: float = 1140.0
    DL: float = 1100.0
    C: float = 924.0             # internal gear: tooth-tip diameter
    Li: float = 874.0
    Di: float = 824.0
    H: float = 80.0
    He: float = 64.0
    Hi: float = 64.0
    flange: float = 10.0
    module: float = 14.0
    teeth: int = 68
    pressure_angle: float = 20.0
    addendum: float = 1.0        # x module
    dedendum: float = 1.25       # x module
    fillet: float = 0.38         # x module, reduced if the gap is too narrow

    def __post_init__(self):
        if self.gear_location not in LOCATIONS:
            raise ValueError(f"gear_location must be one of {LOCATIONS}")
        want = {"C": self.C, "De": self.De, "A": self.A}[self.gear_location]
        if abs(2 * self.r_tip - want) > 0.02 * want:
            raise ValueError(
                f"Tip diameter from module and teeth is {2*self.r_tip:.1f} mm but "
                f"{self.gear_location} is {want:.1f} mm. Change module, teeth or diameter.")

    @property
    def internal(self): return self.gear_location == "C"
    @property
    def r_pitch(self): return self.module * self.teeth / 2
    @property
    def r_tip(self):
        s = -1 if self.internal else 1
        return self.r_pitch + s * self.addendum * self.module
    @property
    def r_root(self):
        s = -1 if self.internal else 1
        return self.r_pitch - s * self.dedendum * self.module
    @property
    def r_base(self): return self.r_pitch * np.cos(np.radians(self.pressure_angle))
    @property
    def height(self): return self.Hi if self.internal else self.He
    @property
    def gear_zone(self):
        """(z start, z end) of the toothed length."""
        return {"C": (0.0, self.Hi - self.flange), "De": (0.0, self.flange),
                "A": (self.flange, self.He)}[self.gear_location]
    @property
    def blocked(self):
        """Is the coil path blocked by a flange at (start, end)?"""
        return {"C": (False, True), "De": (False, False), "A": (True, False)}[self.gear_location]

    def as_dict(self): return asdict(self)


def _inv(a): return np.tan(a) - a


def gap_half_angle(ring, r):
    """Half angle of the tooth gap at radius r (involute flank)."""
    r = np.asarray(r, float)
    a0 = np.radians(ring.pressure_angle)
    ar = np.arccos(np.clip(ring.r_base / np.maximum(r, ring.r_base), -1, 1))
    half = np.pi / (2 * ring.teeth) + _inv(a0) - _inv(ar)   # external-tooth shape
    return half if ring.internal else np.pi / ring.teeth - half


def gap_profile(ring, n=1500):
    """Fine polyline from the root centre (gap centre line) up the flank to the
    tip corner. Returns x (across the gap), y (radius) and arc length s, and the
    index of the middle of the root fillet."""
    s = 1 if ring.internal else -1            # direction from tip to root
    r = np.linspace(ring.r_tip, ring.r_root, 4 * n)
    g = gap_half_angle(ring, r)
    fx, fy = r * np.sin(g), r * np.cos(g)
    tx, ty = np.gradient(fx), np.gradient(fy)
    L = np.hypot(tx, ty)
    nx, ny = -np.abs(ty / L), np.sign(ty) * tx / L   # unit normal into the gap
    # orthogonality: normal . tangent = 0
    ny = np.where(np.abs(ty) > 0, -nx * tx / ty, 0.0); q = np.hypot(nx, ny); nx, ny = nx/q, ny/q

    def centre(rho):
        cx, cy = fx + rho * nx, fy + rho * ny
        f = np.hypot(cx, cy) - (ring.r_root - s * rho)
        k = np.where(np.sign(f[:-1]) != np.sign(f[1:]))[0]
        if len(k) == 0:
            return None
        k = k[-1]; w = f[k] / (f[k] - f[k + 1])
        return cx[k] + w * (cx[k+1] - cx[k]), cy[k] + w * (cy[k+1] - cy[k]), k
    rho = ring.fillet * ring.module
    c = centre(rho)
    if c is None or c[0] < 0:                # full-radius root
        hi = rho
        lo = 0.02 * ring.module
        fun = lambda q: (centre(q)[0] if centre(q) else -1.0)
        rho = 0.97 * brentq(fun, lo, hi, xtol=1e-6)
        c = centre(rho)
    cx, cy, k = c
    # fillet arc between the flank contact point and the root contact point
    a_flank = np.arctan2(fy[k] - cy, fx[k] - cx)
    d = np.hypot(cx, cy)
    a_root = np.arctan2(s * cy / d, s * cx / d)
    da = (a_root - a_flank + np.pi) % (2 * np.pi) - np.pi
    a = a_flank + np.linspace(0, 1, n) * da
    ax, ay = cx + rho * np.cos(a), cy + rho * np.sin(a)
    th = np.linspace(np.arctan2(cx, cy), 0, n)[1:]
    rx, ry = ring.r_root * np.sin(th), ring.r_root * np.cos(th)
    x = np.concatenate([fx[:k], ax, rx])[::-1]
    y = np.concatenate([fy[:k], ay, ry])[::-1]
    sarc = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
    mid = len(rx) + n // 2
    return x, y, sarc, mid, rho


def _cluster(n, ratio):
    """0..1 in n cells, sizes growing by `ratio` from the start."""
    h = ratio ** np.arange(n)
    return np.concatenate([[0], np.cumsum(h)]) / h.sum()


def _graded(L, h0, hmax, ratio):
    """Points 0..L with first cell about h0, growing to at most hmax."""
    h = [h0]
    while sum(h) < L:
        h.append(min(h[-1] * ratio, hmax))
    h = np.array(h) * L / sum(h)
    return np.concatenate([[0], np.cumsum(h)])


def _layered(L, h, h0, hmax, ratio, hc=0.5, dc=5.0, hm=1.0, dm=12.0):
    """Distances from the heated surface: fine cells (at most hc*h) down to dc mm, where the edge of
    the hardened layer is expected; cells of at most hm*h down to dm mm, where the hot steel is
    squeezed without hardening; then growing cells."""
    x, c = [0.0], h0
    while x[-1] < L:
        x.append(x[-1] + c)
        c = min(c * ratio, hc * h if x[-1] < dc else hm * h if x[-1] < dm else hmax)
    x = np.array(x); n = len(x) - 1
    if n > 1 and (L - x[-2]) < 0.5 * (x[-1] - x[-2]):    # merge a thin last cell
        x = x[:-1]
    return x * (L / x[-1])


def _coons(b, t, l, r):
    """Transfinite interpolation; b,t: (n,2) along columns, l,r: (m,2) along rows
    (row 0 = b)."""
    n, m = len(b), len(l)
    u = np.linspace(0, 1, n)[None, :, None]
    # use the true relative arc position of the bottom edge
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(b, axis=0).T))])
    u = (d / d[-1])[None, :, None]
    e = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(r, axis=0).T))])
    v = (e / e[-1])[:, None, None]
    P = (1-v)*b[None] + v*t[None] + (1-u)*l[:, None] + u*r[:, None]
    P -= (1-u)*(1-v)*b[0] + u*(1-v)*b[-1] + (1-u)*v*t[0] + u*v*t[-1]
    return P


@dataclass
class GapMesh:
    ring: Ring
    p: np.ndarray          # (3, n) nodes [m]
    t: np.ndarray          # (8, ne) hexahedra, scikit-fem order
    node2d: np.ndarray     # index of the 2D node for each 3D node
    layer: np.ndarray      # z layer for each 3D node
    z: np.ndarray          # layer coordinates [m]
    p2d: np.ndarray        # (n2, 2) [m]
    d2d: np.ndarray        # depth below the gap-A surface [m]
    s2d: np.ndarray        # position on the gap-A profile, 0 root centre, 1 tip corner
    ray0: np.ndarray       # (n2,2) nearest gap-A surface point [m]
    solid2d_gear: np.ndarray
    facets: dict           # name -> (4, nf) node ids
    info: dict

    def to_skfem(self):
        from skfem import MeshHex
        return MeshHex(self.p, self.t)


def build_mesh(ring, h=1.0, h0=0.3, dz=1.5, depth=None, along=None):
    """h scales the whole mesh (h=1 default, 0.7 finer); h0 is the first cell
    below the heated surface in mm; dz is the axial cell size in mm. depth: finer scale (like h)
    for the cells below the heated surface only; along: the same for the cells along the tooth profile."""
    hd, ha = min(h, depth or h), min(h, along or h); h0, dz = h0 * hd, dz * h
    s = 1 if ring.internal else -1
    x, y, arc, mid, rho = gap_profile(ring)
    m = ring.module
    def on_profile(q):
        return np.c_[np.interp(q, arc, x), np.interp(q, arc, y)]
    nA = max(4, int(np.ceil(arc[mid] / (0.09 * m * ha))))
    rootA = on_profile(np.linspace(0, arc[mid], nA + 1))          # centre -> corner
    nJ = max(10, int(np.ceil((arc[-1] - arc[mid]) / (0.09 * m * ha))))
    flankA = on_profile(np.linspace(arc[mid], arc[-1], nJ + 1))   # corner -> tip
    pitch = 2 * np.pi / ring.teeth
    c, sn = np.cos(pitch), np.sin(pitch)
    def mirror(P):   # reflect about the tooth centre line, theta -> pitch - theta
        X, Y = P[..., 0], P[..., 1]
        return np.stack([-c * X + sn * Y, sn * X + c * Y], -1)
    flankB = mirror(flankA)
    # tooth columns, clustered at both flanks
    wid = np.hypot(*(flankB[0] - flankA[0]))
    half = _layered(wid / 2, hd, h0, 0.16 * m * h, 1.0 + 0.22 * h)
    w = np.concatenate([half, wid - half[::-1][1:]]) / wid
    nT = len(w) - 1
    # tooth block rows: 0 = corner level, nJ = tip
    tooth = flankA[:, None] * (1 - w[None, :, None]) + flankB[:, None] * w[None, :, None]
    # bend the tip row onto the tip circle, fading towards the root
    rr = np.linalg.norm(tooth, axis=2)
    r_row = np.linalg.norm(flankA, axis=1)[:, None]
    f = (np.linspace(0, 1, nJ + 1) ** 2)[:, None]
    tooth *= ((1 - f) + f * r_row / rr)[..., None]
    top = np.concatenate([rootA[:-1], tooth[0], mirror(rootA)[::-1][1:]])
    # body block
    if ring.internal:
        r_back, r_break = ring.DL / 2 - 1.0, None
    else:
        r_back = ring.DL / 2 + 1.0
        r_break = ring.A / 2 if ring.gear_location == "De" else None
    th = np.arctan2(top[:, 0], top[:, 1])
    ncol = len(top)
    arcw = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(top, axis=0).T))])
    th_back = 0.5 * th + 0.5 * pitch * arcw / arcw[-1]
    circ = lambda r, t_: np.c_[r * np.sin(t_), r * np.cos(t_)]
    rows = []
    def add_block(a, b, dist):
        L = np.linalg.norm(b - a, axis=1).mean()
        v = (dist(L) / L)[:, None, None]
        return a[None] * (1 - v) + b[None] * v
    if r_break is None:
        body = add_block(top, circ(r_back, th_back), lambda L: _layered(L, hd, h0, 0.3*m*h, 1+0.2*h))
        k_break = None
    else:
        b1 = add_block(top, circ(r_break, th_back), lambda L: _layered(L, hd, h0, 0.3*m*h, 1+0.2*h))
        b2 = add_block(circ(r_break, th_back), circ(r_back, th_back),
                       lambda L: _graded(L, 0.2*m*h, 0.5*m*h, 1+0.2*h))
        body = np.concatenate([b1, b2[1:]]); k_break = len(b1) - 1
    # flange extension beyond the tooth tips, and gap infill at flange level
    ext_r = {"C": ring.Di / 2, "A": ring.De / 2, "De": None}[ring.gear_location]
    r_t = ring.r_tip
    tip_gapA = circ(r_t, np.linspace(0, 1, nA + 1) * np.arctan2(*flankA[-1]))
    left = circ(1, np.zeros(nJ + 1)) * np.interp(
        np.linspace(0, 1, nJ + 1), [0, 1], [ring.r_root, r_t])[:, None]
    gapA = _coons(rootA, tip_gapA, left, flankA)
    upper = np.concatenate([gapA[:, :-1], tooth, mirror(gapA)[:, ::-1][:, 1:]], axis=1)
    grid = [body[::-1], upper[1:]]           # back -> root -> tip
    nb = len(body) - 1
    if ext_r is not None:
        tiprow = upper[-1]
        a = circ(ext_r, np.arctan2(tiprow[:, 0], tiprow[:, 1]))
        L = abs(ext_r - r_t)
        v = (_graded(L, 0.1*m*h, 0.45*m*h, 1+0.2*h) / L)[1:, None, None]
        grid.append(tiprow[None] * (1 - v) + a[None] * v)
    P = np.concatenate(grid)                 # rows x cols x 2
    nr, nc = P.shape[:2]
    j_root, j_tip = nb, nb + nJ
    # cells
    R, Cc = np.meshgrid(np.arange(nr - 1), np.arange(nc - 1), indexing="ij")
    in_body = R < j_root
    in_tooth = (R >= j_root) & (R < j_tip) & (Cc >= nA) & (Cc < nA + nT)
    gear_cells = in_body | in_tooth
    if ring.gear_location == "C":
        other_cells = np.ones_like(gear_cells)              # flange, full plate
    elif ring.gear_location == "A":
        other_cells = np.ones_like(gear_cells)
    else:                                                    # body below the flange
        other_cells = R < (nb - k_break)
    # layers
    z0, z1 = ring.gear_zone
    def zseg(a, b): return np.linspace(a, b, max(2, int(np.ceil((b - a) / dz))) + 1)
    if ring.gear_location == "C":
        z = np.concatenate([zseg(z0, z1), zseg(z1, ring.height)[1:]])
    elif ring.gear_location == "De":
        fine = zseg(z0, z1); L = ring.height - z1
        z = np.concatenate([fine, z1 + _graded(L, dz, 6 * h, 1 + 0.25*h)[1:]])
    else:
        z = np.concatenate([zseg(0, z0), zseg(z0, z1)[1:]])
    zc = 0.5 * (z[1:] + z[:-1])
    gear_layer = (zc > z0) & (zc < z1)
    nid = np.arange(nr * nc).reshape(nr, nc)
    n2 = nr * nc
    quads = np.stack([nid[:-1, :-1], nid[1:, :-1], nid[1:, 1:], nid[:-1, 1:]], -1)
    # orientation
    p2 = P.reshape(-1, 2)
    q0 = quads.reshape(-1, 4)
    area = 0.5 * ((p2[q0[:, 2], 0]-p2[q0[:, 0], 0])*(p2[q0[:, 3], 1]-p2[q0[:, 1], 1])
                  - (p2[q0[:, 3], 0]-p2[q0[:, 1], 0])*(p2[q0[:, 2], 1]-p2[q0[:, 0], 1]))
    if not (np.all(area > 0) or np.all(area < 0)):
        raise RuntimeError("Tooth-gap mesh is folded; check the gear dimensions.")
    if area[0] > 0:
        quads = quads[..., [0, 3, 2, 1]]
    hexes, tags = [], []
    for k in range(len(z) - 1):
        cells = gear_cells if gear_layer[k] else other_cells
        q = quads[cells]
        lo, hi = q + k * n2, q + (k + 1) * n2
        # reference order: (000)(001)(010)(100)(011)(101)(110)(111) in (xi,eta,zeta)
        hexes.append(np.stack([lo[:, 0], hi[:, 0], lo[:, 3], lo[:, 1],
                               hi[:, 3], hi[:, 1], lo[:, 2], hi[:, 2]], 0))
    t = np.concatenate(hexes, axis=1)
    # exposed gear surfaces
    fac = {k: [] for k in ("rootA", "flankA", "tip", "flankB", "rootB")}
    glay = np.where(gear_layer)[0]
    def strip(name, line):
        line = np.asarray(line)
        for k in glay:
            fac[name].append(np.stack([line[:-1] + k*n2, line[1:] + k*n2,
                                       line[1:] + (k+1)*n2, line[:-1] + (k+1)*n2]))
    strip("rootA", nid[j_root, :nA + 1]); strip("flankA", nid[j_root:j_tip + 1, nA])
    strip("tip", nid[j_tip, nA:nA + nT + 1]); strip("flankB", nid[j_root:j_tip + 1, nA + nT])
    strip("rootB", nid[j_root, nA + nT:])
    fac = {k: np.concatenate(v, axis=1) for k, v in fac.items()}
    # all exterior faces except the pitch cut planes and the tagged gear faces
    F = np.array([[0,1,4,2],[3,5,7,6],[0,1,5,3],[2,4,7,6],[0,2,6,3],[1,4,7,5]])
    allf = np.concatenate([t[f] for f in F], axis=1)
    key = np.sort(allf, axis=0)
    _, idx, cnt = np.unique(key, axis=1, return_index=True, return_counts=True)
    ext = allf[:, idx[cnt == 1]]
    col = (ext % n2) % nc
    ext = ext[:, ~(np.all(col == 0, 0) | np.all(col == nc - 1, 0))]
    tagged = {tuple(q) for v in fac.values() for q in np.sort(v, axis=0).T}
    keep = np.array([tuple(q) not in tagged for q in np.sort(ext, axis=0).T])
    fac["other"] = ext[:, keep]
    # compact numbering
    used = np.unique(t); new = -np.ones(n2 * len(z), int); new[used] = np.arange(len(used))
    t = new[t]; fac = {k: new[v] for k, v in fac.items()}
    node2d, layer = used % n2, used // n2
    p = np.vstack([p2[node2d].T, z[layer]]) * 1e-3
    # depth below, and position on, the gap-A profile
    from scipy.spatial import cKDTree
    fine = np.linspace(0, arc[-1], 6000)
    prof = on_profile(fine)
    d, i = cKDTree(prof).query(p2)
    solid = np.zeros(n2, bool); solid[np.unique(quads[gear_cells])] = True
    on = np.zeros(n2, bool)
    on[nid[j_root, :nA + 1]] = True; on[nid[j_root:j_tip + 1, nA]] = True
    d[on] = 0.0
    info = dict(nr=nr, nc=nc, j_root=j_root, j_tip=j_tip, nA=nA, nT=nT, n2=n2,
                fillet_mm=rho, profile_length_mm=arc[-1], nodes=len(used), cells=t.shape[1],
                gear_layers=(int(glay[0]), int(glay[-1] + 1)))
    return GapMesh(ring, p, t, node2d, layer, z * 1e-3, p2 * 1e-3, d * 1e-3,
                   fine[i] / arc[-1], prof[i] * 1e-3, solid, fac, info)
