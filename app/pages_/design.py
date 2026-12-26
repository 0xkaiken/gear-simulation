"""Inputs of one case, with the ring drawn while it is edited."""
import copy, json
import numpy as np
import pandas as pd
import streamlit as st
import tex
import gear, loadgear, ranges, store, ui
from ringsim.distortion import SETUP_RANGES, Setup
from ringsim.materials import Material, _DB, names
from ringsim.process import RANGES, Process

S = st.session_state; MESH = store.read(store.APP / "mesh_options.json")
if "case" not in S: S.case, S.v = store.default_case(), 0
c = S.case
if "gear" not in c: c["gear"] = gear.from_ring(gear.dims(c))


def reset(case, title=None):
    S.case = copy.deepcopy(case); S.case["gear"] = gear.from_ring(gear.dims(S.case)); S.v += 1
    if title: S.case["title"] = title


# what each setting means, shown under its field
MEAN = dict(
    module="Tooth size: reference diameter divided by the number of teeth. Larger means bigger teeth, which take longer to heat.",
    teeth="Together with the module this sets the gear's diameter.",
    face="Length of the teeth, which the coil scans.",
    profile_shift="Also called x or addendum modification. Positive means thicker teeth. Some gear programs use the opposite sign for internal gears. It changes only the thickness: set head and foot height from the real tip and root diameters.",
    tooth_thinning="Steel taken off the tooth thickness for backlash, measured along the reference circle. 0 means none.",
    pressure_angle="Slope of the tooth flanks. 20° is the usual value.",
    addendum="Height from the reference circle to the tip.", dedendum="Depth from the reference circle to the root.",
    fillet="Rounding at the bottom of the gap. Reduced by itself where the gap is too narrow.",
    arc_teeth="Teeth that the part really has.",
    full_teeth="Teeth that the gear would have if it went all the way round. Together with the module it sets the radius of the arc.",
    end_length="Steel beyond the last tooth gap, measured on the reference circle from the middle of that gap to the cut face. 0 means that the part is cut through the middle of its outermost gaps, so it ends with half a gap on each side.",
    rim="Untreated steel from the tooth root to the back of the part. It draws heat out of the teeth. A thin rim lets the arc bend more.",
    fixture_inplane="How hard the clamp keeps the part from bending open or closed and from sliding on the table. This changes the result strongly: in the example part, held at 10¹⁰ N/m both ways, the back radius grew by 2.00 mm instead of 1.24 mm. The real value is unknown until the clamping is known.",
    wall="Untreated steel. It draws heat out of the teeth and holds them while they cool.",
    target_temperature="Hottest point on the tooth surface. Higher means a deeper hard layer, but coarser grain. Usual range 900 to 1100.",
    power_limit="The generator can't give more than this. If it is too low, the surface temperature is not reached.",
    coil_power="Power taken by the coil. More power means hotter and deeper.",
    efficiency="Share of the coil's power that arrives in the steel as heat.",
    frequency="Lower frequency lets the current flow deeper and heats a thicker layer. Higher heats a thinner one.",
    scan_speed="How fast the coil moves along the tooth. Slower gives the heat more time to flow inwards.",
    coil_length="Length of the heated zone along the tooth. A longer coil heats each point for longer.",
    air_gap="Distance from coil to steel. A wider gap blurs the ends of the heated zone. Its effect on power is part of the efficiency.",
    heat_up_time="Time to reach full heat while the coil stands at the start.",
    start_dwell="Waiting at full heat before the coil moves. Longer means deeper at the start.",
    end_dwell="Waiting at the last position before the power goes off. Longer means deeper at the end.",
    end_clearance="The coil stops this far from the shoulder. The teeth beyond it stay softer.",
    root_weight="Heat on the tooth root compared with the flanks. More makes the root layer deeper.",
    flank_weight="Heat on the flanks compared with the root. Only the ratio of the two matters.",
    coverage="How far up the flank the coil heats. 1 is up to the tooth tip.",
    end_reduction_length="Lowers the power over this last stretch, to avoid overheating at the end. 0 switches it off.",
    end_power_factor="Share of the power left at the very end. 1 means no reduction.",
    initial_grain="Grain size of the steel before heating. It only changes the calculated grain size and its warning. 10.4 is a start value.",
    initial_temperature="Temperature of the gear before the coil starts, for example after preheating.",
    quench_htc="How strongly the spray cools. It depends on medium, flow and nozzle. The start value is a placeholder.",
    quench_temperature="Temperature of the water or polymer solution.",
    quench_distance="Gap between the coil and the spray behind it. Larger lets the heat spread before cooling starts.",
    end_quench_delay="Time from power off until the spray cools the whole tooth.",
    prior_hoop_stress="Stress left in the steel by turning or rolling. Plus is tension, minus is compression. 0 if not known.",
    dt="Time between two steps of the heat calculation. Smaller is more exact and slower.",
    mech_dt="Time between two steps of the stress calculation. Smaller is more exact and slower.")


