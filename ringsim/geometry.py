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
    profile_shift: float = 0.0   # x, positive = thicker teeth, internal gears too; tip and root stay as given above
    tooth_thinning: float = 0.0  # mm taken off the tooth thickness on the reference circle (arc), for backlash

    def __post_init__(self):
        if self.gear_location not in LOCATIONS:
            raise ValueError(f"gear_location must be one of {LOCATIONS}")
        want = {"C": self.C, "De": self.De, "A": self.A}[self.gear_location]
        if abs(2 * self.r_tip - want) > 0.02 * want:
            raise ValueError(
                f"Tip diameter from module and teeth is {2*self.r_tip:.1f} mm but "
                f"{self.gear_location} is {want:.1f} mm. Change module, teeth or diameter.")
        check_teeth(self)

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
    def thicker(self):
        """Half angle by which a tooth is wider than on a gear without profile shift and thinning."""
        return (2 * self.profile_shift * np.tan(np.radians(self.pressure_angle)) - self.tooth_thinning / self.module) / self.teeth
    @property
    def gap_half_pitch(self):
        """Half angle of the tooth gap on the reference circle."""
        return np.pi / (2 * self.teeth) - self.thicker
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


def check_teeth(g):
    """Refuse a profile shift or thinning that leaves no gap, no tooth or no room for the fillet."""
    gap = 2 * gap_half_angle(g, np.array([g.r_tip, g.r_root])); tooth = 2 * np.pi / g.teeth - gap
    if gap[1] <= 0 or tooth[0] <= 0:
        raise ValueError(f"Profile shift {g.profile_shift:g} and tooth thinning {g.tooth_thinning:g} mm leave no "
                         f"{'tooth gap at the root' if gap[1] <= 0 else 'tooth at the tip'}. Check their size and sign.")
    if g.profile_shift or g.tooth_thinning:
        try: gap_profile(g)
        except ValueError:
            raise ValueError(f"Profile shift {g.profile_shift:g} and tooth thinning {g.tooth_thinning:g} mm leave no room for "
                             "a rounded root. Check their size and sign, and set addendum and dedendum from the real tip and root.") from None


@dataclass
class SectorGear:
    """A separate arc-shaped part with teeth, a plain plate of constant thickness. Dimensions in mm.
    Defaults are PLACEHOLDERS, not a product."""
    teeth_on: str = "outside"    # outside or inside of the arc
    module: float = 14.0
    teeth: int = 60              # teeth of the full circle; module x teeth is the pitch diameter
    arc_teeth: int = 12          # whole teeth that exist; arc_teeth + 1 gaps are hardened
    face_width: float = 80.0
    rim: float = 60.0            # steel behind the root circle
    end_length: float = 50.0     # on the pitch circle from the middle of the end gap to the cut face; 0 = cut through the middle of the gap
    pressure_angle: float = 20.0
    addendum: float = 1.0        # x module
    dedendum: float = 1.25       # x module
    fillet: float = 0.38         # x module, reduced if the gap is too narrow
    profile_shift: float = 0.0   # as in Ring
    tooth_thinning: float = 0.0  # as in Ring

    def __post_init__(self):
        if self.teeth_on not in ("outside", "inside"):
            raise ValueError("teeth_on must be outside or inside")
        if not 2 <= self.arc_teeth <= self.teeth - 2:
            raise ValueError(f"arc_teeth must be from 2 to {self.teeth - 2}, two fewer than the full circle.")
        if self.face_width <= 0 or self.rim < self.module:
            raise ValueError("The face width must be positive and the rim behind the teeth at least one module thick.")
        if self.r_back <= 0:
            raise ValueError("The rim is thicker than the radius of the root circle.")
        if self.end_length and self.end_length < 0.6 * np.pi * self.module:
            raise ValueError(f"end_length must be 0 or at least {0.6 * np.pi * self.module:.1f} mm (0.6 pitch), so that steel is left beside the end gap.")
        if self.angle >= 350:
            raise ValueError(f"The part would cover {self.angle:.0f} degrees. Its ends must stay apart: use 350 degrees or less.")
        check_teeth(self)

    internal = property(lambda self: self.teeth_on == "inside")
    r_pitch, r_tip, r_root, r_base, thicker, gap_half_pitch = (getattr(Ring, k) for k in ("r_pitch", "r_tip", "r_root", "r_base", "thicker", "gap_half_pitch"))
    r_back = property(lambda self: self.r_root + (self.rim if self.internal else -self.rim))
    gear_location = property(lambda self: "arc")
    height = property(lambda self: self.face_width)
    DL = property(lambda self: 2 * self.r_back)
    gear_zone = property(lambda self: (0.0, self.face_width))
    blocked = property(lambda self: (False, False))
    end_angle = property(lambda self: self.end_length / self.r_pitch)                    # rad
    angle = property(lambda self: self.arc_teeth * 360 / self.teeth + 2 * np.degrees(self.end_angle))      # degrees, end to end

    def as_dict(self): return asdict(self)


