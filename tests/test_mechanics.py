"""Stress model against exact solutions."""
import numpy as np
import pytest
from ringsim.mechanics import MechFEM, Model, State, update

E, NU = 210e9, 0.3


def lame(E=E, nu=NU): return E / (3*(1-2*nu)), E / (2*(1+nu))


def sector(a, b, nr, nt=6, ang=np.pi/6, nz=1, h=2e-3, grade=1.0):
    """Hexahedral ring sector; the first cut plane is x = 0."""
    r = a + (b - a) * np.linspace(0, 1, nr + 1) ** grade; th = np.linspace(0, ang, nt + 1); z = np.linspace(0, h, nz + 1)
    R, T, Z = np.meshgrid(r, th, z, indexing="ij"); p = np.stack([R*np.sin(T), R*np.cos(T), Z]).reshape(3, -1)
    n = np.arange(R.size).reshape(R.shape); s = lambda i, j, k: n[i:nr+i, j:nt+j, k:nz+k].ravel()
    t = np.stack([s(0,0,0), s(0,0,1), s(0,1,0), s(1,0,0), s(0,1,1), s(1,0,1), s(1,1,0), s(1,1,1)])
    return p, t, n, r


def plane_strain_model(p, n, ang):
    """Symmetry on both cut planes, no axial motion. The tilted plane is handled by a rotated basis."""
    import scipy.sparse as sp
    from ringsim.ring import rotation
    Q = rotation(p); fem_n = p.shape[1]; th = np.arctan2(p[0], p[1]); fix = np.concatenate([np.arange(fem_n)*3 + 2, np.where((th < 1e-9) | (th > ang - 1e-9))[0]*3 + 1])
    return Q.T.tocsr(), fix


def props(fem, T=0., alpha=0., sy=1e12, H=0., c=0., E=E, nu=NU):
    o = np.ones(fem.ne); Kb, G = lame(E, nu)
    return dict(G=o*G, Kb=o*Kb, sy=o*sy, H=o*H, eiso=alpha*T*o, c=o*c)


def test_heated_ring_with_radial_temperature():
    """Thick ring, logarithmic temperature profile, plane strain (Timoshenko)."""
    a, b, ang, T0, al = 0.45, 0.55, np.pi/6, 300.0, 12e-6
    p, t, n, r = sector(a, b, 24, ang=ang); fem = MechFEM(p, t); R, fix = plane_strain_model(p, n, ang)
    rc = np.hypot(*p[:2]); T = fem.to_elements(T0 * np.log(b/rc) / np.log(b/a))
    m = Model(fem, fix, reduce=R); v, s, st = m.step(np.zeros(m.nu), State(fem), props(fem, T, al))
    q = np.linspace(a, b, 20001); I = np.trapezoid(T0*np.log(b/q)/np.log(b/a)*q, q)
    ub = 2*(1+NU)*al*b/(b*b-a*a)*I; ur = v.reshape(-1, 3)[n[-1, 2, 0], 0]
    g = fem.gauss_points(); rg = np.hypot(g[..., 0], g[..., 1]); th = np.arctan2(g[..., 0], g[..., 1])
    hoop = s[..., 0]*np.cos(th)**2 + s[..., 1]*np.sin(th)**2 - 2*s[..., 3]*np.sin(th)*np.cos(th)
    L = np.log(b/a); f = lambda r: E*al*T0/(2*(1-NU)*L)*(1 - np.log(b/r) - a*a/(b*b-a*a)*(1 + b*b/r**2)*L)
    err = np.abs(hoop.mean(0) - f(fem.to_elements(rc))).max() / abs(f(a))
    print(f"outer radius {ur*1e3:.5f} mm, exact {ub*1e3:.5f} mm; hoop stress error {100*err:.2f} %")
    assert ur == pytest.approx(ub, rel=0.02) and err < 0.02


@pytest.mark.parametrize("c", [0.047, 0.06])
def test_elastic_plastic_cylinder(c):
    """Internal pressure, von Mises, perfectly plastic, nearly incompressible, plane strain."""
    a, b, sy, nu = 0.04, 0.08, 300e6, 0.4999; ang = np.pi/6; k = sy/np.sqrt(3); G = lame(E, nu)[1]
    pr = 2*k*(np.log(c/a) + 0.5*(1 - c*c/b/b))
    p, t, n, r = sector(a, b, 40, ang=ang); fem = MechFEM(p, t); R, fix = plane_strain_model(p, n, ang); m = Model(fem, fix, reduce=R)
    f = np.zeros((p.shape[1], 3)); q = n[0]; th = np.arctan2(p[0], p[1])
    for i in range(q.shape[0]-1):
        cells = [q[i, 0], q[i+1, 0], q[i+1, 1], q[i, 1]]; X = p[:, cells]; A = np.linalg.norm(X[:2, 1]-X[:2, 0]) * (p[2].max())
        for j in cells: f[j, 0] += A/4 * pr
    v, st = np.zeros(m.nu), State(fem)
    for w in np.linspace(0, 1, 9)[1:]:
        v, s, st = m.step(v, st, props(fem, sy=sy, E=E, nu=nu), w*(R @ f.ravel()), tol=1e-6)
    ub = v.reshape(-1, 3)[n[-1, 2, 0], 0]; ex = k*c*c/(2*G*b)
    pl = (st.peeq > 1e-9).all(0); rc = np.hypot(*p[:2]); front = rc[t[:, pl]].max()
    print(f"outer radius {ub*1e6:.3f} um, exact {ex*1e6:.3f} um; plastic front {front*1e3:.2f} mm, exact {c*1e3:.2f} mm")
    assert ub == pytest.approx(ex, rel=0.02) and abs(front - c) <= 1.05e-3


