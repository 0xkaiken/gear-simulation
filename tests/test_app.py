"""Interface: packed 3D fields, ranges, queue, reports, and every page opens without an error."""
import json, sys, time
from pathlib import Path
import numpy as np
import pytest
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT / "app"), str(ROOT)]
pytest.importorskip("streamlit"); pytest.importorskip("reportlab")
import fields, ranges, report, store, worker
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
    u = np.tensordot(C, a["B"], 1) + a["temper"]; rad = np.hypot(a["p"][:, 0], a["p"][:, 1]); back = a["row"] == 0; got = 2 * u[:, back, 0].mean(); want = next(q["value"] for q in run["res"]["rows"] if q["name"].startswith("DL, ") and q["name"].endswith("mean change"))
    assert abs(got - want) < 0.03 * abs(want) and rad[back].std() < 1e-2; assert h["basis_error"] < 2e-3
    assert abs(h["buildup"]["DL"][-1] + 2 * np.mean(a["temper"][back, 0]) - want) < 0.03 * abs(want)


def test_mirror_numbers_are_consistent(run):
    _, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); m = a["mirror"].astype(int); assert (m[m] == np.arange(len(m))).all(); assert (a["col"][m] == a["col"].max() - a["col"]).all()


def test_ranges_hold_the_result(run):
    rows, _ = ranges.add(run); assert all(q["lo"] <= q["value"] <= q["hi"] for q in rows)
    n = "C, tooth-tip diameter of the bore gear: mean change"; f = "Flatness of the upper face"
    assert 0 < ranges.mesh_error(f, 2)[0] < ranges.mesh_error(f, 3)[0] < ranges.mesh_error(f, 3.5)[0] < ranges.mesh_error(f, 6)[0]; assert ranges.mesh_error("De, flange outer diameter: mean change", 4, "De") == ranges.mesh_error(n, 4)
    q = next(q for q in rows if q["name"] == n); c, s = ranges.mesh_error(n, 5); assert q["fine"] == pytest.approx(q["value"] * (1 + c)); assert q["fine"] - q["lo"] == pytest.approx(abs(q["fine"]) * (ranges.REF["relative"][n] ** 2 + s ** 2) ** .5)


def test_reports(run, tmp_path):
    report.pdf(run, tmp_path / "r.pdf", dict(author="Ayşe", number="7", note="ğüşiöç")); report.excel(run, tmp_path / "r.xlsx", {}, 1.5)
    import openpyxl, pypdfium2
    d = pypdfium2.PdfDocument(tmp_path / "r.pdf"); t = "".join(d[i].get_textpage().get_text_range() for i in range(len(d))); assert "Uncalibrated, trend only" in t and "Şöğüt" in t and "unverified" in t; d.close()
    w = openpyxl.load_workbook(tmp_path / "r.xlsx"); assert all("ncalibrated" in s["A2"].value for s in w); assert w["Changes"]["B5"].value == pytest.approx(run["res"]["rows"][0]["value"]); assert w["Allowance"]["C7"].value == "=B7*$B$3"


def test_bad_input_is_reported(tmp_path):
    c = store.default_case(); c["process"]["coil_length"] = 90.0; c["kind"] = "heat"; (tmp_path / "case.json").write_text(json.dumps(c)); assert worker.run(tmp_path) == 1; assert "coil is longer" in json.loads((tmp_path / "status.json").read_text())["error"]


@pytest.mark.parametrize("page", ["design", "result", "compare", "report", "calibration", "about"])
def test_pages_open(page):
    from streamlit.testing.v1 import AppTest
    t = AppTest.from_file(str(ROOT / "app" / "pages_" / f"{page}.py"), default_timeout=60).run(); assert not t.exception, t.exception; assert not [e for e in t.main if e.type == "doc_string"]


@pytest.mark.parametrize("preset", sorted(store.PRESETS.glob("*.json"), key=lambda p: p.name), ids=lambda p: p.stem)
def test_presets_draw(preset):
    from ringsim.process import Process
    from ringsim.distortion import Setup
    c = store.read(preset); Process(**c["process"]); Setup(**c["setup"]); h, a = fields.unpack(fields.from_geometry(Ring(**c["ring"]), 3.0)); assert a["hex"].max() < len(a["p"])


def test_every_result_page_shows_the_label():
    from streamlit.testing.v1 import AppTest
    if len([r for r in store.runs() if r["state"] == "done" and r["kind"] == "ring"]) < 2: pytest.skip("needs the two example runs")
    for page in ("result", "compare"):
        t = AppTest.from_file(str(ROOT / "app" / "pages_" / f"{page}.py"), default_timeout=60).run(); assert any("ncalibrated, trend only" in m.value for m in t.markdown), page
