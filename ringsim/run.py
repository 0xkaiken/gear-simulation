"""Run one case file:  python -m ringsim.run case.json  (results go next to it)."""
import argparse, csv, json, sys
from dataclasses import asdict
from pathlib import Path
import numpy as np
from . import LABEL, __version__
from .figures import save_all
from .geometry import Ring, SectorGear, part_of
from .materials import Material
from .process import RANGES, Process
from .solver import depth_lines, shd_along, simulate


def default_case(sector=False):
    return dict(note=f"Placeholder {'sector gear' if sector else 'ring'} and recipe, not a real part. Lengths in mm, temperatures in C.",
                **({"sector": asdict(SectorGear())} if sector else {"ring": asdict(Ring())}), material=dict(name="42CrMo4 Q+T", overrides={}), process=Process().as_dict(),
                hardness_limit_HV=550, mesh=dict(h=2.0, dt=0.1),
                process_units={k: f"{u}, allowed {lo} to {hi}" for k, (u, lo, hi) in RANGES.items()})


def run_case(case, out, verbose=True, plots=True):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    ring = part_of(case); mat = Material(case["material"]["name"], case["material"].get("overrides") or {})
    pr = Process(**case["process"]); lim = float(case.get("hardness_limit_HV", 550))
    r = simulate(ring, mat, pr, verbose=verbose, **case.get("mesh", {}))
    z0, z1 = ring.gear_zone; mid = depth_lines(r, 0.5*(z0+z1), lim)
    on = r.hist["P"] > 0
    lines = [f"RESULT: {LABEL.upper()}", f"ringsim {__version__}, material {case['material']['name']}", "",
             f"Hardened depth at {lim:.0f} HV, mid height: root {mid['root'][2]:.2f} mm, flank {mid['flank'][2]:.2f} mm",
             f"Surface hardness, mid height: root {mid['root'][1][0]:.0f} HV, flank {mid['flank'][1][0]:.0f} HV",
             f"Peak temperature {r.Tmax.max():.0f} C, largest austenite grain {r.grain.max():.0f} um (estimate)",
             f"Next gap's surface reaches {r.neighbour_Tmax:.0f} C",
             f"Heat into the steel {r.hist['P'][on].min()/1e3:.1f} to {r.hist['P'][on].max()/1e3:.1f} kW; at the coil "
             f"{r.hist['P'][on].min()/1e3/pr.efficiency:.1f} to {r.hist['P'][on].max()/1e3/pr.efficiency:.1f} kW at efficiency {pr.efficiency}",
             f"Energy balance error {100*r.energy['error']:.2f} %; run time {r.wall:.0f} s; {r.mesh.info['nodes']} nodes", "Mesh h = %.2g mm, time step %.3g s" % (case.get("mesh", {}).get("h", 2.0), case.get("mesh", {}).get("dt", 0.1)), "", "Warnings:"]
    lines += [f"- {w}" for w in r.warnings] or ["- none"]
    lines += ["", "Material values and their status:"]
    lines += [f"- {q['property']} = {q['value'][:90]} {q['unit']} [{q['status']}] {q['source']}" for q in mat.table()]
    (out / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    zz, d = shd_along(r, lim)
    with open(out / "hardened_depth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow([f"# {LABEL}"]); w.writerow(["z_mm", "root_mm", "flank_mm"]); w.writerows(np.round(np.c_[zz, d["root"], d["flank"]], 3).tolist())
    with open(out / "temperature_history.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow([f"# {LABEL}"]); w.writerow(["time_s", "power_in_steel_W"] + [k + "_C" for k in r.probes])
        w.writerows(np.round(np.c_[r.hist["t"], r.hist["P"], np.array(list(r.probes.values())).T], 3).tolist())
    np.savez_compressed(out / "fields.npz", p=r.mesh.p, t=r.mesh.t, Tmax=r.Tmax, HV=r.HV, grain=r.grain, **{"phase_" + k: v for k, v in r.phases.items()})
    if plots:
        save_all(r, out, lim)
    return r, lines


def main(argv=None):
    a = argparse.ArgumentParser(); a.add_argument("case", nargs="?", default="case.json"); a.add_argument("--out", default="results")
    a = a.parse_args(argv); p = Path(a.case)
    if not p.exists():
        p.write_text(json.dumps(default_case(), indent=2), encoding="utf-8"); print("Wrote", p)
    import matplotlib; matplotlib.use("Agg")
    try:
        _, lines = run_case(json.loads(p.read_text(encoding="utf-8")), a.out)
    except (ValueError, TypeError) as e:
        sys.exit(f"Input problem: {e}")
    print("\n".join(lines[:lines.index('Material values and their status:')])); print("Files are in", Path(a.out).resolve())


if __name__ == "__main__":
    main()
