"""One run: 3D view, numbers with ranges, curves, checks."""
import time
import numpy as np
import pandas as pd
import streamlit as st
import tex
import gear, ranges, section, store, ui

S = st.session_state; allr = store.runs()
if not allr: st.info("Nothing calculated yet. Go to Design and start a run."); st.stop()
ids = [r["id"] for r in allr]; by = {r["id"]: r for r in allr}
if S.get("run") not in ids: S.run = next((r["id"] for r in allr if r["state"] == "done"), ids[0])
t = st.columns([5, 1.3, 1.3], vertical_alignment="bottom"); mark = lambda r: "" if r["state"] == "done" else (" (not finished)" if r["state"] in ("queued", "running") else f" ({r['state']})")
S.run = t[0].selectbox("Run", ids, ids.index(S.run), format_func=lambda i: f"{by[i]['title']}, {ui.KIND[by[i]['kind']].lower()}{mark(by[i])}{', example' if by[i]['example'] else ''}"); r = by[S.run]
if t[1].button("Edit as new design", width="stretch"):
    q = gear.merge(store.default_case(), store.read(store.RUNS / S.run / "case.json")); [q.pop(k, None) for k in ("example", "workers")]; S.case = q; S.v = S.get("v", 0) + 1; st.switch_page(store.APP / "pages_" / "design.py")
with t[2].popover("Delete run", width="stretch", disabled=r["state"] == "running"):
    st.write(f"Delete “{r['title']}” and its files?")
    if st.button("Delete", type="primary"): store.remove(S.run); S.pop("run"); st.rerun()

if r["state"] != "done":
    @st.fragment(run_every=2)
    def wait():
        s = store.status(store.RUNS / S.run)
        if s["state"] == "done": st.rerun()
        if s["state"] in ("failed", "stopped"): st.error(s.get("error") or "This run was stopped."); return
        st.progress(s.get("progress", 0), f"{s['step']}, {max(time.time() - s.get('started', time.time()), 0) / 60:.1f} min so far" if s["state"] == "running" else s["step"])
        st.caption("The calculation goes on when you close this page. Results appear here by themselves.")
        if st.button("Stop this run"): store.stop(S.run)
    wait(); st.stop()

run = store.load(S.run); res, c, z, kp = run["res"], run["case"], run["series"], run["res"]["key"]; ring = gear.dims(c); sector = "sector" in c; full = res["kind"] == "ring"; label, why = ui.label_note(run); lim = c.get("hardness_limit_HV", 550)
rows, src = ranges.add(run) if full else ([], "")
bad = [w for w in res["warnings"] if w.startswith("NOT USABLE")]
if bad: st.error(bad[0])
pic = ui.view3d(store.publish(run["folder"] / "view.bin"), "ring", 700, c["title"], label, ui.dims_of(run, rows) if full else None, lim, True, kp["depth_root"])
if pic and S.get("pic") != pic["id"]: S.pic = pic["id"]; store.add_picture(S.run, pic["png"], pic["caption"], pic["id"]); st.toast("Picture added to the report")
st.markdown(f"**{label}.** {('Reason: ' + why + '. ') if why else ''}")

get = lambda s: next((q for q in rows if q["name"].startswith(s)), None); k = st.columns(6); st.caption("Only the gear is heat treated: the tooth gap down to the tooth root. Depths and temperatures are at mid face width.")
k[0].metric("Hardened depth, root", f"{kp['depth_root']:.1f} mm", help=f"Depth to {lim} HV"); k[1].metric("Hardened depth, flank", f"{kp['depth_flank']:.1f} mm", help=f"Depth to {lim} HV"); k[2].metric("Surface hardness, root / flank", f"{kp['HV_root']:.0f} / {kp['HV_flank']:.0f} HV"); k[3].metric("Peak temperature", f"{kp['T_peak']:.0f} °C"); k[4].metric("Power at the coil", f"{kp['P_min']:.0f} to {kp['P_max']:.0f} kW"); k[5].metric("Next gap reaches", f"{kp['T_next']:.0f} °C", help="A hardened flank is tempered above about 200 °C")

