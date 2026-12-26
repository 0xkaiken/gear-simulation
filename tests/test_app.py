"""Interface: packed 3D fields, ranges, queue, reports, and every page opens without an error."""
import json, os, shutil, sys, time
from pathlib import Path
import numpy as np
import pytest
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT / "app"), str(ROOT)]
pytest.importorskip("streamlit"); pytest.importorskip("reportlab")
import drawing, evidence, fields, gear, ranges, readdraw, readgear, report, section, solid, store, worker
from ringsim.geometry import Ring


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """A real full-ring run on a very coarse mesh."""
    f = tmp_path_factory.mktemp("runs") / "coarse"; f.mkdir(); c = store.default_case(); c.update(title="Test Şöğüt", spread=False, ring_mesh=dict(h=5.0, dt=0.2, h_ring=6.0)); c["setup"].update(order="skip", tempering=True)
    (f / "case.json").write_text(json.dumps(c)); assert worker.run(f) == 0
    with np.load(f / "series.npz") as z: s = {k: z[k] for k in z.files}
    return dict(id="coarse", folder=f, case=c, res=json.loads((f / "results.json").read_text()), series=s, pictures=[])


def test_3d_file_holds_the_solver_result(run):
    """Rebuild the ring's displacement the way the 3D view does and measure DL again."""
    h, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); z = h["ring"]["teeth"]; r = a["ranks"].astype(int); n = a["p"].shape[0]; C = np.zeros((z, a["cU"].shape[1]))
    for j in range(z):
        src = a["cU"] if r[j] > r[(j + 1) % z] else a["cM"]
        for p in range(z): C[p] += src[(p - j) % z]
    u = np.tensordot(C, a["B"], 1) + a["temper"]; rad = np.hypot(a["p"][:, 0], a["p"][:, 1]); back = np.abs(rad - rad.max()) < 1e-2; got = 2 * u[:, back, 0].mean(); want = next(q["value"] for q in run["res"]["rows"] if q["name"].startswith("DL, ") and q["name"].endswith("mean change"))
    assert abs(got - want) < 0.03 * abs(want) and rad[back].std() < 1e-2; assert h["basis_error"] < 2e-3
    assert abs(h["buildup"]["DL"][-1] + 2 * np.mean(a["temper"][back, 0]) - want) < 0.03 * abs(want)


def test_mirror_numbers_are_consistent(run):
    _, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); m = a["mirror"].astype(int); assert (m[m] == np.arange(len(m))).all(); sd = a["side"]; assert (sd == 1).sum() == (sd == 2).sum() > 0 and (sd[m][sd == 1] == 2).all() and (sd[m][sd == 2] == 1).all()


def test_ranges_hold_the_result(run):
    rows, _ = ranges.add(run); assert all(q["lo"] <= q["value"] <= q["hi"] for q in rows)
    n = "C, tooth-tip diameter of the bore gear: mean change"; f = "Flatness of the upper face"
    assert 0 < ranges.mesh_error(f, 2)[0] < ranges.mesh_error(f, 3)[0] < ranges.mesh_error(f, 3.5)[0] < ranges.mesh_error(f, 6)[0]; assert ranges.mesh_error("De, flange outer diameter: mean change", 4, "De") == ranges.mesh_error(n, 4)
    q = next(q for q in rows if q["name"] == n); c, s = ranges.mesh_error(n, 5); assert q["fine"] == pytest.approx(q["value"] * (1 + c)); assert q["fine"] - q["lo"] == pytest.approx(abs(q["fine"]) * (ranges.REF["relative"][n] ** 2 + s ** 2) ** .5)


def test_section_along_the_gear(run):
    """The section holds the values of the mesh nodes, runs over the whole face width and gives the depth of the Result page."""
    s = section.load(run); g = gear.from_ring(run["case"]["ring"]); assert s["x"][0] == pytest.approx(0, abs=1e-4) and s["x"][-1] == pytest.approx(g["face"], abs=1e-3); assert s["root"]["Tmax"].max() == pytest.approx(run["res"]["key"]["T_peak"], rel=.05)
    q = s["nx"][s["faces"]], s["nd"][s["faces"]]; area = .5 * np.abs((q[0][:, 2] - q[0][:, 0]) * (q[1][:, 3] - q[1][:, 1]) - (q[0][:, 3] - q[0][:, 1]) * (q[1][:, 2] - q[1][:, 0])).sum(); assert area == pytest.approx(s["length"] * s["nd"][s["faces"]].max(), rel=1e-3)     # the cells fill the section without gaps
    z = run["series"]; assert np.interp(s["length"] / 2, s["x"], s["depth"]) == pytest.approx(np.interp(s["length"] / 2, z["z"] - z["z"][0], z["depth_root"]), abs=.05); a, b = s["zone"]; assert 0 <= a < b <= s["length"]; assert section.rows(s)[1][1] == pytest.approx(b - a)
    for k in s["v"]: section.figure(s, k, mesh=True).clf()


