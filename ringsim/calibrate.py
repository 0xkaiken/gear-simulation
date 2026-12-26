"""Phase 3: fit a few uncertain model values to measured rings.

Method: Bayesian least squares. Every fitted value starts from its library value with a stated prior
uncertainty; measurements pull it away only as far as they carry information. The fit repeats full
model runs until the values settle. The slopes come from runs on a coarse mesh and are corrected with
the full runs (Broyden). Each ring is also predicted from a fit that never saw it (left out), and that
error sets the range given for new designs."""
import hashlib, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy.stats import t as student
from . import LABEL, __version__
from .distortion import Setup, run_distortion
from .geometry import Ring, part_of
from .materials import Material
from .observe import predict, summary
from .process import RANGES, Process

# name: (what it scales, kind, prior standard deviation, reason). kind log: value * exp(sd * x); add: value + sd * x
PARAMETERS = dict(
    expansion=("Thermal expansion of all phases", "log", 0.08, "Sources for 42CrMo4 differ by 10 to 17 %"),
    core_strength=("Yield strength of the unhardened steel", "log", 0.10, "Heat-to-heat scatter, assumed"),
    martensite_volume=("Volume growth of martensite", "log", 0.20, "Assumed"),
    trip=("Transformation plasticity", "log", 0.20, "Published values run from 4.2e-5 to 7e-5 per MPa"),
    heat=("Peak temperature (or heating efficiency)", "add", 25.0, "C, error of a pyrometer reading, assumed; 10 % efficiency with fixed power"),
    root_weight=("Heat on the root against the flanks", "log", 0.20, "Placeholder input, assumed"),
    quench=("Quench heat transfer", "log", 0.40, "Placeholder input, assumed"))
NAMES = tuple(PARAMETERS)
MODEL_ERROR, NU0 = 0.10, 2       # assumed relative model error before any ring was left out, and its weight in rings
COARSE = dict(h=4.0, dt=0.2, h_ring=4.0)
MIN_RINGS, MAX_HELD_OUT = 3, 0.30   # needed before the label may change: rings, and rms error on rings left out
LIMIT_X = 3.0
FINISH = 0.1, 0.25               # stop when no value moves by more than this share of its prior sd, or of its remaining sd


def factors(x):
    return {n: (np.exp(PARAMETERS[n][2] * v) if PARAMETERS[n][1] == "log" else PARAMETERS[n][2] * v) for n, v in zip(NAMES, x)}


def apply(case, x):
    """Ring, material, process, setup of a case with the fitted values put in."""
    f = factors(x); mat = Material(case["material"]["name"], case["material"].get("overrides") or {}); d = mat.data; pr = dict(case["process"])
    def put(k, v):
        d[k].update(value=v, status="fitted", note=(d[k].get("note", "") + " Changed by the calibration.").strip())
    if any(x):
        put("phase_expansion", {k: v * f["expansion"] for k, v in d["phase_expansion"]["value"].items()})
        y = d["yield_factor_ferritic"]["value"]; put("yield_factor_ferritic", dict(T=y["T"], v=[v * f["core_strength"] for v in y["v"]]))
        r = dict(d["phase_density"]["value"]); r["M"] = r["O"] / (1 + f["martensite_volume"] * ((r["O"] / r["M"]) ** (1/3) - 1)) ** 3; put("phase_density", r)
        put("trip", d["trip"]["value"] * f["trip"])
        clip = lambda k, v: float(np.clip(v, *RANGES[k][1:]))
        if pr.get("control", "temperature") == "temperature": pr["target_temperature"] = clip("target_temperature", pr["target_temperature"] + f["heat"])
        else: pr["efficiency"] = clip("efficiency", pr["efficiency"] * np.exp(0.10 * f["heat"] / PARAMETERS["heat"][2]))
        pr["root_weight"] = clip("root_weight", pr["root_weight"] * f["root_weight"]); pr["quench_htc"] = clip("quench_htc", pr["quench_htc"] * f["quench"])
    return part_of(case), mat, Process(**pr), Setup(**case.get("setup", {}))


