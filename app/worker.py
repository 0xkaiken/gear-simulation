"""Run one case in its own process:  python worker.py <run folder>
The folder holds case.json. Writes status.json while running, then results.json, series.npz and view.bin."""
import json, os, sys, time, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parent)]
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")       # before numpy: with more threads it gets in the way of the direct solver and doubles the run time
import numpy as np


def write_json(path, data):
    t = Path(str(path) + ".part"); t.write_text(json.dumps(data, indent=1, default=float), encoding="utf-8")
    for k in range(20):                                   # Windows refuses the swap while the page reads the file
        try: os.replace(t, path); return
        except PermissionError: time.sleep(0.05)


def heat_summary(r, limit):
    from ringsim.solver import depth_lines, shd_along
    z0, z1 = r.ring.gear_zone; mid = depth_lines(r, 0.5*(z0+z1), limit); zz, d = shd_along(r, limit); on = r.hist["P"] > 0; eff = r.process.efficiency
    kp = dict(depth_root=mid["root"][2], depth_flank=mid["flank"][2], HV_root=mid["root"][1][0], HV_flank=mid["flank"][1][0], T_peak=r.Tmax.max(), grain=r.grain.max(),
              T_next=r.neighbour_Tmax, P_min=r.hist["P"][on].min()/1e3/eff, P_max=r.hist["P"][on].max()/1e3/eff, energy_error=100*r.energy["error"], M_max=100*r.phases["M"].max())
    s = dict(t=r.hist["t"], P=r.hist["P"], zc=r.hist["zc"], z=zz, depth_root=d["root"], depth_flank=d["flank"], line_root_d=mid["root"][0], line_root_HV=mid["root"][1],
             line_flank_d=mid["flank"][0], line_flank_HV=mid["flank"][1], **{"probe_" + k: v for k, v in r.probes.items()})
    return {k: float(v) for k, v in kp.items()}, s


def run(folder):
    folder = Path(folder); case = json.loads((folder / "case.json").read_text(encoding="utf-8")); t0 = time.time()
    st = dict(state="running", progress=0.0, step="Starting", pid=os.getpid(), started=t0)

    def tell(f, step=None):
        st.update(progress=round(float(f), 4), updated=time.time(), elapsed=time.time() - t0)
        if step: st["step"] = step
        write_json(folder / "status.json", st)
    tell(0.0, "Loading the solver")
    try:
        from ringsim import __version__
        from ringsim import distortion as D
        from ringsim.measure import table
        import fields
        from ringsim import calibrate as K
        cal = case.get("calibration"); x = np.array(cal["x"]) if cal else np.zeros(len(K.NAMES))
        ring, mat, pr, setup = K.apply(case, x)
        lim = float(case.get("hardness_limit_HV", 550)); m = case["ring_mesh"]; res = dict(version=__version__, kind=case["kind"], material=mat.table(), derived=dict(Ac1=mat.Ac1, Ac3=mat.Ac3, Ms=mat.Ms, Bs=mat.Bs))
        if case["kind"] == "heat":
            rec = D.Recorder(0.3); tell(0.02, "Heating and quench of one tooth gap")
            r = D.simulate(ring, mat, pr, h=m["h"], dt=m["dt"], record=rec, progress=lambda f: tell(.02 + .9*f)); tell(.93, "Hardened depth")
            kp, series = heat_summary(r, lim); res.update(key=kp, warnings=list(r.warnings), nodes=int(r.mesh.info["nodes"])); blob = fields.from_heat(r, rec)
        elif case["kind"] == "gear":                      # two gaps in a row, as in the full run, without the stress model
            from ringsim.geometry import build_mesh
            from ringsim.ring import mirror_nodes
            tell(.02, "First gap: heating and quench"); rec = [D.Recorder(0.3), D.Recorder(0.3)]
            r1 = D.simulate(ring, mat, pr, h=m["h"], dt=m["dt"], record=rec[0], progress=lambda f: tell(.02 + .46*f)); gm = r1.mesh; mi = mirror_nodes(gm)
            state = dict(phases={k: v[mi] for k, v in r1.phases.items()}, HP=r1.HP[mi], vr700=r1.vr0[mi], T=r1.T[mi] if setup.order == "sequential" else np.full(len(mi), float(pr.initial_temperature)))
            tell(.49, "Second gap: heating and quench"); r2 = D.simulate(ring, mat, pr, dt=m["dt"], mesh=gm, record=rec[1], state0=state, progress=lambda f: tell(.49 + .46*f)); tell(.96, "Hardened depth")
            kp, series = heat_summary(r1, lim); res.update(key=kp, warnings=list(r1.warnings), nodes=int(gm.p.shape[1]), quality=gm.info.get("quality")); blob = fields.from_gear(r1, r2, rec, setup.order)
        else:
            sector = "sector" in case; body = "Whole part" if sector else "Whole gear"; names = {0: "First gap: heating and quench", .15: "First gap: stress", .4: "Second gap: heating and quench", .55: "Second gap: stress", .8: f"{body}: response to every gap", .98: "Repeating with the stress left by earlier gaps", 1.0: f"{body}: measuring"}
            old = D.simulate; base = [.02]

            def simulate(*a, **k):                        # fine progress inside the two heat runs
                a0 = base[0]; k["progress"] = lambda f: tell(a0 + .13 * f); return old(*a, **k)

            def step(f):
                base[0] = f; tell(min(f, .985), names.get(round(f, 2)))
            D.simulate = simulate; tell(.01, "Mesh and stiffness"); st["step"] = names[0]
            try:
                with fields.keep_snapshots() as recs:
                    o = D.run_distortion(ring, mat, pr, setup, h=m["h"], dt=m["dt"], h_ring=m["h_ring"], progress=step)
            finally:
                D.simulate = old
            tell(.985, "Saving 3D fields"); kp, series = heat_summary(o["heat1"], lim); M = o["measures"]; T = M["teeth"]
            rows = [dict(name=a, value=float(b), note=c) for a, b, c in table(M)]
            res.update(key=kp, rows=rows, warnings=list(o["warnings"]), nodes=int(o["model"].gm.info["nodes"]), quality=o["model"].gm.info.get("quality"), peeq=float(o["gap2"]["state"].peeq.max()),
                       residual=[float(o[g]["residual"]) for g in ("gap1", "gap2")]); D_ = M.get("diameters") or {}
            if D_: res["ends"] = {k: [v["upper_end"], v["lower_end"]] for k, v in D_.items()}
            if "angle_deg" in M: series["angle"] = M["angle_deg"]
            if sector: series.update(back_angle=M["back"]["angle_deg"], back_radial=M["back"]["radial"])
            series.update(thickness=T["thickness"], pitch_left=T["left"]["single_pitch"], pitch_right=T["right"]["single_pitch"], lead_z=T["z"],
                          lead_left=T["left"]["lead"].mean(0), lead_right=T["right"]["lead"].mean(0), **{"dia_" + k: v["by_angle"] for k, v in D_.items()})
            blob = (fields.from_sector if sector else fields.from_distortion)(o, recs)
            if case.get("spread"):                        # nine coarse runs: how far the uncertain inputs move every result
                tell(.985, "Range of every result: coarse runs"); done = [0]

                def say(_): done[0] += 1; tell(.985, f"Range of every result: coarse run {done[0]} of {len(K.NAMES) + 1}")
                J = K.slopes(K.Runner(folder.parent / "_cache", int(case.get("workers", 2)), say), [case], K.COARSE)[0]
                res["slopes"] = J.tolist(); res["half_range"] = K.ranges([a["name"] for a in rows], [a["value"] for a in rows], J, cal).tolist()
        res["label"], res["label_reasons"] = K.label(case, cal, m)
        (folder / "view.bin").write_bytes(blob); np.savez_compressed(folder / "series.npz", **series)
        res["wall"] = time.time() - t0; res["finished"] = time.time(); write_json(folder / "results.json", res)
        st["state"] = "done"; tell(1.0, "Finished")
    except Exception as e:                                # shown on the page; the full trace goes to the log
        traceback.print_exc(); st.update(state="failed", error=f"{type(e).__name__}: {e}" if not isinstance(e, ValueError) else str(e)); tell(st["progress"])
        return 1
    return 0


