"""Solver against exact solutions of the heat equation (constant properties)."""
import numpy as np
import pytest
from scipy.integrate import quad
from scipy.special import erf, erfc
from ringsim.fem import HeatFEM

K, RHO, CP = 30.0, 7800.0, 600.0
AL = K / (RHO * CP)


def box(xs, ys, zs):
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    p = np.vstack([X.ravel(), Y.ravel(), Z.ravel()])
    i = np.arange(X.size).reshape(X.shape)
    c = lambda a, b, d: i[a:X.shape[0]-1+a, b:X.shape[1]-1+b, d:X.shape[2]-1+d].ravel()
    t = np.stack([c(0,0,0), c(0,0,1), c(0,1,0), c(1,0,0), c(0,1,1), c(1,0,1), c(1,1,0), c(1,1,1)])
    return p, t


def graded(L, h0, r=1.06):
    n = int(np.ceil(np.log(1 + L*(r-1)/h0) / np.log(r)))
    h = r ** np.arange(n); return np.concatenate([[0], np.cumsum(h)]) / h.sum() * L


def march(fem, t_end, nt, src=None, h=None, T_f=0.0, T0=0.0):
    """Uniform small steps; src(t) nodal power [W], h: nodal h*area."""
    dt = t_end / nt; T = np.full(fem.n, T0); C = RHO * CP * fem.vol / dt
    h = np.zeros(fem.n) if h is None else h
    A = fem.matrix(np.full(fem.n, K), C + h)
    for i in range(nt):
        b = C * T + h * T_f + (src((i + 0.5) * dt) if src else 0)
        T = fem.solve(A, b, T, tol=1e-10)
    return T


def bar():
    x = graded(0.08, 1e-4); p, t = box(x, [0, 1e-3], [0, 1e-3])
    f = HeatFEM(p, t); a = np.where(p[0] == 0, 0.25e-6, 0.0)
    return f, p[0], a


def test_constant_surface_flux():
    """Semi-infinite solid, constant flux (Carslaw and Jaeger)."""
    f, x, a = bar(); q, te = 2e6, 4.0
    T = march(f, te, 800, src=lambda t: q * a)
    s = np.sqrt(AL * te)
    ex = q / K * (2*s/np.sqrt(np.pi) * np.exp(-x**2/(4*s*s)) - x*erfc(x/(2*s)))
    e = np.abs(T - ex).max() / ex.max()
    print(f"max error {100*e:.2f} %"); assert e < 0.02


def test_convective_quench():
    """Semi-infinite solid cooled by a fluid with constant heat transfer coefficient."""
    f, x, a = bar(); H, te, Ti, Tf = 5000.0, 4.0, 900.0, 25.0
    T = march(f, te, 1600, h=H * a, T_f=Tf, T0=Ti)
    s = np.sqrt(AL * te); b = H / K
    ex = Ti + (Tf - Ti) * (erfc(x/(2*s)) - np.exp(b*x + b*b*s*s) * erfc(x/(2*s) + b*s))
    e = np.abs(T - ex).max() / (Ti - Tf)
    print(f"max error {100*e:.2f} %"); assert e < 0.02


@pytest.mark.parametrize("delta", [0.8e-3, 5.4e-3])
def test_skin_depth_source(delta):
    """Exponentially decaying volume heat (skin effect) in a semi-infinite solid."""
    f, x, a = bar(); q, te, m = 2e6, 3.0, 2 / delta
    Q = m * q * np.exp(-m * x); w = f.vol * Q; w *= q * 1e-6 / w.sum()
    T = march(f, te, 800, src=lambda t: w)
    s = np.sqrt(AL * te); g = m * s; u = x / (2*s)
    ier = np.exp(-u*u)/np.sqrt(np.pi) - u*erfc(u)
    from scipy.special import erfcx
    # exp(g^2 +- m x) erfc(g +- u) written with erfcx to avoid overflow
    A = np.exp(-u*u) * erfcx(g + u); B = np.where(g - u > 0, np.exp(-u*u) * erfcx(np.maximum(g - u, 0)),
                                                np.exp(np.minimum(g*g - m*x, 700)) * erfc(g - u))
    ex = q/K * (2*s*ier - np.exp(-m*x)/m + (A + B)/(2*m))
    e = np.abs(T - ex).max() / ex.max()
    print(f"delta {1e3*delta} mm: max error {100*e:.2f} %"); assert e < 0.02


def test_moving_source():
    """Gaussian surface source moving over a half space (Cline and Anthony)."""
    v, sg, P, te = 4e-3, 4e-3, 800.0, 5.0
    fine = np.arange(-0.012, 0.0321, 1e-3)
    far = graded(0.04, 1.2e-3, 1.35)[1:]
    X = np.concatenate([-0.012 - far[::-1], fine, 0.032 + far])
    Y = np.concatenate([np.arange(0, 0.0121, 1e-3), 0.012 + far]); Z = graded(0.05, 2.5e-4, 1.25)
    p, t = box(X, Y, Z); f = HeatFEM(p, t)
    i = np.arange(p.shape[1]).reshape(len(X), len(Y), len(Z))
    top = np.stack([i[:-1,:-1,0].ravel(), i[1:,:-1,0].ravel(), i[1:,1:,0].ravel(), i[:-1,1:,0].ravel()])
    a = f.nodal_area(top)
    def src(tt):
        g = a * np.exp(-((p[0]-v*tt)**2 + p[1]**2) / (2*sg*sg)); return g * (0.5*P / g.sum())
    T = march(f, te, 250, src=src)
    def ex(x, y, z):
        F = lambda w: 2*w * np.exp(-((x-v*(te-w*w))**2+y*y)/(2*(2*AL*w*w+sg*sg)) - z*z/(4*AL*w*w)) / (w*(2*AL*w*w+sg*sg))
        return P/(RHO*CP*np.pi*np.sqrt(np.pi*AL)*2) * quad(F, 1e-9, np.sqrt(te), limit=400)[0]
    pts = [(0.02,0,0),(0.018,0,0),(0.014,0,0),(0.01,0,0),(0.0,0,0),(0.02,0.004,0),(0.016,0,Z[5]),(0.012,0,Z[8]),(0.024,0,0)]
    n = [int(np.argmin((p[0]-a_)**2+(p[1]-b_)**2+(p[2]-c_)**2)) for a_, b_, c_ in pts]
    E = np.array([ex(*p[:, k]) for k in n]); e = np.abs(T[n] - E).max() / E.max()
    print("exact", E.round(1), "fem", T[n].round(1)); print(f"max error {100*e:.2f} %"); assert e < 0.02


def test_first_order_in_time():
    f, x, a = bar(); q, te = 2e6, 4.0; s = np.sqrt(AL*te)
    ex = q/K*(2*s/np.sqrt(np.pi)*np.exp(-x**2/(4*s*s)) - x*erfc(x/(2*s)))
    e = [np.abs(march(f, te, n, src=lambda t: q*a) - ex).max() for n in (20, 40, 80)]
    print(e); assert 1.7 < e[0]/e[1] < 2.3
