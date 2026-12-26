"""Phase 2: from the temperature history of one gap to the shape of the whole ring.

1. Gap 1: heat model and stress model of a gap whose neighbours are not hardened yet.
2. Gap 2: the same for the next gap, starting from the state gap 1 left in the shared tooth.
   In both runs the rest of the ring resists with its own stiffness.
3. The permanent strain left in the sector is placed in every pitch of the 360 degree ring in
   the chosen order, and the ring is released from the fixture and measured.
"""
import time
from dataclasses import asdict, dataclass
import numpy as np
from scipy.spatial import cKDTree
from .geometry import Ring, SectorGear, build_mesh, gap_half_angle
from .materials import Material
from .measure import align, measure, measure_sector
from .mechanics import MechFEM, Model, State, _IJ
from .process import Process
from .ring import Chain, CyclicRing, face_area, fixture_springs, lame, plane_nodes, rest_of_ring
from .sector import SectorChain, SectorPart, end_meshes, end_piece
from .solver import simulate, temper, tempered

import scipy.sparse as sp

ORDERS = ("sequential", "skip")
SETUP_RANGES = dict(fixture_stiffness=("N/m", 0, 1e13), fixture_inplane=("N/m", 0, 1e13), bolt_holes=("-", 0, 400), bolt_hole_d=("mm", 0, 100),
                    prior_hoop_stress=("MPa", -400, 400), tempering_temperature=("C", 20, 650),
                    tempering_time=("h", 0.0, 100), mech_dt=("s", 0.05, 2.0))


@dataclass
class Setup:
    """Everything the ring calculation needs besides ring, material and recipe. PLACEHOLDERS."""
    order: str = "sequential"           # sequential: gap 1, 2, 3 ...; skip: every second gap, then the ones between
    fixture_stiffness: float = 0.0      # N/m, axial, whole ring, spread over the drawing's upper face; 0 = free
    bolt_holes: int = 36                # number of holes on the bolt circle of the hardened ring
    bolt_hole_d: float = 14.0
    prior_hoop_stress: float = 0.0      # MPa at the gear side before hardening, falling linearly to the opposite at the raceway
    tempering: bool = False
    tempering_temperature: float = 180.0
    tempering_time: float = 2.0         # hours
    mech_dt: float = 0.3                # s, stress step while the coil moves
    earlier_gaps: bool = True           # repeat the two gaps with the mean stress that all earlier gaps leave in the ring
    fixture_inplane: float = 0.0        # N/m, sector gears only: hold in the plane of the part, spread over the same face; 0 = free to slide

    def __post_init__(self):
        if self.order not in ORDERS:
            raise ValueError(f"order must be one of {ORDERS}")
        for k, (u, lo, hi) in SETUP_RANGES.items():
            if not lo <= getattr(self, k) <= hi:
                raise ValueError(f"{k} = {getattr(self, k)} {u} is outside {lo} to {hi} {u}")

    def as_dict(self): return asdict(self)


class Recorder:
    """Keeps the nodal fields the stress model needs, at growing intervals."""
    def __init__(self, dt, t_steady=None):
        self.dt, self.next, self.out, self.hot = dt, dt, [], 0.0

    def __call__(self, t, T, ph, HP):
        if T.max() > self.hot + 1 or T.max() > 300:
            self.quiet = t
        self.hot = T.max()
        if t < self.next - 1e-6:
            return
        self.out.append((t, T.astype(np.float32), {k: v.astype(np.float32) for k, v in ph.items()}, HP.astype(np.float32)))
        grow = max(0.0, t - getattr(self, "quiet", t))
        self.next = t + self.dt * (1 + 0.6 * grow)