def alive(folder):
    """Sign of life every few seconds; also obeys the stop button."""
    import threading

    def beat():
        while True:
            (folder / "beat").touch()
            if (folder / "stop").exists():
                s = json.loads((folder / "status.json").read_text(encoding="utf-8")); s.update(state="stopped", step="Stopped"); write_json(folder / "status.json", s)
                kids(); os._exit(3)
            time.sleep(2)
    threading.Thread(target=beat, daemon=True).start()


def kids():
    """End the coarse runs this process started."""
    if os.name == "nt":
        import subprocess
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(os.getpid())], capture_output=True)
    else:
        import signal
        if os.getpgrp() == os.getpid(): os.killpg(os.getpid(), signal.SIGKILL)


def queue(root):
    """Work through the waiting runs, oldest first, each in a process of its own."""
    import subprocess
    root = Path(root); flags = dict(creationflags=0x08000000) if os.name == "nt" else dict(start_new_session=True)
    while True:
        w = []
        for f in root.iterdir():
            try: s = json.loads((f / "status.json").read_text(encoding="utf-8"))
            except (OSError, ValueError): continue
            if s["state"] == "queued": w.append((s.get("queued", 0), f))
        if not w: return
        f = min(w)[1]
        if (f / "stop").exists():
            write_json(f / "status.json", dict(state="stopped", progress=0, step="Stopped")); continue
        with open(f / "log.txt", "w", encoding="utf-8") as log: subprocess.run([sys.executable, str(Path(__file__).resolve()), str(f)], stdout=log, stderr=log, **flags)
        s = json.loads((f / "status.json").read_text(encoding="utf-8"))
        if s["state"] in ("queued", "running"): write_json(f / "status.json", dict(s, state="failed", error="The calculation stopped without finishing. See log.txt in its folder."))


if __name__ == "__main__":
    if sys.argv[1] == "--queue": queue(sys.argv[2])
    else:
        alive(Path(sys.argv[1])); sys.exit(run(sys.argv[1]))
