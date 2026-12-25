"""PDF and Excel report of one run. Every page and sheet carries the calibration label."""
import io, time
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
import drawing, evidence, fields, gear, ranges, section
from ui import label_note, mesh_rows, sg, warn_note

BLUE, ORANGE, GREY, INK = "#1f6fcc", "#c2540a", "#7d8791", "#1a2129"
STEEL = LinearSegmentedColormap.from_list("steel", ["#4a5663", "#41707f", "#389091", "#5cb189", "#a6cb70", "#f0dd66", "#fff7c9"])
RC = {"font.size": 9, "axes.titlesize": 9.5, "axes.labelsize": 8.5, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#8a949e", "legend.frameon": False,
      "axes.titlelocation": "left", "axes.grid": True, "grid.color": "#e8ecf0", "axes.axisbelow": True, "savefig.dpi": 200, "font.family": "DejaVu Sans"}
PROC = dict(control="Control", frequency="Frequency", coil_power="Power at the coil", efficiency="Efficiency", target_temperature="Surface temperature", power_limit="Largest power at the coil", coil_length="Coil length", air_gap="Air gap", scan_speed="Scan speed", heat_up_time="Heat-up time at the start", start_dwell="Dwell at the start",
            end_dwell="Dwell at the end", end_reduction_length="Power reduced over the last", end_power_factor="Power left at the end", root_weight="Heat on the root", flank_weight="Heat on the flanks", coverage="Heated share of the flank", end_clearance="Coil to shoulder at the end", quench_distance="Coil to spray", quench_length="Length of the spray",
            quench_htc="Heat transfer of the spray", quench_temperature="Quench temperature", end_quench_delay="Delay before the final quench", end_quench_time="Final quench time", air_htc="Heat loss to air", emissivity="Emissivity", initial_temperature="Gear temperature at the start", initial_grain="Grain size at the start")
SETUP = dict(order="Order of the gaps", fixture_stiffness="Axial clamp stiffness, whole part", prior_hoop_stress="Hoop stress at the teeth before hardening", mech_dt="Stress step")

def inputs(run):
    """(group, name, value, unit) for every input."""
    from ringsim.distortion import SETUP_RANGES
    from ringsim.process import RANGES
    U = {"C": "°C", "W/m2K": "W/m²K", "um": "µm", "-": ""}; c = run["case"]; out = []; words = dict(temperature="hold temperature", power="fixed power", sequential="one after the other", skip="every second gap first"); w = lambda v: "yes" if v is True else "no" if v is False else words.get(v, v)
    out += [("Gear", n, v, u) for n, v, u in gear.rows(c["ring"])]
    off = gear.unused(c["process"], c["ring"]["gear_location"])
    for k, t in PROC.items():
        if k in off: continue
        u = RANGES.get(k, ("",))[0]; out.append(("Process", t, w(c["process"][k]), U.get(u, u)))
    for k, t in (SETUP.items() if run["res"]["kind"] == "ring" else ()): u = SETUP_RANGES.get(k, ("",))[0]; out.append(("Distortion", t, w(c["setup"][k]), U.get(u, u)))
    m = c["ring_mesh"]; out += [("Calculation", "Mesh", m["h"], ""), ("Calculation", "Heat step", m["dt"], "s"), ("Calculation", "Hardness limit", c.get("hardness_limit_HV", 550), "HV"), ("Steel", "Steel", c["material"]["name"], ""), ("Steel", "Values changed by the user", ", ".join(c["material"].get("overrides") or {}) or "none", "")]
    return out


