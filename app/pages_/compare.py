"""Several full runs side by side."""
import altair as alt
import pandas as pd
import streamlit as st
import gear, ranges, store, ui

st.title("Compare designs"); done = [r for r in store.runs() if r["state"] == "done"]; by = {r["id"]: r for r in done}
if len(done) < 2: st.info("Calculate at least two designs to compare them."); st.stop()
pick = st.multiselect("Runs, up to three", list(by), list(by)[:2], max_selections=3, format_func=lambda i: by[i]["title"])
if len(pick) < 2: st.info("Choose at least two runs."); st.stop()
R = [store.load(i) for i in pick]; T = [f"{chr(65 + k)}: {r['case']['title']}" for k, r in enumerate(R)]; Q = [ranges.add(r)[0] if r["res"]["kind"] == "ring" else [] for r in R]
N = [ui.label_note(r)[0] for r in R]
st.markdown(f"**{N[0]}.**" if len(set(N)) == 1 else "  \n".join(f"**{t}:** {n}" for t, n in zip(T, N)))
if len({r["case"]["ring_mesh"]["h"] for r in R}) > 1: st.warning("These runs use different meshes. Results differ between meshes, so part of the difference may not be real.")
st.subheader("Hardening of the gear"); K = [("Hardened depth, root (mm)", "depth_root", 2), ("Hardened depth, flank (mm)", "depth_flank", 2), ("Surface hardness, root (HV)", "HV_root", 0), ("Surface hardness, flank (HV)", "HV_flank", 0), ("Peak temperature (°C)", "T_peak", 0), ("Highest power at the coil (kW)", "P_max", 1), ("Next gap reaches (°C)", "T_next", 0), ("Largest austenite grain, estimate (µm)", "grain", 0)]
st.dataframe(pd.DataFrame([{"Quantity": n, **{t: f"{r['res']['key'][k]:.{d}f}" for t, r in zip(T, R)}} for n, k, d in K]), hide_index=True, width="stretch")
if sum(bool(q) for q in Q) > 1:
    st.subheader("Distortion caused by the hardening"); T0 = T; T = [t for t, q in zip(T, Q) if q]; Q = [q for q in Q if q]
    long = pd.DataFrame([dict(run=t, what=q["label"], v=q["value"], lo=q["lo"], hi=q["hi"], name=q["name"]) for t, rows in zip(T, Q) for q in rows]); main = long[long.name.str.endswith("mean change") | long.name.str.startswith(("Flat", "Axial"))]; both = main.groupby("what").run.nunique(); main = main[main.what.isin(both[both > 1].index)]
    sc = alt.Scale(domain=T, range=["#257de0", "#f47230", "#00b894"][:len(T)]); y = alt.Y("what", sort=None, title=None, axis=alt.Axis(labelLimit=260)); off = alt.YOffset("run", scale=alt.Scale(domain=T)); tip = [alt.Tooltip("run", title=" "), alt.Tooltip("what", title=" "), alt.Tooltip("v", format="+.3f", title="Result, mm"), alt.Tooltip("lo", format="+.3f", title="From"), alt.Tooltip("hi", format="+.3f", title="To")]
    b = alt.Chart(main).encode(y=y, yOffset=off, tooltip=tip); ch = b.mark_bar(height=6, cornerRadius=3, opacity=.3).encode(x=alt.X("lo", title="Change (mm)"), x2="hi", color=alt.Color("run", scale=sc, title=None, legend=alt.Legend(orient="top", labelLimit=420))) + b.mark_circle(size=80, opacity=1).encode(x="v", color=alt.Color("run", scale=sc, title=None))
    st.altair_chart(ch.properties(height=22 * len(main) + 60).configure_view(strokeWidth=0).configure_axis(gridColor="#e8ecf0", domain=False, ticks=False, labelFontSize=13, titleFontWeight="normal"), width="stretch"); st.caption("Dot: result. Bar: range.")
    w = long.pivot_table(index="what", columns="run", values="v", sort=False)[T]
    for t in T[1:]: w[f"{t[0]} against A (%)"] = [100 * (abs(b) / abs(a) - 1) if pd.notna(a) and pd.notna(b) and abs(a) > .002 else None for a, b in zip(w[T[0]], w[t])]
    st.dataframe(w.rename_axis("Quantity (mm)").reset_index(), hide_index=True, width="stretch", height=560, column_config={**{t: st.column_config.NumberColumn(format="%+.3f") for t in T}, **{f"{t[0]} against A (%)": st.column_config.NumberColumn(format="%+.0f") for t in T[1:]}})
    T = T0
SKIP = gear.HIDDEN | {"bolt_holes", "bolt_hole_d", "hole_d", "h_ring", "tempering", "tempering_temperature", "tempering_time"}
st.subheader("Inputs that differ"); flat = lambda c: {f"{s}: {k.replace('_', ' ')}": str(v) for s in ("process", "setup", "ring_mesh") for k, v in c[s].items() if k not in SKIP and (k != "fixture_inplane" or "sector" in c)} | {f"gear: {n}": str(v) for n, v, _ in gear.rows(gear.dims(c))} | {"steel": c["material"]["name"], "steel values changed": ", ".join(c["material"].get("overrides") or {}) or "none"}
F = [flat(r["case"]) for r in R]; diff = [dict(Input=k, **{t: f.get(k) for t, f in zip(T, F)}) for k in F[0] if len({f.get(k) for f in F}) > 1]
if diff: st.dataframe(pd.DataFrame(diff), hide_index=True, width="stretch")
else: st.write("None.")