def test_hardened_length():
    x = np.array([0., 10, 20, 30]); assert section.zone(x, np.array([300., 700, 700, 300]), 500) == (5, 25); assert section.zone(x, np.array([700.] * 4), 500) == (0, 30); assert section.zone(x, np.array([300.] * 4), 500) is None


RINGS = [k for k in gear.KINDS if k not in gear.SECTOR]


@pytest.mark.parametrize("kind", RINGS)
def test_drawing_shows_the_entered_sizes(kind, run):
    g = dict(gear.START[kind], kind=kind, pressure_angle=20.0, addendum=1.0, dedendum=1.25, fillet=.38, face=43.0); f = drawing.draw(gear.to_ring(g), "Şöğüt"); t = [q.get_text() for q in f.axes[0].texts]; tip, root = gear.radii(g["module"], g["teeth"], kind == "C")
    for v in (43, g["shoulder"], 43 + g["shoulder"], g["wall"], g["depth"], abs(tip - root)): assert drawing.f_(v) in t, v
    for v in (2 * tip, 2 * root): assert "⌀" + drawing.f_(v) in t
    if kind == "C": assert drawing.save(drawing.of_run(run), "pdf")[:4] == b"%PDF" and "Result status: Uncalibrated, trend only" in [q.get_text() for q in drawing.of_run(run).axes[0].texts]


def test_new_measures_are_shown(run):
    """Roundness and the ball dimension come with a plain name, a meaning, a range and the right part of the gear."""
    q = {r["name"]: r for r in ranges.add(run)[0]}; ball = [r for n, r in q.items() if n.startswith("Ball")]; rnd = [r for n, r in q.items() if n.endswith("roundness deviation")]; assert len(ball) == 3 and len(rnd) >= 3
    for r in ball + rnd: assert r["note"] and r["lo"] <= r["value"] <= r["hi"] and r["hi"] > r["lo"], r["name"]
    assert all(r["part"] == "gear" for r in ball) and all(r["lo"] >= 0 for r in rnd); assert ranges.CHECKED


def test_reports(run, tmp_path):
    report.pdf(run, tmp_path / "r.pdf", dict(author="Ayşe", number="7", note="ğüşiöç")); report.excel(run, tmp_path / "r.xlsx", {}, 1.5)
    import openpyxl, pypdfium2
    d = pypdfium2.PdfDocument(tmp_path / "r.pdf"); t = "".join(d[i].get_textpage().get_text_range() for i in range(len(d))); assert "Uncalibrated, trend only" in t and "Şöğüt" in t and "unverified" in t; d.close()
    w = openpyxl.load_workbook(tmp_path / "r.xlsx"); assert all("ncalibrated" in s["A2"].value for s in w); assert w["Distortion"]["C5"].value == pytest.approx(run["res"]["rows"][0]["value"]); assert w["Allowance"]["C7"].value == "=B7*$B$3"


def test_saved_reports(run, tmp_path, monkeypatch):
    """Every report is kept, two in one minute as well, also without its run; an older version's report is taken over once."""
    monkeypatch.setattr(store, "REPORTS", tmp_path / "reports"); store.REPORTS.mkdir(); monkeypatch.setattr(store, "RUNS", tmp_path / "runs"); shutil.copytree(run["folder"], tmp_path / "runs" / "x"); a, b = store.save_report("x", dict(number="7")), store.save_report("x"); assert a != b
    old = tmp_path / "runs" / "x" / "report"; old.mkdir(exist_ok=True); [(old / f"report.{e}").write_bytes(b"old") for e in ("pdf", "xlsx")]; os.utime(old / "report.pdf", (1e9, 1e9)); assert len(store.reports()) == 3 and len(store.reports()) == 3
    shutil.rmtree(tmp_path / "runs" / "x"); r = store.reports(); assert len(r) == 3 and {q["number"] for q in r} == {"7", ""} and r[-1]["pdf"].read_bytes() == b"old"; store.remove_report(a); assert len(store.reports()) == 2