def still(run, field="HV", teeth=3, size=(6.6, 3.7), dpi=220):
    """Shaded picture of a few teeth, drawn without a graphics card."""
    h, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); p, hx, sd = a["p"], a["hex"], a["side"]; al = 2 * np.pi / h["ring"]["teeth"]; inn = h["internal"]
    g0, g1 = h["info"]["gear_layers"]; top = g0 + max(1, (g1 - g0) // 7); hx = hx[(a["cgear"] > 0) & (a["clayer"] >= top)]     # the gear only, cut below its end face so that the hardened layer shows
    F = np.concatenate([hx[:, f] for f in ([0,1,4,2],[3,5,7,6],[0,1,5,3],[2,4,7,6],[0,2,6,3],[1,4,7,5])]); _, i, n = np.unique(np.sort(F, 1), axis=0, return_index=True, return_counts=True); F = F[i[n == 1]]; side = (sd[F] == 1).all(1) | (sd[F] == 2).all(1)
    v = a["f_" + field].astype(float); P, V, SH = [], [], []; tl = np.radians(33); az = np.radians(24); s = -1 if inn else 1; view = np.array([np.sin(az) * np.cos(tl), s * np.cos(az) * np.cos(tl), -np.sin(tl)]); right = np.cross(view, [0, 0, -1.0]); right /= np.linalg.norm(right); up = np.cross(right, view); up *= np.sign(up @ [0, 0, -1.0]); light = view * .55 + up * .75 - right * .35; light /= np.linalg.norm(light); D = []
    for k in range(teeth):
        t = (k - teeth / 2) * al; c_, s_ = np.cos(t), np.sin(t); q = np.c_[p[:, 0] * c_ + p[:, 1] * s_, -p[:, 0] * s_ + p[:, 1] * c_, p[:, 2]]; f = F if k in (0, teeth - 1) else F[~side]; X = q[f]; N = np.cross(X[:, 2] - X[:, 0], X[:, 3] - X[:, 1]); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12; cen = X.mean(1); D.append(cen @ view); P.append(np.stack([X @ right, X @ up], -1)); V.append(v[f].mean(1)); SH.append(np.abs(N @ light))
    P, V, SH, D = map(np.concatenate, (P, V, SH, D)); o = np.argsort(D); lo, hi = v.min(), v.max(); nm = Normalize(lo, hi if hi > lo else lo + 1); C = STEEL(nm(V[o])); C[:, :3] *= (.62 + .42 * SH[o])[:, None]; C = np.clip(C, 0, 1)
    with plt.rc_context(RC):
        fig, ax = plt.subplots(figsize=size, layout="constrained"); ax.add_collection(PolyCollection(P[o], facecolors=C, edgecolors=C, linewidths=.35)); m = h["ring"]["module"]; ry = np.array([0, h["r_root"], h["z"][top]]); cx, cy = ry @ right, ry @ up; w = teeth * al * h["r_root"] * .53; ax.set_xlim(cx - w, cx + w); ax.set_ylim(cy - w * .62, cy + w * .42); ax.set_aspect("equal"); ax.axis("off")
        fig.colorbar(plt.cm.ScalarMappable(nm, STEEL), ax=ax, shrink=.75, label={"HV": "Hardness (HV)", "Tmax": "Peak temperature (°C)"}[field], pad=.02)
    return fig


def figures(run, rows):
    z, kp, lim = run["series"], run["res"]["key"], run["case"].get("hardness_limit_HV", 550); out = {}
    with plt.rc_context(RC):
        if rows:
            m = ranges.main(rows)[::-1]; fig, ax = plt.subplots(figsize=(6.9, .32 * len(m) + .75), layout="constrained"); y = np.arange(len(m)); ax.barh(y, [q["hi"] - q["lo"] for q in m], left=[q["lo"] for q in m], height=.3, color="#b9d5f3", label="Range"); ax.plot([q["value"] for q in m], y, "o", ms=5.5, color=BLUE, label="Result")
            ax.axvline(0, color=GREY, lw=1); ax.set_yticks(y, [q["label"] for q in m]); ax.set_xlabel("Change (mm)"); ax.grid(axis="y", visible=False); fig.legend(*ax.get_legend_handles_labels(), loc="outside upper right", ncols=2); out["changes"] = fig
        fig, ax = plt.subplots(1, 2, figsize=(6.9, 2.7), layout="constrained", width_ratios=[1.6, 1])
        for k, n, c, ls in (("root", "Root surface", BLUE, "-"), ("flank", "Flank surface", ORANGE, "-"), ("4 mm below root", "4 mm below the root", BLUE, "--"), ("neighbour flank", "Flank of the next gap", GREY, ":")): ax[0].plot(z["t"], z["probe_" + k], c=c, ls=ls, lw=1.5, label=n)
        ax[0].set(xlabel="Time (s)", ylabel="Temperature (°C)", title="Temperature at mid height"); on = z["P"] > 0; ax[1].plot(z["t"][on], z["P"][on] / 1e3 / run["case"]["process"]["efficiency"], c=BLUE, lw=1.5); ax[1].set(xlabel="Time (s)", ylabel="Power (kW)", title="Power at the coil"); ax[1].set_ylim(0); fig.legend(*ax[0].get_legend_handles_labels(), loc="outside lower center", ncols=4); out["heat"] = fig
        fig, ax = plt.subplots(1, 2, figsize=(6.9, 2.6), layout="constrained"); d = max(8, 2.5 * max(kp["depth_root"], kp["depth_flank"]))
        for k, n, c, mk in (("root", "Root", BLUE, "o"), ("flank", "Flank", ORANGE, "s")):
            i = z[f"line_{k}_d"] <= d; ax[0].plot(z[f"line_{k}_d"][i], z[f"line_{k}_HV"][i], c=c, marker=mk, ms=3, lw=1.4, label=n); ax[1].plot(z["z"], z["depth_" + k], c=c, marker=mk, ms=3, lw=1.4)
        ax[0].axhline(lim, color=GREY, lw=1, ls="--"); ax[0].set(xlabel="Depth (mm)", ylabel="Hardness (HV)", title=f"Hardness at mid height (dashed: {lim} HV)"); ax[1].set(xlabel="Distance from the scan start (mm)", ylabel="Hardened depth (mm)", title=f"Hardened depth along the tooth"); ax[1].set_ylim(0); fig.legend(*ax[0].get_legend_handles_labels(), loc="outside lower center", ncols=2); out["hardness"] = fig
        q = section.load(run); fig, ax = plt.subplots(1, 2, figsize=(6.9, 2.5), layout="constrained")
        for k, n, c, mk in (("root", "Root surface", ORANGE, "o"), ("sub", f"{q['below']:.1f} mm below the root", BLUE, "s"), ("flank", "Flank surface", GREY, "^")):
            for a, v in zip(ax, ("HV", "Tmax")): a.plot(q["x"], q[k][v], c=c, marker=mk, ms=3, lw=1.4, label=n)
        ax[0].axhline(lim, color=GREY, lw=1, ls="--"); ax[0].set(xlabel="Distance from the scan start (mm)", ylabel="Hardness (HV)", title=f"Hardness along the gear (dashed: {lim} HV)"); ax[1].set(xlabel="Distance from the scan start (mm)", ylabel="Peak temperature (°C)", title="Peak temperature along the gear"); fig.legend(*ax[0].get_legend_handles_labels(), loc="outside lower center", ncols=3); out["along"] = fig
        if rows:
            fig, ax = plt.subplots(1, 2, figsize=(6.9, 2.6), layout="constrained"); ax[0].plot(z["angle"], z["dia_DL"] * 1e3, c=BLUE, lw=1.4); ax[0].margins(y=.15); ax[0].set(xlabel="Angle from the first gap (°)", ylabel="Change of DL (µm)", title="Raceway diameter around the gear", xticks=[0, 90, 180, 270, 360])
            for k, n, c, ls in (("lead_left", "Left flank", BLUE, "-"), ("lead_right", "Right flank", ORANGE, "--")): ax[1].plot(z["lead_z"], z[k] * 1e3, c=c, ls=ls, lw=1.4, label=n)
            ax[1].legend(); ax[1].margins(y=.25); ax[1].set(xlabel="Distance from the scan start (mm)", ylabel="Shift out of the tooth (µm)", title="Flanks along the tooth"); out["around"] = fig
    return out


def pdf(run, path, info=None, margin=1.0):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle as PS
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape as E
    D = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    for n, f in (("DV", "DejaVuSans.ttf"), ("DVB", "DejaVuSans-Bold.ttf")): pdfmetrics.registerFont(TTFont(n, str(D / f)))
    pdfmetrics.registerFontFamily("DV", normal="DV", bold="DVB", italic="DV", boldItalic="DVB")
    info = info or {}; c, res = run["case"], run["res"]; full = res["kind"] == "ring"; rows, src = ranges.add(run) if full else ([], ""); lab, why = label_note(run); kp = res["key"]; W = A4[0] - 36 * mm; ink = colors.HexColor(INK)
    B = PS("b", fontName="DV", fontSize=8.8, leading=13, textColor=ink); S = PS("s", parent=B, fontSize=7.4, leading=10, textColor=colors.HexColor("#55606b")); H = PS("h", parent=B, fontName="DVB", fontSize=12.5, leading=16, spaceBefore=12, spaceAfter=5, keepWithNext=1); T = PS("t", parent=B, fontName="DVB", fontSize=19, leading=24); CE = PS("c", parent=B, fontSize=7.6, leading=10); CR = PS("r", parent=CE, alignment=2)
    P = lambda t, s=B: Paragraph(t, s)

    def tab(head, data, w, right=()):
        cell = lambda v, j: v if isinstance(v, Paragraph) else P(E(str(v)), CR if j in right else CE); q = Table([[P(f"<b>{E(h)}</b>", CR if j in right else CE) for j, h in enumerate(head)]] + [[cell(v, j) for j, v in enumerate(r)] for r in data], colWidths=[x * W for x in w], repeatRows=1)
        q.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), .8, colors.HexColor("#8a949e")), ("LINEBELOW", (0, 1), (-1, -1), .25, colors.HexColor("#d5dce3")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 5)])); return q

    def fig(f, w=W):
        b = io.BytesIO(); f.savefig(b, dpi=200); plt.close(f); b.seek(0); x, y = f.get_size_inches(); return Image(b, w, w * y / x)
    F = figures(run, rows); note = f"<b>{E(lab)}.</b> " + (f"Reason: {E(why)}. " if why else "") + ("Use the numbers to compare designs, not to release a dimension." if "ncalibrated" in lab else "")
    ban = Table([[P(note)]], colWidths=[W]); ban.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fdf0dc")), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    r = c["ring"]; el = [P(E(c["title"]), T), P("Tooth-gap induction hardening of the gear" + (", with the distortion it causes" if full else ""), B), Spacer(1, 4), P(", ".join(E(q) for q in (f"Report {info['number']}" if info.get("number") else "", f"prepared by {info['author']}" if info.get("author") else "", time.strftime("%d.%m.%Y")) if q), S), Spacer(1, 8), ban, Spacer(1, 8)]
    el.append(P(f"{gear.text(r)}. Only the gear is heat treated, from the tooth gap down to the tooth root. Steel {E(c['material']['name'])}. Surface temperature {kp['T_peak']:.0f} °C, scan {c['process']['scan_speed']:g} mm/s, {c['process']['frequency']:g} kHz."))
    if info.get("note"): el += [Spacer(1, 4), P(E(info["note"]).replace("\n", "<br/>"))]
    bad = [w for w in res["warnings"] if w.startswith("NOT USABLE")]
    if bad: el += [Spacer(1, 5), P(f"<b>{E(bad[0])}</b>")]
    el.append(P("Main results", H)); main = ranges.main(rows)
    el += [tab(["Hardening", "Value"], [["Hardened depth, root / flank", f"{kp['depth_root']:.2f} / {kp['depth_flank']:.2f} mm at {c.get('hardness_limit_HV', 550)} HV"], ["Surface hardness, root / flank", f"{kp['HV_root']:.0f} / {kp['HV_flank']:.0f} HV"], ["Power at the coil", f"{kp['P_min']:.0f} to {kp['P_max']:.0f} kW"], ["Largest austenite grain (estimate)", f"{kp['grain']:.0f} µm"], ["Surface of the next gap reaches", f"{kp['T_next']:.0f} °C"]], [.5, .5], (1,))]
    if full: el += [Spacer(1, 6), tab(["Distortion caused by it", "Change (mm)", "Range (mm)"], [[q["label"], sg(q["value"]), f"{sg(q['lo'])} to {sg(q['hi'])}"] for q in main], [.5, .2, .3], (1, 2))]
    if not run["pictures"]: el += [Spacer(1, 6), KeepTogether([fig(still(run), W * .92), P("Hardness on three teeth, cut a little behind the scan start.", S)])]
    el += [KeepTogether([P("Heating and hardening", H), fig(F["heat"])]), Spacer(1, 4), fig(F["hardness"])]
    sec = section.load(run); el += [KeepTogether([P("Along the gear, from the scan start to the scan end", H), P(f"Section through the middle of a tooth gap. The top edge is the surface of the tooth root. White line: hardened depth at {sec['limit']:g} HV.", S), fig(section.figure(sec, size=(8.6, 2.75)))]), Spacer(1, 4), fig(F["along"]), Spacer(1, 4)] + ([tab(["Length along the gear", "Value (mm)", "Meaning"], [[q, f"{v:.2f}" if "depth" in q else f"{v:.0f}", w] for q, v, w in section.rows(sec)], [.34, .16, .5], (1,))] if sec["zone"] else [])
    LA = landscape(A4); sheet = Image(io.BytesIO(drawing.save(drawing.of_run(run, sec), "png", 220)), LA[0] - 20 * mm, (LA[0] - 20 * mm) * 297 / 420); el += [NextPageTemplate("wide"), PageBreak(), sheet, NextPageTemplate("tall")] + ([] if full else [PageBreak()])
    if full:
        el += [PageBreak(), P("Distortion caused by the hardening", H), P("Only the teeth are heat treated. They grow and pull on the untreated steel behind them, which moves with them. After minus before, part free at 20 °C. " + (f"Ranges: 90 % range of uncertain inputs from {E(src)}, plus the error of the mesh. " + ("" if c.get("calibration") else "Errors of the model itself are not included, so the true spread is wider.") + ranges.NOTE)), Spacer(1, 4), fig(F["changes"]), Spacer(1, 6), *(x for part, name in (("gear", "Gear"), ("body", "Steel behind the gear, not heat treated")) for x in (CondPageBreak(45 * mm), P(f"<b>{name}</b>"), Spacer(1, 2), tab(["Quantity", "Result (mm)", "From", "To", "Meaning"], [[q["label"], sg(q["value"]), sg(q["lo"]), sg(q["hi"]), q["note"]] for q in rows if q["part"] == part], [.36, .12, .11, .11, .30], (1, 2, 3)), Spacer(1, 5))), Spacer(1, 6), fig(F["around"], W * .9)]
        al = ranges.allowance(rows, margin); el.append(KeepTogether([P("Machining allowance", H), tab(["Surface", "Stock (mm)", "Where"], [[q["place"], f"{q['stock']:.3f}", q["side"]] for q in al], [.5, .2, .3], (1,)), Spacer(1, 3), P(f"Diameters, per side: half of the largest size change, plus half of the largest ovality, plus a quarter of the largest taper. Faces: the largest flatness error. Safety factor {margin:g}. " + ("Not for release before calibration." if "ncalibrated" in lab else ""), S)]))
    for q in run["pictures"]:
        from PIL import Image as I
        x, y = I.open(q["file"]).size; el.append(KeepTogether([Spacer(1, 8), Image(str(q["file"]), W, W * y / x), P(E(q["caption"]) + ".", S)]))
    el += [P("Warnings and checks", H)] + ([P("• " + E(w + warn_note(w))) for w in res["warnings"]] or [P("No warnings.")])
    chk = [["Energy balance, heat calculation", f"{abs(kp['energy_error']):.2f} % error (limit 1 %)"], ["Mesh", f"{c['ring_mesh']['h']:g}; {res['nodes']} nodes per tooth pitch, all cells hexahedral"], *[list(q[:2]) for q in mesh_rows(res.get("quality"))], ["Calculation time", f"{res['wall'] / 60:.1f} min, solver {res['version']}"]]
    if full: chk[1:1] = [["Force balance, stress calculation", f"{100 * max(res['residual']):.3f} % left over (limit 0.1 %)"], ["Largest plastic strain", f"{100 * res['peeq']:.1f} %"], ["Raceway diameter, estimate for a very fine mesh", next(sg(q["fine"]) + " mm" for q in rows if q["name"].startswith("DL, ") and "mean" in q["name"])]]
    el += [P("Not in the model: a full electromagnetic coil calculation and single clamps at fixed points.", S), Spacer(1, 4), tab(["Check", "Value"], chk, [.42, .58]), PageBreak(), P("Inputs", H), tab(["Group", "Input", "Value", "Unit"], [[g, n, f"{v:g}" if isinstance(v, float) else v, u] for g, n, v, u in inputs(run)], [.18, .42, .27, .13], (2,))]
    ev = [[q["group"], q["what"], evidence.BASIS[q["basis"]], P("<br/>".join(f"<link href='{x['url'].replace('&', '&amp;')}' color='#1f6fcc'>{x['cite'].replace('&', '&amp;')}</link> (read: {x['checked']})" for x in q["sources"]) or "None", CE), q["note"]] for q in evidence.items()]
    el += [PageBreak(), P("Evidence", H), P("What each result rests on. Links open the source. “Own assumption” means that there is no source. Most standards were read only in their free preview or catalogue pages.", S), Spacer(1, 4), tab(["Group", "Calculation", "Basis", "Source", "Remark"], ev, [.12, .16, .12, .3, .3]), Spacer(1, 6), P("Material values and their sources", H), P("Published: from the cited source for this grade. Estimated: calculated with a cited formula. Unverified: borrowed from another steel or assumed. User input: changed in this design.", S), Spacer(1, 4)]
    val = lambda q: (q["value"][:110] + " …") if len(q["value"]) > 110 else q["value"]; el.append(tab(["Property", "Value", "Status", "Source"], [[q["property"].replace("_", " "), f"{val(q)} {q['unit']}", q["status"], q["source"]] for q in res["material"]], [.2, .38, .13, .29]))

    def foot(cv, d): cv.saveState(); cv.setFont("DV", 7.2); cv.setFillColor(colors.HexColor("#55606b")); cv.drawString(18 * mm, 10 * mm, f"{c['title']}   {lab}"); cv.drawRightString(d.pageTemplate.pagesize[0] - 18 * mm, 10 * mm, f"Page {d.page}"); cv.restoreState()
    BaseDocTemplate(str(path), pagesize=A4, title=c["title"], author=info.get("author", ""), pageTemplates=[PageTemplate("tall", [Frame(18 * mm, 18 * mm, W, A4[1] - 34 * mm, 0, 0, 0, 0)], onPage=foot, pagesize=A4), PageTemplate("wide", [Frame(10 * mm, 12 * mm, LA[0] - 20 * mm, LA[1] - 14 * mm, 0, 0, 0, 0)], onPage=foot, pagesize=LA)]).build(el); return path


