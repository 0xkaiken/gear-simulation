"""Dimensioned drawing of the gear on an A3 sheet, made from the values entered in the program.

Lengths are in mm and every view is to the scale written beside it. After a run the hardened zone is drawn in as well."""
import io, time
import numpy as np
import gear
from section import outline
from ringsim.geometry import gap_profile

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
    if gear.is_sector(ring_dict): return draw_sector(ring_dict, title, section, label, steel)
    r = gear.build(ring_dict); g = gear.from_ring(ring_dict); S = Sheet(); inn = r.internal; s = 1 if inn else -1; z0, z1 = r.gear_zone; H = r.height; kind = g["kind"]; x, y, _, mid, rho = gap_profile(r, 300); al = 2 * np.pi / r.teeth
    L = gear.LABELS[kind]; rim = r.r_root + s * g["wall"]; tip, root, m = r.r_tip, r.r_root, r.module
    gap = np.c_[np.r_[-x[::-1], x[1:]], np.r_[y[::-1], y[1:]]]            # one gap from tip to tip, centre line at the top
    rot = turned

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

    dr, df = _teeth(S, r, section, x, y, mid, rho)

    # --- table and title block ---
    T = [("Module", f_(m), "mm"), ("Number of teeth", str(r.teeth), ""), ("Pressure angle", f_(r.pressure_angle), "°"), ("Reference diameter", f_(2 * r.r_pitch), "mm"), ("Tooth tip diameter", f_(2 * tip), "mm"), ("Tooth root diameter", f_(2 * root), "mm"), ("Tooth head height", f_(r.addendum * m), "mm"), ("Tooth foot height", f_(r.dedendum * m), "mm"), ("Tooth height", f_(abs(root - tip)), "mm"), ("Pitch at the reference circle", f_(np.pi * m), "mm"), ("Root radius", f_(rho), "mm")] + ([("Profile shift coefficient", f"{r.profile_shift:+.3f}", "")] if r.profile_shift else []) + ([("Tooth thinning", f_(r.tooth_thinning), "mm")] if r.tooth_thinning else []) + [("Face width", f_(z1 - z0), "mm"), ("Total length", f_(H), "mm"), ("Steel behind the root", f_(g["wall"]), "mm"), (L[0].split(",")[0] + ", " + L[0].split(", ")[-1] if "," in L[0] else L[0], f_(g["shoulder"]), "mm"), ("Shoulder above the tips" if kind != "De" else "Step from root to body", f_(g["depth"]), "mm")]
    return _table(S, T, title, section, label, steel, dr, df)


