"""Calibration checks on made-up data. A quick stand-in for the ring model with known answers lets the
fit, the error on rings left out and the ranges be checked hundreds of times."""
import copy, json
import numpy as np, pytest
from ringsim import LABEL
from ringsim import calibrate as K
from ringsim.measured import load, new_ring, number, shd, template
from ringsim.observe import face_edges, level, predict
from ringsim.geometry import Ring
from ringsim.run import default_case
from ringsim.synthetic import write_ring

N = len(K.NAMES); COARSE = dict(h=5.0); FINE = dict(h=3.0)
G = np.random.default_rng(1).normal(size=(9, N)) * 0.10          # made-up slopes of nine shape terms


def fake(case, x, mesh):
    """Smooth, slightly curved function of the fitted values and the ring; the coarse mesh is a little wrong."""
    r = Ring(**case["ring"]); x = np.asarray(x, float); p = case["process"]; big = r.DL / 1100; tilt = 1 + 0.4 * (r.module / 14 - 1) + 0.3 * (p["scan_speed"] / 3 - 1)
    mix = G * (1 + 0.8 * (r.module / 14 - 1) * np.sign(np.arange(N) - 3)); a = (1 + mix @ x + 0.02 * (mix @ x) ** 2) * (0.93 if mesh["h"] > 4 else 1); z = 24
    base = np.array([-.17, -.10, -.19, -.09, .07, .06, -.05, 2.7, 2.5]) * big * tilt * a; th = (np.arange(z) + .5) * 2 * np.pi / z; w = 0.002 * np.cos(2 * th)[:, None]
    s = {"teeth": np.array(z)}
    for k, n in enumerate(("C", "Di", "DL")):
        s[f"{n}/z"] = np.array([0., 30., 60.]); s[f"{n}/ur"] = base[k] / 2 + base[3] * np.array([-.5, 0, .5]) + w
    for k, f in enumerate(("upper face", "lower face")):
        e = face_edges(r, f); s[f"{f}/r"] = np.linspace(*e, 5); s[f"{f}/uz"] = base[4 + k] * np.linspace(-1, 1, 5) + w
    s["pins"] = np.full(z, base[6]); s["depth/z"] = np.array([0., 50.]); s["depth/root"], s["depth/flank"] = np.full(2, base[7]), np.full(2, base[8]); s["table/values"] = base; return s


def runner(jobs): return [fake(*j) for j in jobs]


def cases():
    out = []
    for ring, pr in (({}, {}), (dict(module=12., teeth=78, C=912.), dict(scan_speed=3.5)), (dict(module=16., teeth=60, C=928.), dict(scan_speed=2.5)), (dict(DL=1080.), dict(scan_speed=3.8))):
        c = default_case(); c["ring"].update(ring); c["process"].update(pr); c["setup"] = {}; out.append(c)
    return out


def rings(tmp, x, seed=0, noise=1.0, biases=(1, 1, 1, 1)):
    rng = np.random.default_rng(seed); return [load(write_ring(tmp / f"R{k}", c, fake(c, x, FINE), rng, noise, bias=b)) for k, (c, b) in enumerate(zip(cases(), biases))]


def test_numbers_and_excel_files_in_turkish(tmp_path):
    assert number("923,875") == 923.875 and number("1.234,5") == 1234.5 and number("1,234.5") == 1234.5 and number("") is None and number("\u22120,2") == -0.2
    f = new_ring(tmp_path / "a", default_case()); lines = template(default_case()).splitlines()
    k = next(i for i, l in enumerate(lines) if l.startswith("diameter C;upper;0;")); lines[k] = "diameter C;upper;0;;924,010;923,840;mm;"
    (f / "measurements.csv").write_bytes("\r\n".join(lines).encode("cp1254")); m = load(f)
    assert len(m.rows) == 1 and abs(m.rows[0]["y"] + 0.17) < 1e-9 and not m.synthetic
    with pytest.raises(FileExistsError): new_ring(f, default_case())


def test_made_up_ring_file_gives_back_what_went_in(tmp_path):
    c = cases()[0]; s = fake(c, np.zeros(N), FINE); m = load(write_ring(tmp_path / "a", c, s, np.random.default_rng(0), noise=0.0)); f = predict(s, m.rows)
    size = np.array([r["group"].startswith("depth") for r in m.rows]); assert not m.skipped and np.abs(m.y - f)[~size].max() < 2.1e-4 and np.abs(m.y - f)[size].max() < 0.1
    assert {r["group"] for r in m.rows} == {"C", "Di", "DL", "upper face", "lower face", "pins", "depth root", "depth flank"}


