"""Sector gears: the joined model against one directly meshed arc and against exact solutions."""
import numpy as np
import pytest
import scipy.sparse as sp
from scipy.spatial import cKDTree
from ringsim.geometry import SectorGear, build_mesh
from ringsim.mechanics import Factor, MechFEM
from ringsim.ring import face_area, lame, rotation
from ringsim import measure as mm
from ringsim.calibrate import apply, label
from ringsim.distortion import Setup, run_distortion
from ringsim.process import Process
from ringsim.run import default_case
from ringsim.sector import SectorPart, _mirror_order, end_meshes, end_piece, gap_ranks

SMALL = dict(module=10.0, teeth=40, arc_teeth=4, rim=20.0, face_width=20.0, end_length=30.0)


class Whole:
    """The complete arc as one ordinary mesh."""
    def __init__(self, part):
        gm, ring = part.gm, part.ring; P, T, self.first = [], [], []; n = 0
        blocks = [(gm.p, gm.t, a, 1) for a in part.angles()]
        if part.end:
            b = ring.arc_teeth * np.pi / ring.teeth; blocks = [(part.end.p, part.end.t, b, -1)] + blocks + [(part.end.p, part.end.t, b, 1)]
        for p, t, a, s in blocks:
            c, d = np.cos(a), np.sin(a); q = np.stack([p[0]*c + p[1]*d, p[1]*c - p[0]*d, p[2]]); q[0] *= s
            P.append(q); T.append((t if s > 0 else t[_mirror_order()]) + n); n += q.shape[1]
        P, T = np.concatenate(P, 1), np.concatenate(T, 1); tree = cKDTree(P.T); same = tree.query_ball_point(P.T, 1e-7); keep = np.array([min(q) for q in same])
        u, inv = np.unique(keep, return_inverse=True); self.p, self.t = P[:, u], inv[T]; self.fem = MechFEM(self.p, self.t); self.map = np.split(inv, np.cumsum([b[0].shape[1] for b in blocks])[:-1])
        Kb, G = lame(); K = self.fem.stiffness(np.full(self.fem.ne, Kb), np.full((8, self.fem.ne), 2 * G)); self.Q = rotation(self.p); self.K = (self.Q @ K @ self.Q.T).tocsr()

    def rigid(self):
        x, y, z = self.p; o, e = 0*x, 0*x + 1; M = np.stack([np.stack(q, 1) for q in ((e, o, o), (o, e, o), (o, o, e), (o, -z, y), (z, o, -x), (-y, x, o))], -1)
        return np.linalg.qr(self.Q @ M.reshape(-1, 6))[0]

    def solve(self, f):
        """f: force per block in cylindrical components."""
        b = np.zeros((self.p.shape[1], 3))
        for i, q in zip(self.map, f): np.add.at(b, i, q)
        K = self.K + sp.identity(self.K.shape[0]) * 1e-10 * self.K.diagonal().mean(); F = Factor(K); R = self.rigid(); u = 0 * b.ravel()
        for _ in range(3): u = u + F.solve(b.ravel() - self.K @ u).reshape(-1); u -= R @ (R.T @ u)       # takes out the effect of the soft springs
        F.free(); return u.reshape(-1, 3)

    def gather(self, part, u, ends):
        """The joined model's answer on this mesh without rigid motion; also the largest mismatch where pieces meet."""
        v = [q for q in u]; v = [ends[0]] + v + [ends[1]] if part.end else v; s = np.zeros((self.p.shape[1], 3)); n = np.zeros(len(s))
        for i, q in zip(self.map, v): np.add.at(s, i, q); np.add.at(n, i, 1)
        s /= n[:, None]; gap = max(np.abs(s[i] - q).max() for i, q in zip(self.map, v)); R = self.rigid(); w = s.ravel(); return (w - R @ (R.T @ w)).reshape(-1, 3), gap


