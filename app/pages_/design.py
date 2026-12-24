"""Inputs of one case, with the ring drawn while it is edited."""
import copy, json
import numpy as np
import pandas as pd
import streamlit as st
import store, ui
from ringsim.distortion import SETUP_RANGES, Setup
from ringsim.geometry import Ring
from ringsim.materials import Material, _DB, names
from ringsim.process import RANGES, Process

S = st.session_state
if "case" not in S: S.case, S.v = store.default_case(), 0
c = S.case


def reset(case, title=None):
    S.case = copy.deepcopy(case); S.v += 1
    if title: S.case["title"] = title


def num(sec, key, label, unit, lo, hi, step=None, help=None, fmt=None, disabled=False):
    v = c[sec][key]; whole = isinstance(v, int) and not isinstance(v, bool)
    step = step or (1 if whole else 1.0); k = f"{sec}.{key}.{S.v}"
    lo, hi, v, step = (int if whole else float)(lo), (int if whole else float)(hi), (int if whole else float)(v), (int if whole else float)(step)
    c[sec][key] = st.number_input(f"{label} ({unit})" if unit not in ("", "-") else label, lo, hi, min(max(v, lo), hi), step, key=k, help=((help + ". ") if help else "") + f"Allowed: {lo:g} to {hi:g}{' ' + unit if unit not in ('', '-') else ''}.", format=fmt or (None if whole else "%g"), disabled=disabled)


def pro(key, label, step=None, help=None, **k):
    u, lo, hi = RANGES[key]; num("process", key, label, {"C": "°C", "W/m2K": "W/m²K", "um": "µm"}.get(u, u), lo, hi, step, help, **k)


def grid(items, n=2):
    for i in range(0, len(items), n):
        for col, f in zip(st.columns(n), items[i:i + n]):
            with col: f()


top = st.columns([3, 2.2, 1.6, 1.6], vertical_alignment="bottom")
c["title"] = top[0].text_input("Name of this design", c.get("title", "New ring"), key=f"title.{S.v}")
pre = store.presets(); pick = top[1].selectbox("Start from a preset", list(pre), index=None, placeholder="Choose a preset", key=f"pick.{S.v}")
if top[2].button("Load preset", width="stretch", disabled=pick is None):
    q = store.default_case(); q.update({k: v for k, v in store.read(pre[pick]).items() if k != "preset"}); reset(q, pick); st.rerun()
with top[3].popover("Save as preset", width="stretch"):
    n = st.text_input("Preset name", c["title"])
    if st.button("Save preset", type="primary", disabled=not n.strip()): store.save_preset(n.strip(), c); st.toast(f"Saved preset {n}"); st.rerun()
    st.download_button("Download this design (JSON)", json.dumps(c, indent=1), f"{store.slug(c['title'])}.json"); up = st.file_uploader("Load a design file", "json", key=f"up.{S.v}")
    if up is not None:
        try: q = store.default_case(); q.update(json.loads(up.getvalue())); Ring(**q["ring"]); Process(**q["process"]); Setup(**q["setup"]); reset(q); st.rerun()
        except (ValueError, TypeError, KeyError) as e: st.error(f"This file can't be used: {e}")