class GapModel:
    """Mesh, finite elements and the stiffness of the rest of the part, shared by all runs of one ring or sector gear."""
    def __init__(self, ring, setup, h=3.0, h_ring=3.0, mesh=None, dz=1.0):
        self.ring, self.setup = ring, setup
        self.gm = mesh or build_mesh(ring, h=h, dz=dz); self.fem = MechFEM(self.gm.p, self.gm.t)
        gm, n3 = self.gm, 3 * self.gm.p.shape[1]; hold = (bool(setup.fixture_stiffness), bool(setup.fixture_inplane)); K = None
        if isinstance(ring, SectorGear):
            # the gap being hardened stands for one in the middle of the part; both sides end free
            for k, v in (("tempering", setup.tempering), ("prior_hoop_stress", setup.prior_hoop_stress)):
                if v: raise ValueError(f"{k} is not available for sector gears.")
            a = face_area(gm, 0.0); area = ring.arc_teeth * a.sum() + (2 * face_area(end_piece(gm, ring), 0.0).sum() if ring.end_length else 0); q = (setup.fixture_stiffness / area, setup.fixture_inplane / area)
            self.chain = SectorChain(ring, h=h_ring, springs=q); K = sp.diags(np.outer(a, [q[1], q[1], q[0]]).ravel()).tocsr() if any(q) else None
        else:
            if setup.fixture_inplane: raise ValueError("fixture_inplane is for sector gears. A ring holds its own shape in its plane.")
            self.kw = dict(fixture=setup.fixture_stiffness or None, holes=setup.bolt_holes, hole_d=setup.bolt_hole_d)
            self.chain = Chain(ring, h=h_ring, **self.kw); K = fixture_springs(gm, ring, self.kw["fixture"]) if self.kw["fixture"] else None
        X = rest_of_ring(gm, self.chain, ring.teeth - 2)
        if K is not None:
            m = X.shape[0] - n3; X = X + sp.block_diag([K, sp.csr_matrix((m, m))]).tocsr()
        self.X = X; self.L, self.R = plane_nodes(gm)
        self.fixed = np.concatenate([3 * self.L, self.pins(self.L, *hold)])
        # mirror image of every integration point about the tooth centre line
        P = self.fem.gauss_points().reshape(-1, 3); a = 2 * np.pi / ring.teeth; c, s = np.cos(a), np.sin(a)
        self.Qm = np.array([[-c, s, 0], [s, c, 0], [0, 0, 1.0]])
        d, self.gpm = cKDTree(P).query(P @ self.Qm.T)
        if d.max() > 1e-6:
            raise RuntimeError("Sector mesh is not symmetric about the tooth.")
        self.nm = cKDTree(gm.p.T).query(gm.p.T @ self.Qm.T)[1]

    def pins(self, L, fixture, inplane=False):
        """Statically determinate supports on the symmetry plane; they carry no force."""
        p = self.gm.p; z0 = L[p[2, L] < 1e-9]; r = np.hypot(*p[:2, z0]); i, j = z0[r.argmax()], z0[r.argmin()]
        return np.array(([] if inplane else [3*i + 1]) + ([] if fixture else [3*i + 2, 3*j + 2]), int)

    def mirror_tensor(self, e):
        q = e.reshape(-1, 6)[self.gpm]; A = np.empty((len(q), 3, 3))
        for k, (i, j) in enumerate(_IJ):
            A[:, i, j] = A[:, j, i] = q[:, k]
        A = self.Qm @ A @ self.Qm.T
        return np.stack([A[:, i, j] for i, j in _IJ], 1).reshape(e.shape)

    def mirror_state(self, st, eps):
        n = object.__new__(State); n.ep = self.mirror_tensor(st.ep); n.e0 = self.mirror_tensor(eps)
        n.kappa = st.kappa.reshape(-1)[self.gpm].reshape(st.kappa.shape); n.peeq = st.peeq.reshape(-1)[self.gpm].reshape(st.peeq.shape)
        return n