def test_drawing_as_dxf(run):
    """The DXF file is valid and its dimensions show the sizes of the ring."""
    import ezdxf, io
    d = ezdxf.read(io.StringIO(drawing.save(drawing.of_run(run), "dxf").decode())); a = d.audit(); assert not a.errors and not a.fixes and d.header["$DIMLFAC"] == 1; q = run["case"]["ring"]; got = [round(e.get_measurement() * e.override().get("dimlfac"), 2) for e in d.modelspace().query("DIMENSION")]
    assert all(any(abs(g - w) < .01 for g in got) for w in (q["Hi"], q["Hi"] - q["flange"], q["flange"])), got; assert any("Uncalibrated, trend only" in e.dxf.text for e in d.modelspace().query("TEXT"))


def test_no_file_waits_for_download():
    """Every download is made when its button is pressed; a file made in advance is fetched as soon as the page opens."""
    import ast
    for p in [ROOT / "app" / "ui.py", *(ROOT / "app" / "pages_").glob("*.py")]:
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "download_button": assert isinstance(n.args[1], (ast.Lambda, ast.Attribute)), f"{p.name}:{n.lineno}"


def test_viewer_file_is_no_download(run):
    assert store.publish(run["folder"] / "view.bin").endswith(".ring3d")


GEARS = ["C", "A", "De"]


def of_kind(k): return Ring(**gear.to_ring(dict(gear.START[k], kind=k, pressure_angle=20.0, addendum=1.0, dedendum=1.25, fillet=.38)))


def closed(step):
    """Every edge of a closed solid belongs to two faces that run along it in opposite directions."""
    import collections, re
    n = collections.Counter(re.findall(rb"ORIENTED_EDGE\('',\*,\*,(#\d+),(\.[TF]\.)\)", step)); e = {q for q, _ in n}; assert set(re.findall(rb"(#\d+)=EDGE_CURVE", step)) == e
    return all(n[q, b".T."] == n[q, b".F."] == 1 for q in e)


@pytest.mark.parametrize("k", GEARS)
def test_solid_as_entered_is_closed(k): assert closed(solid.as_entered(of_kind(k), "x"))


def test_solid_after_hardening(run):
    """Closed, marked as uncalibrated, and the tip circle moves by the reported change."""
    a, b = (solid.after_hardening(run, "x", scale=s) for s in (0, 1)); assert closed(a) and closed(b) and b"Uncalibrated, trend only" in b
    import re
    p, q = (np.array([[float(v) for v in m.split(b",")] for m in re.findall(rb"CARTESIAN_POINT\('',\(([^)]*)\)\)", t)]) for t in (a, b)); r, s = (np.hypot(v[:, 0], v[:, 1]) for v in (p, q)); on = abs(r - run["case"]["ring"]["DL"] / 2) < .02
    want = next(v["value"] for v in run["res"]["rows"] if v["name"].startswith("DL, ") and v["name"].endswith("mean change")); assert abs(2 * (s - r)[on].mean() - want) < .06 * abs(want)


def triangles(ring):
    """The ring as triangles, made here from its outline and not by the program's own solid."""
    from ringsim.geometry import gap_profile
    x, y, *_ = gap_profile(ring, 300); i = np.unique(np.linspace(0, len(x) - 1, 160).astype(int)); th, r = np.arctan2(x[i], y[i]), np.hypot(x[i], y[i]); per = 2 * np.pi / ring.teeth; t1 = np.r_[-th[::-1], th[1:], np.linspace(th[-1], per - th[-1], 6)[1:-1]]; r1 = np.r_[r[::-1], r[1:], np.full(4, ring.r_tip)]
    t = np.concatenate([t1 + k * per for k in range(ring.teeth)]); r = np.tile(r1, ring.teeth); q = solid.parts(ring); at = lambda r, z: np.c_[r * np.cos(t), r * np.sin(t), np.full(len(t), z)]
    L = [at(r, q["free"]), at(r, q["step"]), at(q["sh"], q["step"]), at(q["sh"], q["far"]), at(q["back"], q["far"]), at(q["back"], q["free"])]; V = []
    for a, b in zip(L, L[1:] + L[:1]): c, d = np.roll(a, -1, 0), np.roll(b, -1, 0); V += [np.stack([a, c, d], 1), np.stack([a, d, b], 1)]
    return np.concatenate(V)


@pytest.mark.parametrize("k", GEARS)
def test_gear_is_read_from_a_solid_model(k):
    """Turned and moved in space, the model still gives the values that it was made from."""
    from scipy.spatial.transform import Rotation
    V = triangles(of_kind(k)) @ Rotation.from_euler("xyz", [70, 20, 10], degrees=True).as_matrix().T + [100, -300, 50]; got, why, _ = readgear.read(V); want = gear.from_ring(of_kind(k).as_dict()); assert got["kind"] == k and got["teeth"] == want["teeth"] and got["module"] == want["module"] and got["pressure_angle"] == 20
    for n in ("addendum", "dedendum", "fillet"): assert abs(got[n] - want[n]) < .02, n
    for n in ("face", "wall", "shoulder", "depth"): assert abs(got[n] - want[n]) < .05, n
    assert all(why[n] for n in got)


