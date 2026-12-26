"""Dimensioned drawing of the gear on an A3 sheet, made from the values entered in the program.

Lengths are in mm and every view is to the scale written beside it. After a run the hardened zone is drawn in as well."""
import io, time
import numpy as np
import gear
from section import outline
from ringsim.geometry import Ring, gap_profile

SCALES = [20, 10, 5, 2, 1, 1 / 2, 1 / 5, 1 / 10, 1 / 20, 1 / 50, 1 / 100, 1 / 200]; INK, THIN, RED = "#12181e", "#3d4751", "#b3400a"
NOTE = "Drawn by the program from the values entered in it. For checking the inputs, not for manufacture."
f_ = lambda v, d=2: f"{v:.{d}f}".rstrip("0").rstrip(".") if d else f"{v:.0f}"


def _scale(w, h, W, H): return next((s for s in SCALES if w * s <= W and h * s <= H), min(W / w, H / h))
def _name(s): return f"{f_(s)}:1" if s >= 1 else f"1:{f_(1 / s, 1)}"


class Sheet:
    """A3 landscape page; one unit is 1 mm on paper."""
    def __init__(self):
        self.k = 1.0                                       # scale of the view being drawn
        import matplotlib; matplotlib.use("Agg")
        from matplotlib.figure import Figure
        self.ops, self.deep = [], 0                        # what was drawn, for the DXF file
        self.fig = Figure(figsize=(420 / 25.4, 297 / 25.4)); a = self.ax = self.fig.add_axes([0, 0, 1, 1]); a.set_xlim(0, 420); a.set_ylim(0, 297); a.axis("off"); self.box(10, 10, 400, 277, 2)

    def note(self, *op):
        """Remember a finished element; parts of a dimension or an arrow belong to it and are left out."""
        if not self.deep: self.ops.append(op)

    def line(self, x, y, w=.7, c=INK, ls="-", z=3): self.note("line", np.c_[x, y].astype(float), w, c, ls); self.ax.plot(x, y, color=c, lw=w, ls=ls, zorder=z, solid_capstyle="round", solid_joinstyle="round", dash_capstyle="butt")
    def box(self, x, y, w, h, lw=.7): self.line([x, x + w, x + w, x, x], [y, y, y + h, y + h, y], lw)
    def text(self, x, y, t, s=8, **k): self.note("text", x, y, t, s, k); self.ax.text(x, y, t, fontsize=s, **{"color": INK, "va": "center", "zorder": 6, "bbox": dict(facecolor="white", edgecolor="none", pad=.2), **k})

    def area(self, x, y, hatch=None, face="none", w=1.6, edge=INK, z=2):
        from matplotlib.patches import Polygon
        self.note("area", np.c_[x, y].astype(float), hatch, face, w, edge)
        if hatch: self.ax.add_patch(Polygon(np.c_[x, y], closed=True, facecolor=face, edgecolor="#98a2ac", hatch=hatch, lw=0, zorder=z)); face = "none"
        self.ax.add_patch(Polygon(np.c_[x, y], closed=True, facecolor=face, edgecolor=edge, lw=w, zorder=z + .5, joinstyle="round"))

    def head(self, x, y, a, c=THIN):
        self.note("head", x, y, a, c); u = np.array([np.cos(a), np.sin(a)]); n = np.array([-u[1], u[0]]); p = np.array([x, y]); q = np.stack([p, p - 2.6 * u + .45 * n, p - 2.6 * u - .45 * n]); self.ax.fill(q[:, 0], q[:, 1], color=c, lw=0, zorder=5)

    def dim(self, p, q, at, t, axis="x", c=THIN, out=1):
        """Dimension of p to q along x or y, with its line at the coordinate `at`; text over the line, or beside it where the space is too small."""
        self.note("dim", p, q, at, t, i := 0 if axis == "x" else 1, c, self.k); self.deep += 1; a, b = sorted((p, q), key=lambda v: v[i]); A, B = a[i], b[i]; o = 1 - i; put = lambda u, v: (u, v) if i == 0 else (v, u)
        for v in (a, b):
            s = np.sign(at - v[o]) or 1; self.line(*zip(put(v[i], v[o] + s * .8), put(v[i], at + s * 1.5)), .45, c)
        wide = .52 * len(t) * 2.9 + 1; room = B - A; k = 0 if i == 0 else np.pi / 2; tight = room < 7
        ext = 5 if tight else 0; self.line(*zip(put(A - ext, at), put(B + ext, at)), .45, c); self.head(*put(A, at), k + (0 if tight else np.pi), c); self.head(*put(B, at), k + (np.pi if tight else 0), c)
        inside = wide < room; pos = (A + B) / 2 if inside else (B + ext + 1 + wide / 2 if out > 0 else A - ext - 1 - wide / 2)
        if not inside: e = (B + ext, pos + wide / 2) if out > 0 else (A - ext, pos - wide / 2); self.line(*zip(put(e[0], at), put(e[1], at)), .45, c)
        self.text(*put(pos, at + (2 if i == 0 else -2)), t, ha="center", rotation=0 if i == 0 else 90, color=INK if c == THIN else c); self.deep -= 1

    def leader(self, p, q, t, c=THIN, left=False, under=False):
        """Arrow at p, bend at q, text on a short line."""
        w = (.52 * len(t) * 2.9 + 2) * (-1 if left else 1); self.line([p[0], q[0], q[0] + w], [p[1], q[1], q[1]], .45, c); self.head(*p, np.arctan2(p[1] - q[1], p[0] - q[0]), c); self.text(q[0] + w / 2, q[1] + (-2.1 if under else 2.1), t, ha="center", color=INK if c == THIN else c)

    def title(self, x, y, t, s=None): self.text(x, y, t + (f"   {_name(s)}" if s else ""), 11, weight="bold", ha="center")


