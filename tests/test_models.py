"""Geometry, material data, transformation and source checks."""
from dataclasses import replace
import numpy as np
import pytest
from ringsim.fem import HeatFEM
from ringsim.geometry import Ring, build_mesh, gap_half_angle, gap_profile
from ringsim.measure import ball
from ringsim.materials import MU0, STATUS, Material, names
from ringsim.metallurgy import KM_ALPHA, N_DIFF, Kinetics, grain_size, grain_step, hardness
from ringsim.process import Process
from ringsim.solver import InductionSource

RINGS = {"C": Ring(), "De": Ring(gear_location="De", module=6, teeth=198),
         "A": Ring(gear_location="A", module=6, teeth=188)}


@pytest.mark.parametrize("loc", list(RINGS))
def test_mesh_volume_and_shape(loc):
    r = RINGS[loc]; gm = build_mesh(r, h=2.0); f = HeatFEM(gm.p, gm.t)
    # gap area between root and tip circles by integrating the profile
    x, y, *_ = gap_profile(r); th = np.arctan2(x, y); R = np.hypot(x, y)
    pitch = 2*np.pi/r.teeth; s = 1 if r.internal else -1
    # solid cross-section of the gear zone: sector to the root circle/back + tooth
    back = r.DL/2 - 1 if r.internal else r.DL/2 + 1
    zone = lambda a, b: 0.5*pitch*abs(a*a-b*b)
    gap = 2 * abs(np.trapezoid(0.5*(R**2 - r.r_tip**2), th))
    gear = zone(back, r.r_tip) - gap
    z0, z1 = r.gear_zone
    gear = gear if loc != "De" else gear
    if loc == "C": rest = zone(back, r.Di/2) * r.flange
    elif loc == "A": rest = zone(back, r.De/2) * r.flange
    else: rest = zone(back, r.A/2) * (r.He - r.flange)
    ex = gear*(z1-z0) + rest
    print(loc, "mesh", f.vol.sum()*1e9, "exact", ex)
    assert abs(f.vol.sum()*1e9/ex - 1) < 0.005


@pytest.mark.parametrize("ring", [Ring(), Ring(module=6, teeth=156), Ring(module=12, teeth=78, C=912), Ring(module=16, teeth=60, C=928),
                                  Ring(gear_location="De", module=6, teeth=198), Ring(gear_location="De", module=8, teeth=148),
                                  Ring(gear_location="A", module=6, teeth=188), Ring(gear_location="A", module=8, teeth=148, A=1200, De=1240)], ids=lambda r: f"{r.gear_location}-m{r.module:g}")
def test_only_hexahedra_with_good_shape(ring):
    """Every cell is a hexahedron with positive volume at all corners; the longest edge is at most 6 times the shortest."""
    for h in (4.0, 2.5):
        gm = build_mesh(ring, h=h); q = gm.info["quality"]; print(h, q)
        assert gm.t.shape[0] == 8 and q["hexahedra_share"] == 1 and all(len(set(c)) == 8 for c in gm.t.T[::50])
        assert q["edge_ratio_worst"] < 6 and q["edge_ratio_95"] < 5 and q["edge_ratio_median"] < 4 and q["scaled_jacobian_worst"] > 0.2 and q["corner_angle_over_150"] < 0.003


def test_tooth_thickness_at_pitch_circle():
    for r in RINGS.values():
        assert np.isclose(2*gap_half_angle(r, r.r_pitch)*r.r_pitch, np.pi*r.module/2, rtol=1e-9)


@pytest.mark.parametrize("loc", list(RINGS))
def test_profile_shift_and_thinning(loc):
    """Tooth thickness on the reference circle: m (pi/2 + 2 x tan a) less the thinning, for internal gears with the same sign
    (ISO 21771, AGMA 2002-D19). Tip and root stay, and the measuring ball still touches the drawn flank."""
    r0 = RINGS[loc]; m, al = r0.module, np.radians(r0.pressure_angle)
    assert gap_half_angle(replace(r0, profile_shift=0.0, tooth_thinning=0.0), r0.r_pitch) == gap_half_angle(r0, r0.r_pitch)
    for x, thin in ((0.0, 0.0), (0.3, 0.0), (-0.2, 0.0), (0.0, 0.5), (0.25, 0.4)):
        r = replace(r0, profile_shift=x, tooth_thinning=thin); gap = 2*gap_half_angle(r, r.r_pitch)*r.r_pitch
        assert np.isclose(np.pi*m - gap, m*(np.pi/2 + 2*x*np.tan(al)) - thin, rtol=1e-9) and (r.r_tip, r.r_root) == (r0.r_tip, r0.r_root)
        px, py = gap_profile(r)[:2]; D, am, rc = ball(r)
        assert abs(np.hypot(px, py - r.r_base/np.cos(am)).min() - D/2) < 2e-3*m and abs(rc - r.r_pitch - (-x if r.internal else x)*m) < 0.05*m
        q = build_mesh(r, h=4.0).info["quality"]; print(loc, x, thin, D, q)
        assert q["edge_ratio_worst"] < 6 and q["scaled_jacobian_worst"] > 0.2


