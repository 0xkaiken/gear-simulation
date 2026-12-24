"""Calibration from the command line.
  python -m ringsim.run_calibrate new rings/R1 --case case.json    empty measurement file for one ring
  python -m ringsim.run_calibrate check rings                      read all files and list problems
  python -m ringsim.run_calibrate fit rings --out calibration.json fit and report"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from . import LABEL
from .calibrate import COARSE, LIMIT_X, NAMES, PARAMETERS, Runner, fit
from .measured import load_all, new_ring
from .run import default_case

KIND = {"C": "Diameter C", "De": "Diameter De", "A": "Diameter A", "DL": "Diameter DL", "Di": "Diameter Di", "pins": "Size over pins",
        "upper face": "Upper face, dial readings", "lower face": "Lower face, dial readings", "depth root": "Hardened depth, root", "depth flank": "Hardened depth, flank"}


def value(n, x):
    """Fitted value in words."""
    what, kind, sd, _ = PARAMETERS[n]; return f"{100*(np.exp(sd*x)-1):+.0f} %" if kind == "log" else f"{sd*x:+.0f} C"


def report(cal, data=None):
    syn = cal["data_kind"] != "real"; S = np.sqrt(np.diag(cal["covariance"])); out = ["CALIBRATION" + (" ON MADE-UP DATA. It proves the method, not the model, and results stay " + LABEL.upper() if syn else ""), "",
          f"Rings: {', '.join(cal['rings'])}; {cal['points']} measured values; full runs with mesh {cal['mesh']}", "", "Model values, change from the library or input value:"]
    for n, x, s in zip(cal["names"], cal["x"], S):
        k = PARAMETERS[n]; lo, hi = value(n, x - 1.645*s), value(n, x + 1.645*s)
        out.append(f"- {k[0]}: {value(n, x)} (90 % range {lo} to {hi}). " + ("Learned from the rings." if s < 0.5 else "Partly learned." if s < 0.8 else "NOT learned: the rings say little about it, the starting value stands."))
        if abs(x) > LIMIT_X - 0.01: out.append("  Stopped at its limit. Check the recipe and the measurements.")
    out += ["", "Error, rms in mm (measured size of the change in brackets):", f"{'':28s}{'before':>9s}{'after fit':>11s}{'left out':>10s}"]
    e = cal["errors"]
    for g in KIND:
        rm = lambda L, k="rms_mm": np.sqrt(np.mean([q[g][k] ** 2 for q in L if g in q])) if any(g in q for q in L) else np.nan
        if np.isfinite(rm(e["before"])): out.append(f"{KIND[g]:28s}{rm(e['before']):9.3f}{rm(e['after']):11.3f}{rm(e['left_out']):10.3f}   ({rm(e['before'], 'rms_measured_mm'):.3f})")
    if cal["left_out_rms"] is not None: out += ["", f"Size of the change on rings left out of the fit: wrong by {100*cal['left_out_rms']:.0f} % rms."]
    else: out += ["", "Only one ring: the error on an unseen ring is unknown."]
    if not cal["settled"]: out.append("The fit has NOT settled. Run it again with more rounds, for example --rounds 12.")
    if cal["misfit"] > cal["points"] + 3 * np.sqrt(2 * cal["points"]): out.append("The rings disagree with the model by more than the assumed errors allow. Look for wrong recipes, mixed-up rings or a missing effect.")
    for m in data or []:
        out += [""] * bool(m.skipped or m.notes) + [f"{m.code}: {q}" for q in m.notes] + [f"{m.code}, left out: {q}" for q in m.skipped]
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = a.add_subparsers(dest="do", required=True)
    q = s.add_parser("new"); q.add_argument("folder"); q.add_argument("--case", default="case.json")
    q = s.add_parser("check"); q.add_argument("folder")
    q = s.add_parser("fit"); q.add_argument("folder"); q.add_argument("--out", default="calibration.json"); q.add_argument("--mesh", type=float, default=3.0)
    q.add_argument("--dt", type=float, default=0.1); q.add_argument("--workers", type=int, default=2); q.add_argument("--rounds", type=int, default=8)
    a = a.parse_args(argv)
    try:
        if a.do == "new":
            p = Path(a.case); f = new_ring(a.folder, json.loads(p.read_text(encoding="utf-8")) if p.exists() else default_case())
            print(f"Wrote {f / 'case.json'} (enter this ring's size, steel and recipe) and {f / 'measurements.csv'}."); return
        data = load_all(a.folder)
        for m in data:
            print(f"{m.code}: {len(m.rows)} usable values" + (" (made-up data)" if m.synthetic else "")); [print("  note:", q) for q in m.notes]; [print("  left out:", q) for q in m.skipped]
        if a.do == "check": return
        out = Path(a.out); say = lambda t: print(t, flush=True)
        cal = fit(data, Runner(out.parent / "calibration_runs", a.workers, say), dict(h=a.mesh, dt=a.dt, h_ring=3.5), max_runs=a.rounds, say=say)
    except (ValueError, TypeError, FileNotFoundError, FileExistsError, RuntimeError) as e:
        sys.exit(f"Input problem: {e}")
    out.write_text(json.dumps(cal, indent=1), encoding="utf-8"); t = "\n".join(report(cal, data)); out.with_suffix(".txt").write_text(t, encoding="utf-8"); print("\n" + t)


if __name__ == "__main__":
    main()