def draw(ring_dict, title="", section=None, label="Nothing calculated yet", steel=""):
    """The sheet. section: lengths of the hardened zone from section.load of a finished run."""
    r = Ring(**ring_dict); g = gear.from_ring(ring_dict); S = Sheet(); inn = r.internal; s = 1 if inn else -1; z0, z1 = r.gear_zone; H = r.height; kind = g["kind"]; x, y, _, mid, rho = gap_profile(r, 300); al = 2 * np.pi / r.teeth
    L = gear.LABELS[kind]; rim = r.r_root + s * g["wall"]; tip, root, m = r.r_tip, r.r_root, r.module
    gap = np.c_[np.r_[-x[::-1], x[1:]], np.r_[y[::-1], y[1:]]]            # one gap from tip to tip, centre line at the top
    rot = lambda q, a: np.c_[q[:, 0] * np.cos(a) + q[:, 1] * np.sin(a), -q[:, 0] * np.sin(a) + q[:, 1] * np.cos(a)]

    # --- the whole gear, seen along its axis ---
    edge = {"C": (r.Di / 2, "Shoulder"), "A": (r.De / 2, "Shoulder"), "De": (r.A / 2, "Body")}[kind]; out = max(tip, root, rim, edge[0] if kind != "De" else 0); k = S.k = _scale(2 * out, 2 * out, 128, 128); cx, cy = 84, 205; th = np.linspace(0, 2 * np.pi, 361); ring = lambda q, w, ls="-", c=INK: S.line(cx + k * q * np.sin(th), cy + k * q * np.cos(th), w, c, ls)
    P = np.concatenate([rot(gap, i * al) for i in range(r.teeth)]); P = np.r_[P, P[:1]]; S.line(cx + k * P[:, 0], cy + k * P[:, 1], 1.1 if r.teeth < 120 else .7)
    ring(r.r_pitch, .5, (0, (12, 3, 2, 3)), THIN); ring(rim, 1.2); ring(edge[0], .9, (0, (5, 2.5)) if kind == "De" else "-")
    e = k * out + 5; S.line([cx - e, cx + e], [cy, cy], .5, THIN, (0, (14, 3, 2, 3))); S.line([cx, cx], [cy - e, cy + e], .5, THIN, (0, (14, 3, 2, 3)))
    for v in (1, -1): S.line([cx, cx], [cy + v * e, cy + v * (e + 5)], 1.6) ; S.head(cx + 7, cy + v * (e + 4), 0, INK); S.line([cx, cx + 7], [cy + v * (e + 4)] * 2, .7); S.text(cx - 4, cy + v * (e + 3), "A", 11, weight="bold", ha="center")
    S.title(cx, cy - e - 12, "Gear seen from the scan start" if not kind == "A" else "Gear seen from the scan end", k)
    if e > 0:
        lines = [(rim, "Raceway side"), (root, "Tooth root"), (r.r_pitch, "Reference circle"), (tip, "Tooth tips"), edge]; lines = sorted(lines, key=lambda q: -q[0])
        for i, (q, t) in enumerate(lines): a = np.radians([38, 52, 66, 80, 97][i]); p = (cx + k * q * np.sin(a), cy + k * q * np.cos(a)); S.leader(p, (cx + k * out + 9, cy + 50 - 15 * i - (12 if i > 2 else 0)), f"⌀{f_(2 * q)}"); S.text(cx + k * out + 9.5, cy + 50 - 15 * i - (12 if i > 2 else 0) - 2.6, t, 6.5, color=THIN)

    # --- section along the axis ---
    lo, hi = min(tip, root, rim, edge[0]), max(tip, root, rim, edge[0]); k = S.k = _scale(H, hi - lo, 72, 146); X = lambda q: 226 + k * (np.asarray(q, float) - H / 2); Y = lambda q: 176 + k * (np.asarray(q, float) - (hi + lo) / 2)
    if kind == "De": body = np.array([(0, root), (z1, root), (z1, edge[0]), (H, edge[0]), (H, rim), (0, rim)])
    elif kind == "C": body = np.array([(0, root), (z1, root), (z1, edge[0]), (H, edge[0]), (H, rim), (0, rim)])
    else: body = np.array([(0, edge[0]), (z0, edge[0]), (z0, root), (H, root), (H, rim), (0, rim)])
    S.area(X(body[:, 0]), Y(body[:, 1]), "///"); S.area(X([z0, z1, z1, z0]), Y([tip, tip, root, root]), None, "none", 1.2); S.line(X([z0 - 3 / k, z1 + 3 / k]), [Y(r.r_pitch)] * 2, .5, THIN, (0, (12, 3, 2, 3)))
    top, bot = float(Y(hi)), float(Y(lo)); gear_side = -1 if inn else 1; far = lambda n: (bot - 8 * n) if gear_side < 0 else (top + 8 * n); back = lambda n: (top + 8 * n) if gear_side < 0 else (bot - 8 * n); pt = lambda a, b: (float(X(a)), float(Y(b))); le, ri = float(X(0)), float(X(H)); clear = z1 if kind == "C" else z0 if kind == "A" else None
    S.dim(pt(z0, tip), pt(z1, tip), far(1), f_(z1 - z0)); S.dim(pt(0, rim), pt(H, rim), back(2 if section else 1), f_(H))
    if clear is not None: S.dim(pt(z1, edge[0]) if kind == "C" else pt(0, edge[0]), pt(H, edge[0]) if kind == "C" else pt(z0, edge[0]), far(1), f_(g["shoulder"]), out=1 if kind == "C" else -1)
    else: S.dim(pt(z1, edge[0]), pt(H, edge[0]), far(1), f_(g["shoulder"]))
    free = (lambda n: le - 8 * n) if kind != "A" else (lambda n: ri + 8 * n); fx = z0 if kind != "A" else z1; bx = H if kind != "A" else 0; other = (lambda n: ri + 8 * n) if kind != "A" else (lambda n: le - 8 * n)
    S.dim(pt(fx, tip), pt(fx, root), free(1), f_(abs(root - tip)), "y"); S.dim(pt(fx, root), pt(fx, rim), free(1), f_(g["wall"]), "y"); S.dim(pt(fx, tip), pt(fx, rim), free(2.1), f_(abs(rim - tip)), "y")
    if kind == "De": S.dim(pt(z1, root), pt(H, edge[0]), other(1), f_(g["depth"]), "y")
    else: S.dim(pt(z1 if kind == "C" else z0, tip), pt(bx, edge[0]), other(1), f_(g["depth"]), "y")
    if section and section["zone"]:
        a, b = section["zone"]; q = section["x"]; d = section["depth"]; n, dep = outline(section); S.area(X(z0 + np.r_[n, n[::-1]]), Y(root + s * np.r_[dep, 0 * dep]), None, "#f3b58f", .9, RED, 3)
        S.dim(pt(z0 + a, root), pt(z0 + b, root), back(1), f"{b - a:.0f} hardened", c=RED);
        mx = z0 + section["length"] * .5; dm = float(np.interp(section["length"] / 2, q, d)); S.leader(pt(mx, root + s * dm), (float(X(mx)) - 5, float(Y(root + s * dm)) + s * 11), f"{dm:.2f} deep", RED, True)
    S.title(float(X(H / 2)), max(top, back(2) if inn else far(2)) + 9, "Section A-A, along the gear", k); S.text(float(X(z0)), far(2), "Scan start", 6.5, color=THIN, ha="right"); S.text(float(X(z1)), far(2), "Scan end", 6.5, color=THIN, ha="left")

    # --- teeth, enlarged ---
    w = 2.35 * al * r.r_pitch; dy = 2.25 * m + 1.3 * m; k = S.k = _scale(w, dy, 132, 66); cx, c0 = 92, 58; mean = r.r_pitch + s * .55 * m; X2 = lambda q: cx + k * q[:, 0]; Y2 = lambda q: c0 + k * (q[:, 1] - mean)
    T = np.concatenate([rot(gap, i * al) for i in (-1, 0, 1)]); a = np.linspace(1.5 * al, -1.5 * al, 60); T = T[(abs(np.arctan2(T[:, 0], T[:, 1])) < 1.17 * al)]; rb = root + s * 1.25 * m; ends = np.arctan2(T[[0, -1], 0], T[[0, -1], 1]); a = np.linspace(ends[1], ends[0], 60); B = np.c_[rb * np.sin(a), rb * np.cos(a)]; O = np.r_[T, B]
    S.area(X2(O), Y2(O), "///", w=0); S.line(X2(T), Y2(T), 1.6); a = np.linspace(-1.2 * al, 1.2 * al, 60); C = np.c_[r.r_pitch * np.sin(a), r.r_pitch * np.cos(a)]; S.line(X2(C), Y2(C), .5, THIN, (0, (12, 3, 2, 3)))
    if section and section["zone"]:
        dr = float(np.interp(section["length"] / 2, section["x"], section["depth"])); df = section.get("flank_depth")
        if df:                                                              # the layer, blended from the root to the flank depth; the flank depth holds at the reference circle
            c = np.maximum(np.abs(np.hypot(x, y) - root) / abs(r.r_pitch - root), 0); dd = dr + (df - dr) * np.minimum(c, 1); t = np.gradient(np.c_[x, y], axis=0); t /= np.linalg.norm(t, axis=1)[:, None]; nn = np.c_[-t[:, 1], t[:, 0]]; nn *= np.sign((nn[0] @ [0, s])) or 1; keep = np.hypot(x, y) * s >= (r.r_pitch - s * .55 * m) * s; q = np.c_[x, y]; I = (q + nn * dd[:, None])[keep]; q = q[keep]
            for v in (1, -1): Z = np.r_[q, I[::-1]] * [v, 1]; S.area(X2(Z), Y2(Z), None, "#f3b58f", 0, RED, 3); S.line(X2(I * [v, 1]), Y2(I * [v, 1]), .8, RED, (0, (5, 2)))
    pc = lambda a, q: (cx + k * q * np.sin(a), c0 + k * (q * np.cos(a) - mean)); S.dim(pc(-al / 2, r.r_pitch), pc(al / 2, r.r_pitch), c0 + (-1 if inn else 1) * (k * (abs(tip - mean) + .25 * m) + 8), f"Pitch {f_(np.pi * m)}")
    half = float(np.interp(r.r_pitch, *(lambda o: (np.hypot(x, y)[o], np.arctan2(x, y)[o]))(np.argsort(np.hypot(x, y))))); a, b = pc(half, r.r_pitch), pc(al - half, r.r_pitch); S.dim(a, b, (a[1] + b[1]) / 2 + (1.2 if inn else -5), f_(2 * r.r_pitch * np.sin(al / 2 - half)))
    e = pc(-1.17 * al, tip)[0] - 6; S.dim((pc(-al / 2, tip)[0], pc(0, tip)[1]), (pc(-al, root)[0], pc(0, root)[1]), e, f_(abs(root - tip)), "y")
    f = (x[mid], y[mid]); p = (cx + k * f[0], c0 + k * (f[1] - mean)); S.leader(p, (cx - 6, p[1] - s * k * .8 * m), f"R{f_(rho)}", under=inn); S.title(cx, c0 + k * (max(abs(rb - mean), abs(tip - mean)) if inn else abs(tip - mean)) + (8 if inn else 22), "Teeth, seen along the axis", k)

    # --- table and title block ---
    T = [("Module", f_(m), "mm"), ("Number of teeth", str(r.teeth), ""), ("Pressure angle", f_(r.pressure_angle), "°"), ("Reference diameter", f_(2 * r.r_pitch), "mm"), ("Tooth tip diameter", f_(2 * tip), "mm"), ("Tooth root diameter", f_(2 * root), "mm"), ("Tooth head height", f_(r.addendum * m), "mm"), ("Tooth foot height", f_(r.dedendum * m), "mm"), ("Tooth height", f_(abs(root - tip)), "mm"), ("Pitch at the reference circle", f_(np.pi * m), "mm"), ("Root radius", f_(rho), "mm")] + ([("Profile shift coefficient", f"{r.profile_shift:+.3f}", "")] if r.profile_shift else []) + ([("Tooth thinning", f_(r.tooth_thinning), "mm")] if r.tooth_thinning else []) + [("Face width", f_(z1 - z0), "mm"), ("Total length", f_(H), "mm"), ("Steel behind the root", f_(g["wall"]), "mm"), (L[0].split(",")[0] + ", " + L[0].split(", ")[-1] if "," in L[0] else L[0], f_(g["shoulder"]), "mm"), ("Shoulder above the tips" if kind != "De" else "Step from root to body", f_(g["depth"]), "mm")]
    if section and section["zone"]:
        a, b = section["zone"]; T += [None, ("Hardness limit", f_(section["limit"]), "HV"), ("Hardened length, root", f"{b - a:.0f}", "mm"), ("Soft at the scan start", f"{a:.0f}", "mm"), ("Soft at the scan end", f"{section['length'] - b:.0f}", "mm"), ("Hardened depth, root", f"{dr:.2f}", "mm")] + ([("Hardened depth, flank", f"{df:.2f}", "mm")] if df else [])
    tx, ty = 292, 278; S.text(tx, ty, "Gear data", 11, weight="bold"); yy = ty - 5
    for q in T:
        if q is None: yy -= 7; S.text(tx, yy + 1.5, "Hardened zone, calculated", 11, weight="bold", color=RED); yy -= 3.5; continue
        S.line([tx, 402], [yy, yy], .4, "#aeb7c0"); S.text(tx + 1, yy - 3.4, q[0], 8.5); S.text(388, yy - 3.4, q[1], 8.5, ha="right"); S.text(390.5, yy - 3.4, q[2], 8.5, color=THIN); yy -= 6.8
    S.line([tx, 402], [yy, yy], .4, "#aeb7c0"); bx, by, bw, bh = 230, 10, 180, 47; S.box(bx, by, bw, bh, 1.4); S.line([bx, bx + bw], [by + 30] * 2); S.line([bx, bx + bw], [by + 15] * 2)
    for q in (60, 120): S.line([bx + q] * 2, [by, by + 15])
    cell = lambda a, b, h, t, z=9, **k: (S.text(a + 2, b + 11.5, h, 6.5, color=THIN), S.text(a + 2, b + 5, t, z, **k)); S.text(bx + 2, by + 43, "Design", 6.5, color=THIN); S.text(bx + 2, by + 35.5, title[:58], 13, weight="bold"); S.text(bx + 2, by + 25.5, NOTE, 7); S.text(bx + 2, by + 19.5, f"Result status: {label}", 7.5, weight="bold", color=RED)
    cell(bx, by, "Steel", (steel or "not chosen")[:30]); cell(bx + 60, by, "Units, sheet", "mm, A3"); cell(bx + 120, by, "Date", time.strftime("%d.%m.%Y")); S.fig.sheet = S; return S.fig