@pytest.mark.parametrize("loc", list(RINGS))
def test_shifted_gears_with_their_own_tip_and_root(loc):
    """Tip and root moved by the shift as well, as on a real gear: good cells, and the ball clears the root."""
    r0 = RINGS[loc]; m, s = r0.module, -1 if r0.internal else 1
    for x in (-0.6, -0.3, 0.3, 0.6, 1.0):
        r = Ring(gear_location=loc, module=m, teeth=r0.teeth, addendum=1 + x, dedendum=1.25 - x, profile_shift=x, **{loc: 2*(r0.r_pitch + s*(1 + x)*m)})
        q = build_mesh(r, h=3.0).info["quality"]; D, am, rc = ball(r); print(loc, x, D/m, q["edge_ratio_worst"], q["scaled_jacobian_worst"])
        assert q["edge_ratio_worst"] < 6 and q["scaled_jacobian_worst"] > 0.2
        assert s*(r.r_base/np.cos(am) - s*D/2 - r.r_root) > 0


def test_impossible_teeth_are_refused():
    for bad in (dict(profile_shift=3.0), dict(tooth_thinning=25.0), dict(module=8, teeth=120, C=944.0, profile_shift=0.8)):
        with pytest.raises(ValueError, match="Profile shift"): Ring(**bad)


def test_surface_area():
    gm = build_mesh(RINGS["C"]); f = HeatFEM(gm.p, gm.t); z0, z1 = gm.ring.gear_zone
    a = (f.nodal_area(gm.facets["rootA"]) + f.nodal_area(gm.facets["flankA"])).sum()*1e6
    assert abs(a/(gm.info["profile_length_mm"]*(z1-z0)) - 1) < 0.005


def test_bad_geometry_is_refused():
    with pytest.raises(ValueError): Ring(module=10)
    with pytest.raises(ValueError): Process(frequency=0)


def test_every_property_has_source_and_status():
    for n in names():
        for row in Material(n).table():
            assert row["status"] in STATUS, (n, row); assert row["source"], (n, row)
            if row["source"].startswith("Assumed"): assert row["status"] == "unverified"


def test_martensite_start_matches_measurement():
    """Formula against the measured 321 +- 16 C for Q+T 4140 (Frerichs 2021)."""
    assert abs(Material("42CrMo4 Q+T").Ms - 321) < 16


def test_conductivity_cross_check():
    """Montalvo 2013 fit against the independent Lucefin table, 100 to 600 C."""
    T = np.array([100,200,300,400,500,600.]); v = np.array([45.1,44.1,41.9,39.4,36.9,34.4])
    e = np.abs(Material("42CrMo4 Q+T").k(T, 0)/v - 1).max(); print(f"{100*e:.1f} %"); assert e < 0.06


def test_magnetic_limits():
    m = Material("42CrMo4 Q+T")
    assert np.isclose(m.mu_r(900., 1e4), 1); H = 1e6
    assert np.isclose(m.mu_r(20., H), 1 + 1.32/(MU0*H), rtol=0.01)
    d = m.skin_depth(1000., 1e4, 1e4); assert np.isclose(d, np.sqrt(1.171e-6/(np.pi*1e4*MU0)))


def _ph(n=1, **k):
    p = {q: np.zeros(n) for q in "AFPBMO"}
    for q, v in k.items(): p[q][:] = v
    return p


def test_koistinen_marburger():
    m = Material("42CrMo4 Q+T"); k = Kinetics(m); p = _ph(A=1.0); T = np.linspace(400, 25, 200)
    for a, b in zip(T[:-1], T[1:]): p = k.step(p, np.array([a]), np.array([b]), 1e-4, np.array([9.]))
    assert np.isclose(p["M"][0], 1-np.exp(-KM_ALPHA*(m.Ms-25)), rtol=2e-3)


