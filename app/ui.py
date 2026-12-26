"""Pieces shared by the pages: input fields, the 3D view, charts and the table of results."""
import hashlib
import json
import time
from pathlib import Path
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
import solidworks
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
    import gear
    return store.publish(fields.from_geometry(gear.build(json.loads(ring_json)), h=2.5))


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


def by_solidworks(place, mark, key, kind, name, job, other="The DXF file opens in SOLIDWORKS as well."):
    """Button that lets SOLIDWORKS make a file; once it is there, the button downloads it. mark: what the file is made of."""
    S = st.session_state; have = solidworks.installed(); done = S.get("made", {}).get((kind, mark))
    if done and done.exists():
        place.download_button(kind, done.read_bytes, done.name, key=key + "sld", width="stretch", icon=":material/download:", on_click="ignore", help=f"SOLIDWORKS {'drawing' if kind == 'SLDDRW' else 'part'}"); a, b = st.columns([3, 1], vertical_alignment="center"); a.caption(f"The SOLIDWORKS file is ready and also kept in the folder “drawings” as {done.name}.")
        if b.button("Open in SOLIDWORKS", key=key + "open", width="stretch"): store.open_file(done)
    elif place.button(f"Make {kind}", key=key + "make", width="stretch", disabled=not have, help="SOLIDWORKS on this computer writes the file. This can take a few minutes when SOLIDWORKS is closed." if have else "Needs SOLIDWORKS on this computer"):
        try:
            with st.spinner("SOLIDWORKS is making the file"): x = job()
            store.DRAWINGS.mkdir(exist_ok=True); f = store.DRAWINGS / f"{time.strftime('%Y-%m-%d_%H%M%S')}_{name}.{kind}"; f.write_bytes(x); S.setdefault("made", {})[(kind, mark)] = f
        except RuntimeError as e: st.error(f"No {kind} was made. {e} {other}")
        else: st.rerun()


def show_solid(ring, title, key, run=None):
    """The gear as a solid model: as entered, and for a finished run with the calculated shape."""
    import solid
    st.markdown("**Solid model of the gear**"); shape, scale = "entered", 1
    if run:
        a, b = st.columns([1.5, 1], vertical_alignment="bottom"); shape = a.segmented_control("Shape", ["hardened", "entered"], default="hardened", format_func={"hardened": "After hardening", "entered": "As entered"}.get, key=key + "shape") or "hardened"
        if shape == "hardened": scale = b.selectbox("Distortion drawn", [1, 20, 100], format_func=lambda v: "At its real size" if v == 1 else f"{v} times larger", key=key + "scale", help="The real change is a few tenths of a millimetre and can't be seen. A larger one is for pictures only.")
    note = "As entered, before hardening" if shape == "entered" else f"Calculated shape after hardening. {run['res']['label'][:1].upper() + run['res']['label'][1:]}" + (f". Distortion drawn {scale} times larger, not for measuring" if scale > 1 else ""); name = store.slug(title) + ("" if shape == "entered" else "_hardened" + (f"_x{scale}" if scale > 1 else ""))
    def step(): return solid.as_entered(ring, name, note) if shape == "entered" else solid.after_hardening(run, name, note, scale)
    mark = hashlib.sha256(json.dumps([ring.as_dict(), name, note, run["id"] if run else "", run["res"].get("finished") if run else 0], default=str).encode()).hexdigest(); c = st.columns(4)
    c[0].download_button("STEP", lambda: step(), f"{name}.step", key=key + "step", width="stretch", icon=":material/download:", on_click="ignore", help="Solid model that every CAD program opens")
    by_solidworks(c[1], mark, key, "SLDPRT", name, lambda: solidworks.convert(step(), "part", {"Design": title, "Shape": note, "Module": f"{ring.module:g}", **({"Number of teeth on the part": ring.arc_teeth, "Number of teeth on the full circle": ring.teeth} if hasattr(ring, "arc_teeth") else {"Number of teeth": ring.teeth}), "Pressure angle": f"{ring.pressure_angle:g}"} | ({"Profile shift coefficient": f"{ring.profile_shift:g}"} if ring.profile_shift else {}) | ({"Tooth thinning": f"{ring.tooth_thinning:g}"} if ring.tooth_thinning else {})), "The STEP file opens in SOLIDWORKS as well.")
    st.caption(note + "." + (" The solid holds the size and form of every tooth as calculated; the steel's own machining errors are not in it." if shape == "hardened" else "") + ("" if solidworks.installed() else " Only SOLIDWORKS can write an SLDPRT file, and it was not found on this computer. The STEP file opens in it elsewhere."))


FORMATS = {"pdf": ("PDF", "A3 sheet for viewing and printing"), "dxf": ("DXF", "Opens in SOLIDWORKS, AutoCAD and other CAD programs, with real dimensions and layers"), "svg": ("SVG", "Picture that stays sharp at any size")}


def show_sheet(make, name, key):
    """The drawing with its files. Nothing is made or downloaded before a button is pressed."""
    pic = make("png", 130); st.image(pic, width="stretch"); c = st.columns(4); have = solidworks.installed(); mark = hashlib.sha256(pic).hexdigest()
    for q, (k, (t, h)) in zip(c, FORMATS.items()): q.download_button(t, lambda k=k: make(k, 150), f"{name}_drawing.{k}", key=key + k, width="stretch", icon=":material/download:", on_click="ignore", help=h)
    by_solidworks(c[3], mark, key, "SLDDRW", name, lambda: solidworks.convert(make("dxf", 150)))
    if not have: st.caption("SOLIDWORKS was not found on this computer, and only SOLIDWORKS can write an SLDDRW file. The DXF file opens in SOLIDWORKS on another computer and can be saved there as SLDDRW.")


def dims_of(run, rows):
    if "sector" in run["case"]: return []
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
