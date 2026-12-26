"""The part of the Design page that fills the gear from a CAD file or a technical drawing. The person checks every value before it is used."""
import hashlib
from pathlib import Path
import streamlit as st
import gear, readdraw, readgear, solidworks

NAMES = dict(kind=("Gear", ""), module=("Module", "mm"), teeth=("Number of teeth", ""), pressure_angle=("Pressure angle", "°"), addendum=("Tooth head height", "× module"), dedendum=("Tooth foot height", "× module"), fillet=("Root radius", "× module"), profile_shift=("Profile shift", "× module"), tooth_thinning=("Tooth thinning", "mm"),
             face=("Face width", "mm"), wall=("Thickness behind the tooth root", "mm"), shoulder=("Shoulder, thickness", "mm"), depth=("Shoulder, height", "mm"))
ARC = dict(kind=("Gear", ""), module=("Module", "mm"), arc_teeth=("Teeth on the part", ""), teeth=("Teeth on the full circle", ""), **{k: NAMES[k] for k in ("pressure_angle", "addendum", "dedendum", "fillet", "profile_shift", "tooth_thinning", "face")}, wall=("Rim thickness behind the tooth root", "mm"), end_length=("Smooth length at each end", "mm"))      # a sector gear
LIMITS = dict(module=(1, 40), teeth=(12, 400), pressure_angle=(14, 30), addendum=(.4, 2.0), dedendum=(.25, 1.9), fillet=(.1, .5), profile_shift=(-.6, 1), tooth_thinning=(0, 8), face=(4, 500), wall=(5, 1000), shoulder=(2, 500), depth=(1, 500), arc_teeth=(2, 1998), end_length=(0, 1000))      # the same as in the fields of the page
MUST = ("kind", "module", "teeth", "face")
MODELS, DRAWINGS = (".sldprt", ".step", ".stp", ".stl"), (".pdf", ".dxf", ".slddrw")


@st.cache_data(show_spinner=False, max_entries=6)
def values(data, ending):
    """(values, reasons, remarks, other sizes) of a file."""
    if ending == ".stl": return (*readgear.read(readgear.stl(data)), {})
    if ending in MODELS:
        v, texts = solidworks.triangles(data, ending); got, why, say = readgear.read(v); steel = texts.pop("Material", "")
        hits = readdraw.find([q for i, (k, t) in enumerate(texts.items()) for q in ((str(k), 0, -10 * i, 3, 1, 50), (str(t), 60, -10 * i, 3, 1, 90))])[0]      # texts that the gear program or the designer left in the part
        for k in ("module", "teeth", "pressure_angle", "face"):
            w = {h[0] for h in hits[k]}
            if len(w) == 1 and got.get(k) is None: got[k] = type(got[k] or 0.0)(w.pop()); why[k] = f"Text stored in the part: “{hits[k][0][1]}”"
            elif len(w) == 1 and abs(got[k] - hits[k][0][0]) > .01 * got[k]: say.append(f"{NAMES[k][0]}: the shape gives {got[k]:g}, but a text in the part says {hits[k][0][0]:g}. Check it.")
        return got, why, say + ([f"Material in the file: {steel}. Check that the Steel tab shows the same."] if steel else []), {f"{k}: {t}": (0, 1) for k, t in texts.items() if str(t).strip()}
    if ending == ".slddrw": data, ending = solidworks.convert(data, "dxf"), ".dxf"
    return readdraw.read(data, ending)


