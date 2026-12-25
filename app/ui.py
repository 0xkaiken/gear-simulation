"""Pieces shared by the pages: input fields, the 3D view, charts and the table of results."""
import json
from pathlib import Path
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
import store

LABEL_LONG = "Uncalibrated, trend only"
_view = st.components.v1.declare_component("ring3d", path=str(Path(__file__).parent / "viewer"))
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#8a949e"
KIND = {"heat": "One gap", "gear": "Hardening only", "ring": "Hardening and distortion"}


def view3d(src, key, height=680, title="", label="", dims=None, limit=550, report=False, depth=0):
    return _view(src=src, title=title, label=label, dims=dims, limit=limit, depth=depth, height=height, report=report, key=key, default=None)


def sg(v, d=3): return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}"


@st.cache_data(show_spinner=False, max_entries=20)
def preview(ring_json):
    import fields
    from ringsim.geometry import Ring
    return store.publish(fields.from_geometry(Ring(**json.loads(ring_json)), h=2.5))


@st.cache_data(show_spinner=False, max_entries=20)
def sheet(ring_json, title, steel, kind="png", dpi=130):
    """Drawing of a gear that is not calculated yet."""
    import drawing
    return drawing.save(drawing.draw(json.loads(ring_json), title, steel=steel), kind, dpi)


@st.cache_data(show_spinner=False, max_entries=20)
def run_sheet(folder, stamp, kind="png", dpi=130):
    """Drawing of a finished run with its hardened zone; stamp renews it when the run changes."""
    import drawing
    return drawing.save(drawing.of_run(store.load(Path(folder).name)), kind, dpi)


def show_sheet(make, name, key):
    st.image(make("png", 130), width="stretch"); c = st.columns([1.5, 1.3, 1.2])
    c[0].download_button("Download PDF (A3)", make("pdf", 150), f"{name}_drawing.pdf", key=key + "p", width="stretch", icon=":material/download:", on_click="ignore"); c[1].download_button("Download SVG", make("svg", 150), f"{name}_drawing.svg", key=key + "s", width="stretch", icon=":material/download:", on_click="ignore")


def dims_of(run, rows):
    r = run["case"]["ring"]; out = []
    for q in rows:
        k = q["name"].split(",")[0]
        if q["name"].endswith(": mean change") and k in (r["gear_location"], "DL"): out.append(dict(key="Tooth tips" if k == r["gear_location"] else "Raceway" if k == "DL" else "Shoulder", dia=r[k], value=q["value"], lo=q["lo"], hi=q["hi"]))
    return sorted(out, key=lambda d: -d["dia"])


def lines(df, x, y, c, xt, yt, dom=None, colors=None, height=300, zero=False, dash=None):
    """Line chart with a rule and values under the pointer."""
    near = alt.selection_point(nearest=True, on="pointermove", fields=[x], empty=False); sc = alt.Scale(domain=dom, range=colors) if dom else alt.Undefined
    b = alt.Chart(df).encode(x=alt.X(x, title=xt, scale=alt.Scale(nice=False)), y=alt.Y(y, title=yt, scale=alt.Scale(zero=zero)), color=alt.Color(c, title=None, scale=sc, legend=alt.Legend(orient="top", labelLimit=260)))
    l = b.mark_line(strokeWidth=2) if not dash else b.mark_line(strokeWidth=2).encode(strokeDash=alt.StrokeDash(c, scale=alt.Scale(domain=dom, range=dash), legend=None))
    pts = b.mark_circle(size=70).encode(opacity=alt.condition(near, alt.value(1), alt.value(0)), tooltip=[alt.Tooltip(c, title=" "), alt.Tooltip(x, title=xt, format=".2f"), alt.Tooltip(y, title=yt, format=".3f")]).add_params(near)
    rule = alt.Chart(df).mark_rule(color="#b4bdc6").encode(x=x).transform_filter(near)
    return (l + rule + pts).properties(height=height).configure_view(strokeWidth=0).configure_axis(gridColor="#e8ecf0", domainColor="#c5ccd3", tickColor="#c5ccd3", labelColor="#55606b", titleColor="#55606b", titleFontWeight="normal", labelFontSize=12, titleFontSize=12)


def range_chart(rows, height=None):
    """Value as a dot, range as a bar."""
    df = pd.DataFrame([dict(what=q["label"], value=q["value"], lo=q["lo"], hi=q["hi"]) for q in rows]); y = alt.Y("what", sort=None, title=None, axis=alt.Axis(labelLimit=240))
    tip = [alt.Tooltip("what", title=" "), alt.Tooltip("value", title="Result, mm", format="+.3f"), alt.Tooltip("lo", title="From, mm", format="+.3f"), alt.Tooltip("hi", title="To, mm", format="+.3f")]
    zero = alt.Chart(pd.DataFrame(dict(x=[0]))).mark_rule(color="#8a949e").encode(x="x")
    a = alt.Chart(df).mark_bar(height=8, cornerRadius=4, color="#b9d5f3").encode(x=alt.X("lo", title="Change (mm)"), x2="hi", y=y, tooltip=tip); b = alt.Chart(df).mark_circle(size=90, color=BLUE, opacity=1).encode(x="value", y=y, tooltip=tip)
    return (zero + a + b).properties(height=height or 34 * len(df) + 40).configure_view(strokeWidth=0).configure_axis(gridColor="#e8ecf0", domain=False, ticks=False, labelColor="#38424c", titleColor="#55606b", titleFontWeight="normal", labelFontSize=13)


def table(rows):
    return pd.DataFrame([{"Quantity": q["label"], "Result (mm)": q["value"], "From (mm)": q["lo"], "To (mm)": q["hi"], "Meaning": q["note"]} for q in rows])


def show_table(rows):
    f = st.column_config.NumberColumn(format="%+.3f"); st.dataframe(table(rows), hide_index=True, width="stretch", height=min(36 * len(rows) + 40, 620), column_config={"Result (mm)": f, "From (mm)": f, "To (mm)": f, "Quantity": st.column_config.TextColumn(width="medium"), "Meaning": st.column_config.TextColumn(width="medium")})


def mesh_rows(q):
    """Shape of the cells for the table of checks; empty for runs made before it was recorded."""
    if not q: return []
    e, w, p = (q.get(k) for k in ("edge_ratio_median", "edge_ratio_worst", "edge_ratio_95")); return [("Longest to shortest cell edge", f"typical {e:.1f}, 95 % below {p:.1f}, worst {w:.1f}", "1 is a cube")] + ([("Worst corner angle", f"{q['corner_angle_worst']:.0f}°", "90° is ideal")] if q.get("corner_angle_worst") else [])


def warn_note(w):
    """What a solver warning means for the reader."""
    if not w.startswith("Plastic strain reaches"): return ""
    return " This is the highest value at a single point, usually at the surface of the tooth root. It hardly touches the gear's size, but local values at the root surface are less certain."


def label_note(run):
    why = run["res"].get("label_reasons") or []; t = run["res"].get("label", LABEL_LONG)
    return t[0].upper() + t[1:], "; ".join(why).replace("ring", "part")