tabs = st.tabs(["Along the gear", "Below the surface", "Temperature", "Drawing and solid model", "Warnings and checks"])
with tabs[0]:
    sec = section.load(run); st.subheader("Section along the gear, from the scan start to the scan end"); st.caption("Cut through the middle of a tooth gap, seen from the side. The top edge is the surface of the tooth root, and the steel lies below it.")
    a, b = st.columns([3, 1], vertical_alignment="bottom"); show = a.segmented_control("Show", [q for q in section.MAPS if q in sec["v"]], default="HV", format_func=lambda q: section.MAPS[q][0], key="secmap", label_visibility="collapsed") or "HV"; grid = b.toggle("Mesh lines", key="secmesh")
    st.pyplot(section.figure(sec, show, mesh=grid), width="stretch"); st.caption(f"{'Black' if show in ('hoop', 'axial') else 'White'} line: hardened depth at {lim} HV. It is read with the peak temperature, which is more exact than the colours between two mesh points. The mesh layers are {sec['step']:g} mm apart along the gear, so the ends of the hardened length are known to about that.")
    n = ["Root", f"{sec['below']:.1f} mm below", "Flank"]; along = lambda q: pd.concat([pd.DataFrame(dict(t=sec["x"], v=sec[p][q], s=t_)) for p, t_ in zip(("root", "sub", "flank"), n)]); cols = [ui.ORANGE, ui.BLUE, ui.GREY]; xt = "Distance from the scan start (mm)"
    a, b, d = st.columns(3, gap="large")
    with a: st.subheader("Hardness"); st.altair_chart(ui.lines(along("HV"), "t", "v", "s", xt, "Hardness (HV)", n, cols, 300), width="stretch")
    with b: st.subheader("Peak temperature"); st.altair_chart(ui.lines(along("Tmax"), "t", "v", "s", xt, "Peak temperature (°C)", n, cols, 300), width="stretch")
    with d: st.subheader(f"Hardened depth, {lim} HV"); m = ["Root", "Flank at the pitch circle"]; st.altair_chart(ui.lines(pd.concat([pd.DataFrame(dict(t=z["z"] - z["z"][0], v=z[f"depth_{q}"], s=t_)) for q, t_ in zip(("root", "flank"), m)]), "t", "v", "s", xt, "Hardened depth (mm)", m, [ui.ORANGE, ui.GREY], 300, True), width="stretch")
    st.dataframe(pd.DataFrame([(q, f"{v:.2f}" if "depth" in q else f"{v:.0f}", w) for q, v, w in section.rows(sec)], columns=["Length", "Value (mm)", "Meaning"]), hide_index=True, width="stretch")
with tabs[1]:
    n = ["Root", "Flank at the pitch circle"]; st.subheader("Hardness below the surface, mid height"); d = max(8, 2.5 * max(kp["depth_root"], kp["depth_flank"])); df = pd.concat([pd.DataFrame(dict(t=z[f"line_{q}_d"], v=z[f"line_{q}_HV"], s=t_)) for q, t_ in zip(("root", "flank"), n)]); st.altair_chart(ui.lines(df[df.t <= d], "t", "v", "s", "Depth (mm)", "Hardness (HV)", n, [ui.BLUE, ui.ORANGE], 340), width="stretch")
with tabs[2]:
    N = {"root": "Root surface", "flank": "Flank surface", "2 mm below root": "2 mm below the root", "4 mm below root": "4 mm below the root", "8 mm below root": "8 mm below the root", "neighbour flank": "Flank of the next gap"}; cols = ["#0b4fa0", ui.ORANGE, "#3f8fe0", "#7db4ec", "#b3d2f3", ui.GREY]
    a, b = st.columns([1.6, 1], gap="large"); i = np.unique(np.linspace(0, len(z["t"]) - 1, 260).astype(int)); df = pd.concat([pd.DataFrame(dict(t=z["t"][i], v=z["probe_" + q][i], s=n)) for q, n in N.items()])
    with a: st.subheader("Temperature at mid height"); st.altair_chart(ui.lines(df, "t", "v", "s", "Time (s)", "Temperature (°C)", list(N.values()), cols, 360), width="stretch")
    with b: st.subheader("Power at the coil"); on = z["P"] > 0; st.altair_chart(ui.lines(pd.DataFrame(dict(t=z["t"][on], v=z["P"][on] / 1e3 / c["process"]["efficiency"], s="Power at the coil")), "t", "v", "s", "Time (s)", "Power (kW)", ["Power at the coil"], [ui.BLUE], 360, True), width="stretch")
with tabs[3]:
    st.caption("Drawn from the values entered for this design, with the calculated hardened zone in orange. All sizes in mm.")
    ui.show_sheet(lambda k, d: ui.run_sheet(str(run["folder"]), (run["folder"] / "view.bin").stat().st_mtime, k, d), store.slug(c["title"]), "rsheet"); ui.show_solid(gear.build(ring), c["title"], "rsolid", run if full else None)
with tabs[4]:
    for w in res["warnings"]: st.warning(tex.md(w + ui.warn_note(w)))
    if not res["warnings"]: st.success("No warnings.")
    h = c["ring_mesh"]["h"]; chk = [("Energy balance of the heat calculation", f"{abs(kp['energy_error']):.2f} % error", "limit 1 %"), ("Mesh", f"{h:g}, {res['nodes']:,} nodes per tooth pitch, all cells hexahedral", "smaller is finer"), *ui.mesh_rows(res.get("quality")), ("Calculation time", f"{res['wall'] / 60:.1f} min", "")]
    if full: chk[1:1] = [("Force balance of the stress calculation", f"{100 * max(res['residual']):.3f} % left over", "limit 0.1 %"), ("Largest plastic strain", f"{100 * res['peeq']:.1f} %", "above 10 % is beyond the theory used"), *([] if sector else [("Raceway diameter, estimate for a very fine mesh", f"{ui.sg(get('DL, ')['fine'])} mm", "from the mesh series of the reference gear; the ranges include it")])]
    st.dataframe(pd.DataFrame(chk, columns=["Check", "Value", "Note"]), hide_index=True, width="stretch")