def test_bad_rows_are_left_out_with_a_reason(tmp_path):
    f = new_ring(tmp_path / "a", default_case()); L = ["quantity,position,angle_deg,depth_mm,before,after,unit,gauge_sd"]
    good = [f"diameter C,upper,{a},,924.00,923.8{k},mm," for k, a in enumerate((0, 45, 90, 135))]
    bad = ["diameter C,lower,0,,924.0,824.0,mm,", "diameter C,lower,45,,294.0,293.8,mm,", "diameter C,upper,0,,924.0,923.8,mm,", "diameter Q,upper,0,,1,1,mm,", "diameter C,lower,90,,36.4,36.4,inch,",
           "diameter C,lower,135,,abc,924,mm,", "diameter DL,middle,0,,1100.0,,mm,", "face upper,inner,0,,0,0.01,mm,", "hardness root,middle,,1,,1650,HV,"]
    (f / "measurements.csv").write_text("\n".join(L + good + bad)); m = load(f); assert len(m.rows) == 4 and len(m.skipped) == len(bad), m.skipped
    (f / "measurements.csv").write_text("\n".join(L + good + ["diameter C,upper,60,,924.00,924.90,mm,"])); m = load(f); assert len(m.rows) == 4 and "disagrees" in m.skipped[0]
    (f / "measurements.csv").write_text("\n".join(L + good + ["part temperature,,,,20,25,C,"])); m = load(f)
    assert abs(m.rows[0]["y"] - (923.80 / (1 + 11.5e-6 * 5) - 924.0)) < 1e-9 and m.notes          # 5 C warmer reads 0.053 mm too large
    (f / "measurements.csv").write_text("\n".join(L)); pytest.raises(ValueError, load, f)


def test_hardened_depth_from_hardness_points():
    assert shd([(0.3, 650), (1, 650), (2, 600), (3, 500), (4, 280)], 550)[0] == pytest.approx(2.5)
    assert "never falls" in shd([(1, 650), (2, 640), (3, 630)], 550) and "starts below" in shd([(1, 300), (2, 290), (3, 280)], 550)


def test_levelling_removes_tilt_and_keeps_warp():
    a = np.tile(np.arange(0, 360, 45.), 2); r = np.repeat([480., 550.], 8); dish = np.where(r > 500, .05, -.05)
    assert np.abs(level(a, r, 3 + 1e-4 * r * np.sin(np.radians(a)) + dish) - dish).max() < 1e-12
    one = r > 500; assert np.abs(level(a[one], r[one], dish[one])).max() < 1e-12                    # one circle cannot show warp


def test_known_values_come_back(tmp_path):
    x = np.array([-.9, .8, .5, -.5, .6, .7, -.6]); d = rings(tmp_path, x, noise=0.02)
    for m in d:
        for r in m.rows: r["sd"] *= 0.02
    old = K.MODEL_ERROR; K.MODEL_ERROR = 1e-3                                                      # nearly exact data and model
    try: cal = K.fit(d, runner, FINE, COARSE, max_runs=8, say=lambda s: None)
    finally: K.MODEL_ERROR = old
    err = np.array(cal["x"]) - x; sd = np.sqrt(np.diag(cal["covariance"])); print("\nerror in prior sd", err.round(3), "posterior sd", sd.round(3))
    assert cal["settled"] and np.abs(err).max() < 0.25 and (np.abs(err) < 4 * sd + 0.02).all()


def test_ranges_hold_the_truth_as_often_as_they_say(tmp_path):
    """200 made-up calibrations: the 90 % ranges of the fitted values must hold the truth in 85 to 97 %."""
    rng = np.random.default_rng(5); c = cases(); rows = [m.rows for m in rings(tmp_path, np.zeros(N))]; J = K.slopes(runner, c, FINE, rows); f = [predict(fake(q, np.zeros(N), FINE), r) for q, r in zip(c, rows)]
    hit = []
    for _ in range(200):
        x = rng.standard_normal(N); d = []
        for r, a, j in zip(rows, f, J):
            sd = np.array([q["sd"] for q in r]); t = a + j @ x; y = t + np.linalg.cholesky(K.noise(r, sd, a, {})) @ rng.standard_normal(len(t))
            d.append(type("M", (), dict(rows=r, sd=sd, y=y)))
        q, S = K.solve(d, f, J, np.zeros(N), {}); hit.append(np.abs(q - x) < 1.645 * np.sqrt(np.diag(S)))
    share = np.mean(hit, 0); print("\nshare of truths inside:", share.round(3)); assert 0.88 < np.mean(hit) < 0.94 and share.min() > 0.83 and share.max() < 0.97