def part_of(case):
    """The part of a case file: a SectorGear when it has a block "sector", otherwise the Ring in the block "ring"."""
    return SectorGear(**case["sector"]) if "sector" in case else Ring(**case["ring"])


def _inv(a): return np.tan(a) - a


def gap_half_angle(ring, r):
    """Half angle of the tooth gap at radius r (involute flank)."""
    r = np.asarray(r, float)
    a0 = np.radians(ring.pressure_angle)
    ar = np.arccos(np.clip(ring.r_base / np.maximum(r, ring.r_base), -1, 1))
    half = np.pi / (2 * ring.teeth) + _inv(a0) - _inv(ar)   # external-tooth shape
    return (half if ring.internal else np.pi / ring.teeth - half) - ring.thicker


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


def _sizes(L, first, last, growth):
    """Points 0..L: cells start at about `first` and grow by `growth` to at most `last`."""
    h = [first]
    while sum(h) < L:
        h.append(min(h[-1] * growth, last))
    if len(h) > 1 and sum(h) - L > 0.5 * h[-1]:
        h.pop()
    h = np.array(h) * L / sum(h)
    return np.concatenate([[0], np.cumsum(h)])


def _geometric(L, n, first):
    """Points 0..L in n cells, the first one `first` long, all others growing by one ratio."""
    first = min(first, 1.6 * L / n)                         # never shrink steeply where the tooth is thin
    f = lambda q: first * (n if abs(q - 1) < 1e-9 else (q**n - 1) / (q - 1)) - L
    q = brentq(f, 0.3, 5.0)
    x = np.concatenate([[0], np.cumsum(first * q ** np.arange(n))]); return x * (L / x[-1])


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
    lines: dict            # 2D node numbers along named lines: surfaceA and surfaceB (root centre to tip
                           # corner), tip, left and right (cut planes), back

    def to_skfem(self):
        from skfem import MeshHex
        return MeshHex(self.p, self.t)


CORNERS = ((0, (1, 2, 3)), (1, (0, 4, 5)), (2, (0, 4, 6)), (3, (0, 5, 6)), (4, (1, 2, 7)), (5, (1, 3, 7)), (6, (2, 3, 7)), (7, (4, 5, 6)))
EDGES = ((0, 1), (0, 2), (0, 3), (1, 4), (1, 5), (2, 4), (2, 6), (3, 5), (3, 6), (4, 7), (5, 7), (6, 7))