def element_props(fem, mat, T, ph, HP, prev, hv0):
    """Values for one stress step at the integration points, so that strength follows the steep change
    across the hardened edge inside an element. prev: phases there at the last step."""
    q_ = fem.to_gauss; pe = {k: q_(v.astype(float)) for k, v in ph.items()}
    M = ph["M"].astype(float) + 1e-9; hv = q_(M * tempered(mat, hv0, HP.astype(float))) / q_(M)   # hardness of the martensite that is there
    q = mat.mechanical(q_(T.astype(float)), pe, hv)
    lost = np.maximum(prev["A"] - pe["A"], 0); q["c"] = 1.5 * mat.data["trip"]["value"] * lost
    w = fem.w / fem.vol
    for k in ("Kb", "eiso"): q[k] = (q[k] * w).sum(0)
    # steel that has just changed phase starts without work hardening: the share kept is the share of the
    # old structure that is still there, whatever the number of steps the change takes
    left = lambda a, b: np.where(b < a, np.clip(b, 0, 1) / np.maximum(a, 1e-6), 1.0); cold = lambda p: sum(p[k] for k in "FPBM")
    return q, pe, left(1 - prev["A"], 1 - pe["A"]) * left(1 - cold(prev), 1 - cold(pe))


def stress_history(gmod, mat, snaps, state, fext, phases0, verbose=False, label=""):
    """March the stress model through the recorded fields and cool to 20 C.
    Returns displacement (n, 3) of this stage, stress, state and total strain."""
    fem = gmod.fem; mod = Model(fem, gmod.fixed, gmod.X); hv0 = mat.martensite_hardness()
    Kb, G = lame(); mod.refactor(fem.stiffness(np.full(fem.ne, Kb), np.full((8, fem.ne), 2 * G)))
    v = np.zeros(mod.nu); F = np.zeros(mod.nu)
    if fext is not None:
        F[:mod.N] = fext.ravel()
    prev = {k: fem.to_gauss(np.asarray(x, float)) for k, x in phases0.items()}; t0 = time.time()
    t, T, ph, HP = snaps[-1]; end = [(t, (20 + (T - 20) * w).astype(np.float32), ph, HP) for w in (0.5, 0.0)]
    dv = None
    for k, (t, T, ph, HP) in enumerate(list(snaps) + end):
        q, prev, keep = element_props(fem, mat, T, ph, HP, prev, hv0)
        st = state.copy(); st.kappa *= keep
        w, s, new = mod.step(v, st, q, F); dv = w - v; v = w; state = new
        if verbose and k % 10 == 0:
            print(f"{label} t={t:6.1f} T={T.max():5.0f} newton/cg={mod.stats[-1][:2]} peeq={state.peeq.max():.4f} [{time.time()-t0:.0f} s]", flush=True)
    u = v[:mod.N].reshape(-1, 3); eps = state.e0 + fem.strain(u); mod.F.free()
    bad = max(x[2] for x in mod.stats)
    return dict(u=u, stress=s, state=state, eps=eps, eiso=q["eiso"], stats=mod.stats, residual=bad, phases=prev)


def prior_stress(gmod):
    """Hoop stress before hardening at the integration points and the strain that carries it."""
    r = gmod.ring; P = gmod.fem.gauss_points(); rad = np.hypot(P[..., 0], P[..., 1]) * 1e3
    x = np.clip((rad - r.r_root) / (gmod.gm.p2d[0].dot(gmod.gm.p2d[0])**0.5 * 1e3 - r.r_root), 0, 1)
    s0 = gmod.setup.prior_hoop_stress * 1e6 * (1 - 2 * x); th = np.arctan2(P[..., 0], P[..., 1])
    a, b = np.cos(th), -np.sin(th); s = np.zeros(P.shape[:2] + (6,))
    s[..., 0], s[..., 1], s[..., 3] = s0*a*a, s0*b*b, s0*a*b
    Kb, G = lame(); m = s[..., :3].sum(-1) / 3; e = s / (2 * G); e[..., :3] += (m * (1 / (3 * Kb) - 1 / (2 * G)))[..., None]
    return s, e


def inherent_force(fem, out, cells=None):
    """Nodal forces (cartesian) that the permanent strain exerts on the elastic part. cells: only of these cells."""
    Kb, G = lame(); e = 2 * G * out["state"].ep; e[..., :3] += (3 * Kb * out["eiso"])[..., None]
    return fem.force(e if cells is None else np.where(cells[None, :, None], e, 0.0))


