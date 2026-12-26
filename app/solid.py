"""The gear as a solid model, written as a STEP file: as entered, or with the shape it has after hardening.

As entered: true cylinders and planes, flanks as splines. After hardening: every face is a spline surface through points
of the entered shape moved by the calculated displacement. SOLIDWORKS turns the STEP file into an SLDPRT (solidworks.py)."""
import time
import numpy as np
from scipy.interpolate import LinearNDInterpolator, make_interp_spline
from scipy.spatial import cKDTree
import fields

UNCAL = "Uncalibrated, trend only"


class Step:
    """A closed solid in the STEP format AP214. Edges with the same ends and the same middle are one edge."""
    def __init__(self): self.out, self.pts, self.verts, self.edges, self.faces, self.same = [], [], {}, {}, [], {}
    def add(self, t): self.out.append(t); return len(self.out)

    def point(self, p): return self.add("CARTESIAN_POINT('',(%.7f,%.7f,%.7f))" % tuple(p + 0.0))
    def direction(self, d): return self.add("DIRECTION('',(%.10f,%.10f,%.10f))" % tuple(np.asarray(d, float) + 0.0))

    def frame(self, o, z=(0, 0, 1), x=(1, 0, 0)):
        k = ("frame", tuple(np.round(o, 7)), z, x)
        if k not in self.same: self.same[k] = self.add(f"AXIS2_PLACEMENT_3D('',#{self.point(np.asarray(o, float))},#{self.direction(z)},#{self.direction(x)})")
        return self.same[k]

    def near(self, p):
        """Number of a corner; points closer than 0.0001 mm are the same corner."""
        c = np.round(np.asarray(p) / 1e-3).astype(int)
        for i in (0, -1, 1):
            for j in (0, -1, 1):
                for k in (0, -1, 1):
                    for q, n in self.verts.get((c[0] + i, c[1] + j, c[2] + k), ()):
                        if np.abs(q - p).max() < 1e-4: return n
        n = self.add(f"VERTEX_POINT('',#{self.point(p)})"); self.verts.setdefault(tuple(c), []).append((np.array(p), n)); return n

    def edge(self, path, curve):
        """Edge along path (points in order); curve() writes its geometry in the direction of path. Returns (number, forward)."""
        a, b = self.near(path[0]), self.near(path[-1]); m = path[len(path) // 2] if len(path) % 2 else (path[len(path) // 2] + path[len(path) // 2 - 1]) / 2
        for q, n, a0 in self.edges.get((min(a, b), max(a, b)), ()):
            if np.abs(q - m).max() < 1e-3: return n, a == a0
        n = self.add(f"EDGE_CURVE('',#{a},#{b},#{curve()},.T.)"); self.edges.setdefault((min(a, b), max(a, b)), []).append((m, n, a)); return n, True

    def line(self, p, q):
        p, q = np.asarray(p, float), np.asarray(q, float); L = np.linalg.norm(q - p)
        return np.array([p, (p + q) / 2, q]), lambda: self.add(f"LINE('',#{self.point(p)},#{self.add(f"VECTOR('',#{self.direction((q - p) / L)},{L:.7f})")})")

    def arc(self, c, r, a0, a1, z):
        """Part of a circle about (c, z), from angle a0 to a1, measured from the x axis."""
        t = np.linspace(a0, a1, 9); P = np.c_[c[0] + r * np.cos(t), c[1] + r * np.sin(t), np.full(9, z)]
        return P, lambda: self.add(f"CIRCLE('',#{self.frame((c[0], c[1], z), (0, 0, 1) if a1 > a0 else (0, 0, -1))},{r:.7f})")

    def spline(self, P, t):
        """Curve through the points P at the parameters t."""
        return P, lambda: self.curve(make_interp_spline(t, P, 3))

    def curve(self, s):
        k, m = knots(s.t); return self.add(f"B_SPLINE_CURVE_WITH_KNOTS('',3,({','.join(f'#{self.point(c)}' for c in s.c)}),.UNSPECIFIED.,.F.,.F.,({m}),({k}),.UNSPECIFIED.)")

    def surface(self, C, tu, tv, ku=3, kv=3):
        a, ma = knots(tu); b, mb = knots(tv); rows = ",".join("(" + ",".join(f"#{self.point(c)}" for c in q) + ")" for q in C)
        return self.add(f"B_SPLINE_SURFACE_WITH_KNOTS('',{ku},{kv},({rows}),.UNSPECIFIED.,.F.,.F.,.F.,({ma}),({mb}),({a}),({b}),.UNSPECIFIED.)")

    def cylinder(self, c, r): return self.add(f"CYLINDRICAL_SURFACE('',#{self.frame((c[0], c[1], 0.0))},{r:.7f})")
    def plane(self, z): return self.add(f"PLANE('',#{self.frame((0.0, 0.0, z))})")

    def face(self, surface, sense, loops, out):
        """Face with outward direction out. loops: lists of (path, curve) in order; the first is the outer one."""
        B = []
        for i, L in enumerate(loops):
            P = [np.asarray(p) for p, _ in L]; n = len(P)
            for j in range(n):                            # let every piece start where the one before ends
                if j == 0: turn = min(np.abs(P[0][-1] - q).max() for q in (P[1 % n][0], P[1 % n][-1])) > 1e-4 if n > 2 else False
                else: turn = np.abs(P[j][0] - end).max() > 1e-4
                if turn: P[j] = P[j][::-1]
                end = P[j][-1]
            Q = np.concatenate([p[:-1] for p in P]); area = np.cross(Q - Q[0], np.roll(Q, -1, 0) - Q[0]).sum(0) @ np.asarray(out, float); keep = (area > 0) == (i == 0); E = []
            for p, (q, c) in zip(P, L):
                e, fwd = self.edge(np.asarray(q), c); same = np.abs(p[0] - q[0]).max() < 1e-9 and np.abs(p[-1] - q[-1]).max() < 1e-9 and np.abs(p[1] - q[1]).max() < 1e-9; E.append((e, (fwd == same) == keep))
            E = E if keep else E[::-1]; loop = self.add(f"EDGE_LOOP('',({','.join('#%d' % self.add(f"ORIENTED_EDGE('',*,*,#{e},{'.T.' if f else '.F.'})") for e, f in E)}))"); B.append(self.add(f"{'FACE_OUTER_BOUND' if i == 0 else 'FACE_BOUND'}('',#{loop},.T.)"))
        self.faces.append(self.add(f"ADVANCED_FACE('',({','.join(f'#{b}' for b in B)}),#{surface},{'.T.' if sense else '.F.'})"))

    def text(self, name, note):
        clean = lambda t: "".join(c if 32 <= ord(c) < 127 and c not in "'\\" else "_" for c in t); a = self.add; name, note = clean(name), clean(note)
        solid = a(f"MANIFOLD_SOLID_BREP('{name}',#{a(f"CLOSED_SHELL('',({','.join(f'#{f}' for f in self.faces)}))")})"); ctx = a("APPLICATION_CONTEXT('core data for automotive mechanical design processes')"); a(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#{ctx})")
        prod = a(f"PRODUCT('{name}','{name}','{note}',(#{a(f"PRODUCT_CONTEXT('',#{ctx},'mechanical')")}))"); a(f"PRODUCT_RELATED_PRODUCT_CATEGORY('part','',(#{prod}))"); shape = a(f"PRODUCT_DEFINITION_SHAPE('','',#{a(f"PRODUCT_DEFINITION('design','',#{a(f"PRODUCT_DEFINITION_FORMATION('','',#{prod})")},#{a(f"PRODUCT_DEFINITION_CONTEXT('part definition',#{ctx},'design')")})")})")
        mm, rad, sr = a("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))"), a("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))"), a("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())"); tol = a(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-4),#{mm},'distance_accuracy_value','')")
        g = a(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{tol}))GLOBAL_UNIT_ASSIGNED_CONTEXT((#{mm},#{rad},#{sr}))REPRESENTATION_CONTEXT('',''))"); a(f"SHAPE_DEFINITION_REPRESENTATION(#{shape},#{a(f"ADVANCED_BREP_SHAPE_REPRESENTATION('',(#{self.frame((0.0, 0.0, 0.0))},#{solid}),#{g})")})")
        return (f"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('{note}'),'2;1');\nFILE_NAME('{name}','{time.strftime('%Y-%m-%dT%H:%M:%S')}',(''),(''),'','ringsim','');\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN {{ 1 0 10303 214 1 1 1 1 }}'));\nENDSEC;\nDATA;\n" + "\n".join(f"#{i + 1}={t};" for i, t in enumerate(self.out)) + "\nENDSEC;\nEND-ISO-10303-21;\n").encode("ascii")


def knots(t):
    u, n = np.unique(t, return_counts=True); return ",".join("%.9f" % v for v in u), ",".join(map(str, n))


def parts(ring):
    """Sizes shared by both shapes: radii of the back and of the shoulder, heights of the teeth and of the shoulder."""
    z0, z1 = ring.gear_zone; H = ring.height; sh = {"C": ring.Di / 2, "A": ring.De / 2, "De": ring.A / 2}[ring.gear_location]
    return dict(back=ring.DL / 2, sh=sh, free=z0 if z0 < 1e-9 else z1, step=z1 if z0 < 1e-9 else z0, far=H if z0 < 1e-9 else 0.0, s=1 if ring.internal else -1)


def profile(ring, n=600):
    """Half of the gap from the root centre to the tip corner, and where the root arc and the fillet end."""
    from ringsim.geometry import gap_profile
    x, y, s, _, rho = gap_profile(ring, n); return np.c_[x, y], s, n - 1, 2 * n - 2, rho


def as_entered(ring, name, note=""):
    if fields.is_sector(ring): return sector_entered(ring, name, note)
    S = Step(); q = parts(ring); P, _, i, j, rho = profile(ring); z = ring.teeth; pitch = 2 * np.pi / z; sgn = q["s"]; levels = (q["free"], q["step"]); up = lambda z1, z0: np.array([0, 0, np.sign(z1 - z0)])
    f = P[j:]; f = f[np.linspace(0, len(f) - 1, 14).round().astype(int)]; a = P[i + (j - i) // 2]; cen = circle(P[i], a, P[j]); tf = np.r_[0, np.cumsum(np.hypot(*np.diff(f, axis=0).T))]; loops = [[], []]
    ang = lambda p, c=(0, 0): np.arctan2(p[1] - c[1], p[0] - c[0]); near = lambda b, a0: a0 + (b - a0 + np.pi) % (2 * np.pi) - np.pi
    for k in range(z):
        t = k * pitch; R = lambda p, m=1: np.stack([m * p[..., 0] * np.cos(t) + p[..., 1] * np.sin(t), -m * p[..., 0] * np.sin(t) + p[..., 1] * np.cos(t)], -1); nxt = lambda p: np.stack([p[0] * np.cos(pitch) + p[1] * np.sin(pitch), -p[0] * np.sin(pitch) + p[1] * np.cos(pitch)])
        def side(mk, surf, sense, ends, out):
            """Face standing on one piece of the tooth outline."""
            c = [mk(h) for h in levels]; [L.append(e) for L, e in zip(loops, c)]; S.face(surf, sense, [[c[0], S.line(*[np.r_[ends[1], h] for h in levels]), c[1], S.line(*[np.r_[ends[0], h] for h in levels])]], np.r_[out, 0])
        l, r = R(P[i], -1), R(P[i]); a0 = ang(l); mid = R(np.array([0.0, 1.0])); side(lambda h: S.arc((0, 0), ring.r_root, a0, near(ang(r), a0), h), S.cylinder((0, 0), ring.r_root), sgn < 0, (l, r), -sgn * mid)
        for m in (1, -1):
            c = R(cen, m); u, v = R(P[i], m), R(P[j], m); a0 = ang(u, c); side(lambda h: S.arc(c, rho, a0, near(ang(v, c), a0), h), S.cylinder(c, rho), False, (u, v), c - R(a, m))
            F = R(f, m); sp = make_interp_spline(tf, F, 3); C = np.stack([np.c_[sp.c, np.full(len(sp.c), h)] for h in levels], 1); d = F[-1] - F[0]; nrm = np.array([d[1], -d[0]]); nrm = nrm * np.sign(nrm @ (mid * (F[0] @ mid) - F[0])); su = np.cross(np.r_[d, 0], [0, 0, levels[1] - levels[0]])[:2] @ nrm > 0
            side(lambda h: S.spline(np.c_[F, np.full(len(F), h)], tf), S.surface(C, sp.t, np.array([0., 0, 1, 1]), 3, 1), su, (F[0], F[-1]), nrm)
        l, r = R(P[-1]), R(nxt(P[-1] * [-1, 1])); a0 = ang(l); mid = R(np.array([np.sin(pitch / 2), np.cos(pitch / 2)])); side(lambda h: S.arc((0, 0), ring.r_tip, a0, near(ang(r), a0), h), S.cylinder((0, 0), ring.r_tip), sgn < 0, (l, r), -sgn * mid)
    ordered = []
    for L in loops:                                       # the pieces of the outline in the order in which they meet
        n = len(L) // z; o = [0, 1, 2, 5]; ordered.append([e for k in range(z) for e in (L[n * k + 4], L[n * k + 3], L[n * k], L[n * k + 1], L[n * k + 2], L[n * k + 5])])
    ringed = lambda r, h: [S.arc((0, 0), r, 0, np.pi, h), S.arc((0, 0), r, np.pi, 2 * np.pi, h)]; b, sh, fr, st, fa = (q[k] for k in ("back", "sh", "free", "step", "far"))
    order = lambda a, b: [a, b] if sgn > 0 else [b, a]    # the larger circle is the outer edge
    S.face(S.plane(fr), up(fr, fa)[2] > 0, order(ringed(b, fr), ordered[0]), up(fr, fa)); S.face(S.plane(fa), up(fa, fr)[2] > 0, order(ringed(b, fa), ringed(sh, fa)), up(fa, fr))
    beyond = sgn * (ring.r_tip - sh) > 0                  # the shoulder reaches past the tips, or stays behind the roots
    S.face(S.plane(st), (up(fr, fa)[2] > 0) == beyond, order(ordered[1], ringed(sh, st)) if beyond else order(ringed(sh, st), ordered[1]), up(fr, fa) * (1 if beyond else -1))
    for r, h0, h1, o in ((b, fr, fa, sgn), (sh, st, fa, -sgn)):
        for a0 in (0, np.pi): e = [np.array([r * np.cos(v), r * np.sin(v)]) for v in (a0, a0 + np.pi)]; S.face(S.cylinder((0, 0), r), o > 0, [[S.arc((0, 0), r, a0, a0 + np.pi, h0), S.line(np.r_[e[1], h0], np.r_[e[1], h1]), S.arc((0, 0), r, a0, a0 + np.pi, h1), S.line(np.r_[e[0], h0], np.r_[e[0], h1])]], o * np.array([np.cos(a0 + np.pi / 2), np.sin(a0 + np.pi / 2), 0]))
    return S.text(name, note)


def circle(a, b, c):
    A = 2 * np.array([b - a, c - a]); return np.linalg.solve(A, [b @ b - a @ a, c @ c - a @ a])


def displacement(run, scale=1.0):
    """u(pitch, theta, r, z): calculated displacement (radial, along the circle, axial) in mm at points of the pitch, theta from its left gap."""
    h, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); z = h["ring"]["teeth"]; rk = a["ranks"].astype(int); left = rk > np.roll(rk, -1); f = np.fft.rfft; n = a["cU"].shape[1]
    C = np.fft.irfft(f(a["cU"], axis=0) * f(left.astype(float))[:, None] + f(a["cM"], axis=0) * f((~left).astype(float))[:, None], n=z, axis=0); B = a["B"].astype(float)
    if "temper" in a: B = np.concatenate([B, a["temper"][None]]); C = np.c_[C, np.ones(z)]; n += 1
    p = a["p"].astype(float); rp = h["r_pitch"]; r = np.hypot(p[:, 0], p[:, 1]); th = np.arctan2(p[:, 0], p[:, 1]); lo, hi = np.c_[th * rp, r, p[:, 2]].min(0), np.c_[th * rp, r, p[:, 2]].max(0)
    B = np.moveaxis(B, 0, 1).reshape(len(p), -1); X = np.c_[th * rp, r, p[:, 2]]; lin = LinearNDInterpolator(X, B); tree = cKDTree(X)

    def shapes(theta, r, z_):
        q = np.clip(np.stack([np.asarray(theta) * rp, r, z_], -1).reshape(-1, 3), lo + 1e-6, hi - 1e-6); v = lin(q); bad = np.isnan(v[:, 0])
        if bad.any(): d, i = tree.query(q[bad], 4); w = 1 / (d + 1e-9); v[bad] = (B[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1)
        return v.reshape(*np.shape(theta), n, 3)
    return shapes, C * scale


def after_hardening(run, name, note=UNCAL, scale=1.0, n=(8, 7, 9, 6, 5)):
    """Solid with the calculated shape. scale > 1 draws the distortion larger than it is.
    n: points on the fillet and on the flank, on the tip, along the tooth, across the faces, along the shoulder. The outline is met within 0.005 mm."""
    import gear
    ring = gear.build(gear.dims(run["case"]))
    if fields.is_sector(ring): return sector_hardened(run, ring, name, note, scale, n[:4])
    S = Step(); q = parts(ring); P, s, i, j, _ = profile(ring); z = ring.teeth; pitch = 2 * np.pi / z; sgn = q["s"]; shapes, C = displacement(run, scale); ns, nt, nz, nr, nh = n
    k = np.r_[0, np.linspace(s[i], s[j], ns + 1), s[j] + (s[-1] - s[j]) * np.linspace(0, 1, ns + 1)[1:] ** 1.6]; p = np.c_[np.interp(k, s, P[:, 0]), np.interp(k, s, P[:, 1])]; th, r = np.arctan2(p[:, 0], p[:, 1]), np.hypot(p[:, 0], p[:, 1]); tt = np.linspace(th[-1], pitch - th[-1], nt)
    # nominal lines across one pitch: from the left gap centre to the tip corner, the tip, and from the next corner to the next gap centre
    SEG = [(th, r), (tt, np.full(nt, ring.r_tip)), (pitch - th[::-1], r[::-1])]; par = [np.r_[-k[::-1], k[1:]], np.linspace(0, 1, nt)]; b, sh, fr, st, fa = (q[v] for v in ("back", "sh", "free", "step", "far")); L = lambda a, b, m: np.linspace(0, 1, m) * (b - a) + a
    def grids(t_, r_):
        """Six faces over one line: angle, radius and height of their points, first along the line, then across."""
        m = len(t_); T = lambda c: np.repeat(t_[:, None], c, 1); R = lambda a, b_, c: a[:, None] + (b_ - a)[:, None] * np.linspace(0, 1, c); Z = lambda h, c: np.full((m, c), h); o = np.ones(m)
        return [(T(nz), np.repeat(r_[:, None], nz, 1), np.tile(L(fr, st, nz), (m, 1))), (T(nr), R(r_, b * o, nr), Z(fr, nr)), (T(nz), np.full((m, nz), b), np.tile(L(fr, fa, nz), (m, 1))), (T(nr), R(b * o, sh * o, nr), Z(fa, nr)), (T(nh), np.full((m, nh), sh), np.tile(L(fa, st, nh), (m, 1))), (T(nr), R(sh * o, r_, nr), Z(st, nr))]
    G = [grids(*v) for v in SEG]; V = [[shapes(*g) for g in q_] for q_ in G]
    def moved(seg, face, kp):
        t_, r_, z_ = G[seg][face]; u = np.einsum("...rc,r->...c", V[seg][face], C[kp % z]); a = t_ + kp * pitch + u[..., 1] / r_; e = r_ + u[..., 0]; return np.stack([e * np.sin(a), e * np.cos(a), z_ + u[..., 2]], -1)
    for kp in range(z):
        for face in range(6):
            left, right = moved(2, face, kp - 1), moved(0, face, kp); gap = np.concatenate([left[:-1], (left[-1:] + right[:1]) / 2, right[1:]]); tip = moved(1, face, kp); tip[0], tip[-1] = right[-1], moved(2, face, kp)[0]
            for Q, t_ in ((gap, par[0]), (tip, par[1])):
                w = np.linspace(0, 1, Q.shape[1]); a, c = Q.shape[0] // 2, Q.shape[1] // 2; nrm = np.cross(Q[a + 1, c] - Q[a - 1, c], Q[a, c + 1] - Q[a, c - 1]); m = (kp + (.5 if t_ is par[1] else 0)) * pitch; rad = np.array([np.sin(m), np.cos(m), 0]); up = np.array([0, 0, np.sign(fr - fa)]); out = (-sgn * rad, up, sgn * rad, -up, -sgn * rad, up * (1 if sgn * (ring.r_tip - sh) > 0 else -1))[face]
                A = make_interp_spline(t_, Q, 3); M = make_interp_spline(w, np.moveaxis(A.c, 1, 0), 3); S.face(S.surface(np.moveaxis(M.c, 0, 1), A.t, M.t), nrm @ out > 0, [[S.spline(Q[:, 0], t_), S.spline(Q[-1], w), S.spline(Q[:, -1], t_), S.spline(Q[0], w)]], out)
    return S.text(name, note)


def sector_entered(ring, name, note=""):
    """Sector gear as entered: cylinders, planes and splines; the two ends are plane radial cuts."""
    S = Step(); P, _, i, j, rho = profile(ring); n, H = ring.arc_teeth, ring.height; pitch = 2 * np.pi / ring.teeth; sgn = 1 if ring.internal else -1; w = n * pitch / 2 + ring.end_length / ring.r_pitch; levels = (0.0, H); loops = [[], []]
    f = P[j:]; f = f[np.linspace(0, len(f) - 1, 14).round().astype(int)]; a = P[i + (j - i) // 2]; cen = circle(P[i], a, P[j]); tf = np.r_[0, np.cumsum(np.hypot(*np.diff(f, axis=0).T))]
    ang = lambda p, c=(0, 0): np.arctan2(p[1] - c[1], p[0] - c[0]); near = lambda b, a0: a0 + (b - a0 + np.pi) % (2 * np.pi) - np.pi; at = lambda q, t: np.array([q * np.sin(t), q * np.cos(t)])

    def side(mk, surf, sense, ends, out):
        """Face standing on one piece of the outline; the pieces come in order, clockwise."""
        c = [mk(h) for h in levels]; [L.append(e) for L, e in zip(loops, c)]; S.face(surf, sense, [[c[0], S.line(*[np.r_[ends[1], h] for h in levels]), c[1], S.line(*[np.r_[ends[0], h] for h in levels])]], np.r_[out, 0])

    def round_(q, u, v, outward):
        """Part of the circle q about the axis, from u to v; outward: +1 if the steel lies inside it."""
        a0 = ang(u); m = (u + v) / 2; m = m / np.hypot(*m); side(lambda h: S.arc((0, 0), q, a0, near(ang(v), a0), h), S.cylinder((0, 0), q), outward > 0, (u, v), outward * m)

    def half(t, m):
        """Fillet and flank on one side (m = 1: clockwise) of the gap at angle t."""
        R = lambda p: np.stack([m * p[..., 0] * np.cos(t) + p[..., 1] * np.sin(t), -m * p[..., 0] * np.sin(t) + p[..., 1] * np.cos(t)], -1); mid = at(1, t); c = R(cen); u, v = R(P[i]), R(P[j]); a0 = ang(u, c); F = R(f); sp = make_interp_spline(tf, F, 3); C = np.stack([np.c_[sp.c, np.full(len(sp.c), h)] for h in levels], 1); d = F[-1] - F[0]; nrm = np.array([d[1], -d[0]]); nrm = nrm * np.sign(nrm @ (mid * (F[0] @ mid) - F[0])); su = np.cross(np.r_[d, 0], [0, 0, H])[:2] @ nrm > 0
        fillet = lambda: side(lambda h: S.arc(c, rho, a0, near(ang(v, c), a0), h), S.cylinder(c, rho), False, (u, v), c - R(a)); flank = lambda: side(lambda h: S.spline(np.c_[F, np.full(len(F), h)], tf), S.surface(C, sp.t, np.array([0., 0, 1, 1]), 3, 1), su, (F[0], F[-1]), nrm)
        return (fillet, flank) if m > 0 else (flank, fillet), R(P[i]), R(P[-1])
    last = at(ring.r_tip, -w) if ring.end_length else None
    for g in range(n + 1):
        t = (g - n / 2) * pitch; lo = hi = at(ring.r_root, t)
        if g > 0 or ring.end_length: todo, lo, tip = half(t, -1); round_(ring.r_tip, last, tip, -sgn); [q() for q in todo]
        rest = None
        if g < n or ring.end_length: rest, hi, last = half(t, 1)
        round_(ring.r_root, lo, hi, -sgn)
        if rest: [q() for q in rest]
    if ring.end_length: round_(ring.r_tip, last, at(ring.r_tip, w), -sgn)
    back = [S.arc((0, 0), ring.r_back, np.pi / 2 - w, np.pi / 2 + w, h) for h in levels] if w < 1.5 else None
    if back: arcs = [[b] for b in back]; pieces = [(np.pi / 2 - w, np.pi / 2 + w)]
    else: pieces = [(np.pi / 2 - w, np.pi / 2), (np.pi / 2, np.pi / 2 + w)]; arcs = [[S.arc((0, 0), ring.r_back, u, v, h) for u, v in pieces] for h in levels]
    for k, (u, v) in enumerate(pieces): e = [ring.r_back * np.array([np.cos(q), np.sin(q)]) for q in (u, v)]; m = np.array([np.cos((u + v) / 2), np.sin((u + v) / 2), 0]); S.face(S.cylinder((0, 0), ring.r_back), sgn > 0, [[arcs[0][k], S.line(np.r_[e[1], 0], np.r_[e[1], H]), arcs[1][k], S.line(np.r_[e[0], 0], np.r_[e[0], H])]], sgn * m)
    first = ring.r_tip if ring.end_length else ring.r_root; cut = lambda t, h: S.line(np.r_[at(first, t), h], np.r_[at(ring.r_back, t), h])
    for v in (-1, 1):
        t = v * w; out = v * np.array([np.cos(t), -np.sin(t), 0]); o = np.r_[at(ring.r_back, t), 0]; ax = np.r_[at(1, t), 0]; pl = S.add(f"PLANE('',#{S.frame(o, tuple(out), tuple(ax))})"); S.face(pl, True, [[cut(t, 0.0), S.line(np.r_[at(ring.r_back, t), 0], np.r_[at(ring.r_back, t), H]), cut(t, H), S.line(np.r_[at(first, t), 0], np.r_[at(first, t), H])]], out)
    for k, h in enumerate(levels): S.face(S.plane(h), k == 1, [[*loops[k], cut(w, h), *arcs[k], cut(-w, h)]], (0, 0, 1 if k else -1))
    return S.text(name, note)


def sector_displacement(run, scale=1.0):
    """u(piece, theta, r, z) in mm (radial, along the circle, axial). piece: pitch number, -1 the first end, n the last one. theta counts from the first tooth gap."""
    h, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); n, n0, rp = h["sector"]["teeth"], h["info"]["nodes"], h["r_pitch"]; al = 2 * np.pi / h["ring"]["teeth"]; p = a["p"].astype(float); B = a["B"].astype(float); C = a["cP"].astype(float); made = {}

    def field(key):
        if key not in made:
            i = np.arange(n0) if key == 0 else np.unique(a["hex"][a["cend"] == key]); q = p[i]; X = np.c_[np.arctan2(q[:, 0], q[:, 1]) * rp, np.hypot(q[:, 0], q[:, 1]), q[:, 2]]
            if key == 2: X[:, 0] = (X[:, 0] + (0 if n * al < np.pi - .5 else 2 * np.pi * rp * (X[:, 0] < 0)))
            V = np.moveaxis(B[:, i], 0, 1).reshape(len(i), -1); made[key] = (LinearNDInterpolator(X, V), cKDTree(X), V, X.min(0), X.max(0))
        return made[key]

    def u(piece, th, r, z_):
        key = 1 if piece < 0 else 2 if piece >= n else 0; lin, tree, V, lo, hi = field(key); q = np.clip(np.stack([(np.asarray(th) - (piece * al if key == 0 else 0)) * rp, r, z_], -1).reshape(-1, 3), lo + 1e-6, hi - 1e-6); v = lin(q); bad = np.isnan(v[:, 0])
        if bad.any(): d, i = tree.query(q[bad], 4); w = 1 / (d + 1e-9); v[bad] = (V[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1)
        return np.einsum("...rc,r->...c", v.reshape(*np.shape(th), -1, 3), C[n if key else piece]) * scale
    return u


def sector_hardened(run, ring, name, note, scale, n):
    """Sector gear with its calculated shape: panels along the outline, each with the tooth surface, both faces and the back, and the two cut faces."""
    S = Step(); P, s, i, j, _ = profile(ring); N, H = ring.arc_teeth, ring.height; al = 2 * np.pi / ring.teeth; sgn = 1 if ring.internal else -1; u = sector_displacement(run, scale); ns, nt, nz, nr = n; end = ring.end_length / ring.r_pitch
    k = np.r_[0, s[i] / 2, np.linspace(s[i], s[j], ns + 1), s[j] + (s[-1] - s[j]) * np.linspace(0, 1, ns + 1)[1:] ** 1.6]; p = np.c_[np.interp(k, s, P[:, 0]), np.interp(k, s, P[:, 1])]; th, r = np.arctan2(p[:, 0], p[:, 1]), np.hypot(p[:, 0], p[:, 1]); tip = lambda a, b, m: (np.linspace(a, b, m), np.full(m, ring.r_tip)); ne = max(5, int(np.ceil(end * ring.r_pitch / 8)))
    panels = [([(-1, *tip(-end, -th[-1], ne))], None)] if end else []; first = ring.r_tip if end else ring.r_root
    for g in range(N + 1):
        c = []
        if g or end: c.append((g - 1, g * al - th[::-1], r[::-1]))
        if g < N or end: c.append((g, g * al + th, r))
        panels.append((c, np.r_[-k[::-1], k[1:]] if len(c) == 2 else k if g == 0 else -k[::-1]))
        if g < N: panels.append(([(g, *tip(g * al + th[-1], (g + 1) * al - th[-1], nt))], None))
    if end: panels.append(([(N, *tip(N * al + th[-1], N * al + end, ne))], None))
    W = lambda m: np.linspace(0, 1, m); b = ring.r_back

    def place(piece, t, q, z_): d = u(piece, t, q, z_); a = t - N * al / 2 + d[..., 1] / q; e = q + d[..., 0]; return np.stack([e * np.sin(a), e * np.cos(a), z_ + d[..., 2]], -1)

    def grids(piece, t, q):
        m = len(t); T = lambda c: np.repeat(np.asarray(t, float)[:, None], c, 1); R = lambda c: q[:, None] + (b - q)[:, None] * W(c); Z = np.tile(H * W(nz), (m, 1)); full = lambda v, c: np.full((m, c), float(v))
        return [place(piece, T(nz), np.repeat(q[:, None], nz, 1), Z), place(piece, T(nr), R(nr), full(0, nr)), place(piece, T(nz), full(b, nz), Z), place(piece, T(nr), R(nr), full(H, nr))]

    def skin(Q, t_, out):
        w = W(Q.shape[1]); a, c = Q.shape[0] // 2, Q.shape[1] // 2; nrm = np.cross(Q[a + 1, c] - Q[a - 1, c], Q[a, c + 1] - Q[a, c - 1]); A = make_interp_spline(t_, Q, 3); M = make_interp_spline(w, np.moveaxis(A.c, 1, 0), 3)
        S.face(S.surface(np.moveaxis(M.c, 0, 1), A.t, M.t), nrm @ out > 0, [[S.spline(Q[:, 0], t_), S.spline(Q[-1], w), S.spline(Q[:, -1], t_), S.spline(Q[0], w)]], out)
    prev = None; start = None
    for parts_, t_ in panels:
        G = [grids(*c) for c in parts_]; F = G[0] if len(G) == 1 else [np.concatenate([x[:-1], (x[-1:] + y[:1]) / 2, y[1:]]) for x, y in zip(*G)]; t_ = W(len(F[0])) if t_ is None else t_
        if prev is not None:
            for x, y in zip(F, prev): x[0] = y[-1]
        start = start or F; prev = F; m = parts_[0][1][-1] - N * al / 2; rad = np.array([np.sin(m), np.cos(m), 0]); up = np.array([0, 0, -1.0])
        for Q, out in zip(F, (-sgn * rad, up, sgn * rad, -up)): skin(Q, t_, out)
    for v, F, piece, t in ((-1, [x[0] for x in start], -1 if end else 0, -end), (1, [x[-1] for x in prev], N if end else N - 1, N * al + end)):
        q = first + (b - first) * W(nr); Q = place(piece, np.full((nr, nz), t), np.repeat(q[:, None], nz, 1), np.tile(H * W(nz), (nr, 1))); Q[0], Q[-1], Q[:, 0], Q[:, -1] = F[0], F[2], F[1], F[3]; a = t - N * al / 2; skin(Q, W(nr), v * np.array([np.cos(a), -np.sin(a), 0]))
    return S.text(name, note)