def cell_quality(p, t):
    """Per cell: aspect ratio (longest over shortest edge), scaled Jacobian (1 = right angles,
    <= 0 = folded) and the corner angle furthest from 90 degrees."""
    X = p[:, t].transpose(2, 1, 0); L = np.stack([np.linalg.norm(X[:, a] - X[:, b], axis=1) for a, b in EDGES], 1)
    J, A = [], []
    for a, n in CORNERS:
        e = [X[:, m] - X[:, a] for m in n]; e = [v / np.linalg.norm(v, axis=1)[:, None] for v in e]
        J.append(np.einsum("ij,ij->i", np.cross(e[0], e[1]), e[2]))
        A += [np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", e[i], e[j]), -1, 1))) for i, j in ((0, 1), (0, 2), (1, 2))]
    J, A = np.stack(J, 1), np.stack(A, 1); J = J * np.sign(np.median(J, 0))
    return L.max(1) / L.min(1), J.min(1), A[np.arange(len(A)), np.abs(A - 90).argmax(1)]


def quality_summary(p, t):
    """Numbers to show with every mesh."""
    ar, sj, ang = cell_quality(p, t); w = ang[np.abs(ang - 90).argmax()]
    return dict(cells=int(t.shape[1]), hexahedra_share=1.0, edge_ratio_median=float(np.median(ar)), edge_ratio_95=float(np.percentile(ar, 95)), edge_ratio_worst=float(ar.max()),
                edge_ratio_over_5=float((ar > 5).mean()), scaled_jacobian_worst=float(sj.min()), corner_angle_worst=float(w), corner_angle_over_150=float((np.abs(ang - 90) > 60).mean()))


def build_mesh(ring, h=2.0, dz=1.0, first=0.27):
    """Hexahedra only. h: edge length in mm along the tooth surface and (times dz) along the scan;
    the first cell below the heated surface is `first` * h deep. Refining h refines every direction.
    Small teeth get smaller cells: at most 0.3 module."""
    s = 1 if ring.internal else -1; m = ring.module; h = min(h, 0.3 * m); dz = dz * h; h1 = first * h
    x, y, arc, mid, rho = gap_profile(ring)
    def on_profile(q):
        return np.c_[np.interp(q, arc, x), np.interp(q, arc, y)]
    nA = max(3, int(round(arc[mid] / h)))
    rootA = on_profile(np.linspace(0, arc[mid], nA + 1))          # centre -> corner
    row = _sizes(arc[-1] - arc[mid], 0.6 * h, h, 1.25)
    nJ = len(row) - 1; flankA = on_profile(arc[mid] + row)        # corner -> tip
    pitch = 2 * np.pi / ring.teeth
    c, sn = np.cos(pitch), np.sin(pitch)
    def mirror(P):   # reflect about the tooth centre line, theta -> pitch - theta
        X, Y = P[..., 0], P[..., 1]
        return np.stack([-c * X + sn * Y, sn * X + c * Y], -1)
    flankB = mirror(flankA)
    # tooth columns: the same number in every row, the first cell equally deep in every row
    wid = np.linalg.norm(flankB - flankA, axis=1); nH = max(3, int(round(0.5 * wid.min() / h1))); nT = 2 * nH
    w = np.stack([_geometric(0.5 * q, nH, h1) for q in wid])
    w = np.concatenate([w, wid[:, None] - w[:, ::-1][:, 1:]], 1) / wid[:, None]
    # tooth block rows: 0 = corner level, nJ = tip
    tooth = flankA[:, None] * (1 - w[..., None]) + flankB[:, None] * w[..., None]
    # bend the tip row onto the tip circle, fading towards the root
    rr = np.linalg.norm(tooth, axis=2)
    r_row = np.linalg.norm(flankA, axis=1)[:, None]
    f = ((row / row[-1]) ** 2)[:, None]
    tooth *= ((1 - f) + f * r_row / rr)[..., None]
    top = np.concatenate([rootA[:-1], tooth[0], mirror(rootA)[::-1][1:]])
    # body block
    if ring.gear_location == "arc":
        r_back, r_break = ring.r_back, None
    elif ring.internal:
        r_back, r_break = ring.DL / 2 - 1.0, None
    else:
        r_back = ring.DL / 2 + 1.0
        r_break = ring.A / 2 if ring.gear_location == "De" else None
    ncol = len(top); th = np.arctan2(top[:, 0], top[:, 1])
    even = np.linspace(0, pitch, ncol)
    circ = lambda r, t_: np.c_[r * np.sin(t_), r * np.cos(t_)]
    # under the teeth the rows start further apart than under the heated root
    arcw = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(top, axis=0).T))]); q = np.minimum(arcw, arcw[-1] - arcw)
    under = np.clip((q - q[nA]) / max(q.max() - q[nA], 1e-9), 0, 1); under = np.sin(0.5 * np.pi * under) ** 2
    def fan(a, r1, a0, a1, d, relax):
        """Rows from the line a to the circle r1: angles run from a0 to a1, d: row positions 0..1 per column."""
        r0 = np.linalg.norm(a, axis=1); r = r0[None] + (r1 - r0)[None] * d
        k = np.clip(np.abs(r - r0[None]) / relax, 0, 1); k = k * k * (3 - 2 * k)
        ang = a0[None] * (1 - k) + a1[None] * k; return np.stack([r * np.sin(ang), r * np.cos(ang)], -1)
    def positions(L, h_a, cap):
        x = _sizes(L, h_a, cap, 1.2)[:, None]; z = min(L, 1.6 * m); u = np.minimum(x / z, 1)
        return (x + 1.6 * under * x * (1 - u) ** 2) / L
    if r_break is None:
        L = abs(r_back - ring.r_root); body = fan(top, r_back, th, even, positions(L, h1, 2.4 * h), min(L, 1.2 * m)); k_break = None
    else:
        L = abs(r_break - ring.r_root); b1 = fan(top, r_break, th, even, positions(L, h1, 1.6 * h), L)
        v = _sizes(abs(r_back - r_break), 1.2 * h, 1.8 * h, 1.2); v = v / v[-1]
        b2 = fan(circ(r_break, even), r_back, even, even, np.repeat(v[:, None], ncol, 1), 1.0)
        body = np.concatenate([b1, b2[1:]]); k_break = len(b1) - 1
    # flange extension beyond the tooth tips, and gap infill at flange level
    ext_r = {"C": ring.Di / 2, "A": ring.De / 2, "De": None}[ring.gear_location] if ring.gear_location != "arc" else None
    r_t = ring.r_tip
    tip_gapA = circ(r_t, np.linspace(0, 1, nA + 1) * np.arctan2(*flankA[-1]))
    left = circ(1, np.zeros(nJ + 1)) * (ring.r_root + (r_t - ring.r_root) * row / row[-1])[:, None]
    gapA = _coons(rootA, tip_gapA, left, flankA)
    upper = np.concatenate([gapA[:, :-1], tooth, mirror(gapA)[:, ::-1][:, 1:]], axis=1)
    grid = [body[::-1], upper[1:]]           # back -> root -> tip
    nb = len(body) - 1
    if ext_r is not None:
        tiprow = upper[-1]; tt = np.arctan2(tiprow[:, 0], tiprow[:, 1]); L = abs(ext_r - r_t); v = _sizes(L, 0.6 * h, 2.4 * h, 1.2) / L
        grid.append(fan(tiprow, ext_r, tt, even, np.repeat(v[:, None], ncol, 1), min(L, 1.2 * m))[1:])
    P = np.concatenate(grid)                 # rows x cols x 2
    nr, nc = P.shape[:2]
    j_root, j_tip = nb, nb + nJ
    # cells
    R, Cc = np.meshgrid(np.arange(nr - 1), np.arange(nc - 1), indexing="ij")
    in_body = R < j_root
    in_tooth = (R >= j_root) & (R < j_tip) & (Cc >= nA) & (Cc < nA + nT)
    gear_cells = in_body | in_tooth
    if ring.gear_location in ("C", "arc"):
        other_cells = np.ones_like(gear_cells)              # flange, full plate; a sector gear has none
    elif ring.gear_location == "A":
        other_cells = np.ones_like(gear_cells)
    else:                                                    # body below the flange
        other_cells = R < (nb - k_break)
    # layers
    z0, z1 = ring.gear_zone
    def zseg(a, b): return np.linspace(a, b, max(2, int(np.ceil((b - a) / dz))) + 1)
    if ring.gear_location == "arc":
        z = zseg(z0, z1)
    elif ring.gear_location == "C":
        z = np.concatenate([zseg(z0, z1), zseg(z1, ring.height)[1:]])
    elif ring.gear_location == "De":
        fine = zseg(z0, z1); L = ring.height - z1
        z = np.concatenate([fine, z1 + _sizes(L, dz, 2 * dz, 1.2)[1:]])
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
    present = np.zeros(n2, bool); present[node2d] = True; keep = lambda i: np.asarray(i)[present[i]]
    lines = dict(surfaceA=np.r_[nid[j_root, :nA], nid[j_root:j_tip + 1, nA]], tip=nid[j_tip, nA:nA + nT + 1],
                 surfaceB=np.r_[nid[j_root, nc - 1:nA + nT:-1], nid[j_root:j_tip + 1, nA + nT]],
                 left=keep(nid[:, 0]), right=keep(nid[:, -1]), back=nid[0])
    info = dict(nr=nr, nc=nc, j_root=j_root, j_tip=j_tip, nA=nA, nT=nT, n2=n2,
                fillet_mm=rho, profile_length_mm=arc[-1], nodes=len(used), cells=t.shape[1],
                gear_layers=(int(glay[0]), int(glay[-1] + 1)), size_mm=h, first_cell_mm=h1, dz_mm=dz, quality=quality_summary(p, t))
    return GapMesh(ring, p, t, node2d, layer, z * 1e-3, p2 * 1e-3, d * 1e-3,
                   fine[i] / arc[-1], prof[i] * 1e-3, solid, fac, info, lines)
