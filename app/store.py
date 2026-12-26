"""Runs, presets and the calculation queue. Everything is a plain file below the project folder."""
import hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np

APP = Path(__file__).resolve().parent; ROOT = APP.parent; RUNS = ROOT / "runs"; PRESETS = ROOT / "presets"; RINGS = ROOT / "rings"; REPORTS = ROOT / "reports"; DRAWINGS = ROOT / "drawings"; DATA = APP / "viewer" / "data"
for d in (RUNS, PRESETS, REPORTS, DATA): d.mkdir(parents=True, exist_ok=True)
BEAT = 40                                     # s without a sign of life before a run counts as stopped


def read(p, default=None):
    for _ in range(5):
        try: return json.loads(Path(p).read_text(encoding="utf-8"))
        except FileNotFoundError: return default
        except (json.JSONDecodeError, PermissionError): time.sleep(0.05)
    return default


def slug(t):
    t = t.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")); return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:48] or "run"


# --- runs -----------------------------------------------------------------------------------------------
def status(f):
    s = read(f / "status.json") or dict(state="new", progress=0, step="")
    if s["state"] == "running":
        b = f / "beat"; age = time.time() - max(b.stat().st_mtime if b.exists() else 0, s.get("started", 0))
        if age > BEAT: s.update(state="failed", error="The calculation stopped without finishing. See log.txt in its folder.")
        s["elapsed"] = time.time() - s.get("started", time.time())
    return s


def runs():
    """All runs, newest first: list of dicts id, title, kind, state."""
    out = []
    for f in RUNS.iterdir():
        c = read(f / "case.json") if f.is_dir() and not f.name.startswith("_") else None
        if c: out.append(dict(id=f.name, title=c.get("title", f.name), kind=c.get("kind", "ring"), example=c.get("example", False), time=(f / "case.json").stat().st_mtime, **{k: v for k, v in status(f).items() if k in ("state", "progress", "step", "error", "elapsed")}))
    return sorted(out, key=lambda r: (r["example"], -r["time"]))


def busy(): return any(status(f)["state"] == "running" for f in RUNS.iterdir() if f.is_dir())


def start(case):
    """Save the case and calculate it now, or after the runs before it."""
    n = f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(case['title'])}"; f = RUNS / n; f.mkdir(parents=True)
    (f / "case.json").write_text(json.dumps(case, indent=1), encoding="utf-8"); wait = busy()
    (f / "status.json").write_text(json.dumps(dict(state="queued", progress=0, step="Waiting for the run before it", queued=time.time())), encoding="utf-8")
    if not wait: launch()
    return n


def launch():
    """One background process works through the queue, so runs go on when the page is closed."""
    flags = dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else dict(start_new_session=True)
    with open(RUNS / "_queue.log", "a", encoding="utf-8") as log:
        subprocess.Popen([sys.executable, str(APP / "worker.py"), "--queue", str(RUNS)], stdout=log, stderr=log, stdin=subprocess.DEVNULL, cwd=str(ROOT), **flags)


def stop(n): (RUNS / n / "stop").write_text("")
def remove(n): shutil.rmtree(RUNS / n)


def load(n):
    f = RUNS / n; r = read(f / "results.json")
    if r is None: return None
    with np.load(f / "series.npz") as z: s = {k: z[k] for k in z.files}
    pics = sorted((f / "pictures").glob("*.json")) if (f / "pictures").exists() else []
    return dict(id=n, folder=f, case=read(f / "case.json"), res=r, series=s, pictures=[dict(read(p), file=p.with_suffix(".jpg")) for p in pics])


def add_picture(n, png, caption, key):
    import base64
    d = RUNS / n / "pictures"; d.mkdir(exist_ok=True); p = d / f"{int(key)}.jpg"
    if not p.exists(): p.write_bytes(base64.b64decode(png.split(",", 1)[1])); p.with_suffix(".json").write_text(json.dumps(dict(caption=caption)), encoding="utf-8")