@pytest.mark.parametrize("k", GEARS)
@pytest.mark.parametrize("x, thin, head, foot", [(.5, 0, 1.5, .75), (.3, .2, 1.3, .95), (-.3, 0, .7, 1.55), (0, .3, 1, 1.25), (.5, .25, 1.4, .75)])
def test_shifted_gear_keeps_its_tooth_thickness(k, x, thin, head, foot):
    """The thickness that the page takes over is the one of the model, also where the split into shift and thinning is not known."""
    from ringsim.geometry import gap_half_angle
    g = gear.from_ring(of_kind(k).as_dict()) | dict(addendum=head, dedendum=foot, fillet=.25, profile_shift=float(x), tooth_thinning=float(thin)); r = Ring(**gear.to_ring(g)); got, why, _ = readgear.read(triangles(r)); q = Ring(**gear.to_ring(g | {n: v for n, v in got.items() if v is not None}))
    assert abs(got["addendum"] - head) < .01 and abs(got["dedendum"] - foot) < .01 and abs(gap_half_angle(q, q.r_pitch) - gap_half_angle(r, r.r_pitch)) * 2 * r.r_pitch < .02 and abs(got["fillet"] - g["fillet"]) < .03
    if head - 1 == pytest.approx(1.25 - foot): assert abs(got["profile_shift"] - x) < .01 and abs(got["tooth_thinning"] - thin) < .03
    assert closed(solid.as_entered(r, "x"))


def test_shift_goes_through_the_drawing_and_old_designs():
    g = gear.from_ring(of_kind("C").as_dict()) | dict(addendum=1.3, dedendum=.95, profile_shift=.3, tooth_thinning=.2); q = gear.to_ring(g); S = drawing.draw(q, "x")
    for k in ("pdf", "dxf"): got = readdraw.read(drawing.save(S, k), "." + k)[0]; assert (got["profile_shift"], got["tooth_thinning"]) == (.3, .2), k
    old = {n: v for n, v in of_kind("C").as_dict().items() if n not in gear.ZERO}; assert gear.to_ring(gear.from_ring(old)) == gear.to_ring(gear.from_ring(of_kind("C").as_dict()))
    got, _, say, _ = readdraw.read(sheet([("Modül", "m", "14"), ("Diş sayısı", "z", "68"), ("Profil kaydırma faktörü", "x", "+0,3"), ("Diş Üstü Çapı", "da", "915,6"), ("Diş Dibi Çapı", "df", "978,6")]), ".dxf"); assert got["profile_shift"] == .3 and got["addendum"] == 1.3 and any("opposite sign" in t for t in say)


def test_part_from_solidworks(monkeypatch):
    """Texts in the part are compared with its shape; a shifted profile is reported and not hidden."""
    import loadgear
    V = triangles(of_kind("A")); monkeypatch.setattr(loadgear.solidworks, "triangles", lambda d, e: (V, {"Module": "8", "Number of teeth": "150", "Material": "42CrMo4", "Part Number": "7"})); loadgear.values.clear(); got, _, say, more = loadgear.values(b"1", ".sldprt")
    assert got["teeth"] == 148 and any("150" in t for t in say) and not any(t.startswith("Module") for t in say) and any("42CrMo4" in t for t in say) and "Part Number: 7" in more


def test_only_our_own_solidworks_is_closed(monkeypatch):
    """In doubt SOLIDWORKS belongs to the user and stays open."""
    import subprocess, solidworks as sw
    says = lambda t, code=0: monkeypatch.setattr(sw.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, code, t, ""))
    says('"SLDWORKS.exe","4312","Console","1","900,000 K"\n'); assert sw.running() == {4312} and not sw.ours(sw.running(), 4312) and sw.ours(sw.running(), 99)
    says("INFO: No tasks are running which match the specified criteria.\n"); assert sw.running() == set() and sw.ours(sw.running(), 4312) and not sw.ours(sw.running(), 0)
    says("", 1); assert sw.running() is None and not sw.ours(None, 4312)


def test_plain_ring_is_no_gear():
    V = triangles(of_kind("C")); r = np.hypot(V[..., 0], V[..., 1]); low = r < 540; V[..., :2] = np.where(low[..., None], V[..., :2] * (450 / r)[..., None], V[..., :2])
    with pytest.raises(ValueError, match="No gear teeth"): readgear.read(V)