# --- model runs, kept on disk ----------------------------------------------------------------------
def _code():
    h = hashlib.sha256(); here = Path(__file__).parent
    for p in sorted(list(here.glob("*.py")) + list(here.glob("data/*.json"))):
        if p.name not in ("calibrate.py", "measured.py", "run_calibrate.py", "synthetic.py", "figures.py", "figures_ring.py", "fields.py", "run.py", "run_ring.py", "__init__.py"):
            h.update(p.read_bytes())
    return h.hexdigest()


def job(case, x, mesh):
    k = "sector" if "sector" in case else "ring"; q = dict({k: case[k]}, material=case["material"], process=case["process"], setup=case.get("setup", {}), limit=float(case.get("hardness_limit_HV", 550)),
             x=[round(float(v), 6) for v in x], mesh=mesh)
    return q, hashlib.sha256((json.dumps(q, sort_keys=True) + _code() + str(PARAMETERS)).encode()).hexdigest()[:20]


def run_job(path):
    """Worker: one model run, written next to the job file."""
    p = Path(path); q = json.loads(p.read_text()); o = run_distortion(*apply(q, q["x"]), **q["mesh"]); s = summary(o, q["limit"])
    tmp = p.with_suffix(".tmp.npz"); np.savez_compressed(tmp, **s); os.replace(tmp, p.with_suffix(".npz"))