def ranks(order, z):
    """Time rank of every gap."""
    seq = np.arange(z) if order == "sequential" else np.concatenate([np.arange(0, z, 2), np.arange(1, z, 2)])
    r = np.empty(z, int); r[seq] = np.arange(z); return r


def superpose(cr, U, order, scale=None):
    """Ring displacement (z, n, 3) for the influence U of one pitch whose left gap was hardened
    second. Pitch p lies between gaps p and p+1; pitches with the left gap first are mirror images."""
    z = cr.z; r = ranks(order, z) if isinstance(order, str) else np.asarray(order); out = np.zeros_like(U)
    Um = np.stack([cr.mirror(U[(-p) % z]) for p in range(z)])
    left_second = r > np.roll(r, -1); idx = np.arange(z)
    fU, fM = (np.fft.rfft(x, axis=0) for x in (U, Um))
    a, b = np.fft.rfft(left_second.astype(float)), np.fft.rfft((~left_second).astype(float))
    return np.fft.irfft(fU * a[:, None, None] + fM * b[:, None, None], n=z, axis=0)


def earlier_gap_displacement(cr, U, order):
    """Elastic displacement (2, n, 3) of one pitch caused by the gaps hardened before its first gap and before its
    second, averaged over all pitches, in the frame of the first gap (on the left). U: response to one finished pitch
    whose left gap was second. The two pitches next door are left out: the two-gap model contains them. A pitch with
    one gap finished counts half."""
    z = cr.z; r = ranks(order, z); own = np.sort(np.stack([r, np.roll(r, -1)]), axis=0); left_second = r > np.roll(r, -1); out = []
    for m in (0, 1):
        W = np.zeros((2, 2, z))
        for p in range(z):
            done = 0.5 * (own < own[m, p]).sum(0); d = (p - np.arange(z)) % z; done[(d < 2) | (d > z - 2)] = 0
            for o in (0, 1):                                              # orientation of the pitch that acts
                q = left_second == bool(o); np.add.at(W[int(left_second[p]), o], d[q], done[q] / z)
        # U acts from pitch 0 on pitch d; its mirror image acts on pitch -d
        f = [np.tensordot(W[k, 1], U, 1) + cr.mirror(np.tensordot(W[k, 0][(-np.arange(z)) % z], U, 1)) for k in (0, 1)]
        out.append(f[0] + cr.mirror(f[1]))
    return np.stack(out)


