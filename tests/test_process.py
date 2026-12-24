"""Full gap simulation: energy balance and basic behaviour (coarse mesh)."""
import numpy as np
import pytest
from ringsim.process import Process
from ringsim.geometry import Ring
from ringsim.solver import depth_lines, simulate


@pytest.fixture(scope="module")
def res(): return simulate(h=1.7, dt=0.25)


def test_energy_balance(res):
    print(res.energy); assert abs(res.energy["error"]) < 0.01


def test_temperature_control_holds_target(res):
    on = (res.hist["t"] > res.timing["t_off"]-2) & (res.hist["t"] <= res.timing["t_off"])
    assert np.abs(res.hist["Tsurf"][on]-950).max() < 5


def test_hardened_layer_and_unaffected_core(res):
    d = depth_lines(res, 27.)
    assert 0.5 < d["root"][2] < 10 and d["root"][1][-1] == pytest.approx(275, abs=1)
    assert abs(sum(res.phases.values())-1).max() < 1e-9


def test_slower_scan_heats_the_flank_deeper(res):
    """With the peak temperature held, a slower scan deepens the flank. The root is not used
    here: slow scanning lets its heat flow into the body, so it runs cooler and barely deepens."""
    f = simulate(h=1.7, dt=0.2, process=Process(scan_speed=6.0))
    a, b = depth_lines(res, 27.)["flank"][2], depth_lines(f, 27.)["flank"][2]
    print(a, b); assert a > b


def test_more_power_gives_more_depth():
    d = []
    for kw in (5.0, 6.5):
        r = simulate(h=1.7, dt=0.2, process=Process(control="power", coil_power=kw, end_quench_time=40))
        d.append(depth_lines(r, 27.)["flank"][2]); print(kw, r.Tmax.max(), d[-1])
    assert d[1] > d[0]


@pytest.mark.parametrize("loc,z", [("De", 198), ("A", 188)])
def test_other_gear_locations_run(loc, z):
    r = simulate(ring=Ring(gear_location=loc, module=6, teeth=z), h=1.7, dt=0.25,
                 process=Process(coil_length=8, end_quench_time=5))
    assert abs(r.energy["error"]) < 0.01 and r.phases["M"].max() > 0.5


def test_depth_is_steady_when_the_time_step_is_halved(res):
    """The full mesh study takes longer: python convergence.py h dt out.json"""
    f = simulate(h=1.7, dt=0.125)
    for z in (6., 27.):
        a, b = depth_lines(res, z), depth_lines(f, z)
        for k in ("root", "flank"):
            print(z, k, a[k][2], b[k][2]); assert abs(a[k][2]/b[k][2] - 1) < 0.05
