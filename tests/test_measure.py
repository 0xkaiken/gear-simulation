"""Measuring the calculated ring, and one coarse run of the whole chain."""
import numpy as np
import pytest
from scipy.optimize import brentq
from ringsim import fields
from ringsim.distortion import Setup, ranks, run_distortion
from ringsim.geometry import Ring, build_mesh
from ringsim.measure import ball, measure, table
from ringsim.ring import plane_nodes

GEARS = {"C": Ring(), "De": Ring(gear_location="De", module=6, teeth=198), "A": Ring(gear_location="A", module=6, teeth=188)}


@pytest.mark.parametrize("where", list(GEARS))
def test_known_shape_is_measured_correctly(where):
    """1 per mille growth, 0.1 mm two-lobe ovality, 0.2 mm dish and a tilt that must not count."""
    ring = GEARS[where]; gm = build_mesh(ring, h=4.0); z = ring.teeth; p = gm.p; r = np.hypot(p[0], p[1]); th = np.arctan2(p[0], p[1])
    a = th[None] + np.arange(z)[:, None]*2*np.pi/z; u = np.zeros((z, p.shape[1], 3))
    u[..., 0] = 1e-3*r + 0.025e-3*np.cos(2*a); s = (r - r.min())/np.ptp(r); u[..., 2] = 0.2e-3*s + 3e-4*r*np.cos(a)
    M = measure(gm, ring, u); tip = {"C": ring.C, "De": ring.De, "A": ring.A}[where]
    d = M["diameters"][where]; print(where, d["mean"], d["ovality"], M["upper face"]["flatness"])
    assert d["mean"] == pytest.approx(1e-3*tip, rel=2e-3) and d["ovality"] == pytest.approx(0.1, rel=0.03)
    assert M["diameters"]["DL"]["mean"] == pytest.approx(1e-3*2e3*r[(gm.node2d//gm.info["nc"]) == 0].mean(), rel=2e-3)
    i = np.abs(p[2]) < 1e-9; assert M["upper face"]["flatness"] == pytest.approx(0.2*np.ptp(s[i]), rel=0.02)
    assert np.isfinite([v for _, v, _ in table(M)]).all()


@pytest.mark.parametrize("where", list(GEARS))
def test_roundness_follows_iso_12181(where):
    """A pure oval: the diameter varies by twice the roundness deviation, which is taken on the radius."""
    ring = GEARS[where]; gm = build_mesh(ring, h=4.0); z = ring.teeth; p = gm.p; a = np.arctan2(p[0], p[1])[None] + np.arange(z)[:, None]*2*np.pi/z
    u = np.zeros((z, p.shape[1], 3)); u[..., 0] = 0.025e-3*np.cos(2*a) + 0.3e-3*np.cos(a - 0.4) + 1e-4       # oval, off centre, larger
    for d in measure(gm, ring, u)["diameters"].values():
        assert d["roundness"] == pytest.approx(0.05, rel=0.02) and d["ovality"] == pytest.approx(0.1, rel=0.03)


@pytest.mark.parametrize("teeth", [None, "odd"])
@pytest.mark.parametrize("where", list(GEARS))
def test_dimension_over_balls(where, teeth):
    """Against the textbook equation: uniform growth, and teeth that only get thicker."""
    ring = GEARS[where]
    if teeth: ring = Ring(gear_location=where, module=ring.module, teeth=ring.teeth + 1, **{where: 2*ring.r_tip + ring.module})
    z, s = ring.teeth, -1 if ring.internal else 1; D, am, rc = ball(ring); inv = lambda q: np.tan(q) - q; al = np.radians(ring.pressure_angle)
    assert abs(rc - ring.r_pitch) < 0.05*ring.module and 1.4 < D/ring.module < 2.0
    def M(scale, ds):                                                # centre distance of the two balls
        rb = ring.r_base*scale; f = lambda q: inv(q) - inv(al) - s*(D/(2*rb) + (ds/ring.r_pitch - np.pi/z)/2)
        return 2*rb/np.cos(brentq(f, 1e-6, 1.4, xtol=1e-14)) * (1 if z % 2 == 0 else np.cos(np.pi/(2*z)))
    gm = build_mesh(ring, h=4.0); p = gm.p; r = np.hypot(p[0], p[1]); th = np.arctan2(p[0], p[1]); u = np.zeros((z, p.shape[1], 3)); eps, ds = 3e-4, 0.03
    u[..., 0] = eps*r; b = measure(gm, ring, u)["teeth"]["balls"]; assert np.allclose(b["change"], M(1 + eps, 0) - M(1, 0), rtol=5e-3)
    u[..., 0] = 0; u[..., 1] = np.sign(th - np.pi/z)*ds/2*1e-3*r/(ring.r_pitch*1e-3); T = measure(gm, ring, u)["teeth"]; b = T["balls"]
    assert np.allclose(b["change"], M(1, ds) - M(1, 0), rtol=1e-2) and np.allclose(b["thickness"]/(1 if z % 2 == 0 else np.cos(np.pi/(2*z))), ds, rtol=1e-2) and np.allclose(T["thickness"], ds, rtol=1e-2)


def test_order_of_gaps():
    assert list(ranks("sequential", 5)) == [0, 1, 2, 3, 4]
    assert sorted(ranks("skip", 9)) == list(range(9)) and all(ranks("skip", 9)[i] < ranks("skip", 9)[i+1] for i in (0, 2, 4, 6))


def test_wrong_inputs_are_refused():
    for bad in (dict(order="random"), dict(prior_hoop_stress=900), dict(tempering_temperature=900)):
        with pytest.raises(ValueError): Setup(**bad)


def test_whole_chain_on_a_coarse_mesh():
    o = run_distortion(h=4.0, dt=0.25, h_ring=4.0, setup=Setup(mech_dt=0.8)); d = o["measures"]["diameters"]
    print({k: round(v["mean"], 3) for k, v in d.items()}, f"{o['wall']:.0f} s"); assert max(o[g]["residual"] for g in ("gap1", "gap2")) < 1e-3
    assert -0.5 < d["C"]["mean"] < 0 and -0.5 < d["DL"]["mean"] < 0 and 0 <= d["C"]["ovality"] < 0.02
    # the 3D field file: right-handed cells, closed seams between pitches, same shape as the measured one
    f = fields.collect(o); x = f["nodes"][f["hexes"]]; v = np.einsum("ei,ei->e", np.cross(x[:, 1] - x[:, 0], x[:, 3] - x[:, 0]), x[:, 4] - x[:, 0]); assert v.min() > 0
    L, R = plane_nodes(o["model"].gm); P = fields.ring_points(f, [0, 1], scale=50); assert np.allclose(P[0][R], P[1][L], atol=1e-6)
    assert f["T2"].shape == (len(f["time2"]), len(f["nodes"])) and 500 < f["HV"].max() < 800 and "uncalibrated" in str(f["label"]).lower()