def num(sec, key, label, unit, lo, hi, step=None, help=None, fmt=None, disabled=False, means=None):
    v = c[sec][key]; whole = isinstance(v, int) and not isinstance(v, bool)
    step = step or (1 if whole else 1.0); k = f"{sec}.{key}.{S.v}"
    lo, hi, v, step = (int if whole else float)(lo), (int if whole else float)(hi), (int if whole else float)(v), (int if whole else float)(step)
    c[sec][key] = st.number_input(f"{label} ({unit})" if unit not in ("", "-") else label, lo, hi, min(max(v, lo), hi), step, key=k, help=((help + ". ") if help else "") + f"Allowed: {lo:g} to {hi:g}{' ' + unit if unit not in ('', '-') else ''}.", format=fmt or (None if whole else "%g"), disabled=disabled)
    if means or key in MEAN: st.caption(means or MEAN[key])


def pro(key, label, step=None, help=None, **k):
    u, lo, hi = RANGES[key]; num("process", key, label, tex.UNITS.get(u, u), lo, hi, step, help, **k)


def grid(items, n=2):
    for i in range(0, len(items), n):
        for col, f in zip(st.columns(n), items[i:i + n]):
            with col: f()


top = st.columns([3, 2.2, 1.6, 1.6], vertical_alignment="bottom")
c["title"] = top[0].text_input("Name of this design", c.get("title", "New gear"), key=f"title.{S.v}")
pre = store.presets(); pick = top[1].selectbox("Start from a preset", list(pre), index=None, placeholder="Choose a preset", key=f"pick.{S.v}")
if top[2].button("Load preset", width="stretch", disabled=pick is None):
    q = gear.merge(store.default_case(), {k: v for k, v in store.read(pre[pick]).items() if k != "preset"}); reset(q, pick); st.rerun()
with top[3].popover("Save as preset", width="stretch"):
    n = st.text_input("Preset name", c["title"])
    if st.button("Save preset", type="primary", disabled=not n.strip()): store.save_preset(n.strip(), c); st.toast(f"Saved preset {n}"); st.rerun()
    st.download_button("Download this design (JSON)", lambda t=json.dumps({k: v for k, v in c.items() if k != "gear"}, indent=1): t, f"{store.slug(c['title'])}.json", on_click="ignore"); up = st.file_uploader("Load a design file", "json", key=f"up.{S.v}")
    if up is not None:
        try: q = gear.merge(store.default_case(), json.loads(up.getvalue())); gear.build(gear.dims(q)); Process(**q["process"]); Setup(**q["setup"]); reset(q); st.rerun()
        except (ValueError, TypeError, KeyError) as e: st.error(f"This file can't be used: {e}")

with st.expander("Load a gear from a CAD file or a technical drawing", icon=":material/upload_file:", expanded=bool(S.get("loaded"))): loadgear.panel(c, S)

