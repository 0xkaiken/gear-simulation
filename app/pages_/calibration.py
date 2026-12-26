"""Measured rings: enter, check, fit, compare."""
import json, os, subprocess, sys, time
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
import store, ui
from ringsim import calibrate as K, measured
from ringsim.run_calibrate import KIND, value

st.title("Calibration"); st.caption("For gears with teeth all the way round. Sector gears can't be calibrated yet, so their results stay marked as uncalibrated."); st.write("Load before and after measurements of hardened parts. The fit adjusts the most uncertain model values and then predicts each part from the others, so you see the error on a part it has never met.")
LOG, OUT = store.ROOT / "calibration.log", store.ROOT / "calibration.json"; S = st.session_state
a, b = st.columns([1, 1.2], gap="large")
with a:
    st.subheader("1. Add a part"); runs = [r for r in store.runs() if "sector" not in store.read(store.RUNS / r["id"] / "case.json")]; by = {r["id"]: r["title"] for r in runs}
    src = st.selectbox("Design and recipe the part was made with", ["current"] + list(by), format_func=lambda i: "The design now open on the Design page" if i == "current" else by[i]); name = st.text_input("Part name", placeholder="R1")
    kind = st.radio("Measurements are", ["real", "synthetic"], format_func=dict(real="Real", synthetic="Made up, to try the method").get, horizontal=True)
    if st.button("Create measurement sheet", disabled=not name.strip() or (src == "current" and "sector" in (S.get("case") or {}))):
        q = S.get("case") or store.default_case()
        if src != "current": q = store.read(store.RUNS / src / "case.json")
        q = {k: v for k, v in q.items() if k in ("ring", "process", "setup", "material", "hardness_limit_HV")}
        try: measured.new_ring(store.RINGS / store.slug(name), q, kind); st.rerun()
        except (FileExistsError, ValueError) as e: st.error(str(e))
    rings = sorted(p.parent for p in store.RINGS.glob("*/measurements.csv"))
    st.subheader("2. Fill in the sheets"); st.caption("Open the CSV in Excel, fill in what was measured, save and upload it here. Everything stays on this computer.")
    good = []
    for r in rings:
        with st.expander(r.name, expanded=len(rings) < 4):
            c1, c2 = st.columns([1, 1.6], vertical_alignment="top"); c1.download_button("Download sheet", (r / "measurements.csv").read_bytes, f"{r.name}-measurements.csv", key=f"d{r.name}", on_click="ignore"); u = c2.file_uploader("Filled sheet", "csv", key=f"u{r.name}", label_visibility="collapsed")
            if u is not None and S.get(f"seen{r.name}") != u.file_id: (r / "measurements.csv").write_bytes(u.getvalue()); S[f"seen{r.name}"] = u.file_id
            try:
                m = measured.load(r); good.append(m); st.success(f"{len(m.rows)} usable values" + (", made-up data" if m.synthetic else "")); [st.caption(q) for q in m.notes]
                if m.skipped: st.warning("Left out: " + "; ".join(m.skipped))
            except (ValueError, KeyError) as e: st.info("Still empty." if "no usable measurement" in str(e) and not str(e).rstrip().split("measurement.")[-1].strip() else str(e))
    if not rings: st.write("No parts yet.")
    st.subheader("3. Fit"); h = st.selectbox("Mesh", [4.0, 5.0, 3.0], format_func=lambda q: f"{q:g}"); proc = S.get("fitproc"); going = proc is not None and proc.poll() is None; n = len(good)
    st.caption(f"With {n} parts: about {8 * n} coarse and up to {4 * n} full runs, some hours on a normal PC. A stopped fit goes on where it was. At least {K.MIN_RINGS} real parts are needed before results stop being marked as uncalibrated.")
    if st.button("Start the fit", type="primary", disabled=going or n < 1 or n != len(rings), help="Every sheet must hold usable values"):
        with open(LOG, "w", encoding="utf-8") as f: S.fitproc = subprocess.Popen([sys.executable, "-m", "ringsim.run_calibrate", "fit", str(store.RINGS), "--out", str(OUT), "--mesh", str(h)], cwd=store.ROOT, stdout=f, stderr=f, stdin=subprocess.DEVNULL, **(dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt" else {}))
        st.rerun()
    if going:
        @st.fragment(run_every=3)
        def watch():
            if S.fitproc.poll() is not None: st.rerun()
            st.code((LOG.read_text(encoding="utf-8").strip() or "Starting")[-900:])
        watch()
    elif proc is not None and proc.returncode: st.error("The fit stopped. " + LOG.read_text(encoding="utf-8")[-500:])
with b:
    cal = store.read(OUT); st.subheader("Result of the fit")
    if not cal: st.info("No calibration yet. Every result stays marked “uncalibrated, trend only”."); st.stop()
    if cal["data_kind"] != "real": st.warning("This fit used made-up measurements. It shows that the method works, not that the model is right, and results stay marked as uncalibrated.")
    k = st.columns(3); k[0].metric("Parts", len(cal["rings"])); k[1].metric("Measured values", cal["points"]); k[2].metric("Error on a part left out", "unknown" if cal["left_out_rms"] is None else f"{100 * cal['left_out_rms']:.0f} %")
    sd = np.sqrt(np.diag(cal["covariance"])); st.dataframe(pd.DataFrame([{"Model value": K.PARAMETERS[n][0], "Change": value(n, x), "90 % range": f"{value(n, x - 1.645 * s)} to {value(n, x + 1.645 * s)}", "Learned?": "yes" if s < .5 else "partly" if s < .8 else "no"} for n, x, s in zip(cal["names"], cal["x"], sd)]), hide_index=True, width="stretch")
    e = cal["errors"]; rm = lambda L, g, q="rms_mm": float(np.sqrt(np.mean([v[g][q] ** 2 for v in L if g in v]))) if any(g in v for v in L) else None
    T = [("Before the fit", "before"), ("After the fit", "after"), ("Part left out", "left_out")]; df = pd.DataFrame([dict(what=t, step=n, v=rm(e[q], g)) for g, t in KIND.items() for n, q in T if rm(e[q], g) is not None])
    st.subheader("Predicted against measured, rms error"); st.altair_chart(alt.Chart(df).mark_bar(height=8, cornerRadiusEnd=4).encode(y=alt.Y("what", sort=None, title=None, axis=alt.Axis(labelLimit=220)), yOffset=alt.YOffset("step", sort=[n for n, _ in T]), x=alt.X("v", title="Error (mm)"), color=alt.Color("step", title=None, scale=alt.Scale(domain=[n for n, _ in T], range=["#8a949e", "#257de0", "#f47230"]), legend=alt.Legend(orient="top")), tooltip=["what", "step", alt.Tooltip("v", format=".3f", title="mm")]).properties(height=40 * df.what.nunique() + 60).configure_view(strokeWidth=0).configure_axis(gridColor="#e8ecf0", titleFontWeight="normal"), width="stretch")
    st.caption("“Part left out” is the honest number: each part predicted from a fit that never saw it."); st.write("To use it, switch it on under Design, Calculation.")