def sheet(cells, notes=()):
    import ezdxf, io
    d = ezdxf.new(); m = d.modelspace()
    for i, row in enumerate(cells):
        for j, t in enumerate(row): m.add_text(t, height=3).set_placement((200 + 50 * j, 250 - 7 * i))
    for i, t in enumerate(notes): m.add_mtext(t, dxfattribs=dict(char_height=3, insert=(10, 100 - 20 * i)))
    f = io.StringIO(); d.write(f); return f.getvalue().encode()


def test_gear_is_read_from_a_drawing(run):
    """The program's own drawing, and tables in Turkish and German with threads and scales beside them."""
    for k in ("pdf", "dxf"):
        got = readdraw.read(drawing.save(drawing.of_run(run), k), "." + k)[0]; want = gear.from_ring(run["case"]["ring"])
        for n in ("module", "teeth", "pressure_angle", "face", "wall", "shoulder", "depth"): assert got[n] == pytest.approx(want[n], abs=.05), (k, n)
    got, why, say, more = readdraw.read(sheet([("Modül", "m", "14"), ("DİŞ SAYISI", "z", "68"), ("Kavrama Açısı", "α", "20°"), ("Diş Üstü Çapı", "da", "Ø924 h11"), ("Diş Dibi Çapı", "df", "Ø987")], ["20xM16 / 42CrMo4+QT", "DETAY Z 5:1"]), ".dxf")
    assert (got["kind"], got["module"], got["teeth"], got["pressure_angle"], got["addendum"], got["dedendum"]) == ("C", 14, 68, 20, 1, 1.25) and got["face"] is None and "Not found" in why["face"] and any("42CrMo4" in t for t in say)
    got = readdraw.read(sheet([("Modul", "mn", "8"), ("Zähnezahl", "z", "148"), ("Kopfkreisdurchmesser", "da", "1200 -0,5"), ("Zahnbreite", "b", "54,0")]), ".dxf")[0]; assert (got["kind"], got["module"], got["teeth"], got["face"]) == ("A", 8, 148, 54)


def test_round_side_of_a_coarse_model():
    """56 straight edges on a bore of 326.3 mm: the corners lie on the circle, the edges up to 0.5 mm inside it."""
    t = (np.arange(readgear.RAYS) + .5) * 2 * np.pi / readgear.RAYS; w = np.pi / 56
    assert abs(readgear.circle(326.3 * np.cos(w) / np.cos((t % (2 * w)) - w)) - 326.3) < .01


def test_words_cut_by_a_font_change_are_read(tmp_path):
    """A PDF made elsewhere cuts Turkish and German words at ş, ı, ğ and ff."""
    import matplotlib.pyplot as plt
    with plt.rc_context({"pdf.fonttype": 42}):
        f = plt.figure(figsize=(8, 5))
        for i, (n, v) in enumerate((("Modül", "m = 16"), ("Diş sayısı", "64"), ("Eingriffswinkel", "20°"), ("Diş üstü çapı", "Ø992"), ("Diş dibi çapı", "Ø1064"), ("Diş genişliği", "95 mm"), ("Profil kaydırma katsayısı", "+0,1"))): f.text(.1, .9 - .1 * i, n, size=8); f.text(.6, .9 - .1 * i, v, size=8)
        f.savefig(tmp_path / "a.pdf"); plt.close(f)
    got = readdraw.read((tmp_path / "a.pdf").read_bytes(), ".pdf")[0]
    assert [got[k] for k in ("kind", "module", "teeth", "pressure_angle", "addendum", "dedendum", "face", "profile_shift")] == ["C", 16, 64, 20, 1, 1.25, 95, .1]


def test_drawing_is_not_guessed():
    got, _, say, _ = readdraw.read(sheet([("Module 14",), ("Module 12",), ("M16",), ("B-B",)]), ".dxf"); assert all(v is None for v in got.values()) and any("several values" in t for t in say)
    with pytest.raises(ValueError, match="helix"): readdraw.read(sheet([("Helix angle", "12°")]), ".dxf")
    with pytest.raises(ValueError, match="no readable text"): readdraw.read(sheet([]), ".dxf")


def test_bad_input_is_reported(tmp_path):
    c = store.default_case(); c["process"]["coil_length"] = 90.0; c["kind"] = "heat"; (tmp_path / "case.json").write_text(json.dumps(c)); assert worker.run(tmp_path) == 1; assert "coil is longer" in json.loads((tmp_path / "status.json").read_text())["error"]


@pytest.mark.parametrize("page", ["design", "result", "compare", "report", "calibration", "evidence", "about"])
def test_pages_open(page):
    from streamlit.testing.v1 import AppTest
    t = AppTest.from_file(str(ROOT / "app" / "pages_" / f"{page}.py"), default_timeout=60).run(); assert not t.exception, t.exception; assert not [e for e in t.main if e.type == "doc_string"]