left, right = st.columns([5, 7], gap="large")
problem = None
with left:
    tabs = st.tabs(["Gear", "Heating", "Quench", "Steel", "Distortion", "Calculation"]); g = c["gear"]; [g.setdefault(k, v) for k, v in gear.ZERO.items()]
    with tabs[0]:
        def moved(): k = S[f"kind.{S.v}"]; g.update(gear.START[k], kind=k); S.v += 1
        st.selectbox("Gear", list(gear.KINDS), list(gear.KINDS).index(g["kind"]), format_func=gear.KINDS.get, key=f"kind.{S.v}", on_change=moved, help="Changing the type also sets matching starting values.")
        sector = g["kind"] in gear.SECTOR; tip, root = gear.radii(g["module"], g["teeth"], g["kind"] in ("C", "SI"), g["addendum"], g["dedendum"])
        if sector:
            st.caption("A separate arc-shaped part with teeth on a piece of a circle. It is not part of a bearing.")
            grid([lambda: num("gear", "module", "Module", "mm", 1, 40, 1.0), lambda: num("gear", "arc_teeth", "Teeth on the part", "", 2, max(g["teeth"] - 2, 2)), lambda: num("gear", "teeth", "Teeth on the full circle", "", 12, 2000, means=MEAN["full_teeth"]), lambda: num("gear", "face", "Face width", "mm", 4, 500, 1.0)])
            tip, root = gear.radii(g["module"], g["teeth"], g["kind"] == "SI", g["addendum"], g["dedendum"])
        else:
            grid([lambda: num("gear", "module", "Module", "mm", 1, 40, 1.0), lambda: num("gear", "teeth", "Number of teeth", "", 12, 400), lambda: num("gear", "face", "Face width", "mm", 4, 500, 1.0)])
            tip, root = gear.radii(g["module"], g["teeth"], g["kind"] == "C", g["addendum"], g["dedendum"]); st.caption(f"Tooth tip diameter {2 * tip:.1f} mm, tooth root diameter {2 * root:.1f} mm, from module and teeth.")
        with st.expander("Tooth shape"):
            grid([lambda: num("gear", "pressure_angle", "Pressure angle", "°", 14, 30, .5), lambda: num("gear", "addendum", "Tooth head height", "× module", .4, 2.0, .05), lambda: num("gear", "dedendum", "Tooth foot height", "× module", .25, 1.9, .05), lambda: num("gear", "fillet", "Root radius", "× module", .1, .5, .01), lambda: num("gear", "profile_shift", "Profile shift", "× module", -.6, 1.0, .05), lambda: num("gear", "tooth_thinning", "Tooth thinning", "mm", 0, round(.2 * g["module"], 2), .05)])
        st.markdown("**Steel around the teeth, not heat treated**" if sector else "**Steel around the gear, not heat treated**")
        if sector:
            low = gear.end_min(g["module"]); smooth = st.toggle("Smooth ends beyond the last teeth", g["end_length"] > 0, key=f"ends.{S.v}")
            if not smooth: g["end_length"] = 0.0; st.caption("Off: the part is cut through the middle of its outermost tooth gaps, so it ends with half a gap on each side.")
            else: g["end_length"] = max(g["end_length"], low)
            grid([lambda: num("gear", "wall", "Rim thickness behind the tooth root", "mm", 5, 1000, 1.0, means=MEAN["rim"])] + ([lambda: num("gear", "end_length", "Smooth length at each end", "mm", low, 1000, 1.0)] if smooth else []))
            m, z = g["module"], g["teeth"]; a = 360 * g["arc_teeth"] / z + 2 * np.degrees(2 * g["end_length"] / (m * z)); rb = root + (1 if g["kind"] == "SI" else -1) * g["wall"]
            st.caption(f"This gives: tip radius {tip:.1f} mm, root radius {root:.1f} mm, back radius {rb:.1f} mm, {a:.1f}° from end to end, {2 * max(tip, rb) * np.sin(np.radians(min(a, 180) / 2)):.0f} mm across.")
        else: L = gear.LABELS[g["kind"]]; grid([lambda: num("gear", "wall", "Thickness behind the tooth root", "mm", 5, 1000, 1.0), lambda: num("gear", "shoulder", L[0], "mm", 2, 500, 1.0, means="Untreated steel beside the teeth. It holds them while they cool." if g["kind"] == "De" else "Untreated steel at the end of the teeth. The coil can't pass it, so the teeth stay softer there."), lambda: num("gear", "depth", L[1], "mm", 1, 500, 1.0, means="Untreated steel. A higher one is stiffer and changes how the gear distorts.")])
    P = c["process"]
    with tabs[1]:
        m = st.segmented_control("Control", ["temperature", "power"], default=P["control"], format_func=dict(temperature="Hold a surface temperature", power="Fixed power").get, key=f"ctl.{S.v}"); st.caption("Hold a surface temperature: the program finds the power that keeps it. Fixed power: you enter the power, and the temperature follows."); P["control"] = m or P["control"]; hold = P["control"] == "temperature"; some = lambda items: grid([f for k, f in items if k not in gear.unused(P, g["kind"])])
        some([("target_temperature", lambda: pro("target_temperature", "Surface temperature", 10)), ("power_limit", lambda: pro("power_limit", "Largest power at the coil", 5)), ("coil_power", lambda: pro("coil_power", "Power at the coil", 1)), ("efficiency", lambda: pro("efficiency", "Efficiency, coil to steel", .05)),
              ("frequency", lambda: pro("frequency", "Frequency", 1)), ("scan_speed", lambda: pro("scan_speed", "Scan speed", .5)), ("coil_length", lambda: pro("coil_length", "Coil length", 1)), ("air_gap", lambda: pro("air_gap", "Air gap", .5)),
              ("heat_up_time", lambda: pro("heat_up_time", "Heat-up time at the start", .5)), ("start_dwell", lambda: pro("start_dwell", "Dwell at the start", .5)), ("end_dwell", lambda: pro("end_dwell", "Dwell at the end", .5)), ("end_clearance", lambda: pro("end_clearance", "Coil to shoulder, at the end", .5))])
        if hold and P["target_temperature"] > 1000: st.warning("Above 1000 °C the austenite grain can grow. This limit is provisional and unverified.")
        with st.expander("Heat pattern and power at the end"):
            some([("root_weight", lambda: pro("root_weight", "Heat on the root", .1)), ("flank_weight", lambda: pro("flank_weight", "Heat on the flanks", .1)), ("coverage", lambda: pro("coverage", "Heated share of the flank profile", .05)), ("end_reduction_length", lambda: pro("end_reduction_length", "Power reduced over the last", 1)), ("end_power_factor", lambda: pro("end_power_factor", "Power left at the end", .05)), ("initial_temperature", lambda: pro("initial_temperature", "Gear temperature at the start", 5))])
    with tabs[2]:
        st.caption("The quench medium and its flow enter through the heat transfer coefficient.")
        grid([lambda: pro("quench_htc", "Heat transfer of the spray", 500), lambda: pro("quench_temperature", "Quench temperature", 1), lambda: pro("quench_distance", "Coil to spray", 1), lambda: pro("end_quench_delay", "Delay before the final quench", .5)])
    with tabs[3]:
        M = c["material"]; n0 = st.selectbox("Steel and starting condition", names(), names().index(M["name"]), key=f"mat.{S.v}")
        if n0 != M["name"]: M.update(name=n0, overrides={})
        ov = M.setdefault("overrides", {}); db = Material(M["name"]).data; mat = Material(M["name"], ov)
        st.caption("Change any value to make a custom steel. Changed values are marked as user input in the report.")
        N = dict(Ac1="$A_{c1}$ (°C)", Ac3="$A_{c3}$ (°C)", Ms="$M_s$ (°C)", base_hardness="Hardness before (HV)"); cols = st.columns(4)
        st.caption("$A_{c1}$ and $A_{c3}$: austenite starts to form, and is complete, on slow heating. $M_s$: martensite starts to form on cooling. Hardness before: hardness of the steel that is not hardened.")
        for col, (k, t) in zip(cols, N.items()):
            base = float(getattr(Material(M["name"]), {"base_hardness": "HV0"}.get(k, k))); now = float(getattr(mat, {"base_hardness": "HV0"}.get(k, k))); v = col.number_input(t, 100.0 if k != "base_hardness" else 120.0, 1000.0, now, 5.0, key=f"m.{k}.{M['name']}.{S.v}", format="%.0f")
            if abs(v - base) > .5: ov[k] = v
            else: ov.pop(k, None)
        grid([lambda: pro("initial_grain", "Grain size before heating", 1)])
        with st.expander("Composition (weight %)"):
            comp = dict(ov.get("composition", db["composition"]["value"])); e = st.data_editor(pd.DataFrame([comp]), hide_index=True, key=f"comp.{M['name']}.{S.v}", width="stretch").iloc[0].to_dict(); e = {k: float(v) for k, v in e.items()}
            if e != {k: float(v) for k, v in db["composition"]["value"].items()}: ov["composition"] = e
            else: ov.pop("composition", None)
        with st.expander("All other properties"):
            keys = [k for k in db if k not in ("composition", *N)]; k = st.selectbox("Property", keys, format_func=lambda q: tex.uni(tex.PROP.get(q, q.replace("_", " "))), key=f"prop.{S.v}"); d = db[k]; v = ov.get(k, d["value"]); src = _DB["sources"].get(d["source"], dict(cite=d["source"], url=""))
            st.markdown(f"Status: **{'user input' if k in ov else d['status']}**. Source: {src['cite']}" + (f" ([link]({src['url']}))" if src.get("url") else "") + (f". {tex.md(d['note'])}" if d.get("note") else "")); st.caption(f"Unit: {tex.uni(tex.UNITS.get(d.get('unit', '-'), d.get('unit', '-'))) or 'none'}"); new = v; kk = f"p.{k}.{M['name']}.{S.v}"
            if isinstance(v, (int, float)): new = st.number_input("Value", value=float(v), key=kk, format="%.6g")
            elif isinstance(v, dict) and "T" in v: q = st.data_editor(pd.DataFrame({"Temperature (°C)": v["T"], "Value": v["v"]}), num_rows="dynamic", hide_index=True, key=kk, width="stretch").dropna().sort_values("Temperature (°C)"); new = dict(T=q.iloc[:, 0].astype(float).tolist(), v=q.iloc[:, 1].astype(float).tolist())
            elif isinstance(v, dict) and "poly" in v: q = st.data_editor(pd.DataFrame({"Coefficient of Tⁿ, n = 0, 1, 2 …": v["poly"]}), key=kk, width="stretch"); new = dict(poly=q.iloc[:, 0].astype(float).tolist())
            elif isinstance(v, dict): q = st.data_editor(pd.DataFrame({"Name": list(v), "Value": list(v.values())}), hide_index=True, disabled=["Name"], key=kk, width="stretch"); new = dict(zip(q["Name"], q["Value"].astype(float)))
            else: st.write(f"Built-in function: {v}")
            same = lambda a, b: json.dumps(a, default=float) == json.dumps(b, default=float) or np.array_equal(np.array(list(a.values()), object) if isinstance(a, dict) else a, np.array(list(b.values()), object) if isinstance(b, dict) else b)
            if not same(new, d["value"]): ov[k] = new
            else: ov.pop(k, None)
            if k in ov and st.button("Back to the library value"): ov.pop(k); S.v += 1; st.rerun()
        tb = pd.DataFrame(mat.table()); cnt = tb["status"].value_counts(); st.caption(", ".join(f"{cnt.get(q, 0)} {q}" for q in ("published", "estimated", "unverified", "user input") if cnt.get(q, 0)) + ". See Evidence for every source.")
    with tabs[4]:
        st.caption("These settings change only how the gear moves while it hardens. They leave hardness and hardened depth as they are.")
        o = st.segmented_control("Order of the tooth gaps", ["sequential", "skip"], default=c["setup"]["order"], format_func=dict(sequential="One after the other", skip="Every second gap first").get, key=f"ord.{S.v}"); st.caption("One after the other goes along the gear gap by gap. Every second gap first goes along it twice, so the gap being heated has cold neighbours."); c["setup"]["order"] = o or c["setup"]["order"]
        k0 = c["setup"]["fixture_stiffness"]; cl = st.toggle("Clamped along the axis at the scan start", k0 > 0, key=f"cl.{S.v}", help="The clamp acts evenly around the part. Single clamps at fixed points are not in the model.")
        if cl:
            e = st.slider("Clamp stiffness $k$, whole part, as $\\log_{10}k$ with $k$ in N/m", 6.0, 13.0, float(np.log10(k0)) if k0 > 0 else 10.0, .25, key=f"ke.{S.v}"); st.caption("How hard the clamp resists movement. One step more is ten times stiffer."); c["setup"]["fixture_stiffness"] = float(10 ** e)
        else: c["setup"]["fixture_stiffness"] = 0.0
        if sector:
            k1 = c["setup"].get("fixture_inplane", 0.0); hold1 = st.toggle("Held against bending in its own plane", k1 > 0, key=f"cp.{S.v}", help="Acts evenly along the part. Single clamps at fixed points are not in the model.")
            if hold1:
                e = st.slider("In-plane clamp stiffness $k$, whole part, as $\\log_{10}k$ with $k$ in N/m", 6.0, 13.0, float(np.log10(k1)) if k1 > 0 else 10.0, .25, key=f"kp.{S.v}"); st.caption(MEAN["fixture_inplane"] + " One step more is ten times stiffer."); c["setup"]["fixture_inplane"] = float(10 ** e)
            else: c["setup"]["fixture_inplane"] = 0.0; st.caption("Off: the part can bend open or closed freely while it is hardened. Whether it is held changes the result strongly (in the example part the back radius grew by 1.24 mm free and 2.00 mm held), so find out how the part is really clamped.")
        elif c["setup"].get("fixture_inplane"): c["setup"]["fixture_inplane"] = 0.0
        num("setup", "prior_hoop_stress", "Hoop stress at the teeth before hardening", "MPa", -400, 400, 10)
    with tabs[5]:
        h0 = c["ring_mesh"]["h"]; OPT = [dict(q, **q["sector"]) if sector else q for q in MESH]; H = [q["h"] for q in OPT]
        base = next((i for i, q in enumerate(OPT) if q.get("default")), 0)
        def option(v): q = OPT[H.index(v)]; t = q.get("time_min"); return f"{q['name']}: mesh {v:g}" + (f", about {t:.1f} min" if t else "")
        h = st.radio("Mesh size", H, H.index(h0) if h0 in H else base, format_func=option, captions=[q["means"] for q in OPT], key=f"h.{S.v}"); c["ring_mesh"].update(h=h, h_ring=3.5)
        if any(q.get("time_min") for q in OPT): st.caption(f"Times measured on a computer with 4 cores and 15 GB RAM, for the example {'sector gear with 12 teeth' if sector else 'gear (a full ring)'}, without the extra runs for the range." + ranges.note(c).replace("; the value used here was measured with version " + ranges.REF["solver"], ""))
        st.caption("The gear is divided into small blocks (hexahedra), and the calculation is made on them. The number is the edge length of a block along the tooth surface in mm; below the surface the blocks start at about a quarter of it. A smaller number means smaller blocks and a longer run. On every setting a single run can also be off by about " + ("21 % for the radius of the back surface, 15 % for flatness, 25 % for the tooth thickness" if sector else "9 % for diameters, 16 % for flatness of the upper face, 30 % for the lower face") + " and 8 % for the hardened depth, so a finer mesh does not improve the depth. The ranges on the Result page include the mesh error of the sizes. Small teeth get smaller blocks by themselves. Compare designs on the same mesh.")
        c["spread"] = st.checkbox("Calculate the range of the distortion for this very design (8 more coarse runs)", c.get("spread", True), key=f"spread.{S.v}", help="Off: the range is an assumed 35 % of each value." if sector else "Off: the range is taken over in per cent from the reference gear."); rm = next((q["range_min"] for q in MESH if q.get("range_min")), None); st.caption("Varies the uncertain inputs and shows how far each distortion value could move. Off is faster, but less exact for your gear." + (f" Takes about {max(1, round(rm))} min more (estimated)." if rm else ""))
        c["hardness_limit_HV"] = st.number_input("Hardness limit for hardened depth (HV)", 300, 800, int(c.get("hardness_limit_HV", 550)), 10, key=f"lim.{S.v}", help="ISO 18203: for surface hardening usually 0.80 times the minimum surface hardness on the drawing; 550 HV is its limit for case hardening."); st.caption("Steel at or above this hardness counts as hardened. A lower limit gives a larger depth.")
        with st.expander("Time steps"): grid([lambda: num("ring_mesh", "dt", "Heat step", "s", .02, .5, .02), lambda: num("setup", "mech_dt", "Stress step", "s", .05, 2, .05)])
        cal = store.read(store.ROOT / "calibration.json")
        if sector: c["calibration"] = None; st.caption("Calibration on measured parts is not available for sector gears yet.")
        elif cal:
            use = st.toggle(f"Use the calibration of {cal['created']} ({len(cal['rings'])} parts{', made-up data' if cal['data_kind'] != 'real' else ''})", bool(c.get("calibration")), key=f"cal.{S.v}"); c["calibration"] = cal if use else None
        else: c["calibration"] = None