def draw_sector(q, title="", section=None, label="Nothing calculated yet", steel=""):
    """Sheet of a sector gear: the arc from the side, a section through the rim, the teeth and the table."""
    r = gear.build(q); S = Sheet(); inn = r.internal; s = 1 if inn else -1; x, y, _, mid, rho = gap_profile(r, 300); al = 2 * np.pi / r.teeth; tip, root, m, back, H, n = r.r_tip, r.r_root, r.module, r.r_back, r.height, r.arc_teeth
    gap = np.c_[np.r_[-x[::-1], x[1:]], np.r_[y[::-1], y[1:]]]; half = n * al / 2; end = r.end_length / r.r_pitch; w = half + end; arc = lambda q_, a, b, k=80: np.c_[q_ * np.sin(np.linspace(a, b, k)), q_ * np.cos(np.linspace(a, b, k))]
    G = [turned(gap, (i - n / 2) * al) for i in range(n + 1)]; c = len(x) - 1
    if not end: G[0], G[-1] = G[0][c:], G[-1][:c + 1]     # cut through the middle of the outer gaps
    row = np.concatenate(([arc(tip, -w, np.arctan2(*G[0][0]), 20)] if end else []) + G + ([arc(tip, np.arctan2(*G[-1][-1]), w, 20)] if end else [])); O = np.r_[row, arc(back, w, -w)]; lo, hi = O.min(0), O.max(0); wide, high = hi - lo

    # --- the part, seen along its axis ---
    k = S.k = _scale(wide, high, 178, 92); cx, cy = 112, 222 - k * high / 2 + 4; mean = (lo[1] + hi[1]) / 2; X = lambda v: cx + k * v; Y = lambda v: cy + k * (v - mean); pt = lambda v: (float(X(v[0])), float(Y(v[1])))
    S.line(X(np.r_[O[:, 0], O[0, 0]]), Y(np.r_[O[:, 1], O[0, 1]]), 1.2); C = arc(r.r_pitch, -w, w, 160); S.line(X(C[:, 0]), Y(C[:, 1]), .5, THIN, (0, (12, 3, 2, 3)))
    top, bot = float(Y(hi[1])), float(Y(lo[1])); S.line([cx, cx], [bot - 5, top + 5], .5, THIN, (0, (14, 3, 2, 3)))
    for v, e in ((1, top + 5), (-1, bot - 5)): S.line([cx, cx], [e, e + v * 5], 1.6); S.head(cx + 7, e + v * 4, 0, INK); S.line([cx, cx + 7], [e + v * 4] * 2, .7); S.text(cx - 4, e + v * 3, "A", 11, weight="bold", ha="center")
    ra = max(tip, back); big = arc(ra, -w, w, 2) if w < np.pi / 2 else np.array([[lo[0], 0], [hi[0], 0]]); S.dim(pt(big[0]), pt(big[1]), bot - 16, f_(big[1, 0] - big[0, 0]))
    lines = sorted([(tip, "Tooth tips"), (r.r_pitch, "Reference circle"), (root, "Tooth root"), (back, "Back surface")], key=lambda v: -v[0])
    for i, (v, t) in enumerate(lines): a = w * (.9, .74, .58, .42)[i]; p = pt((v * np.sin(a), v * np.cos(a))); yy = top + 12 - 13 * i; S.leader(p, (float(X(hi[0])) + 8, yy), f"R{f_(v)}"); S.text(float(X(hi[0])) + 8.5, yy - 2.6, t, 6.5, color=THIN)
    S.text(cx - k * wide / 2, bot - 24, f"{n} teeth of {r.teeth} on the full circle, {f_(np.degrees(2 * w))}° from end to end, " + (f"smooth length {f_(r.end_length)} mm at each end on the reference circle" if end else "cut through the middle of the outermost gaps"), 7.5)
    S.title(cx, bot - 32, "Sector gear seen from the scan end", k)

    # --- section through a tooth gap at the middle of the arc ---
    lo_, hi_ = min(tip, root, back), max(tip, root, back); k = S.k = _scale(H, hi_ - lo_, 62, 52); ox, oy = 208, 75; X = lambda v: ox + k * (np.asarray(v, float) - H / 2); Y = lambda v: oy + k * (np.asarray(v, float) - (hi_ + lo_) / 2); pt = lambda a, b: (float(X(a)), float(Y(b)))
    S.area(X([0, H, H, 0]), Y([root, root, back, back]), "///"); S.area(X([0, H, H, 0]), Y([tip, tip, root, root]), None, "none", 1.2); S.line(X([-3 / k, H + 3 / k]), [float(Y(r.r_pitch))] * 2, .5, THIN, (0, (12, 3, 2, 3)))
    far = (lambda q_: float(Y(hi_)) + 8 * q_) if not inn else (lambda q_: float(Y(lo_)) - 8 * q_); bk = (lambda q_: float(Y(lo_)) - 8 * q_) if not inn else (lambda q_: float(Y(hi_)) + 8 * q_); S.dim(pt(0, tip), pt(H, tip), far(1), f_(H)); le = float(X(0)); S.dim(pt(0, tip), pt(0, root), le - 8, f_(abs(root - tip)), "y"); S.dim(pt(0, root), pt(0, back), le - 8, f_(r.rim), "y"); S.dim(pt(0, tip), pt(0, back), le - 17, f_(abs(back - tip)), "y")
    if section and section["zone"]:
        a, b = section["zone"]; q_, dep = outline(section); S.area(X(np.r_[q_, q_[::-1]]), Y(root + s * np.r_[dep, 0 * dep]), None, "#f3b58f", .9, RED, 3); S.dim(pt(a, root), pt(b, root), bk(1), f"{b - a:.0f} hardened", c=RED)
        z = section["length"] / 2; dm = float(np.interp(z, section["x"], section["depth"])); S.leader(pt(z, root + s * dm), (float(X(z)) - 5, float(Y(root + s * dm)) + s * 9), f"{dm:.2f} deep", RED, True)
    S.title(ox, float(Y(hi_)) + (20 if not inn else 18), "Section A-A, through a tooth gap", k); S.text(le - 1, far(1.9), "Scan start", 6.5, color=THIN, ha="left"); S.text(float(X(H)) + 1, far(1.9), "Scan end", 6.5, color=THIN, ha="right")
    dr, df = _teeth(S, r, section, x, y, mid, rho)
    T = [("Module", f_(m), "mm"), ("Teeth on the part", str(n), ""), ("Teeth on the full circle", str(r.teeth), ""), ("Pressure angle", f_(r.pressure_angle), "°"), ("Reference radius", f_(r.r_pitch), "mm"), ("Tooth tip radius", f_(tip), "mm"), ("Tooth root radius", f_(root), "mm"), ("Radius of the back surface", f_(back), "mm"), ("Tooth height", f_(abs(root - tip)), "mm"), ("Tooth head height", f_(r.addendum * m), "mm"), ("Tooth foot height", f_(r.dedendum * m), "mm"), ("Pitch at the reference circle", f_(np.pi * m), "mm"), ("Root radius", f_(rho), "mm")]
    T += ([("Profile shift coefficient", f"{r.profile_shift:+.3f}", "")] if r.profile_shift else []) + ([("Tooth thinning", f_(r.tooth_thinning), "mm")] if r.tooth_thinning else []) + [("Face width", f_(H), "mm"), ("Rim behind the tooth root", f_(r.rim), "mm"), ("Smooth length at each end", f_(r.end_length), "mm"), ("Angle from end to end", f_(np.degrees(2 * w)), "°")]
    return _table(S, T, title, section, label, steel, dr, df)