def test_jmak_isothermal_and_additive():
    f = np.zeros(1); b, n = 0.3, 2.0
    for _ in range(100): f = Kinetics.jmak_step(f, np.ones(1), b, n, 0.05)
    assert np.isclose(f[0], 1-np.exp(-(b*5)**n), rtol=1e-6)


def test_bainite_times_reproduce_the_ttt_model():
    """Marching the model isothermally returns the 1 % time of the source formula."""
    k = Kinetics(Material("42CrMo4 Q+T")); G = np.array([9.]); T = 450.; t1 = k.t1(T, 9.)[2]
    p = _ph(A=1.0); t, dt = 0, t1/400
    while p["B"][0] < 0.01: p = k.step(p, np.array([T+1e-6]), np.array([T]), dt, G); t += dt
    assert abs(t/t1 - 1) < 0.02


def test_phases_sum_to_one():
    k = Kinetics(Material("C45 normalized")); p = _ph(O=1.0); G = np.array([9.])
    T = np.concatenate([np.linspace(20, 950, 300), np.linspace(950, 20, 600)])
    for a, b in zip(T[:-1], T[1:]):
        p = k.step(p, np.array([a]), np.array([b]), 0.02, G)
        assert abs(sum(p.values())[0]-1) < 1e-9 and min(v[0] for v in p.values()) > -1e-12


def test_austenite_temperature_rises_with_heating_rate():
    m = Material("42CrMo4 Q+T"); k = Kinetics(m); mid = []
    for rate in (10., 100., 1000.):
        p, T, dT = _ph(O=1.0), 700., 0.25
        while p["A"][0] < 0.5: p = k.step(p, np.array([T]), np.array([T+dT]), dT/rate, np.array([9.])); T += dT
        mid.append(T)
    print("50 % austenite at", mid); assert mid[0] < mid[1] < mid[2]
    assert abs(mid[2]-830) < 30        # Frerichs 2021: (Ac1+Ac3)/2 = 830 C at about 1000 K/s


def test_grain_growth_matches_source_table():
    """Wang 2013, 120 to 480 s at 900, 1000 and 1100 C, starting from the t = 0 size."""
    for T, d0, d in ((900,21.54,38.93),(1000,45.02,73.15),(1100,79.93,136.17)):
        g = grain_size(grain_step(np.zeros(1), T, 480.), d0)[0]; print(T, g, d); assert abs(g/d-1) < 0.15


def test_martensite_hardness_level():
    m = Material("42CrMo4 Q+T"); hv = hardness(m, _ph(M=1.0), np.array([100.]))[0]
    print(hv); assert abs(hv-700) < 50     # about 700 HV1 on induction-hardened 42CrMo4 (Schoening 2022)


def test_source_power_is_exact_and_stays_in_the_coil_zone():
    gm = build_mesh(RINGS["C"], h=2.0); f = HeatFEM(gm.p, gm.t); m = Material("42CrMo4 Q+T")
    s = InductionSource(gm, f, m, Process()); T = np.full(f.n, 25.)
    q = s.unit(25., T, 2e4); assert np.isclose((q*f.vol).sum(), 1); assert q.min() >= 0
    z = gm.p[2]*1e3; assert (q*f.vol)[np.abs(z-25) > 10+6].sum() < 1e-3
    def depth(T0):
        q = s.unit(25., np.full(f.n, T0), 2e4)*f.vol; d = gm.d2d[gm.node2d]; return (q*d).sum()
    assert depth(900.) > 3*depth(25.)       # heat goes deeper once the steel is non-magnetic


def test_largest_ferrite_share():
    """With almost no alloying the eutectoid carbon comes close to the iron-carbon diagram's 0.77 %; chromium and molybdenum steels have less room for ferrite."""
    m = Material("C45 normalized"); a = float(m.ferrite_limit(600.0)); m.ferrite_rule = "plain"; assert abs(a - m.ferrite_limit(600.0)) < 0.005 and abs(m.C_eut - 0.77) < 0.01
    m = Material("42CrMo4 Q+T"); T = np.array([m.Ae3 + 1, m.Ae3 - 1, m.Ae1, 500.0]); f = m.ferrite_limit(T); assert f[0] == 0 and 0 < f[1] < f[2] and f[2] == pytest.approx(f[3], abs=1e-9)
    assert f[3] == pytest.approx((m.C_eut - 0.42)/(m.C_eut - 0.03)) and 0.60 < m.C_eut < 0.63 and f[3] < 0.35