@pytest.mark.parametrize("preset", sorted(store.PRESETS.glob("*.json"), key=lambda p: p.name), ids=lambda p: p.stem)
def test_presets_draw(preset):
    from ringsim.process import Process
    from ringsim.distortion import Setup
    c = store.read(preset); Process(**c["process"]); Setup(**c["setup"]); h, a = fields.unpack(fields.from_geometry(gear.build(gear.dims(c)), 3.0)); assert a["hex"].max() < len(a["p"])


def test_every_result_page_shows_the_label():
    from streamlit.testing.v1 import AppTest
    if len([r for r in store.runs() if r["state"] == "done" and r["kind"] == "ring"]) < 2: pytest.skip("needs the two example runs")
    for page in ("result", "compare"):
        t = AppTest.from_file(str(ROOT / "app" / "pages_" / f"{page}.py"), default_timeout=60).run(); assert any("ncalibrated, trend only" in m.value for m in t.markdown), page


def test_only_the_gear_is_shown(run):
    """The picture holds the teeth and a thin band behind them, never the body."""
    h, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); p = a["p"][a["hex"][a["cgear"] == 1].astype(int)].reshape(-1, 3); r = np.hypot(p[:, 0], p[:, 1]); z0, z1 = h["gear_zone"]
    assert p[:, 2].min() >= z0 - 1e-3 and p[:, 2].max() <= z1 + 1e-3; assert abs(r.max() - h["r_root"] - h["band"]) < 6 and r.min() == pytest.approx(h["r_tip"], abs=.5)


def test_hardening_only(tmp_path):
    c = store.default_case(); c.update(kind="gear", ring_mesh=dict(h=4.0, dt=0.2, h_ring=3.0)); (tmp_path / "case.json").write_text(json.dumps(c)); assert worker.run(tmp_path) == 0
    r = json.loads((tmp_path / "results.json").read_text()); assert "rows" not in r and r["key"]["depth_root"] > 1 and r["quality"]["hexahedra_share"] == 1; h, _ = fields.unpack((tmp_path / "view.bin").read_bytes()); assert h["kind"] == "gear"


@pytest.mark.parametrize("preset", sorted(store.PRESETS.glob("*.json"), key=lambda p: p.name), ids=lambda p: p.stem)
def test_gear_inputs_give_the_same_ring(preset):
    a = gear.dims(store.read(preset)); b = gear.to_ring(gear.from_ring(a))
    if gear.is_sector(a): assert b == a; return
    x, y = Ring(**a), Ring(**b)
    assert x.r_tip == pytest.approx(y.r_tip) and x.r_root == pytest.approx(y.r_root) and x.DL == pytest.approx(y.DL) and x.gear_zone == pytest.approx(y.gear_zone) and x.teeth == y.teeth


def sector_shell(r):
    """Triangles of a sector gear as a CAD program would give them."""
    from ringsim.geometry import gap_profile
    x,y,*_=gap_profile(r,300); i=np.unique(np.linspace(0,len(x)-1,160).astype(int)); th,R=np.arctan2(x[i],y[i]),np.hypot(x[i],y[i]); al=2*np.pi/r.teeth; n=r.arc_teeth; e=r.end_length/r.r_pitch; T,Q=[],[]
    for g in range(n+1):
        a=(g-n/2)*al
        if g or e: T+=list(a-th[::-1]); Q+=list(R[::-1])
        if g<n or e: s=1 if (g or e) else 0; T+=list(a+th[s:]); Q+=list(R[s:])
        if g<n: f=np.linspace(th[-1],al-th[-1],6)[1:-1]; T+=list(a+f); Q+=[r.r_tip]*4
    if e: w=n/2*al+e; f=np.linspace(0,1,30); T=list(-w+(T[0]+w)*f[:-1])+T+list(T[-1]+(w-T[-1])*f[1:]); Q=[r.r_tip]*29+Q+[r.r_tip]*29
    T,Q=np.array(T),np.array(Q); at=lambda q,z:np.c_[q*np.sin(T),q*np.cos(T),np.full(len(T),z)]; L=[at(Q,0),at(Q,r.height),at(r.r_back,r.height),at(r.r_back,0)]; V=[]
    for a,b in zip(L,L[1:]+L[:1]): V+=[np.stack([a[:-1],a[1:],b[1:]],1),np.stack([a[:-1],b[1:],b[:-1]],1)]
    for k in (0,-1): p=[l[k] for l in L]; V.append(np.array([[p[0],p[1],p[2]],[p[0],p[2],p[3]]]))
    return np.concatenate(V)