def test_error_is_reported_on_rings_the_fit_never_saw(tmp_path):
    d = rings(tmp_path, np.zeros(N), biases=(1, 1, 1, 1.6)); cal = K.fit(d, runner, FINE, COARSE, max_runs=6, say=lambda s: None); e = [np.sqrt(np.mean([q["relative"] ** 2 for q in h.values()])) for h in cal["errors"]["left_out"]]
    fit_e = [np.sqrt(np.mean([q["relative"] ** 2 for q in h.values()])) for h in cal["errors"]["after"]]; print("\nleft out", np.round(e, 2), "in the fit", np.round(fit_e, 2))
    assert int(np.argmax(e)) == 3 and e[3] > 1.1 * fit_e[3]                                        # the odd ring stands out only when it is left out
    # the prediction for a ring left out must not change when that ring's own readings change
    d2 = copy.deepcopy(d); x0 = np.zeros(N); rows = [m.rows for m in d]; J = K.slopes(runner, [m.case for m in d], FINE, rows); f = [predict(fake(m.case, x0, FINE), m.rows) for m in d]
    for r in d2[3].rows: r["y"] *= 5
    assert np.array_equal(K.solve(d[:3], f[:3], J[:3], x0, {})[0], K.solve(d2[:3], f[:3], J[:3], x0, {})[0])


def test_label_changes_only_with_enough_real_rings_of_the_same_kind(tmp_path):
    d = rings(tmp_path, np.zeros(N)); cal = K.fit(d, runner, FINE, COARSE, max_runs=6, say=lambda s: None); c = d[0].case
    assert K.label(c)[0] == LABEL and K.label(c, cal, FINE)[0] == LABEL and "made-up" in K.label(c, cal, FINE)[1][0]
    real = dict(cal, data_kind="real"); assert K.label(c, real, FINE) == ("calibrated on 4 rings", []); json.dumps(real)
    def why(cal=real, mesh=FINE, **k):
        q = copy.deepcopy(c)
        for a, b in k.items(): q[a].update(b)
        t, w = K.label(q, cal, mesh); assert t == LABEL and len(w) == 1, w; return w[0]
    assert "steel" in why(material=dict(name="C45 Q+T")) and "mesh" in why(mesh=dict(h=2.0)) and "scan" in why(process=dict(scan_speed=9.0)) and "size" in why(ring=dict(DL=1500.0)) and "order" in why(setup=dict(order="skip"))
    assert "gear on De" in why(ring=dict(gear_location="De", De=980.0)) and "needed" in why(dict(real, rings=["a", "b"])) and "left out" in why(dict(real, left_out_rms=.5)) and "model was changed" in why(dict(real, code="x"))
    mixed = d[:2] + [copy.deepcopy(d[2])]; mixed[2].case["data_kind"] = "real"; pytest.raises(ValueError, K.fit, mixed, runner, FINE)


def test_range_of_a_new_design(tmp_path):
    c = cases()[0]; J = K.slopes(runner, [c], COARSE)[0]; v = fake(c, np.zeros(N), FINE)["table/values"]; n = ["C, x", "Di, x", "DL, x"] + ["other"] * 6; free = K.ranges(n, v, J)
    cal = K.fit(rings(tmp_path, np.zeros(N)), runner, FINE, COARSE, max_runs=6, say=lambda s: None); after = K.ranges(n, v, J, cal); print("\nrange/size before", (free / abs(v)).round(2), "after", (after / abs(v)).round(2))
    assert (after < free).mean() > 0.6 and (after > 0).all()


def test_fitted_values_reach_the_model():
    c = default_case(); c["setup"] = {}; x = np.ones(N); r, m, p, s = K.apply(c, x); _, m0, p0, _ = K.apply(c, 0 * x); g = lambda q, k: q.data[k]["value"]
    assert g(m, "phase_expansion")["A"] / g(m0, "phase_expansion")["A"] == pytest.approx(np.exp(.08)) and p.target_temperature == p0.target_temperature + 25 and p.root_weight == pytest.approx(1.3 * np.exp(.2))
    e = lambda q: (g(q, "phase_density")["O"] / g(q, "phase_density")["M"]) ** (1/3) - 1; assert e(m) / e(m0) == pytest.approx(np.exp(.2))
    assert m.data["trip"]["status"] == "fitted" and m0.data["trip"]["status"] == "published" and m.data["yield_from_hardness"]["status"] == m0.data["yield_from_hardness"]["status"]