def forces(part, seed=0):
    """Two self-balanced loads like those of the hardened layer: strain near the left gap, unsymmetric along the scan."""
    gm = part.gm; fem = MechFEM(gm.p, gm.t); g = fem.gauss_points(); r = np.hypot(g[..., 0], g[..., 1]) * 1e3; a = np.arctan2(g[..., 0], g[..., 1]); Kb, G = lame(); out = []
    for w in (1.0, 0.7):
        near = np.exp(-(a / 0.03)**2) + (w == 1.0) * 0.6 * np.exp(-((a - 2*np.pi/part.ring.teeth) / 0.03)**2); e = 4e-3 * w * np.exp(-((r - part.ring.r_root) / 6)**2) * (1 + 20 * g[..., 2]) * near
        if w < 1: e = np.where(part.left[None], e, 0)
        s = np.zeros(e.shape + (6,)); s[..., :3] = (3 * Kb * e)[..., None]; s[..., 0] += 2 * G * 0.5 * e; out.append((rotation(gm.p) @ fem.force(s).ravel()).reshape(-1, 3))
    return out


@pytest.mark.parametrize("kw", [dict(), dict(teeth_on="inside", rim=25.0), dict(end_length=0.0), dict(arc_teeth=2), dict(arc_teeth=7, end_length=60.0), dict(arc_teeth=3, end_length=0.0)])
@pytest.mark.parametrize("order", ["sequential", "skip"])
def test_joined_part_equals_direct_mesh(kw, order):
    ring = SectorGear(**(SMALL | kw)); gm = build_mesh(ring, h=6.0); part = SectorPart(gm, ring); W = Whole(part); two, one = forces(part)
    f = part.loads(two, one, order); u, ends = part.displacement(f); ref = W.solve(f); got, gap = W.gather(part, u, ends); big = np.abs(ref).max()
    assert gap < 1e-7 * big and np.abs(got - ref).max() < 1e-6 * big


def test_uniform_growth_is_exact():
    """The same strain everywhere only makes the part larger."""
    ring = SectorGear(**SMALL); gm = build_mesh(ring, h=6.0); part = SectorPart(gm, ring); Kb, _ = lame(); e0 = 1e-3; f = []
    for p, t in ((gm.p, gm.t), (part.end.p, part.end.t)):
        fem = MechFEM(p, t); s = np.zeros((8, fem.ne, 6)); s[..., :3] = 3 * Kb * e0; f.append((rotation(p) @ fem.force(s).ravel()).reshape(-1, 3))
    u, ends = part.displacement([f[1] * [1, -1, 1]] + [f[0]] * ring.arc_teeth + [f[1]]); W = Whole(part); got, _ = W.gather(part, u, ends)
    x = (W.Q @ (e0 * W.p.T).ravel()); R = W.rigid(); x -= R @ (R.T @ x); assert np.abs(got.ravel() - x).max() < 1e-7 * np.abs(x).max()


def test_earlier_gaps_mean_equals_direct_sum():
    ring = SectorGear(**(SMALL | dict(arc_teeth=5))); gm = build_mesh(ring, h=7.0); part = SectorPart(gm, ring); two, one = forces(part); N = ring.arc_teeth; K = part.pieces[1].K
    for order in ("sequential", "skip"):
        r = gap_ranks(order, N); f = part.loads(two, one, order); got = part.earlier(two, one, order); ref = np.zeros_like(got)
        for p in range(N):
            for m in (0, 1):
                now = sorted((r[p], r[p+1]))[m]; w = [float(p > 0 and r[0] < now)] + [0.0 if abs(q - p) < 2 else 0.5 * (int(r[q] < now) + int(r[q+1] < now)) for q in range(N)] + [float(p < N - 1 and r[N] < now)]
                u = part.displacement([q * c for q, c in zip(f, w)])[0][p] if any(w) else 0 * two; ref[m] += (part.mirror(u) if r[p] > r[p+1] else u) / N
        for m in (0, 1):                                                       # compare the forces: rigid motion plays no part
            a, b = K @ got[m].ravel(), K @ ref[m].ravel(); assert np.abs(b).max() > 0 and np.abs(a - b).max() < 1e-6 * np.abs(b).max()


def strained(part, field):
    """Answer of the part to a strain field(r in m) that is equal in all directions of the plane and zero along the axis."""
    Kb, G = lame(); f = []
    for m in [part.gm] + ([part.end] if part.end else []):
        fem = MechFEM(m.p, m.t); g = fem.gauss_points(); e = field(np.hypot(g[..., 0], g[..., 1])); s = np.zeros(e.shape + (6,)); s[..., 0] = s[..., 1] = (2*Kb + 2*G/3) * e; s[..., 2] = 2 * (Kb - 2*G/3) * e
        f.append((rotation(m.p) @ fem.force(s).ravel()).reshape(-1, 3))
    return part.displacement([f[1] * [1, -1, 1]] + [f[0]] * part.N + [f[1]] if part.end else [f[0]] * part.N)