def run_distortion(ring=None, material=None, process=None, setup=None, h=3.0, dt=0.1, h_ring=3.0, dz=1.0, verbose=False, progress=None):
    """Full chain. Returns a dict with the local runs, the ring displacement and its measures.
    ring: a Ring or a SectorGear. A sector gear has u for its arc_teeth pitches and `ends`, its two smooth end pieces.
    Mesh: hexahedra with edges of h mm along the tooth surface and the scan, 0.27 h deep at the heated
    surface. Refine by h alone: every direction then follows."""
    t0 = time.time(); ring, pr, setup = ring or Ring(), process or Process(), setup or Setup(); arc = isinstance(ring, SectorGear)
    mat = material if isinstance(material, Material) else Material(material or "42CrMo4 Q+T")
    say = lambda s: print(f"[{time.time()-t0:5.0f} s] {s}", flush=True) if verbose else None
    tell = lambda f: progress(f) if progress else None
    g = GapModel(ring, setup, h=h, h_ring=h_ring, dz=dz); fem, gm = g.fem, g.gm; say(f"mesh {gm.info['nodes']} nodes, ring stiffness ready")
    # first gap: neighbours not hardened
    rec = Recorder(setup.mech_dt); r1 = simulate(ring, mat, pr, dt=dt, mesh=gm, record=rec); say(f"gap 1 heat, {len(rec.out)} stress steps"); tell(.15)
    st = State(fem); fext = None
    if setup.prior_hoop_stress:
        s, st.e0 = prior_stress(g); fext = fem.force(s)
    p0 = {k: np.zeros(gm.p.shape[1]) for k in "AFPBM"}; p0["O"] = np.ones(gm.p.shape[1])
    # with earlier_gaps this first pass only supplies the stress of the earlier gaps: a third of the stress steps is enough
    few = (lambda q: q[:-1][::3] + q[-1:]) if setup.earlier_gaps else (lambda q: q)
    m1 = stress_history(g, mat, few(rec.out), st, fext, p0, verbose, "gap 1"); say("gap 1 stress"); tell(.4)
    # second gap: mirror the sector so that the gap to be heated is again on the symmetry plane
    mi = g.nm; ph = {k: v[mi] for k, v in r1.phases.items()}; ti = pr.initial_temperature
    start = dict(phases=ph, HP=r1.HP[mi], vr700=r1.vr0[mi], T=r1.T[mi] if setup.order == "sequential" else np.full(len(mi), float(ti)))
    rec2 = Recorder(setup.mech_dt); r2 = simulate(ring, mat, pr, dt=dt, mesh=gm, record=rec2, state0=start); say("gap 2 heat"); tell(.55)
    st2 = g.mirror_state(m1["state"], m1["eps"]); s1 = g.mirror_tensor(m1["stress"])
    m2 = stress_history(g, mat, few(rec2.out), st2, fem.force(s1), ph, verbose, "gap 2"); say("gap 2 stress"); tell(.8)
    cr = SectorPart(gm, ring) if arc else CyclicRing(gm, fem, ring, holes=setup.bolt_holes, hole_d=setup.bolt_hole_d); U = None
    # what the finished gaps exert on the part: a pitch between two gaps, and for a sector gear the half behind its last gap
    load = lambda m, cells=None: (cr.Q @ inherent_force(fem, m, cells).ravel()).reshape(-1, 3)
    if arc: f2, f1 = load(m2), load(m1, cr.left)
    else: U = cr.influence(load(m2), lambda q: tell(.8 + .18*q))
    say("response of the part" if arc else "ring response")
    if setup.earlier_gaps:
        Kb, G = lame(); E = [fem.strain((cr.Q.T @ q.ravel()).reshape(-1, 3)) for q in (cr.earlier(f2, f1, setup.order) if arc else earlier_gap_displacement(cr, U, setup.order))]
        def hooke(e): q = 2*G*e; q[..., :3] += ((Kb - 2*G/3) * e[..., :3].sum(-1))[..., None]; return q
        e, s = E[0], hooke(E[0]); de = E[1] - E[0]; st = State(fem); st.e0 = e
        if setup.prior_hoop_stress:
            s0, e0 = prior_stress(g); s = s + s0; st.e0 = e + e0
        m1 = stress_history(g, mat, rec.out, st, fem.force(s), p0, verbose, "gap 1, later")
        st2 = g.mirror_state(m1["state"], m1["eps"] + de); s1 = g.mirror_tensor(m1["stress"] + hooke(de))    # stress that came in between the two gaps
        m2 = stress_history(g, mat, rec2.out, st2, fem.force(s1), ph, verbose, "gap 2, later"); say("the same with the stress of earlier gaps")
        if arc: f2, f1 = load(m2), load(m1, cr.left)
        else: U = cr.influence(load(m2))
    if arc: u, ends = align(cr, *cr.displacement(cr.loads(f2, f1, setup.order)))
    else: u = superpose(cr, U, setup.order)
    out = dict(ring=ring, material=mat, process=pr, setup=setup, model=g, heat1=r1, heat2=r2, gap1=m1, gap2=m2, cyclic=cr, influence=U, u=u, h=h, dt=dt, snaps1=rec.out, snaps2=rec2.out)
    if setup.tempering:
        out["u_before_tempering"] = u; out["temper"] = temper_ring(out); out["u"] = u + out["temper"]["du"]; say("tempering")
    if arc:
        # an end piece is the half pitch behind a gap whose other side is not hardened: first pass
        out["ends"] = [q | dict(u=e, HV=end_field(cr.end, r1.HV), Tmax=end_field(cr.end, r1.Tmax)) for q, e in zip(end_meshes(ring, gm, cr.end), ends)]
    out["measures"] = measure_sector(cr, u, ends) if arc else measure(gm, ring, out["u"]); out["wall"] = time.time() - t0; out["warnings"] = warnings(out); tell(1.0)
    return out