if full:
    st.divider(); st.header("Distortion caused by the hardening"); st.write("The hardened teeth grow and pull on the steel behind them. These are the sizes that change because of it. The steel behind the teeth is not heat treated.")
    k = st.columns(4)
    for col, (n, t_) in zip(k, [(q["name"], q["label"]) for q in ranges.main(rows)[:4]] if sector else ((ring["gear_location"] + ", ", "Tooth tip diameter"), ("Root d", "Tooth root diameter"), ("Tooth t", "Tooth thickness"), ("DL, ", "Raceway diameter (DL)"))):
        q = get(n)
        if q: col.metric(t_, f"{ui.sg(q['value'])} mm"); col.caption(f"Range {ui.sg(q['lo'])} to {ui.sg(q['hi'])}")
    dt = st.tabs(["Teeth", "Shape of the part", "Tooth by tooth", "Machining allowance"] if sector else ["Gear", "Steel behind the gear", "Around the gear", "Machining allowance"])
    for tab, part in zip(dt, ("gear", "body")):
        with tab:
            a, b = st.columns([1, 1.25], gap="large")
            with a: st.subheader("Main changes and their range"); st.altair_chart(ui.range_chart(ranges.main(rows, part)), width="stretch"); st.caption(f"Dot: result. Bar: {ranges.about(c, src)}. Errors of the model itself are {'included from the calibration' if c.get('calibration') else 'not included, so the true spread is wider'}.{ranges.note(c)}")
            with b: st.subheader("All values"); ui.show_table([q for q in rows if q["part"] == part])
    with dt[2]:
        a, b = st.columns(2, gap="large"); ang = np.arange(len(z["thickness"])) + 1 if sector else z["angle"]; xa = "Tooth, counted from the first gap" if sector else "Angle from the first gap (°)"; keys = [q[4:] for q in z if q.startswith("dia_")]; d = None if sector else a.selectbox("Diameter", keys, keys.index("DL") if "DL" in keys else 0, format_func=lambda q: "Tooth root" if q == "root" else "Tooth tips" if q == ring["gear_location"] else "Raceway (DL)" if q == "DL" else "Shoulder" if q in ("Di", "De", "C") else q)
        if sector:
            st.markdown("**Back surface along the arc**"); st.altair_chart(ui.lines(pd.DataFrame(dict(a=z["back_angle"], v=z["back_radial"] * 1e3, s="Mean over the height")), "a", "v", "s", "Angle from the middle of the part (°)", "Radial shift (µm)", ["Mean over the height"], [ui.BLUE], height=240), width="stretch"); st.caption("Plus: away from the centre of the arc. The part is laid on its original shape by the best fit of the back surface.")
        if sector: a.markdown("**Tooth thickness**"); a.altair_chart(ui.lines(pd.DataFrame(dict(a=ang, v=z["thickness"] * 1e3, s="At the reference circle")), "a", "v", "s", xa, "Change of thickness (µm)", ["At the reference circle"], [ui.BLUE]), width="stretch")
        else: a.altair_chart(ui.lines(pd.DataFrame(dict(a=ang, v=z["dia_" + d] * 1e3, s="Measured across at each angle")), "a", "v", "s", xa, "Change of diameter (µm)", ["Measured across at each angle"], [ui.BLUE]), width="stretch")
        b.markdown("**Single pitch**"); n = ["Left flanks", "Right flanks"]
        b.altair_chart(ui.lines(pd.concat([pd.DataFrame(dict(a=ang[:len(z[q])], v=(z[q] - z[q].mean()) * 1e3, s=t_)) for q, t_ in zip(("pitch_left", "pitch_right"), n)]), "a", "v", "s", xa, "Pitch deviation (µm)", n, [ui.BLUE, ui.ORANGE], dash=[[1, 0], [6, 4]]), width="stretch")
        st.altair_chart(ui.lines(pd.concat([pd.DataFrame(dict(a=z["lead_z"], v=z[q] * 1e3, s=t_)) for q, t_ in zip(("lead_left", "lead_right"), n)]), "a", "v", "s", "Distance from the scan start (mm)", "Flank shift, out of the tooth (µm)", n, [ui.BLUE, ui.ORANGE], height=240), width="stretch")
    with dt[3]:
        st.write("Stock that would cover the calculated change at the bad end of its range."); m = st.number_input("Safety factor", 1.0, 5.0, 1.0, .1, key="margin"); A = ranges.allowance(rows, m)
        st.dataframe(pd.DataFrame([{"Surface": q["place"], "Stock (mm)": q["stock"], "Where": q["side"], "Calculated change (mm)": q["size"], "Taper (mm)": q["taper"]} for q in A]), hide_index=True, width="stretch", column_config={x: st.column_config.NumberColumn(format="%.3f") for x in ("Stock (mm)", "Calculated change (mm)", "Taper (mm)")})
        st.caption(ranges.rule(c) + " Multiplied by the safety factor."); st.warning("Do not release a machining allowance from these numbers before the tool is calibrated on measured parts.") if "ncalibrated" in label else None