def _teeth(S, r, section, x, y, mid, rho):
    """Three teeth, enlarged, with their hardened layer. Returns the hardened depths of root and flank."""
    inn = r.internal; s = 1 if inn else -1; al = 2 * np.pi / r.teeth; tip, root, m = r.r_tip, r.r_root, r.module; gap = np.c_[np.r_[-x[::-1], x[1:]], np.r_[y[::-1], y[1:]]]; rot = turned; dr = df = None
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
    return dr, df


def turned(q, a): return np.c_[q[:, 0] * np.cos(a) + q[:, 1] * np.sin(a), -q[:, 0] * np.sin(a) + q[:, 1] * np.cos(a)]


def _table(S, T, title, section, label, steel, dr, df):
    """Table of the gear's data and the title block. Returns the finished figure."""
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
    s = sec or section.load(run); s = dict(s, flank_depth=float(run["res"]["key"]["depth_flank"])); return draw(gear.dims(run["case"]), run["case"]["title"], s, label_note(run)[0], run["case"]["material"]["name"])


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
    def open_at_texts(p):
        """Pieces of a centre line that stay clear of the texts; the picture has a white field behind them, the DXF has not."""
        n = np.maximum(np.ceil(np.hypot(*np.diff(p, axis=0).T) / .2).astype(int), 1); p = np.r_[np.concatenate([a + (b - a) * np.arange(k)[:, None] / k for a, b, k in zip(p[:-1], p[1:], n)]), p[-1:]]
        hit = np.any([Path(o).contains_points(p) for o in rooms], axis=0); c = np.flatnonzero(np.diff(hit)) + 1; return [thin(v) for v, h in zip(np.split(p, c), hit[np.r_[0, c]]) if not h and len(v) > 1]

    for op, *q in S.ops:
        if op == "line":
            p, w, c, ls = q; lay = "HARDENED" if c == RED else "CENTRE" if ls != "-" and w <= .5 else "THIN" if w < .7 or c not in (INK,) else "OUTLINE"; [m.add_lwpolyline(v, dxfattribs=dict(layer=lay, lineweight=weight(w), **(dict(linetype="DASHED") if ls != "-" and lay != "CENTRE" else {}))) for v in (open_at_texts(p) if lay == "CENTRE" else [thin(p)])]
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