def end_field(end, v):
    """A nodal field of the tooth pitch on an end piece; beyond the first half tooth it keeps the value of the tooth centre."""
    i = np.where(end.same >= 0)[0]; mid = end.col[i].max(); at = {(l, r): v[end.same[k]] for k, l, r, c in zip(i, end.layer[i], end.row[i], end.col[i]) if c == mid}
    return np.array([v[s] if s >= 0 else at[l, r] for s, l, r in zip(end.same, end.layer, end.row)])


def temper_ring(o):
    """Uniform furnace tempering of the finished ring, all pitches alike: relaxation by the lower
    yield strength and the volume lost by martensite. Creep is not included."""
    g, mat, s = o["model"], o["material"], o["setup"]; fem, gm, cr = g.fem, g.gm, o["cyclic"]; n = gm.p.shape[1]
    f = (cr.Q @ inherent_force(fem, o["gap2"]).ravel()).reshape(-1, 3); ub = cr.uniform(f)
    st = o["gap2"]["state"].copy(); st.e0 = fem.strain((cr.Q.T @ ub.ravel()).reshape(-1, 3))
    R = (cr.Q.T @ cr.uniform_matrix()).tocsr(); r2 = o["heat2"]; ph = r2.phases
    new = {v: k for k, v in enumerate(cr.red)}; L = gm.p; z0 = np.where(L[2] < 1e-9)[0]; a = z0[0]
    X = sp.identity(3 * n, format="csr") * cr.soft
    mod = Model(fem, [], X, reduce=R); HP = r2.HP.copy(); T0 = np.full(n, 20.0); prev = {k: fem.to_gauss(v) for k, v in ph.items()}
    Tt = s.tempering_temperature; v = np.zeros(mod.nu); C = mat.data["tempering"]["value"]["C"]; steps = []
    for w in (1/3, 2/3, 1.0):
        steps.append((20 + w * (Tt - 20), HP))
    HP2 = np.where(ph["M"] > 0.01, temper(HP, np.full(n, Tt), max(s.tempering_time, 1e-3) * 3600, C), HP)
    for w in (0.5, 1.0):
        steps.append((Tt, HP + w * (HP2 - HP)))
    steps += [(20 + w * (Tt - 20), HP2) for w in (0.5, 0.0)]
    for T, hp in steps:
        q, prev, keep = element_props(fem, mat, np.full(n, T), ph, hp, prev, mat.martensite_hardness())
        v, sig, st = mod.step(v, st, q)
    mod.F.free(); du = (cr.uniform_matrix() @ v).reshape(-1, 3)
    from .metallurgy import hardness
    return dict(du=np.repeat(du[None], cr.z, 0), stress=sig, state=st, eiso=q["eiso"], HV=hardness(mat, ph, np.where(r2.vr0 > 0, r2.vr0, 1.0), HP2), residual=max(x[2] for x in mod.stats))


def warnings(o):
    out = [f"First gap: {w}" for w in o["heat1"].warnings]
    for n in ("gap1", "gap2"):
        if o[n]["residual"] > 1e-3:
            out.append(f"A stress step in {n} left {100*o[n]['residual']:.2f} % force imbalance. Use a smaller mech_dt.")
    p = o["gap2"]["state"].peeq.max()
    g = o["model"]; back = g.gm.node2d // g.gm.info["nc"] == 0; Tb = o["heat1"].Tmax[back].max()
    if Tb > 400:
        out.append(f"{'The back surface' if isinstance(o['ring'], SectorGear) else 'The raceway side of the ring'} reaches {Tb:.0f} C. The wall behind the teeth is too thin for this recipe, or the scan is too slow.")
    if p > 0.30:
        out.append(f"NOT USABLE: plastic strain reaches {100*p:.0f} %. The hot section gives way and the calculated shape has no meaning.")
    elif p > 0.10:
        out.append(f"Plastic strain reaches {100*p:.0f} %, beyond the small-strain theory used here.")
    return out
