"""One run: 3D view, numbers with ranges, curves, checks."""
import time
import numpy as np
import pandas as pd
import streamlit as st
import ranges, store, ui

S = st.session_state; allr = store.runs()
if not allr: st.info("Nothing calculated yet. Go to Design and start a run."); st.stop()
ids = [r["id"] for r in allr]; by = {r["id"]: r for r in allr}
if S.get("run") not in ids: S.run = next((r["id"] for r in allr if r["state"] == "done"), ids[0])
t = st.columns([5, 1.3, 1.3], vertical_alignment="bottom"); mark = lambda r: "" if r["state"] == "done" else (" (not finished)" if r["state"] in ("queued", "running") else f" ({r['state']})")
S.run = t[0].selectbox("Run", ids, ids.index(S.run), format_func=lambda i: f"{by[i]['title']}, {ui.KIND[by[i]['kind']].lower()}{mark(by[i])}{', example' if by[i]['example'] else ''}"); r = by[S.run]
if t[1].button("Edit as new design", width="stretch"):
    q = store.default_case(); q.update(store.read(store.RUNS / S.run / "case.json")); [q.pop(k, None) for k in ("example", "workers")]; S.case = q; S.v = S.get("v", 0) + 1; st.switch_page(store.APP / "pages_" / "design.py")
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

run = store.load(S.run); res, c, z, kp = run["res"], run["case"], run["series"], run["res"]["key"]; ring = c["ring"]; full = res["kind"] == "ring"; label, why = ui.label_note(run); lim = c.get("hardness_limit_HV", 550)
rows, src = ranges.add(run) if full else ([], "")
bad = [w for w in res["warnings"] if w.startswith("NOT USABLE")]
if bad: st.error(bad[0])
pic = ui.view3d(store.publish(run["folder"] / "view.bin"), "ring", 700, c["title"], label, ui.dims_of(run, rows) if full else None, lim, (c["setup"]["bolt_holes"], c["setup"]["bolt_hole_d"]), True)
if pic and S.get("pic") != pic["id"]: S.pic = pic["id"]; store.add_picture(S.run, pic["png"], pic["caption"], pic["id"]); st.toast("Picture added to the report")
st.markdown(f"**{label}.** {('Reason: ' + why + '. ') if why else ''}" + ("" if full else "This heat check covers one tooth gap. Calculate the full ring to see the change of shape."))

get = lambda s: next((q for q in rows if q["name"].startswith(s)), None); k = st.columns(6 if full else 5)
if full:
    tip = ring["gear_location"]
    for col, (n, t_) in zip(k, ((f"{tip}, ", f"{tip} changes by"), ("DL, ", "DL changes by"), ("Flatness of the upper", "Flatness, upper face"), ("Axial warp of the upper", "Axial warp, upper face"))):
        q = get(n)
        if q: f = (lambda v: f"{v:.3f}") if n.startswith("Flat") else ui.sg; col.metric(t_, f"{f(q['value'])} mm"); col.caption(f"Range {f(q['lo'])} to {f(q['hi'])}")
    k = k[4:]
k[0].metric("Hardened depth, root", f"{kp['depth_root']:.1f} mm"); k[0].caption(f"at {lim} HV, mid height"); k[1].metric("Hardened depth, flank", f"{kp['depth_flank']:.1f} mm"); k[1].caption(f"Surface {kp['HV_flank']:.0f} HV")
if not full: k[2].metric("Peak temperature", f"{kp['T_peak']:.0f} °C"); k[3].metric("Power at the coil", f"{kp['P_min']:.0f} to {kp['P_max']:.0f} kW"); k[4].metric("Next gap reaches", f"{kp['T_next']:.0f} °C")