left, right = st.columns([5, 7], gap="large")
problem = None
with left:
    tabs = st.tabs(["Ring", "Heating", "Quench", "Fixture and order", "Steel", "Calculation"])
    R = c["ring"]
    with tabs[0]:
        LOC = {"C": "C, bore (internal gear)", "De": "De, flange outside", "A": "A, body outside"}

        def moved():
            g = S[f"loc.{S.v}"]; R.update(gear_location=g, **{"C": dict(module=14.0, teeth=68, C=924.0), "De": dict(module=8.0, teeth=148, De=1200.0), "A": dict(module=8.0, teeth=148, A=1200.0, De=1260.0, Le=1230.0)}[g]); S.v += 1
        st.selectbox("Gear position", list(LOC), list(LOC).index(R["gear_location"]), format_func=LOC.get, key=f"loc.{S.v}", on_change=moved, help="Changing the position also sets a matching module and tooth count.")
        grid([lambda: num("ring", "module", "Module", "mm", 1, 40, 1.0), lambda: num("ring", "teeth", "Number of teeth", "", 12, 400)])
        tip = {"C": "C", "De": "De", "A": "A"}[R["gear_location"]]; s = -1 if tip == "C" else 1; dt = R["module"] * (R["teeth"] + 2 * s * R["addendum"])
        auto = st.checkbox(f"Take {tip} from module and teeth ({dt:.1f} mm)", True, key=f"auto.{S.v}")
        if auto: R[tip] = float(dt)
        L = dict(De="De, flange outside", Le="Le, bolt circle, outer ring", A="A, body outside", DL="DL, raceway", C="C, bore", Li="Li, bolt circle, inner ring", Di="Di, flange inside", H="H, bearing height", He="He, outer ring height", Hi="Hi, inner ring height", flange="Flange thickness")

        def size(k):
            if k == tip and auto: st.text_input(f"{L[k]} (mm)", f"{R[k]:.1f}", disabled=True, key=f"ring.{k}.auto.{S.v}.{R[k]}")
            else: num("ring", k, L[k], "mm", 2 if k in ("H", "He", "Hi", "flange") else 50, 500 if k in ("H", "He", "Hi", "flange") else 6000, 1.0)
        grid([lambda k=k: size(k) for k in ("De", "Le", "A", "DL", "C", "Li", "Di", "H", "He", "Hi", "flange")])
        grid([lambda: num("setup", "bolt_holes", "Bolt holes", "", 0, 400), lambda: num("setup", "bolt_hole_d", "Bolt hole diameter", "mm", 0, 100, 1.0)])
        with st.expander("Tooth shape"):
            grid([lambda: num("ring", "pressure_angle", "Pressure angle", "°", 14, 30, .5), lambda: num("ring", "addendum", "Tooth head height", "× module", .6, 1.3, .05), lambda: num("ring", "dedendum", "Tooth foot height", "× module", .9, 1.6, .05), lambda: num("ring", "fillet", "Root radius", "× module", .1, .5, .01, "Reduced by itself where the gap is too narrow")])
    P = c["process"]
    with tabs[1]:
        m = st.segmented_control("Control", ["temperature", "power"], default=P["control"], format_func=dict(temperature="Hold a surface temperature", power="Fixed power").get, key=f"ctl.{S.v}"); P["control"] = m or P["control"]; hold = P["control"] == "temperature"
        grid([lambda: pro("target_temperature", "Surface temperature", 10, "Usual range 900 to 1100", disabled=not hold), lambda: pro("power_limit", "Largest power at the coil", 5, disabled=not hold), lambda: pro("coil_power", "Power at the coil", 1, disabled=hold), lambda: pro("efficiency", "Efficiency, coil to steel", .05),
              lambda: pro("frequency", "Frequency", 1), lambda: pro("scan_speed", "Scan speed", .5), lambda: pro("coil_length", "Coil length", 1), lambda: pro("air_gap", "Air gap", .5, "Sets how sharply the heated zone ends along the tooth, and the drawing of the coil"),
              lambda: pro("heat_up_time", "Heat-up time at the start", .5), lambda: pro("start_dwell", "Dwell at the start", .5), lambda: pro("end_dwell", "Dwell at the end", .5), lambda: pro("end_clearance", "Coil to flange, at the end", .5)])
        if hold and P["target_temperature"] > 1000: st.warning("Above 1000 °C the austenite grain can grow. This limit is provisional and unverified.")
        with st.expander("Heat pattern and power at the end"):
            grid([lambda: pro("root_weight", "Heat on the root", .1, "Relative to the flanks"), lambda: pro("flank_weight", "Heat on the flanks", .1), lambda: pro("coverage", "Heated share of the flank profile", .05, "1 = up to the tooth tip"), lambda: pro("end_reduction_length", "Power reduced over the last", 1), lambda: pro("end_power_factor", "Power left at the end", .05, "1 = no reduction"), lambda: pro("initial_temperature", "Ring temperature at the start", 5), lambda: pro("initial_grain", "Grain size at the start", 1), lambda: pro("emissivity", "Emissivity", .05), lambda: pro("air_htc", "Heat loss to air", 5)])
    with tabs[2]:
        st.caption("The quench medium and its flow enter through the heat transfer coefficient.")
        grid([lambda: pro("quench_htc", "Heat transfer of the spray", 500, "Placeholder value; depends on medium, flow and nozzle"), lambda: pro("quench_temperature", "Quench temperature", 1), lambda: pro("quench_distance", "Coil to spray", 1), lambda: pro("quench_length", "Length of the spray", 1), lambda: pro("end_quench_delay", "Delay before the final quench", .5), lambda: pro("end_quench_time", "Final quench time", 5)])
        c["setup"]["tempering"] = st.toggle("Temper the ring in a furnace afterwards", c["setup"]["tempering"], key=f"tmp.{S.v}"); off = not c["setup"]["tempering"]
        grid([lambda: num("setup", "tempering_temperature", "Tempering temperature", "°C", 20, 650, 10, disabled=off), lambda: num("setup", "tempering_time", "Tempering time", "h", 0, 100, .5, disabled=off)])
    with tabs[3]:
        o = st.segmented_control("Order of the tooth gaps", ["sequential", "skip"], default=c["setup"]["order"], format_func=dict(sequential="One after the other", skip="Every second gap first").get, key=f"ord.{S.v}"); c["setup"]["order"] = o or c["setup"]["order"]
        k0 = c["setup"]["fixture_stiffness"]; cl = st.toggle("Clamp the ring axially on its upper side", k0 > 0, key=f"cl.{S.v}")
        if cl:
            e = st.slider("Clamp stiffness, whole ring (10^x N/m)", 6.0, 13.0, float(np.log10(k0)) if k0 > 0 else 10.0, .25, key=f"ke.{S.v}"); c["setup"]["fixture_stiffness"] = float(10 ** e)
        else: c["setup"]["fixture_stiffness"] = 0.0
        num("setup", "prior_hoop_stress", "Hoop stress in the ring before hardening, gear side", "MPa", -400, 400, 10, "From turning or rolling; falls to the opposite value at the raceway")
        st.info("The clamp acts evenly on the drawing's upper side. Single clamps at fixed points, the balls and the second ring are not in the model yet.")
    with tabs[4]:
        M = c["material"]; n0 = st.selectbox("Steel and starting condition", names(), names().index(M["name"]), key=f"mat.{S.v}")
        if n0 != M["name"]: M.update(name=n0, overrides={})
        ov = M.setdefault("overrides", {}); db = Material(M["name"]).data; mat = Material(M["name"], ov)
        st.caption("Change any value to make a custom steel. Changed values are marked as user input in the report.")
        N = dict(Ac1="Ac1 (°C)", Ac3="Ac3 (°C)", Ms="Ms (°C)", base_hardness="Hardness before (HV)"); cols = st.columns(4)
        for col, (k, t) in zip(cols, N.items()):
            base = float(getattr(Material(M["name"]), {"base_hardness": "HV0"}.get(k, k))); now = float(getattr(mat, {"base_hardness": "HV0"}.get(k, k))); v = col.number_input(t, 100.0 if k != "base_hardness" else 120.0, 1000.0, now, 5.0, key=f"m.{k}.{M['name']}.{S.v}", format="%.0f")
            if abs(v - base) > .5: ov[k] = v
            else: ov.pop(k, None)
        with st.expander("Composition (weight %)"):
            comp = dict(ov.get("composition", db["composition"]["value"])); e = st.data_editor(pd.DataFrame([comp]), hide_index=True, key=f"comp.{M['name']}.{S.v}", width="stretch").iloc[0].to_dict(); e = {k: float(v) for k, v in e.items()}
            if e != {k: float(v) for k, v in db["composition"]["value"].items()}: ov["composition"] = e
            else: ov.pop("composition", None)
        with st.expander("All other properties"):
            keys = [k for k in db if k not in ("composition", *N)]; k = st.selectbox("Property", keys, format_func=lambda q: q.replace("_", " "), key=f"prop.{S.v}"); d = db[k]; v = ov.get(k, d["value"]); src = _DB["sources"].get(d["source"], dict(cite=d["source"], url=""))
            st.markdown(f"Status: **{'user input' if k in ov else d['status']}**. Source: {src['cite']}" + (f" ([link]({src['url']}))" if src.get("url") else "") + (f". {d['note']}" if d.get("note") else "")); st.caption(f"Unit: {d.get('unit', '-')}"); new = v; kk = f"p.{k}.{M['name']}.{S.v}"
            if isinstance(v, (int, float)): new = st.number_input("Value", value=float(v), key=kk, format="%.6g")
            elif isinstance(v, dict) and "T" in v: q = st.data_editor(pd.DataFrame({"Temperature (°C)": v["T"], "Value": v["v"]}), num_rows="dynamic", hide_index=True, key=kk, width="stretch").dropna().sort_values("Temperature (°C)"); new = dict(T=q.iloc[:, 0].astype(float).tolist(), v=q.iloc[:, 1].astype(float).tolist())
            elif isinstance(v, dict) and "poly" in v: q = st.data_editor(pd.DataFrame({"Coefficient of T^n": v["poly"]}), key=kk, width="stretch"); new = dict(poly=q.iloc[:, 0].astype(float).tolist())
            elif isinstance(v, dict): q = st.data_editor(pd.DataFrame({"Name": list(v), "Value": list(v.values())}), hide_index=True, disabled=["Name"], key=kk, width="stretch"); new = dict(zip(q["Name"], q["Value"].astype(float)))
            else: st.write(f"Built-in function: {v}")
            same = lambda a, b: json.dumps(a, default=float) == json.dumps(b, default=float) or np.array_equal(np.array(list(a.values()), object) if isinstance(a, dict) else a, np.array(list(b.values()), object) if isinstance(b, dict) else b)
            if not same(new, d["value"]): ov[k] = new
            else: ov.pop(k, None)
            if k in ov and st.button("Back to the library value"): ov.pop(k); S.v += 1; st.rerun()
        tb = pd.DataFrame(mat.table()); cnt = tb["status"].value_counts(); st.caption(", ".join(f"{cnt.get(q, 0)} {q}" for q in ("published", "estimated", "unverified", "user input") if cnt.get(q, 0)) + ". See Model and sources for every value.")
    with tabs[5]:
        Q = {6.0: "Draft (mesh 6)", 5.0: "Quick (mesh 5)", 4.0: "Everyday (mesh 4)", 3.0: "Fine (mesh 3)"}; T = {6.0: "about 3 min", 5.0: "about 4 min", 4.0: "about 9 min", 3.0: "about 22 min"}; h0 = c["ring_mesh"]["h"]
        h = st.radio("Mesh of the full ring calculation", list(Q), list(Q).index(h0) if h0 in Q else 2, format_func=lambda q: f"{Q[q]}, {T[q]}", key=f"h.{S.v}"); c["ring_mesh"].update(h=h, h_ring=3.5)
        st.caption("Times are for the example ring on a 12th-generation i5, without the extra runs for the range. Results differ between meshes, more on coarse ones; the range shown with every result covers this. Compare designs on the same mesh.")
        c["spread"] = st.checkbox("Calculate the range for this very design (8 more coarse runs)", c.get("spread", True), key=f"spread.{S.v}", help="Off: the range is taken over in per cent from the reference ring.")
        c["hardness_limit_HV"] = st.number_input("Hardness limit for hardened depth (HV)", 300, 800, int(c.get("hardness_limit_HV", 550)), 10, key=f"lim.{S.v}")
        with st.expander("Time steps"): grid([lambda: num("ring_mesh", "dt", "Heat step", "s", .02, .5, .02), lambda: num("setup", "mech_dt", "Stress step", "s", .05, 2, .05)])
        cal = store.read(store.ROOT / "calibration.json")
        if cal:
            use = st.toggle(f"Use the calibration of {cal['created']} ({len(cal['rings'])} rings{', made-up data' if cal['data_kind'] != 'real' else ''})", bool(c.get("calibration")), key=f"cal.{S.v}"); c["calibration"] = cal if use else None
        else: c["calibration"] = None