@pytest.mark.parametrize("kw", [dict(teeth=60, arc_teeth=8), dict(teeth=60, arc_teeth=8, teeth_on="inside"), dict(teeth=60, arc_teeth=9, end_length=0.0)])
def test_bending_strain_has_an_exact_solution(kw):
    """The strain A + B ln r, equal in all directions of the plane, fits together without stress in an arc with free ends, whatever its
    outline: ur = r (A + B ln r - B), ut = B r a. Teeth and all, the back circle grows by the share A + B ln R - B and the arc closes or opens by B."""
    ring = SectorGear(**(SMALL | kw)); gm = build_mesh(ring, h=4.0); part = SectorPart(gm, ring); B = 2e-3; r0 = ring.r_root * 1e-3; e = lambda r: B * np.log(r / r0); u, ends = mm.align(part, *strained(part, e)); M = mm.measure_sector(part, u, ends)
    R, b = ring.r_back, np.radians(ring.angle / 2); g = e(R * 1e-3) - B; new, ang = R * (1 + g), b * (1 + B); q = M["back"]; near = lambda x, y, t=0.01: abs(x - y) < t * abs(y)
    assert near(q["radius"], R * g) and near(q["chord"], 2 * R * (g * np.sin(b) + np.cos(b) * b * B)) and near(q["rise"], R * (g * (1 - np.cos(b)) + np.sin(b) * b * B)) and new > 0 and ang > 0
    a = np.pi / ring.teeth; rp = ring.r_pitch; gp = e(rp * 1e-3) - B; T = M["teeth"]; pitch = 2 * rp * (gp * np.sin(a) + np.cos(a) * a * B)
    assert np.abs(T["left"]["single_pitch"] - pitch).max() < 2e-4 and np.abs(T["right"]["single_pitch"] - pitch).max() < 2e-4                      # mm
    ut = ring.r_tip * (e(ring.r_tip * 1e-3) - B) - R * g; assert np.abs(M["depth"]["tip"] - ut * (-1 if ring.internal else 1)).max() < 1e-3 * B * abs(ring.r_tip - R); assert M["upper face"]["flatness"] < 1e-3 * R * B


def test_measures_ignore_how_the_part_lies():
    ring = SectorGear(**SMALL); gm = build_mesh(ring, h=6.0); part = SectorPart(gm, ring); two, one = forces(part); u, ends = mm.align(part, *part.displacement(part.loads(two, one, "sequential"))); T = mm.table(mm.measure_sector(part, u, ends))
    c = np.array([2e-4, -1e-4, 3e-4, 1e-6, -2e-6, 5e-7]); off = lambda p, t, s=1: mm._rigid_modes(s * (np.arctan2(p[0], p[1]) + t), np.hypot(p[0], p[1]) * 1e3, p[2] * 1e3 - ring.height / 2) @ c; last = part.N * np.pi / ring.teeth
    v, e = mm.align(part, u + np.stack([off(gm.p, t) for t in part.angles()]), [q + off(part.end.p, last, s) for s, q in zip((-1, 1), ends)])
    assert np.allclose(v, u, atol=1e-12) and np.allclose([r[1] for r in mm.table(mm.measure_sector(part, v, e))], [r[1] for r in T], atol=1e-9)