tabs = st.tabs((["Size and shape", "Around the ring", "Machining allowance"] if full else []) + ["Temperature", "Hardness", "Warnings and checks"])
if full:
    with tabs[0]:
        a, b = st.columns([1, 1.25], gap="large"); main = [q for q in rows if q["name"].endswith("mean change") or q["name"].startswith(("Flat", "Axial"))]
        with a: st.subheader("Main changes and their range"); st.altair_chart(ui.range_chart(main), width="stretch"); st.caption(f"Dot: result. Bar: 90 % range of uncertain inputs from {src}, plus the error of the mesh. Errors of the model itself are {'included from the calibration' if c.get('calibration') else 'not included, so the true spread is wider'}.")
        with b: st.subheader("All results"); ui.show_table(rows)
    with tabs[1]:
        a, b = st.columns(2, gap="large"); ang = z["angle"]; keys = [q[4:] for q in z if q.startswith("dia_")]; d = a.selectbox("Diameter", keys, keys.index("DL") if "DL" in keys else 0, format_func=lambda q: "Tooth root" if q == "root" else q)
        a.altair_chart(ui.lines(pd.DataFrame(dict(a=ang, v=z["dia_" + d] * 1e3, s=f"{d}, measured across at each angle")), "a", "v", "s", "Angle from the first gap (°)", "Change of diameter (µm)", [f"{d}, measured across at each angle"], [ui.BLUE]), width="stretch")
        b.selectbox("Tooth pitch", ["Each single pitch"], key="pp"); n = ["Left flanks", "Right flanks"]
        b.altair_chart(ui.lines(pd.concat([pd.DataFrame(dict(a=ang, v=(z[q] - z[q].mean()) * 1e3, s=t_)) for q, t_ in zip(("pitch_left", "pitch_right"), n)]), "a", "v", "s", "Angle from the first gap (°)", "Pitch deviation (µm)", n, [ui.BLUE, ui.ORANGE], dash=[[1, 0], [6, 4]]), width="stretch")
        st.altair_chart(ui.lines(pd.concat([pd.DataFrame(dict(a=z["lead_z"], v=z[q] * 1e3, s=t_)) for q, t_ in zip(("lead_left", "lead_right"), n)]), "a", "v", "s", "Height from the drawing's upper face (mm)", "Flank shift, out of the tooth (µm)", n, [ui.BLUE, ui.ORANGE], height=240), width="stretch")
    with tabs[2]:
        st.write("Stock that would cover the calculated change at the bad end of its range."); m = st.number_input("Safety factor", 1.0, 5.0, 1.0, .1, key="margin"); A = ranges.allowance(rows, m)
        st.dataframe(pd.DataFrame([{"Surface": q["place"], "Stock (mm)": q["stock"], "Where": q["side"], "Calculated change (mm)": q["size"], "Taper (mm)": q["taper"]} for q in A]), hide_index=True, width="stretch", column_config={x: st.column_config.NumberColumn(format="%.3f") for x in ("Stock (mm)", "Calculated change (mm)", "Taper (mm)")})
        st.caption("Diameters, per side: half of the largest size change, plus half of the largest ovality, plus a quarter of the largest taper. Faces: the largest flatness error. Multiplied by the safety factor."); st.warning("Do not release a machining allowance from these numbers before the tool is calibrated on measured rings.") if "ncalibrated" in label else None
    tabs = tabs[3:]
with tabs[0]:
    N = {"root": "Root surface", "flank": "Flank surface", "2 mm below root": "2 mm below the root", "4 mm below root": "4 mm below the root", "8 mm below root": "8 mm below the root", "neighbour flank": "Flank of the next gap"}; cols = ["#0b4fa0", ui.ORANGE, "#3f8fe0", "#7db4ec", "#b3d2f3", ui.GREY]
    a, b = st.columns([1.6, 1], gap="large"); i = np.unique(np.linspace(0, len(z["t"]) - 1, 260).astype(int)); df = pd.concat([pd.DataFrame(dict(t=z["t"][i], v=z["probe_" + q][i], s=n)) for q, n in N.items()])
    with a: st.subheader("Temperature at mid height"); st.altair_chart(ui.lines(df, "t", "v", "s", "Time (s)", "Temperature (°C)", list(N.values()), cols, 360), width="stretch")
    with b: st.subheader("Power at the coil"); on = z["P"] > 0; st.altair_chart(ui.lines(pd.DataFrame(dict(t=z["t"][on], v=z["P"][on] / 1e3 / c["process"]["efficiency"], s="Power at the coil")), "t", "v", "s", "Time (s)", "Power (kW)", ["Power at the coil"], [ui.BLUE], 360, True), width="stretch")
with tabs[1]:
    a, b = st.columns(2, gap="large"); n = ["Root", "Flank at the pitch circle"]
    with a: st.subheader("Hardness below the surface, mid height"); d = max(8, 2.5 * max(kp["depth_root"], kp["depth_flank"])); df = pd.concat([pd.DataFrame(dict(t=z[f"line_{q}_d"], v=z[f"line_{q}_HV"], s=t_)) for q, t_ in zip(("root", "flank"), n)]); st.altair_chart(ui.lines(df[df.t <= d], "t", "v", "s", "Depth (mm)", "Hardness (HV)", n, [ui.BLUE, ui.ORANGE], 340), width="stretch")
    with b: st.subheader(f"Hardened depth along the tooth, {lim} HV"); st.altair_chart(ui.lines(pd.concat([pd.DataFrame(dict(t=z["z"], v=z[f"depth_{q}"], s=t_)) for q, t_ in zip(("root", "flank"), n)]), "t", "v", "s", "Height from the drawing's upper face (mm)", "Hardened depth (mm)", n, [ui.BLUE, ui.ORANGE], 340, True), width="stretch")
with tabs[2]:
    for w in res["warnings"]: st.warning(w + ui.warn_note(w))
    if not res["warnings"]: st.success("No warnings.")
    h = c["ring_mesh"]["h"]; chk = [("Energy balance of the heat calculation", f"{abs(kp['energy_error']):.2f} % error", "limit 1 %"), ("Mesh", f"{h:g}, {res['nodes']:,} nodes per tooth pitch", "smaller is finer"), ("Calculation time", f"{res['wall'] / 60:.1f} min", "")]
    if full: q = get("DL, "); chk[1:1] = [("Force balance of the stress calculation", f"{100 * max(res['residual']):.3f} % left over", "limit 0.1 %"), ("Largest plastic strain", f"{100 * res['peeq']:.1f} %", "above 10 % is beyond the theory used"), ("DL, estimate for a very fine mesh", f"{ui.sg(q['fine'])} mm", "from the mesh series of the reference ring; the ranges include it")]
    st.dataframe(pd.DataFrame(chk, columns=["Check", "Value", "Note"]), hide_index=True, width="stretch")