def panel(c, S):
    have = solidworks.installed(); st.caption("Solid model: SLDPRT, STEP or STL. Technical drawing: PDF, DXF or SLDDRW, as saved from CAD; a scan or a photo can't be read. The file is read on this computer only and is not kept." + ("" if have else " SLDPRT, STEP and SLDDRW need SOLIDWORKS, which was not found here."))
    f = st.file_uploader("File", [e[1:] for e in MODELS + DRAWINGS], key=f"cad.{S.v}", label_visibility="collapsed")
    if S.get("loaded") and f is None: st.success(f"Values taken from {S.loaded}. Check them in the fields below."); S.loaded = None; return
    if f is None: return
    data, end = f.getvalue(), Path(f.name).suffix.lower()
    try:
        with st.spinner("SOLIDWORKS is opening the file" if end in (".sldprt", ".step", ".stp", ".slddrw") else "Reading the file"): got, why, say, more = values(data, end)
    except (ValueError, RuntimeError) as e: st.error(str(e)); return
    except Exception as e: st.error(f"This file can't be read ({type(e).__name__}). Save it again from CAD, or try another format."); return
    g, mark = c["gear"], hashlib.sha256(data).hexdigest()[:10]; key0 = f"got.{mark}.kind.{S.v}"; arc = (S.get(key0) or got.get("kind")) in gear.SECTOR; N = ARC if arc else NAMES; wide_z = 2000 if arc else 400; n = sum(got.get(k) is not None for k in N)
    st.markdown(f"**{n} of {len(N)} values were read.** Check them, and fill the empty ones. A field left empty keeps the value the design has now.")
    for t in say: st.warning(t)
    out = {}
    for i in range(0, len(N), 4):
        for col, k in zip(st.columns(4), list(N)[i:i + 4]):
            t, u = N[k]; v = got.get(k); key = f"got.{mark}.{k}.{S.v}"
            with col:
                if k == "kind": L = list(gear.KINDS); out[k] = st.selectbox(t, L, L.index(v) if v else None, format_func=gear.KINDS.get, placeholder="Choose", key=key)
                elif k in ("teeth", "arc_teeth"): a = 12 if k == "teeth" else 2; out[k] = st.number_input(t, a, wide_z, None if v is None or not a <= v <= wide_z else int(v), 1, key=key, placeholder="Not read")
                else: out[k] = st.number_input(f"{t} ({u})", value=None if v is None else float(v), step=.01 if u == "× module" or k == "tooth_thinning" else 1.0, format="%.4g" if v is None or abs(v) < 1000 else "%.1f", key=key, placeholder="Not read")
                st.caption(why.get(k, "Not found") + ("" if v is not None or k in MUST else (f". Now {g[k]:g}" if k in g else "")))
    if more:
        with st.popover(f"Other sizes in the drawing ({len(more)})" if end in DRAWINGS else f"Texts stored in the part ({len(more)})"): st.caption("Their meaning is not written beside them, so they were not used." if end in DRAWINGS else "For information."); st.write(", ".join(more) if end in DRAWINGS else "  \n".join(more))
    empty = [N[k][0].lower() for k in MUST + (("arc_teeth",) if arc else ()) if out[k] is None]
    if empty: st.info(f"Still needed: {', '.join(empty)}.")
    if out["module"] and (out["tooth_thinning"] or 0) > .2 * out["module"]: st.info(f"Tooth thinning can be at most {.2 * out['module']:g} mm at this module."); empty.append("")
    wide = [f"{N[k][0]} {out[k]:g} (allowed {a:g} to {b if k != 'teeth' else wide_z:g})" for k, (a, b) in LIMITS.items() if out.get(k) is not None and not a <= out[k] <= (b if k != "teeth" else wide_z)]
    if wide: st.info(f"Outside what the program can calculate: {', '.join(wide)}. Change or empty these fields.")
    if st.button("Use these values", type="primary", disabled=bool(empty or wide)):
        q = dict(gear.START[out["kind"]] if out["kind"] != g["kind"] else {}, **{k: v for k, v in g.items() if k in ("pressure_angle", "addendum", "dedendum", "fillet") or out["kind"] == g["kind"]}) | dict(gear.ZERO, **{k: v for k, v in out.items() if v is not None})
        try: ring = gear.to_ring(q)
        except ValueError as e: st.error(f"These values don't make a gear. {e}"); return
        gear.put(c, ring); c["gear"], c["title"] = q, f.name.rsplit(".", 1)[0]; S.loaded = f.name; S.v += 1; st.rerun()