SECTORS = [dict(kind=k) | o for k in gear.SECTOR for o in (dict(end_length=40.0), dict(), dict(module=6.0, teeth=200, arc_teeth=41, end_length=25.0, profile_shift=.3, addendum=1.3, dedendum=.95))]


def sector_of(o): return gear.START[o["kind"]] | gear.ZERO | dict(module=10.0, teeth=90, arc_teeth=16, face=60.0, wall=40.0, end_length=0.0) | dict(pressure_angle=20.0, addendum=1.0, dedendum=1.25, fillet=.25) | o


@pytest.mark.parametrize("o", SECTORS)
def test_sector_gear_is_read_from_model_and_drawing(o):
    """A separate arc-shaped part, turned and moved in space: every value comes back from the shape and from the program's own drawing."""
    from scipy.spatial.transform import Rotation
    g = sector_of(o); r = gear.build(gear.to_ring(g)); M = Rotation.from_euler("xyz", [70, 20, 10], degrees=True).as_matrix(); got = readgear.read(sector_shell(r) @ M.T + [100, -300, 50])[0]
    for k, v in g.items(): assert got[k] == (v if isinstance(v, (str, int)) else pytest.approx(v, abs=.06)), k
    f = drawing.draw(r.as_dict(), "Sector")
    for e in ("dxf", "pdf"):
        got = readdraw.read(drawing.save(f, e), "." + e)[0]
        for k in ("kind", "module", "teeth", "arc_teeth", "face", "wall", "addendum", "dedendum"): assert got[k] == (g[k] if isinstance(g[k], (str, int)) else pytest.approx(g[k], abs=.02)), (e, k)


@pytest.mark.parametrize("o", SECTORS)
def test_sector_solid_is_closed(o):
    g = sector_of(o); s = solid.as_entered(gear.build(gear.to_ring(g)), "sector", "x"); s = s if isinstance(s, str) else s.decode(); assert s.count("CLOSED_SHELL(") == 1
    import re
    use = re.findall(r"ORIENTED_EDGE\('',\*,\*,(#\d+),\.([TF])\.\)", s); n = {}
    for e, d in use: n.setdefault(e, []).append(d)
    assert use and all(sorted(v) == ["F", "T"] for v in n.values())     # every edge is shared by two faces, once each way


def test_a_case_holds_a_ring_or_a_sector():
    c = store.default_case(); q = gear.to_ring(sector_of(SECTORS[0])); gear.put(c, q); assert "ring" not in c and gear.dims(c) == q; d = gear.merge(store.default_case(), c); assert "ring" not in d; gear.put(d, store.default_case()["ring"]); assert "sector" not in d
    with pytest.raises(ValueError): gear.to_ring(sector_of(dict(kind="SO", arc_teeth=89)))
    assert dict((n, v) for n, v, _ in gear.rows(q))["Tooth tip radius"] == 460 and dict((n, v) for n, v, _ in gear.rows(gear.to_ring(sector_of(dict(kind="SI")))))["Tooth tip radius"] == 440


def test_design_page_with_a_sector_gear():
    from streamlit.testing.v1 import AppTest
    t = AppTest.from_file(str(ROOT / "app" / "pages_" / "design.py"), default_timeout=60).run()
    for k in gear.SECTOR:
        next(q for q in t.selectbox if q.label == "Gear").select(k).run(); assert not t.exception, t.exception; names = {q.label for q in t.number_input}; assert {"Teeth on the part", "Teeth on the full circle", "Rim thickness behind the tooth root (mm)"} <= names and "Number of teeth" not in names
        next(q for q in t.toggle if q.label.startswith("Smooth ends")).set_value(True).run(); assert not t.exception and not t.error; assert "Smooth length at each end (mm)" in {q.label for q in t.number_input} and t.session_state.case["sector"]["end_length"] > 0 and "ring" not in t.session_state.case
    next(q for q in t.selectbox if q.label == "Gear").select("C").run(); assert not t.exception and "sector" not in t.session_state.case


@pytest.mark.parametrize("o", SECTORS[:2])
def test_sector_hardening_only(o, tmp_path):
    c = gear.put(store.default_case(), gear.to_ring(sector_of(o))); c.update(title="Sector", kind="gear", ring_mesh=dict(h=5.0, dt=0.2, h_ring=3.0)); (tmp_path / "case.json").write_text(json.dumps(c)); assert worker.run(tmp_path) == 0
    r = json.loads((tmp_path / "results.json").read_text()); assert r["key"]["depth_root"] > 1; h, a = fields.unpack((tmp_path / "view.bin").read_bytes()); assert h["sector"]["teeth"] == 16
    with np.load(tmp_path / "series.npz") as z: s = {k: z[k] for k in z.files}
    q = dict(id="x", folder=tmp_path, case=c, res=r, series=s, pictures=[]); report.pdf(q, tmp_path / "r.pdf"); report.excel(q, tmp_path / "r.xlsx"); assert (tmp_path / "r.pdf").read_bytes()[:4] == b"%PDF"