try:
    gear.put(c, gear.to_ring(g)); ring = gear.build(gear.dims(c)); c["setup"].update(bolt_holes=0, tempering=False)
    pr = Process(**c["process"]); Setup(**c["setup"]); mat = Material(c["material"]["name"], c["material"].get("overrides") or {}); z0, z1 = ring.gear_zone
    if z1 - z0 < pr.coil_length and any(ring.blocked): raise ValueError(f"The coil ({pr.coil_length:g} mm) is longer than the toothed length ({z1 - z0:g} mm) next to the shoulder.")
except (ValueError, TypeError, KeyError, RuntimeError) as e: problem = str(e)

with right:
    if problem: st.error(f"This design can't be calculated yet. {problem}")
    else:
        rj = json.dumps(gear.dims(c), sort_keys=True); how = st.segmented_control("View", ["3D view", "Drawing and solid model"], default="3D view", key="how", label_visibility="collapsed")
        try:
            if how == "Drawing and solid model": ui.show_sheet(lambda k, d: ui.sheet(rj, c["title"], c["material"]["name"], k, d), store.slug(c["title"]), "sheet"); ui.show_solid(ring, c["title"], "solid")
            else: ui.view3d(ui.preview(rj), "preview", 560, c["title"], "Geometry only, nothing calculated yet")
        except Exception as e: problem = str(e); st.error(f"This gear can't be meshed. {e}")
    if not problem:
        d = float(mat.skin_depth(900.0, 1e5, pr.frequency * 1e3)) * 1e3; th = abs((ring.r_back if sector else ring.DL / 2) - ring.r_root); k = st.columns(4); k[0].metric("Angle from end to end", f"{gear.angle(g):.1f}°") if sector else k[0].metric("Tooth tip diameter", f"{2 * ring.r_tip:.0f} mm"); k[1].metric("Tooth height", f"{abs(ring.r_tip - ring.r_root):.1f} mm"); k[2].metric("Skin depth at 900 °C", f"{d:.1f} mm"); t = pr.heat_up_time + pr.start_dwell + pr.end_dwell + max(0, (z1 - z0 - pr.coil_length)) / pr.scan_speed + pr.end_quench_delay + pr.end_quench_time; k[3].metric("Time for all gaps, about", f"{t * (ring.arc_teeth + 1 if sector else ring.teeth) / 60:.0f} min")
        if th < 2 * ring.module and th < 20: st.warning("The wall behind the teeth is thin. The model may show it heating through.")
        if pr.control == "temperature" and pr.target_temperature < mat.Ac3 + 50: st.warning(f"The surface temperature is close to $A_{{c3}}$ ({mat.Ac3:.0f} °C). The steel may not harden fully.")
    b = st.columns([1, 1.2]); go = None
    if b[0].button("Hardening only", width="stretch", disabled=bool(problem), icon=":material/local_fire_department:", help="Temperature, phases, hardness and hardened depth of the teeth"): go = "gear"
    if b[1].button("Hardening and distortion", type="primary", width="stretch", disabled=bool(problem), icon=":material/play_arrow:", help="The same, and how the hardened teeth change the gear's size and shape"): go = "ring"
    if go:
        q = copy.deepcopy({k: v for k, v in c.items() if k != "gear"}); q["kind"] = go; q.pop("example", None)
        if go == "gear": q["ring_mesh"] = dict(h=min(q["ring_mesh"]["h"], 2.0), dt=q["ring_mesh"]["dt"], h_ring=3.5)
        S.run = store.start(q); st.switch_page(store.APP / "pages_" / "result.py")