def excel(run, path, info=None, margin=1.0):
    from openpyxl import Workbook
    from openpyxl.chart import Reference, ScatterChart, Series
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as L
    info = info or {}; c, res, z = run["case"], run["res"], run["series"]; full = res["kind"] == "ring"; rows, src = ranges.add(run) if full else ([], ""); lab, why = label_note(run); kp = res["key"]; lim = c.get("hardness_limit_HV", 550); wb = Workbook(); wb.remove(wb.active)
    f0, fb, line = Font(name="Calibri", size=11), Font(name="Calibri", size=11, bold=True), Border(bottom=Side(style="thin", color="8A949E"))

    def put(ws, r, j, v):
        q = ws.cell(r, j, v.item() if hasattr(v, "item") else v); q.font = f0
        if isinstance(v, str): q.data_type = "s"
        return q

    def sheet(name, head, data, widths, fmt=None, start=4):
        ws = wb.create_sheet(name); put(ws, 1, 1, name).font = Font(name="Calibri", size=15, bold=True); q = put(ws, 2, 1, lab); q.font = Font(name="Calibri", size=11, bold=True, color="9A5B00"); ws.sheet_view.showGridLines = False
        for j, h in enumerate(head, 1): q = put(ws, start, j, h); q.font = fb; q.border = line; q.alignment = Alignment(wrap_text=True, vertical="bottom", horizontal="right" if data and not isinstance(data[0][j-1], str) else "left"); q.fill = PatternFill("solid", fgColor="F1F4F7")
        for i, r in enumerate(data, start + 1):
            for j, v in enumerate(r, 1):
                if v is None: continue
                q = put(ws, i, j, v); q.alignment = Alignment(vertical="top", wrap_text=isinstance(v, str) and len(v) > 40)
                if fmt and j in fmt and not isinstance(v, str): q.number_format = fmt[j]
        for j, w in enumerate(widths, 1): ws.column_dimensions[L(j)].width = w
        ws.freeze_panes = ws.cell(start + 1, 1); ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True; return ws

    def chart(ws, x, ys, n, at, title, xt, yt, start=4):
        ch = ScatterChart(); ch.style = 2; ch.title = title; ch.x_axis.title, ch.y_axis.title = xt, yt; ch.height, ch.width = 8.5, 16; ch.x_axis.delete = ch.y_axis.delete = False; ch.legend.position = "b"
        for y, col in zip(ys, ("257DE0", "F47230", "00B894", "8A949E")): s = Series(Reference(ws, min_col=y, min_row=start, max_row=start + n), Reference(ws, min_col=x, min_row=start + 1, max_row=start + n), title_from_data=True); s.marker.symbol = "none"; s.graphicalProperties.line.solidFill = col; s.graphicalProperties.line.width = 22000; s.smooth = False; ch.series.append(s)
        ws.add_chart(ch, at)
    from openpyxl.worksheet.properties import PageSetupProperties
    base = [("Design", c["title"]), ("Report number", info.get("number", "")), ("Prepared by", info.get("author", "")), ("Date", time.strftime("%d.%m.%Y")), ("Result status", lab + (f": {why}" if why else "")), ("Steel", c["material"]["name"]), ("Gear", gear.text(c["ring"])), ("Heat treated", "Only the gear, from the tooth gap down to the tooth root"), ("Hardened depth, root (mm)", kp["depth_root"]), ("Hardened depth, flank (mm)", kp["depth_flank"]), ("Surface hardness, root (HV)", kp["HV_root"]), ("Surface hardness, flank (HV)", kp["HV_flank"]), ("Peak temperature (°C)", kp["T_peak"]), ("Largest grain, estimate (µm)", kp["grain"]), ("Power at the coil, lowest (kW)", kp["P_min"]), ("Power at the coil, highest (kW)", kp["P_max"]), ("Next gap reaches (°C)", kp["T_next"]), ("Energy balance error (%)", kp["energy_error"]), ("Mesh", c["ring_mesh"]["h"]), ("Comment", info.get("note", ""))]
    old = wb.create_sheet; wb.create_sheet = lambda n: (lambda w: (setattr(w.sheet_properties, "pageSetUpPr", PageSetupProperties()), w)[1])(old(n))
    sheet("Summary", ["Item", "Value"], base + [("Warning", w) for w in res["warnings"]], [34, 90], {2: "0.00"})
    for q in wb["Summary"]["B"]: q.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    if full:
        sheet("Distortion", ["Part", "Quantity", "Result (mm)", "From (mm)", "To (mm)", "Meaning"], [["Gear" if q["part"] == "gear" else "Steel behind", q["label"], q["value"], q["lo"], q["hi"], q["note"]] for q in rows], [14, 44, 13, 13, 13, 62], {j: "+0.000;-0.000;0.000" for j in (3, 4, 5)}); ws = wb["Distortion"]; put(ws, 3, 1, f"After minus before, part free at 20 °C. Range: 90 % of uncertain inputs from {src}, plus the error of the mesh.{ranges.NOTE}")
        al = ranges.allowance(rows, 1.0); ws = sheet("Allowance", ["Surface", "Needed stock (mm)", "With safety factor (mm)", "Where"], [[q["place"], q["stock"], None, q["side"]] for q in al], [44, 20, 24, 16], {2: "0.000"}, 6); put(ws, 3, 1, "Safety factor").font = fb; put(ws, 3, 2, float(margin)); put(ws, 4, 1, "Diameters, per side: half of the largest size change, plus half of the largest ovality, plus a quarter of the largest taper. Faces: the largest flatness error.")
        for i in range(7, 7 + len(al)): q = ws.cell(i, 3, f"=B{i}*$B$3"); q.number_format = "0.000"; q.font = f0
        d = [k for k in z if k.startswith("dia_")]; n = len(z["angle"]); ws = sheet("By tooth", ["Tooth", "Angle (°)"] + [f"{k[4:]} (mm)".replace("root", "Tooth root") for k in d] + ["Pitch, left flank (mm)", "Pitch, right flank (mm)", "Tooth thickness (mm)"], [[i + 1, z["angle"][i]] + [z[k][i] for k in d] + [z["pitch_left"][i], z["pitch_right"][i], z["thickness"][i]] for i in range(n)], [9, 11] + [14] * (len(d) + 3), {2: "0.0", **{j: "+0.0000;-0.0000;0.0000" for j in range(3, 6 + len(d))}}); chart(ws, 2, [3 + d.index("dia_DL")], n, f"{L(len(d) + 7)}4", "Change of the raceway diameter around the gear", "Angle (°)", "mm")
    n = len(z["z"]); ws = sheet("Hardened depth", ["Distance from the scan start (mm)", "Root (mm)", "Flank (mm)"], np.c_[z["z"], z["depth_root"], z["depth_flank"]].tolist(), [20, 14, 14], {1: "0.0", 2: "0.00", 3: "0.00"}); chart(ws, 1, [2, 3], n, "F4", f"Hardened depth at {lim} HV", "Distance (mm)", "mm")
    n = max(len(z["line_root_d"]), len(z["line_flank_d"])); g = lambda a, i: a[i] if i < len(a) else None; sheet("Hardness", ["Depth, root (mm)", "Root (HV)", "Depth, flank (mm)", "Flank (HV)"], [[g(z[k], i) for k in ("line_root_d", "line_root_HV", "line_flank_d", "line_flank_HV")] for i in range(n)], [18, 14, 18, 14], {1: "0.00", 2: "0", 3: "0.00", 4: "0"})
    q = section.load(run); ws = sheet("Along the gear", ["Distance from the scan start (mm)", "Root surface (HV)", f"{q['below']:.1f} mm below root (HV)", "Flank surface (HV)", "Root surface, peak (°C)", f"{q['below']:.1f} mm below root, peak (°C)", "Flank surface, peak (°C)"], np.c_[q["x"], *(q[a][b] for b in ("HV", "Tmax") for a in ("root", "sub", "flank"))].tolist(), [20] + [16] * 6, {1: "0.0", **{j: "0" for j in range(2, 8)}}); chart(ws, 1, [2, 3, 4], len(q["x"]), "I4", "Hardness along the gear", "Distance (mm)", "HV"); chart(ws, 1, [5, 6, 7], len(q["x"]), "I22", "Peak temperature along the gear", "Distance (mm)", "°C")
    n0 = len(q["x"]) + 7; [[put(ws, n0 + i, j, v if j != 2 else round(v, 2)) for j, v in enumerate(w, 1)] for i, w in enumerate(section.rows(q))]
    k = ["root", "flank", "4 mm below root", "neighbour flank"]; ws = sheet("Temperature", ["Time (s)", "Root (°C)", "Flank (°C)", "4 mm below root (°C)", "Next gap (°C)", "Power in the steel (kW)"], [[z["t"][i]] + [z["probe_" + q][i] for q in k] + [z["P"][i] / 1e3] for i in range(len(z["t"]))], [12, 14, 14, 20, 16, 22], {1: "0.0", **{j: "0.0" for j in range(2, 7)}}); chart(ws, 1, [2, 3, 4, 5], len(z["t"]), "H4", "Temperature at mid height", "Time (s)", "°C")
    sheet("Inputs", ["Group", "Input", "Value", "Unit"], [list(q) for q in inputs(run)], [20, 42, 26, 12])
    for q in wb["Inputs"]["C"]: q.alignment = Alignment(horizontal="right")
    d = evidence.rows(); sheet("Evidence", list(d[0]), [list(q.values()) for q in d], [22, 34, 40, 30, 24, 60, 50, 24, 70, 26])
    ws = sheet("Materials", ["Property", "Value", "Unit", "Status", "Source", "Link", "Note"], [[q[k] for k in ("property", "value", "unit", "status", "source", "url", "note")] for q in res["material"]], [26, 50, 16, 14, 50, 40, 60])
    wb.save(path); return path