try:
    ring = Ring(**c["ring"]); r = c["ring"]; order = [("Di", "Li"), ("Li", "C"), ("C", "DL"), ("DL", "A"), ("A", "Le"), ("Le", "De")]
    if ring.gear_location == "A" and ring.r_root <= ring.DL / 2 + 5 or ring.gear_location == "C" and ring.r_root >= ring.DL / 2 - 5 or ring.gear_location == "De" and ring.r_root <= ring.A / 2 + 2: raise ValueError("The tooth root cuts into the ring body. Change module, teeth or diameters.")
    bad = [f"{a} must be smaller than {b}" for a, b in order if not r[a] < r[b]]
    if bad: raise ValueError("; ".join(bad) + ".")
    if ring.height <= ring.flange: raise ValueError("The flange is as thick as the ring is high.")
    pr = Process(**c["process"]); Setup(**c["setup"]); mat = Material(c["material"]["name"], c["material"].get("overrides") or {}); z0, z1 = ring.gear_zone
    if z1 - z0 < pr.coil_length and any(ring.blocked): raise ValueError(f"The coil ({pr.coil_length:g} mm) is longer than the toothed length ({z1 - z0:g} mm) next to the flange.")
except (ValueError, TypeError, KeyError, RuntimeError) as e: problem = str(e)