def test_profile_and_lead_do_not_see_the_bending():
    """The same hardening on a short and a long part gives a middle tooth the same profile and lead."""
    out = []
    for n in (6, 14):
        ring = SectorGear(**(SMALL | dict(teeth=60, arc_teeth=n))); gm = build_mesh(ring, h=6.0); part = SectorPart(gm, ring); two, one = forces(part); T = mm.measure_sector(part, *mm.align(part, *part.displacement(part.loads(two, one, "sequential"))))["teeth"]; out.append([T[s][k][n // 2] for s in ("left", "right") for k in ("profile_slope", "lead_slope", "lead_range")])
    assert np.allclose(out[0], out[1], rtol=0.01, atol=1e-6)


def test_measuring_ball_for_few_and_many_teeth():
    """The ball touches both flanks at the pitch circle; its centre follows from the involute (ISO 21771)."""
    for on in ("outside", "inside"):
        for z in (15, 25, 40, 80, 200):
            r = SectorGear(module=10.0, teeth=z, arc_teeth=4, teeth_on=on, end_length=0.0, rim=20.0); D, am, rc = mm.ball(r); assert abs(rc - r.r_pitch) < 0.2 and 14 < D < 20


def test_end_pieces_fit_the_last_gaps():
    """End meshes: right volume, right-handed, and they meet the toothed pitches node for node."""
    for on in ("outside", "inside"):
        ring = SectorGear(teeth_on=on); gm = build_mesh(ring, h=4.0); E = end_meshes(ring, gm); x, y = gm.p[:2] * 1e3; L = E[1]["nodes"]; b = ring.arc_teeth * np.pi / ring.teeth
        a = np.arctan2(L[:, 0], L[:, 1]); assert abs(a.max() - np.radians(ring.angle / 2)) < 1e-9 and abs(a.min() - b) < 1e-9
        V = [MechFEM(e["nodes"].T * 1e-3, e["cells"].T).vol for e in E]; assert min(v.min() for v in V) > 0 and abs(V[0].sum() / V[1].sum() - 1) < 1e-9
        t = a[:, None]; edge = L[np.abs(a - b) < 1e-9]; last = part_edge = gm.p.T[np.abs(np.arctan2(x, y) - 2 * np.pi / ring.teeth) < 1e-9] * 1e3; r = lambda q: np.round(np.c_[np.hypot(q[:, 0], q[:, 1]), q[:, 2]], 6)
        assert set(map(tuple, r(edge))) == set(map(tuple, r(last))) and end_piece(gm, ring).info["quality"]["edge_ratio_worst"] < 6


def test_wrong_inputs_are_refused():
    for kw, word in ((dict(arc_teeth=59), "arc_teeth"), (dict(end_length=10.0), "end_length"), (dict(rim=3.0), "rim"), (dict(teeth_on="top"), "teeth_on"), (dict(rim=600.0), "rim"), (dict(arc_teeth=57, end_length=120.0), "ends")):
        with pytest.raises(ValueError, match=word): SectorGear(**kw)
    from ringsim.distortion import GapModel
    with pytest.raises(ValueError, match="tempering"): GapModel(SectorGear(**SMALL), Setup(tempering=True), h=6.0)
    from ringsim.geometry import Ring
    with pytest.raises(ValueError, match="fixture_inplane"): GapModel(Ring(), Setup(fixture_inplane=1e8), h=6.0)


def test_case_file_and_label():
    c = default_case(sector=True); assert "ring" not in c and isinstance(apply(c, np.zeros(7))[0], SectorGear) and label(c)[0] == "uncalibrated, trend only" and label(c, dict(domain={}))[0] == "uncalibrated, trend only"


def test_whole_calculation(tmp_path):
    """Coarse run of a small part from heat to shape: files, signs and symmetry."""
    from ringsim import fields
    from ringsim.observe import summary
    ring = SectorGear(module=10.0, teeth=50, arc_teeth=4, rim=30.0, face_width=24.0, end_length=30.0); o = run_distortion(ring, process=Process(coil_length=10.0), setup=Setup(mech_dt=1.0, fixture_stiffness=1e8, fixture_inplane=1e8), h=6.0, dt=0.4, h_ring=6.0)
    assert o["u"].shape == (4, o["model"].gm.p.shape[1], 3) and len(o["ends"]) == 2 and np.isfinite([r[1] for r in mm.table(o["measures"])]).all() and o["ends"][0]["HV"].max() > 550
    fields.save(o, tmp_path / "f.npz"); f = fields.load(tmp_path / "f.npz"); x = fields.ring_points(f); assert int(f["arc_teeth"]) == 4 and x.shape[0] == 4 and abs(x[..., 0].max() + x[..., 0].min()) < 1e-3
    s = summary(o); assert len(s["table/values"]) == len(mm.table(o["measures"])) and s["depth/root"].max() > 0.5
