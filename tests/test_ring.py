"""Whole-ring model: consistency of the step from one tooth gap to the ring."""
import numpy as np
import pytest
from ringsim.distortion import GapModel, Setup, superpose
from ringsim.geometry import Ring, build_mesh
from ringsim.measure import measure
from ringsim.mechanics import MechFEM, Model, State
from ringsim.ring import CyclicRing, lame, plane_nodes, rest_of_ring


@pytest.fixture(scope="module")
def setup():
    ring = Ring(); g = GapModel(ring, Setup(), h=4.0, h_ring=4.0); cr = CyclicRing(g.gm, g.fem, ring, holes=36, hole_d=14.0)
    # shrinkage and growth of a shell around the left tooth gap, as hardening leaves it
    P = g.fem.gauss_points(); d = np.hypot(P[..., 0], P[..., 1] - ring.r_root/1e3); w = np.exp(-(d/8e-3)**2)
    e = np.zeros(P.shape[:2] + (6,)); e[..., 0], e[..., 1], e[..., 2] = -2e-3*w, 1.5e-3*w, 1e-3*w
    return ring, g, cr, e


def load(g, cr, e):
    Kb, G = lame(); s = 2*G*e; s[..., :3] += ((3*Kb - 2*G)*e[..., :3].sum(-1)/3)[..., None]
    return (cr.Q @ g.fem.force(s).ravel()).reshape(-1, 3)


def test_free_ring_expands_without_stress(setup):
    """The same volume growth everywhere scales the ring exactly."""
    ring, g, cr, _ = setup; e = np.zeros((8, g.fem.ne, 6)); e[..., :3] = 1e-3; free = CyclicRing(g.gm, g.fem, ring); u = free.uniform(load(g, free, e))
    r = np.hypot(*g.gm.p[:2]); err = np.abs(u[:, 0]/r - 1e-3).max()/1e-3; print(f"radial growth error {100*err:.4f} %"); assert err < 1e-3


def test_single_pitch_response_adds_up_to_the_uniform_ring(setup):
    ring, g, cr, e = setup; f = load(g, cr, e); U = cr.influence(f); a, b = U.sum(0), cr.uniform(f)
    a, b = a - a[:, 2].mean()*np.array([0, 0, 1]), b - b[:, 2].mean()*np.array([0, 0, 1])
    assert np.abs(a - b).max() < 1e-6*np.abs(b).max()


def test_equal_strains_give_the_same_shape_in_any_order(setup):
    ring, g, cr, e = setup; e = 0.5*(e + g.mirror_tensor(e)); U = cr.influence(load(g, cr, e)); rng = np.random.default_rng(0)
    M = [measure(g.gm, ring, superpose(cr, U, o)) for o in ("sequential", "skip", rng.permutation(ring.teeth))]
    v = np.array([[m["diameters"][k]["mean"] for k in ("C", "root", "DL", "Di")] + [m["upper face"]["flatness"], m["upper face"]["dish"]] for m in M])
    print(v); assert np.abs(v - v[0]).max() < 1e-6*np.abs(v[0]).max()
    assert max(m["diameters"]["C"]["ovality"] for m in M) < 1e-6*abs(v[0, 0])


def test_sector_with_ring_stiffness_matches_the_full_ring(setup):
    """Strain next to the gap: sector tied to the condensed ring against the exact ring."""
    ring, g, cr, e = setup; fem = g.fem; sym = 0*e; Kb, G = lame()
    mod = Model(fem, g.fixed, g.X); mod.refactor(fem.stiffness(np.full(fem.ne, Kb), np.full((8, fem.ne), 2*G)))
    P = fem.gauss_points()
    # the gap's two halves: pitch 0 carries e, the pitch before it the mirror image about the gap
    f0 = load(g, cr, e); fm = f0[cr.m]*np.array([1, -1, 1]); U = cr.influence(f0); Um = cr.influence(fm); ur = U[0] + Um[1]
    st = State(fem); st.ep = e.copy(); m = e[..., :3].mean(-1); st.ep[..., :3] -= m[..., None]; o = np.ones(fem.ne)
    s = 2*G*e; s[..., :3] += ((3*Kb - 2*G)*e[..., :3].sum(-1)/3)[..., None]; F = np.zeros(mod.nu); F[:mod.N] = fem.force(s).ravel()
    r = F*mod.free; v, _ = mod._pcg(fem.stiffness(np.full(fem.ne, Kb), np.full((8, fem.ne), 2*G)), r, 1e-8)
    a = fem.strain(v[:mod.N].reshape(-1, 3)); b = fem.strain((cr.Q.T @ ur.ravel()).reshape(-1, 3))
    err = np.sqrt(((a - b)**2).mean()/(b**2).mean()); print(f"strain difference {100*err:.2f} % rms"); assert err < 0.02


@pytest.mark.parametrize("order", ["sequential", "skip"])
def test_stress_of_earlier_gaps(order):
    """The mean effect of the earlier gaps against a plain sum over all pairs of pitches."""
    from ringsim.distortion import earlier_gap_displacement, ranks
    class Ring5:                                                       # any response will do; mirror = swap of two nodes and sign of the second component
        z = 9
        def mirror(self, f): g = f[::-1].copy(); g[:, 1] *= -1; return g
    cr = Ring5(); z = cr.z; U = np.random.default_rng(1).normal(size=(z, 4, 3)); r = ranks(order, z); own = [sorted((r[p], r[(p+1) % z])) for p in range(z)]; got = earlier_gap_displacement(cr, U, order)
    for m in (0, 1):                                                   # before the pitch's first gap, before its second
        want = 0
        for p in range(z):
            u = np.zeros((4, 3))
            for q in range(z):
                if min((p-q) % z, (q-p) % z) < 2: continue
                u = u + sum(t < own[p][m] for t in own[q]) / 2 * (U[(p-q) % z] if r[q] > r[(q+1) % z] else cr.mirror(U[(q-p) % z]))
            want = want + (cr.mirror(u) if r[p] > r[(p+1) % z] else u) / z
        assert np.allclose(got[m], want)