def cube():
    p, t, n, r = sector(1.0, 1.01, 1, 1, 0.01, 1, 0.01); X = np.array([[0,0,0],[0,0,1],[0,1,0],[1,0,0],[0,1,1],[1,0,1],[1,1,0],[1,1,1]], float).T * 0.01
    return MechFEM(X, np.arange(8)[:, None]), X


def test_transformation_plasticity_under_constant_stress():
    fem, X = cube(); K, sig = 5.2e-11, 80e6; fix = np.concatenate([np.where(X[i] < 1e-9)[0]*3 + i for i in range(3)]); m = Model(fem, fix)
    f = np.zeros(24); f[np.where(X[2] > 1e-9)[0]*3 + 2] = sig*1e-4/4; v, st = np.zeros(24), State(fem)
    v, s, st = m.step(v, st, props(fem), f)
    for _ in range(10):
        v, s, st = m.step(v, st, props(fem, c=1.5*K*0.1), f)
    e = v.reshape(-1, 3)[X[2] > 1e-9, 2].mean()/0.01; ex = sig/E + K*sig
    print(e, ex); assert e == pytest.approx(ex, rel=1e-6)


def test_clamped_bar_heated_and_cooled():
    """Heated above 2 yield strains and cooled: the residual stress is the yield stress in tension."""
    fem, X = cube(); al, sy = 12e-6, 200e6; ends = np.where((X[2] < 1e-9) | (X[2] > 1e-9))[0]*3 + 2
    fix = np.concatenate([np.where(X[i] < 1e-9)[0]*3 + i for i in range(2)] + [ends]); m = Model(fem, fix); v, st = np.zeros(24), State(fem)
    for T in list(np.linspace(0, 400, 9)[1:]) + list(np.linspace(400, 0, 9)[1:]):
        v, s, st = m.step(v, st, props(fem, T, al, sy=sy), tol=1e-7)
    assert s[..., 2].mean() == pytest.approx(sy, rel=1e-3) and abs(s[..., 0]).max() < 1e-2*sy


def test_tangent_matches_finite_differences():
    rng = np.random.default_rng(1); fem, X = cube(); st = State(fem); u = rng.normal(size=(8, 3))*3e-5
    a = [props(fem, sy=250e6, H=5e9, c=2e-12)[k] for k in ("G", "Kb", "sy", "H", "eiso", "c")]
    s, ep, dg, A, C, N = update(fem.strain(u), st, *a); assert dg.max() > 0
    K = fem.stiffness(a[1], A, C, N).toarray(); d = rng.normal(size=(8, 3))*1e-10
    f = lambda u: fem.force(update(fem.strain(u), st, *a)[0]).ravel()
    num = (f(u + d) - f(u - d))/2; assert np.abs(K @ d.ravel() - num).max() < 1e-4*np.abs(num).max()


def test_hardening_lost_in_a_phase_change_does_not_depend_on_the_steps():
    """Steel that turns to austenite and back forgets its work hardening; one big step or many small ones give the same."""
    from ringsim.distortion import element_props
    from ringsim.materials import Material
    fem, _ = cube(); mat = Material("42CrMo4 Q+T"); n = fem.n; one = np.ones(n); f = lambda **k: {p: k.get(p, 0.0) * one for p in "AFPBMO"}
    def kept(path):
        prev = {k: fem.to_gauss(v) for k, v in path[0].items()}; keep = 1.0
        for ph in path[1:]:
            _, prev, q = element_props(fem, mat, 500 * one, ph, 0 * one, prev, 678.0); keep = keep * q
        return float(np.mean(keep))
    heat = lambda m, end: [f(A=a, O=1 - a) for a in np.linspace(0, end, m + 1)]; cool = lambda m: [f(A=1 - a, M=a) for a in np.linspace(0, 0.9, m + 1)]
    for m in (1, 2, 10):
        assert kept(heat(m, 1.0)) == pytest.approx(0, abs=1e-9) and kept(heat(m, 0.6)) == pytest.approx(0.4) and kept(cool(m)) == pytest.approx(0.1)
