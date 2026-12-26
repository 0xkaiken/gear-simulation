"""Heat, stress and ring shape for one case file:  python -m ringsim.run_ring case.json --out results_ring"""
import argparse, csv, json, sys
from dataclasses import asdict
from pathlib import Path
import numpy as np
from . import LABEL, __version__
from .calibrate import COARSE, NAMES, Runner, apply, label, ranges, slopes
from .distortion import SETUP_RANGES, Setup, run_distortion
from .figures_ring import save_all, view
from .geometry import Ring
from .materials import Material
from .measure import table
from .process import Process
from .run import default_case


def add_setup(case):
    case.setdefault("setup", Setup().as_dict()); case.setdefault("ring_mesh", dict(h=3.0, dt=0.1, h_ring=3.0))
    case.setdefault("setup_units", {k: f"{u}, allowed {lo} to {hi}" for k, (u, lo, hi) in SETUP_RANGES.items()}); return case


def run_ring(case, out, verbose=True, plots=True, cal=None, spread=False, workers=2):
    """cal: result of the calibration; spread: also run the coarse cases that give every result its range."""
    out = Path(out); out.mkdir(parents=True, exist_ok=True); case = add_setup(case)
    x = np.array(cal["x"]) if cal else np.zeros(len(NAMES)); ring, mat, pr, setup = apply(case, x); tag, why = label(case, cal, case["ring_mesh"])
    o = run_distortion(ring, mat, pr, setup, verbose=verbose, **case["ring_mesh"])
    rows = table(o["measures"]); s = o["setup"]; pm = None; arc = "ends" in o
    if spread:
        pm = ranges([k for k, _, _ in rows], [v for _, v, _ in rows], slopes(Runner(out / "range_runs", workers), [case], COARSE)[0], cal)
    lines = [f"RESULT: {tag.upper()}"] + [f"  because {q}" for q in why] + [f"ringsim {__version__}, material {mat.name}, " + (f"sector gear, teeth on the {ring.teeth_on}, module {ring.module}, {ring.arc_teeth} of {ring.teeth} teeth, {ring.angle:.1f} degrees" if arc else f"gear on {ring.gear_location}, module {ring.module}, {ring.teeth} teeth"),
             f"Order of gaps: {s.order}; axial clamp stiffness {s.fixture_stiffness:.3g} N/m" + (f"; hold in the plane {s.fixture_inplane:.3g} N/m" if arc else "") + f"; tempering {'%g C, %g h' % (s.tempering_temperature, s.tempering_time) if s.tempering else 'none'}",
             "", f"Changes in mm, after minus before, {'part' if arc else 'ring'} free at 20 C:"]
    lines += [f"- {k}: {v:+.3f}" + (f" \u00b1 {pm[i]:.3f}" if spread else "") + (f" ({n})" if n else "") for i, (k, v, n) in enumerate(rows)]
    if spread:
        lines.append("Range: 90 %, " + ("from the calibration and its error on rings left out" if cal else "only from uncertain inputs. It leaves out errors of the model itself, so the true spread is wider"))
    lines += ["", f"Run time {o['wall']:.0f} s; {o['model'].gm.info['nodes']} nodes; mesh {case['ring_mesh']}", "", "Warnings:"] + ([f"- {w}" for w in o["warnings"]] or ["- none"])
    lines += ["", "Material values and their status:"] + [f"- {q['property']} = {q['value'][:90]} {q['unit']} [{q['status']}] {q['source']}" for q in mat.table()]
    (out / "ring_summary.txt").write_text("\n".join(lines), encoding="utf-8")
    with open(out / "ring_changes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow([f"# {tag}"]); w.writerow(["quantity", "change_mm", "range_90_mm", "note"]); w.writerows([(k, round(v, 5), "" if pm is None else round(float(pm[i]), 5), n) for i, (k, v, n) in enumerate(rows)])
    M = o["measures"]; T = M["teeth"]
    with open(out / "ring_by_tooth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow([f"# {tag}"])
        if arc:
            w.writerow(["tooth", "angle_deg", "tip_to_back_change_mm", "root_to_back_change_mm", "pitch_to_next_left_mm", "pitch_to_next_right_mm", "tooth_thickness_change_mm"]); nx = lambda v: [*v, np.nan]; rf = lambda v: "" if np.isnan(v) else round(float(v), 5)
            w.writerows([[i + 1] + [rf(x) for x in q] for i, q in enumerate(zip(M["angle_deg"], M["depth"]["tip"], M["depth"]["root"], nx(T["left"]["single_pitch"]), nx(T["right"]["single_pitch"]), T["thickness"]))])
        d = {} if arc else M["diameters"]
        if not arc: w.writerow(["tooth", "angle_deg"] + [f"{k}_diameter_change_mm" for k in d] + ["pitch_change_left_mm", "pitch_change_right_mm", "tooth_thickness_change_mm"])
        if not arc: w.writerows([[i + 1] + [round(float(x), 5) for x in q] for i, q in enumerate(zip(M["angle_deg"], *[v["by_angle"] for v in d.values()], T["left"]["single_pitch"], T["right"]["single_pitch"], T["thickness"]))])
    if plots:
        save_all(view(o), out, tag)
    return o, lines


def main(argv=None):
    a = argparse.ArgumentParser(); a.add_argument("case", nargs="?", default="case.json"); a.add_argument("--out", default="results_ring")
    a.add_argument("--sector", action="store_true", help="when the case file does not exist yet, write one for a sector gear")
    a.add_argument("--calibration", help="calibration.json from the calibration step"); a.add_argument("--range", action="store_true", help="add a 90 %% range to every result (8 more coarse runs)")
    a = a.parse_args(argv); p = Path(a.case); case = json.loads(p.read_text(encoding="utf-8")) if p.exists() else default_case(a.sector)
    if not p.exists() or "setup" not in case:
        p.write_text(json.dumps(add_setup(case), indent=2), encoding="utf-8"); print("Wrote ring settings to", p)
    import matplotlib; matplotlib.use("Agg")
    try:
        cal = json.loads(Path(a.calibration).read_text(encoding="utf-8")) if a.calibration else None
        _, lines = run_ring(case, a.out, cal=cal, spread=a.range)
    except (ValueError, TypeError, KeyError, FileNotFoundError, RuntimeError) as e:
        sys.exit(f"Input problem: {e}")
    print("\n".join(lines[:lines.index("Material values and their status:")])); print("Files are in", Path(a.out).resolve())


if __name__ == "__main__":
    main()