# --- saved reports: one PDF, one Excel file and a note about them each, kept until deleted, even without the run ---------
def save_report(n, info=None, margin=1.0):
    """Write the report of a run into the folder reports; returns its id."""
    import report
    run = load(n); t = time.localtime(); k = base = f"{time.strftime('%Y-%m-%d_%H%M', t)}_{slug(run['case']['title'])}"; i = 1
    while (REPORTS / f"{k}.json").exists(): i += 1; k = f"{base}_{i}"
    report.pdf(run, REPORTS / f"{k}.pdf", info, margin); report.excel(run, REPORTS / f"{k}.xlsx", info, margin)
    (REPORTS / f"{k}.json").write_text(json.dumps(dict(run=n, title=run["case"]["title"], kind=run["case"].get("kind", "ring"), number=(info or {}).get("number", ""), author=(info or {}).get("author", ""), time=time.time())), encoding="utf-8"); return k


def reports():
    """Saved reports, newest first. Reports that older versions kept inside the run's folder are taken over once."""
    for p in RUNS.glob("*/report/report.pdf"):
        x = p.with_suffix(".xlsx"); c = read(p.parent.parent / "case.json") or {}; m = p.stat().st_mtime; k = f"{time.strftime('%Y-%m-%d_%H%M', time.localtime(m))}_{slug(c.get('title', p.parent.parent.name))}"
        if x.exists() and not (REPORTS / f"{k}.json").exists(): shutil.copy2(p, REPORTS / f"{k}.pdf"); shutil.copy2(x, REPORTS / f"{k}.xlsx"); (REPORTS / f"{k}.json").write_text(json.dumps(dict(run=p.parent.parent.name, title=c.get("title", ""), kind=c.get("kind", "ring"), number="", author="", time=m)), encoding="utf-8")
    out = [dict(read(p), id=p.stem, pdf=p.with_suffix(".pdf"), xlsx=p.with_suffix(".xlsx")) for p in REPORTS.glob("*.json") if read(p)]
    return sorted((r for r in out if r["pdf"].exists() and r["xlsx"].exists()), key=lambda r: -r["time"])


def remove_report(k): [(REPORTS / f"{k}{e}").unlink(missing_ok=True) for e in (".pdf", ".xlsx", ".json")]


def open_file(p):
    """Open a file or folder of the project with the computer's own program. The page runs on the same computer."""
    if os.name == "nt": os.startfile(str(p))
    else: subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def publish(blob_or_file):
    """Put a 3D file where the page can fetch it; returns the address. Old copies are cleared.
    The ending is one that download managers do not know: a .bin file can be taken over and shown as a download."""
    b = Path(blob_or_file).read_bytes() if isinstance(blob_or_file, (str, Path)) else blob_or_file
    n = hashlib.sha256(b).hexdigest()[:20] + ".ring3d"; p = DATA / n
    if not p.exists():
        old = sorted([*DATA.glob("*.ring3d"), *DATA.glob("*.bin")], key=lambda q: q.stat().st_mtime)[:-12]
        for q in old: q.unlink(missing_ok=True)
        p.write_bytes(b)
    else: os.utime(p)
    return "data/" + n


# --- cases and presets ------------------------------------------------------------------------------------
def default_case():
    from ringsim.run import default_case as d
    from ringsim.run_ring import add_setup
    c = add_setup(d())
    for k in ("process_units", "setup_units", "mesh", "note"): c.pop(k, None)
    c.update(title="New gear", kind="ring", spread=True, ring_mesh=dict(h=3.0, dt=0.1, h_ring=3.5)); c["setup"].update(bolt_holes=0, tempering=False); return c


def presets(): return {read(p)["preset"]: p for p in sorted(PRESETS.glob("*.json")) if read(p) and "preset" in read(p)}


def save_preset(name, case):
    c = {k: v for k, v in case.items() if not (k == "ring" and "sector" in case) and k in ("ring", "sector", "process", "setup", "material", "hardness_limit_HV", "ring_mesh", "spread")}
    (PRESETS / f"{slug(name)}.json").write_text(json.dumps(dict(c, preset=name), indent=1), encoding="utf-8")