def of_run(run, sec=None):
    """Sheet of a finished run with its hardened zone."""
    import section
    from ui import label_note
    s = sec or section.load(run); s = dict(s, flank_depth=float(run["res"]["key"]["depth_flank"])); return draw(run["case"]["ring"], run["case"]["title"], s, label_note(run)[0], run["case"]["material"]["name"])


def thin(p, tol=.004):
    """Leave out points that lie within tol mm of the line between their neighbours."""
    keep = np.zeros(len(p), bool); keep[[0, -1]] = True; todo = [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2: continue
        u = p[b] - p[a]; n = np.hypot(*u); v = p[a + 1:b] - p[a]; d = np.abs(u[0] * v[:, 1] - u[1] * v[:, 0]) / n if n > 1e-9 else np.hypot(*v.T); k = int(d.argmax())
        if d[k] > tol: k += a + 1; keep[k] = True; todo += [(a, k), (k, b)]
    return p[keep]


LAYERS = {"OUTLINE": 7, "THIN": 8, "CENTRE": 1, "HATCH": 8, "DIMENSIONS": 5, "TEXT": 7, "HARDENED": 30}


def dxf(S):
    """The sheet as a DXF file: outlines, hatches, texts and real dimensions, each kind on its own layer.
    One unit is 1 mm on the A3 sheet; the dimensions carry the scale of their view and so show the true size."""
    import ezdxf
    from ezdxf.enums import TextEntityAlignment as TA
    d = ezdxf.new("R2010", setup=True); d.units = 4; m = d.modelspace(); cap = lambda pt: .254 * pt
    for n, c in LAYERS.items(): d.layers.add(n, color=c, linetype="CENTER" if n == "CENTRE" else "CONTINUOUS")
    d.header["$LTSCALE"] = .35; d.header["$DIMLFAC"] = 1.0;        # SOLIDWORKS scales the whole sheet by this header value
    clean = lambda t: t.replace("⌀", "%%c").replace("°", "%%d"); weight = lambda w: min((13, 18, 25, 35, 50, 70), key=lambda q: abs(q - 25.4 / 72 * w * 100))
    st = d.styles.add("SHEET", font="arial.ttf")
    from matplotlib.path import Path; rooms = []
    for op, *q in S.ops:                                   # the space of every text, so that hatch lines do not cross it
        if op == "text": x, y, t, size, k = q; w, h = .55 * len(t) * .3528 * size / 2 + .8, .3528 * size / 2 + .4; x += {"center": 0, "right": -w}.get(k.get("ha"), w); w, h = (h, w) if k.get("rotation") else (w, h); rooms.append((x, y, w, h))
        elif op == "dim": a, b, at, t, i, *_ = q; w, h, v = .55 * len(t) * 2.82 / 2 + .8, 1.8, (a[i] + b[i]) / 2; rooms.append((v, at + 2, w, h) if i == 0 else (at - 2, v, h, w))
    rooms = [np.array([(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)]) for x, y, w, h in rooms]
    for op, *q in S.ops:
        if op == "line":
            p, w, c, ls = q; p = thin(p); lay = "HARDENED" if c == RED else "CENTRE" if ls != "-" and w <= .5 else "THIN" if w < .7 or c not in (INK,) else "OUTLINE"; m.add_lwpolyline(p, dxfattribs=dict(layer=lay, lineweight=weight(w), **(dict(linetype="DASHED") if ls != "-" and lay != "CENTRE" else {})))
        elif op == "area":
            p, hatch, face, w, edge = q; p = thin(p); red = edge == RED
            if hatch: h = m.add_hatch(dxfattribs=dict(layer="HATCH")); h.set_pattern_fill("ANSI31", scale=1.0); h.paths.add_polyline_path(p, is_closed=True, flags=1); [h.paths.add_polyline_path(o, is_closed=True, flags=16) for o in rooms if Path(p).contains_points(o).all()]
            if face != "none": h = m.add_hatch(dxfattribs=dict(layer="HARDENED")); h.set_solid_fill(color=30); h.rgb = (243, 181, 143); h.paths.add_polyline_path(p, is_closed=True)
            if w: m.add_lwpolyline(p, close=True, dxfattribs=dict(layer="HARDENED" if red else "OUTLINE", lineweight=weight(w)))
        elif op == "head": x, y, a, c = q; u, n = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)]); t = np.array([x, y]); m.add_solid([t, t - 2.6 * u + .45 * n, t - 2.6 * u - .45 * n], dxfattribs=dict(layer="HARDENED" if c == RED else "OUTLINE" if c == INK else "THIN"))
        elif op == "text":
            x, y, t, size, k = q; at = dict(center=TA.MIDDLE_CENTER, right=TA.MIDDLE_RIGHT).get(k.get("ha"), TA.MIDDLE_LEFT); m.add_text(clean(t), height=cap(size), rotation=k.get("rotation", 0), dxfattribs=dict(layer="HARDENED" if k.get("color") == RED else "TEXT", style="SHEET")).set_placement((x, y), align=at)
        else:
            a, b, at, t, i, c, k = q; size = abs(a[i] - b[i]) / k
            try: true = abs(size - float(t)) < .006
            except ValueError: true = False
            m.add_linear_dim(base=(a[0], at) if i == 0 else (at, a[1]), p1=a, p2=b, angle=0 if i == 0 else 90, text="<>" if true else clean(t), dimstyle="EZDXF",
                             override=dict(dimlfac=1 / k, dimscale=1, dimtxt=cap(8), dimasz=2.4, dimblk="", dimexe=1.5, dimexo=.8, dimgap=.7, dimdec=2, dimzin=8, dimtad=1, dimdsep=46, dimtxsty="SHEET", dimtix=0, dimclrd=30 if c == RED else 5, dimclre=30 if c == RED else 5, dimclrt=30 if c == RED else 7), dxfattribs=dict(layer="HARDENED" if c == RED else "DIMENSIONS")).render()
    f = io.StringIO(); d.write(f); return f.getvalue().encode("utf-8")


def save(fig, kind, dpi=150):
    if kind == "dxf": return dxf(fig.sheet)
    import matplotlib
    b = io.BytesIO()
    with matplotlib.rc_context({"pdf.fonttype": 42, "svg.fonttype": "path", "hatch.linewidth": .5}): fig.savefig(b, format=kind, dpi=dpi)
    return b.getvalue()