def test_sector_distortion(tmp_path):
    """A full run of a sector gear: the 3D file, the table, the report and the solid model tell the same story."""
    c = gear.put(store.default_case(), gear.to_ring(sector_of(dict(kind="SO", module=14.0, teeth=60, arc_teeth=5, face=40.0, end_length=40.0)))); c.update(title="Sector", spread=False, ring_mesh=dict(h=6.0, dt=0.3, h_ring=8.0)); f = tmp_path / "s"; f.mkdir(); (f / "case.json").write_text(json.dumps(c)); assert worker.run(f) == 0
    with np.load(f / "series.npz") as z: s = {k: z[k] for k in z.files}
    q = dict(id="s", folder=f, case=c, res=json.loads((f / "results.json").read_text()), series=s, pictures=[]); rows, src = ranges.add(q); assert "35 %" in src and all(r["lo"] <= r["value"] <= r["hi"] for r in rows) and {r["part"] for r in rows} == {"gear", "body"} and len(ranges.main(rows)) == 10
    h, a = fields.unpack((f / "view.bin").read_bytes()); n = h["info"]["nodes"]; U = np.tensordot(a["cP"], a["B"], 1); r = np.hypot(a["p"][:, 0], a["p"][:, 1]); back = np.abs(r - h["sector"]["back"]) < 1e-2; q0 = np.arctan2(a["p"][:, 0], a["p"][:, 1]); v = s["back_radial"]
    for e, m in ((0, np.isclose(q0, q0[back].min())), (-1, np.isclose(q0, q0[back].max()))): i = back & m; assert i.sum() > 3 and U[5][i, 0].mean() == pytest.approx(v[e], abs=.004)      # both cut faces, mean over the height
    assert {r["name"] for r in rows} <= set(ranges.REF_S["mesh"]) and all(r["fine"] != r["value"] for r in rows if r["value"]) and "plus the error of the mesh" in ranges.about(c, src)      # every row has its own mesh error
    A = ranges.allowance(rows); assert [x["place"] for x in A][0] == "Back surface" and len(A) == 5 and all(x["stock"] > 0 for x in A); report.pdf(q, f / "r.pdf"); report.excel(q, f / "r.xlsx")
    b = solid.after_hardening(q, "x", scale=1); assert closed(b)


def test_evidence_is_complete():
    I = evidence.items(); assert len({q["what"] for q in I}) == len(I)
    for q in I:
        assert q["basis"] in evidence.BASIS and q["group"] in evidence.GROUPS, q["what"]; assert q["sources"] or (q["basis"] == "own assumption" and q["note"]), q["what"]
        for s in q["sources"]: assert s["url"].startswith("https://") and s["cite"] and s["checked"], q["what"]


def test_formulas_are_typeset():
    """Every formula has LaTeX that the report can draw, and no typed-out symbol is left in the texts."""
    import re, evidence, tex
    from matplotlib.mathtext import MathTextParser
    draw = MathTextParser("path").parse
    for q in evidence.items():
        f = q["formula"]; assert f in tex.EQ or not re.search(r"_|[\w)] = [\w(]|\b(delta|eps|rho|sigma|sqrt|exp|tau)\b", f.replace("kept share = share", "")), f
        for t in (f, q["note"]): assert not re.search(r"\b(delta|eps|rho|sigma|tau|mu0)\b|\+-|\d C\b|m2K|\de-?\d", tex.uni(t)), t
    for t in [t for L in tex.EQ.values() for t in L if t[0] != "@"] + [a for a, *_ in tex.SYMBOLS]: draw(f"${t}$")
    assert not set(tex.EQ) - {q["formula"] for q in evidence.items()}      # nothing left over from an older text
    assert tex.uni("rho 5e-5 1/K, W/m2K, Ac3 at 20 C, x^2") == "ρ 5×10⁻⁵ 1/K, W/(m²·K), Ac₃ at 20 °C, x²" and tex.md("Ms and 10 C") == "$M_{s}$ and 10 °C"
    assert [(r.font.vertAlign if hasattr(r, "font") else None, str(r)) for r in tex.rich("Rp^2")] == [(None, "R"), ("subscript", "p"), ("superscript", "2")]