class Runner:
    """Runs the model in separate processes and remembers every result, so a stopped fit goes on where it was."""
    def __init__(self, cache, workers=2, say=print):
        self.cache, self.workers, self.say = Path(cache), workers, say; self.cache.mkdir(parents=True, exist_ok=True); self.count = 0

    def one(self, a):
        q, key = job(*a); f = self.cache / f"{key}.npz"
        if not f.exists():
            j = self.cache / f"{key}.json"; j.write_text(json.dumps(q)); n = str(max(1, (os.cpu_count() or 2) // self.workers)); t = time.time()
            env = dict(os.environ, OMP_NUM_THREADS=n, MKL_NUM_THREADS=n, PYTHONPATH=str(Path(__file__).resolve().parents[1]) + os.pathsep + os.environ.get("PYTHONPATH", ""))
            r = subprocess.run([sys.executable, "-m", "ringsim.calibrate", str(j)], env=env, capture_output=True, text=True)
            if r.returncode or not f.exists():
                raise RuntimeError(f"A model run failed: {(r.stderr or r.stdout).strip()[-600:]}")
            self.count += 1; self.say(f"  model run {self.count} finished in {time.time()-t:.0f} s")
        with np.load(f) as z: return {k: z[k] for k in z.files}

    def __call__(self, jobs):
        with ThreadPoolExecutor(self.workers) as ex: return list(ex.map(self.one, jobs))


# --- the fit ---------------------------------------------------------------------------------------
def noise(rows, sd, f, share):
    """Covariance of one ring's data around the model: gauge error plus a model error that is mostly a
    common scale error of each kind of measurement, so ten angles do not count as ten proofs."""
    R = np.diag(sd ** 2); g = np.array([r["group"] for r in rows])
    for k in np.unique(g):
        i = np.where(g == k)[0]; v = f[i]; size = max(np.sqrt((v ** 2).mean()), 0.005); e = share.get(k, MODEL_ERROR)
        w = np.where(np.abs(v) > 0.2 * size, v, 0.2 * size * np.where(v < 0, -1, 1)); R[np.ix_(i, i)] += e ** 2 * np.outer(w, w); R[i, i] += (0.5 * e * size) ** 2
    return R


def solve(data, f, J, x0, share, prior=1.0):
    """Posterior mean and covariance for the model f + J (x - x0), all rings together, |x| <= LIMIT_X."""
    n = len(x0); A = np.eye(n) / prior ** 2; b = np.zeros(n)
    for m, fi, Ji in zip(data, f, J):
        W = np.linalg.inv(noise(m.rows, m.sd, fi, share)); A += Ji.T @ W @ Ji; b += Ji.T @ W @ (m.y - fi + Ji @ x0)
    free = np.ones(n, bool); x = np.linalg.solve(A, b)
    for _ in range(n):                                               # hold values that run into the limit
        out = free & (np.abs(x) > LIMIT_X + 1e-9)
        if not out.any(): break
        x[out] = np.sign(x[out]) * LIMIT_X; free &= ~out
        x[free] = np.linalg.solve(A[np.ix_(free, free)], b[free] - A[np.ix_(free, ~free)] @ x[~free])
    return x, np.linalg.inv(A)


def slopes(runner, cases, mesh, rows=None):
    """Change of every prediction for one prior sd of every value, from coarse runs."""
    n = len(NAMES); jobs = [(c, x, mesh) for c in cases for x in np.vstack([np.zeros(n), np.eye(n)])]; r = runner(jobs); out = []
    for k in range(len(cases)):
        s = r[k*(n+1):(k+1)*(n+1)]; g = (lambda q: predict(q, rows[k])) if rows else (lambda q: q["table/values"])
        b = g(s[0]); out.append(np.stack([g(q) - b for q in s[1:]], 1))
    return out


def ring_error(m, f):
    """Relative error (measured over calculated, minus 1) and rms error in mm for each kind of measurement."""
    out = {}; g = np.array([r["group"] for r in m.rows])
    for k in np.unique(g):
        i = g == k; w = 1 / m.sd[i] ** 2; s = (w * f[i] ** 2).sum()
        out[str(k)] = dict(relative=float((w * f[i] * m.y[i]).sum() / s - 1) if s > 0 else 0.0, rms_mm=float(np.sqrt(((m.y - f)[i] ** 2).mean())), rms_measured_mm=float(np.sqrt((m.y[i] ** 2).mean())), points=int(i.sum()))
    return out


def shares(errors):
    """Relative model error of each kind of measurement from rings left out, blended with the assumed one.
    Returns {group: (share, degrees of freedom)}."""
    out = {}
    for k in {g for e in errors for g in e}:
        v = np.array([e[k]["relative"] for e in errors if k in e]); out[k] = (float(np.sqrt((NU0 * MODEL_ERROR ** 2 + (v ** 2).sum()) / (NU0 + len(v)))), NU0 + len(v))
    return out


def fit(data, runner, mesh, coarse=COARSE, max_runs=4, say=print):
    """Calibrate on a list of Measured rings. Returns a plain dict that can be written to JSON."""
    kinds = {m.synthetic for m in data}
    if len(kinds) > 1:
        raise ValueError("Real and made-up rings must not be mixed in one calibration.")
    if len({m.case["material"]["name"] for m in data}) > 1:
        raise ValueError("Calibrate one steel at a time.")
    cases = [m.case for m in data]; rows = [m.rows for m in data]; n = len(NAMES); say(f"Slopes: {len(data) * (n + 1)} coarse runs")
    J = slopes(runner, cases, coarse, rows); x = np.zeros(n); f = None; path = []
    ev = lambda q: [predict(s, r) for s, r in zip(runner([(c, q, mesh) for c in cases]), rows)]
    for k in range(max_runs):
        say(f"Full runs, round {k + 1} of at most {max_runs}: {len(data)} rings"); fn = ev(x)
        if f is not None:                                            # correct the slopes with what really happened
            dx = x - xo; J = [Ji + np.outer(a - b - Ji @ dx, dx) / (dx @ dx) for Ji, a, b in zip(J, fn, f)]
        if k == 0: first = fn
        f = fn; xo = x.copy(); path.append(x.tolist()); x, S = solve(data, f, J, xo, {})
        settled = bool((np.abs(x - xo) < np.maximum(FINISH[0], FINISH[1] * np.sqrt(np.diag(S)))).all())
        if settled: break
    fx = [a + Ji @ (x - xo) for a, Ji in zip(f, J)]
    before, after = ([ring_error(m, q) for m, q in zip(data, w)] for w in (first, fx)); held = []
    if len(data) > 1:
        for i in range(len(data)):
            o = [k for k in range(len(data)) if k != i]; xi, _ = solve([data[k] for k in o], [f[k] for k in o], [J[k] for k in o], xo, {})
            held.append(ring_error(data[i], f[i] + J[i] @ (xi - xo)))
    sh = shares(held if held else after); r = [Ring(**c["ring"]) for c in cases]; span = lambda v: [float(min(v)), float(max(v))]
    e = [q["relative"] for h in held for q in h.values()]
    dof = sum(len(m.rows) for m in data); W = [np.linalg.inv(noise(m.rows, m.sd, q, {})) for m, q in zip(data, fx)]
    return dict(version=__version__, code=_code()[:20], created=time.strftime("%Y-%m-%d %H:%M"), data_kind="synthetic" if kinds == {True} else "real", rings=[m.code for m in data],
                names=list(NAMES), x=x.tolist(), covariance=S.tolist(), mesh=mesh, coarse=coarse, settled=settled, path=path, share=sh,
                misfit=float(sum((m.y - q) @ w @ (m.y - q) for m, q, w in zip(data, fx, W)) + x @ x), points=dof,
                errors=dict(before=before, after=after, left_out=held), left_out_rms=float(np.sqrt(np.mean(np.square(e)))) if e else None,
                domain=dict(gear_location=sorted({q.gear_location for q in r}), material=cases[0]["material"]["name"], module=span([q.module for q in r]), size=span([q.DL for q in r]), height=span([q.height for q in r]),
                            order=sorted({c.get("setup", {}).get("order", "sequential") for c in cases}),
                            **{k: span([getattr(Process(**c["process"]), k) for c in cases]) for k in ("frequency", "target_temperature", "scan_speed")}))


def outside(case, cal, mesh):
    """Reasons why a calibration does not support this case. An empty list means it does."""
    if "sector" in case: return ["a calibration with rings does not hold for a sector gear"]
    d = cal["domain"]; r = Ring(**case["ring"]); p = Process(**case["process"]); out = []
    if cal["data_kind"] != "real": out.append("the calibration used made-up measurements")
    if len(cal["rings"]) < MIN_RINGS: out.append(f"only {len(cal['rings'])} measured ring(s), {MIN_RINGS} are needed")
    if cal["left_out_rms"] is None or cal["left_out_rms"] > MAX_HELD_OUT: out.append("the error on rings left out of the fit is " + ("unknown" if cal["left_out_rms"] is None else f"{100*cal['left_out_rms']:.0f} %, above {100*MAX_HELD_OUT:.0f} %"))
    if not cal["settled"]: out.append("the fit had not settled")
    if cal["code"] != _code()[:20]: out.append("the model was changed after the calibration")
    if case["material"]["name"] != d["material"]: out.append(f"steel {case['material']['name']} was not calibrated")
    if r.gear_location not in d["gear_location"]: out.append(f"gear on {r.gear_location} was not calibrated")
    if case.get("setup", {}).get("order", "sequential") not in d["order"]: out.append("this order of gaps was not calibrated")
    if any(mesh.get(k) != v for k, v in cal["mesh"].items()): out.append(f"the mesh differs from the calibrated one {cal['mesh']}")
    near = dict(module=(r.module, .1), size=(r.DL, .15), height=(r.height, .2), frequency=(p.frequency, .2), target_temperature=(p.target_temperature, .02), scan_speed=(p.scan_speed, .2))
    for k, (v, tol) in near.items():
        lo, hi = d[k]
        if not lo * (1 - tol) <= v <= hi * (1 + tol): out.append(f"{k.replace('_', ' ')} {v:g} is outside the calibrated {lo:g} to {hi:g}")
    return out


def label(case, cal=None, mesh=None):
    """(label, reasons) for a result."""
    if cal is None: return LABEL, ["no measured ring has been loaded"]
    why = outside(case, cal, mesh or case.get("ring_mesh", {})); return (LABEL, why) if why else (f"calibrated on {len(cal['rings'])} rings", [])


GROUP_OF = (("C,", "C"), ("De,", "De"), ("A,", "A"), ("DL,", "DL"), ("Di,", "Di"), ("Flatness of the upper", "upper face"), ("Axial warp of the upper", "upper face"),
            ("Flatness of the lower", "lower face"), ("Axial warp of the lower", "lower face"))


def ranges(names, values, J, cal=None, level=0.90):
    """Half width of the range of every result. Before calibration: spread of uncertain inputs only, no model error."""
    S = np.array(cal["covariance"]) if cal else np.eye(len(NAMES)); var = np.einsum("ij,jk,ik->i", J, S, J); out = []
    top = max(cal["share"].values(), key=lambda q: q[0]) if cal else (0.0, np.inf)
    for n, v, w in zip(names, values, var):
        g = next((b for a, b in GROUP_OF if str(n).startswith(a)), None); s, nu = cal["share"].get(g, top) if cal else top
        out.append(float(student.ppf(0.5 + level / 2, nu) * np.sqrt(w + (s * v) ** 2)))
    return np.array(out)


if __name__ == "__main__":
    run_job(sys.argv[1])