with right:
    if problem: st.error(f"This design can't be calculated yet. {problem}")
    else:
        try: ui.view3d(ui.preview(json.dumps(c["ring"], sort_keys=True)), "preview", 560, c["title"], "Geometry only, nothing calculated yet", holes=(c["setup"]["bolt_holes"], c["setup"]["bolt_hole_d"]))
        except Exception as e: problem = str(e); st.error(f"This ring can't be meshed. {e}")
    if not problem:
        d = float(mat.skin_depth(900.0, 1e5, pr.frequency * 1e3)) * 1e3; th = abs(ring.DL / 2 - ring.r_root); k = st.columns(4); k[0].metric("Toothed length", f"{z1 - z0:.0f} mm"); k[1].metric("Wall behind the tooth root", f"{th:.0f} mm"); k[2].metric("Skin depth at 900 °C", f"{d:.1f} mm"); t = pr.heat_up_time + pr.start_dwell + pr.end_dwell + max(0, (z1 - z0 - pr.coil_length)) / pr.scan_speed + pr.end_quench_delay + pr.end_quench_time; k[3].metric("Time for all gaps, about", f"{t * ring.teeth / 60:.0f} min")
        if th < 2 * ring.module and th < 20: st.warning("The wall behind the teeth is thin. The model may show it heating through.")
        if pr.control == "temperature" and pr.target_temperature < mat.Ac3 + 50: st.warning(f"The surface temperature is close to Ac3 ({mat.Ac3:.0f} °C). The steel may not harden fully.")
    b = st.columns([1, 1.2]); go = None
    if b[0].button("Heat check only (about a minute)", width="stretch", disabled=bool(problem), icon=":material/local_fire_department:", help="Temperature, phases, hardness and hardened depth of one tooth gap"): go = "heat"
    if b[1].button("Calculate the full ring", type="primary", width="stretch", disabled=bool(problem), icon=":material/play_arrow:", help="Heat, stress, and the change in size and shape of the whole ring"): go = "ring"
    if go:
        q = copy.deepcopy(c); q["kind"] = go; q.pop("example", None)
        if go == "heat": q["ring_mesh"] = dict(h=min(q["ring_mesh"]["h"], 2.0), dt=q["ring_mesh"]["dt"], h_ring=3.5)
        S.run = store.start(q); st.switch_page(store.APP / "pages_" / "result.py")
