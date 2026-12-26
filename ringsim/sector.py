"""Sector gears: a separate arc-shaped part with teeth, free at both ends.

The part consists of the toothed pitches, all on the mesh of one tooth pitch, and of a smooth piece at each end that
starts in the middle of the end gap. Every piece is condensed exactly to its cut planes; the pieces are then joined in
pairs, equal pairs only once. The result is the exact elastic answer of the meshed part.

Tooth p = 0 .. arc_teeth - 1 lies between gaps p and p + 1; gap 0 is hardened first. Angles run clockwise
(x = r sin a, y = r cos a) and the middle of the part is at angle 0. Displacements are cylindrical: radial,
circumferential, axial.
"""
from types import SimpleNamespace
import numpy as np
from scipy.linalg import cho_factor, cho_solve
from .geometry import _sizes, build_mesh, quality_summary
from .mechanics import Factor, MechFEM
from .ring import Chain, face_area, lame, mirror_nodes, plane_nodes, rotation

FLIP = np.array([1.0, -1.0, 1.0])                                     # cylindrical components of a mirror image


def dofs(n): return (np.asarray(n)[:, None] * 3 + np.arange(3)).ravel()


def end_piece(gm, ring):
    """Smooth end after the last gap: from the middle of the gap (angle 0) to the cut face, solid up to the tip circle.
    Up to the middle of the first tooth it has the nodes and cells of the tooth pitch, so its hardened flank has the same mesh.
    Returns a mesh with `same`: node numbers of the tooth pitch for the shared nodes, and `edge`: nodes on the cut face at the gap."""
    i = gm.info; nc, n2, jr, jt = i["nc"], i["n2"], i["j_root"], i["j_tip"]; mid = i["nA"] + i["nT"] // 2; P = gm.p2d.reshape(-1, nc, 2)[:jt+1, :mid+1] * 1e3
    r, a = np.hypot(P[:, mid, 0], P[:, mid, 1]), np.arctan2(P[:, mid, 0], P[:, mid, 1]); L = (ring.end_angle - a.mean()) * r.max(); h = i["size_mm"]
    v = _sizes(L, h, 2.0 * h, 1.15)[1:] / L; ang = a[:, None] + (ring.end_angle - a)[:, None] * v; Q = np.stack([r[:, None] * np.sin(ang), r[:, None] * np.cos(ang)], -1)
    G = np.concatenate([P, Q], 1); mc = G.shape[1]; key = gm.layer * n2 + gm.node2d; cell = key[gm.t[0]]; lay, row, col = cell // n2, cell % n2 // nc, cell % n2 % nc
    there = np.zeros((len(gm.z) - 1, jt, mc - 1), bool); there[lay[col < mid], row[col < mid], col[col < mid]] = True; there[:, :, mid:] = True
    K, R, C = np.where(there); off = np.array([0, 1, mc + 1, mc]); q = G[[0, 1, 1, 0], [0, 0, 1, 1]]      # orientation as in build_mesh
    A = (q[2, 0]-q[0, 0])*(q[3, 1]-q[1, 1]) - (q[3, 0]-q[1, 0])*(q[2, 1]-q[0, 1]); off = np.array([0, 1, mc + 1, mc]) if A > 0 else np.array([0, mc, mc + 1, 1])
    m2 = G.shape[0] * mc; lo = K * m2 + R * mc + C + off[:, None]; hi = lo + m2; t = np.stack([lo[0], hi[0], lo[3], lo[1], hi[3], hi[1], lo[2], hi[2]])
    used, t = np.unique(t, return_inverse=True); t = t.reshape(8, -1); l, rc = used // m2, used % m2; row, col = rc // mc, rc % mc
    p = np.vstack([G.reshape(-1, 2)[rc].T * 1e-3, gm.z[l]]); s = col <= mid; same = -np.ones(len(used), int)
    where = -np.ones((len(gm.z), n2), int); where[gm.layer, gm.node2d] = np.arange(gm.p.shape[1]); same[s] = where[l[s], row[s] * nc + col[s]]; assert same[s].min() >= 0
    e = np.where(col == 0)[0]; e = e[np.lexsort((row[e], l[e]))]; f = np.where(col == mc - 1)[0]
    return SimpleNamespace(p=p, t=t, layer=l, row=row, col=col, z=gm.z, same=same, edge=e, face=f, info=dict(nc=mc, j_root=jr, j_tip=jt, quality=quality_summary(p * 1e3, t)))


def piece_stiffness(p, t, springs=None):
    """Elastic stiffness of one piece in cylindrical components. springs: (axial, in-plane) stiffness per area of the upper face, N/m3."""
    fem = MechFEM(p, t); Kb, G = lame(); K = fem.stiffness(np.full(fem.ne, Kb), np.full((8, fem.ne), 2 * G)); Q = rotation(p); K = (Q @ K @ Q.T).tocsr()
    if springs and any(springs):
        import scipy.sparse as sp
        a = face_area(SimpleNamespace(p=p, t=t), 0.0); K = (K + sp.diags(np.outer(a, [springs[1], springs[1], springs[0]]).ravel())).tocsr()
    return (0.5 * (K + K.T)).tocsr()


class Leaf:
    """One piece condensed to the unknowns it shares with its neighbours (left cut plane, then right)."""
    def __init__(self, K, p, left, right, chunk=384):
        self.K, self.p, self.r = K, p, right; self.edge = np.concatenate([dofs(left), dofs(right)]).astype(int); self.nl = 3 * len(left); self.F = None
        self.ins = np.setdiff1d(np.arange(K.shape[0]), self.edge); self.Kie = K[self.ins][:, self.edge].tocsc(); m = len(self.edge); S = K[self.edge][:, self.edge].toarray(); self.open()
        for a in range(0, m, chunk):
            S[:, a:a+chunk] -= self.Kie.T @ self.F.solve(self.Kie[:, a:a+chunk].toarray()).reshape(len(self.ins), -1)
        self.S = 0.5 * (S + S.T); self.close()

    def open(self):
        if self.F is None: self.F = Factor(self.K[self.ins][:, self.ins])

    def close(self):
        if self.F is not None: self.F.free(); self.F = None

    def reduced(self, f):
        """The force f (n, 3) as seen from the cut planes."""
        f = f.ravel(); self.open(); return f[self.edge] - self.Kie.T @ self.F.solve(f[self.ins]).reshape(-1)

    def recover(self, edge, f=None):
        """Displacement (n, 3) for given motion of the cut planes and the force f inside."""
        self.open(); b = -(self.Kie @ edge); b = b if f is None else b + f.ravel()[self.ins]
        u = np.empty(self.K.shape[0]); u[self.edge] = edge; u[self.ins] = self.F.solve(b).reshape(-1); return u.reshape(-1, 3)


class Mirrored:
    """The mirror image of an end piece: the same matrices with the circumferential direction reversed, joined on its right."""
    def __init__(self, leaf):
        self.leaf = leaf; self.nl = 0; f = np.tile(FLIP, len(leaf.S) // 3); self.S = leaf.S * f * f[:, None]; self.r = leaf.edge[::3] // 3; self.p = leaf.p * np.array([[-1], [1], [1]])
        self.f = f

    def reduced(self, f): return self.f * self.leaf.reduced(f * FLIP)
    def recover(self, edge, f=None): return self.leaf.recover(self.f * edge, None if f is None else f * FLIP) * FLIP
    def close(self): self.leaf.close()


def rigid(p, nodes):
    """Rigid motions of some nodes in cylindrical components, orthonormal."""
    x, y, z = p[:, nodes]; o, e = 0*x, 0*x + 1
    M = np.stack([np.stack(q, 1) for q in ((e, o, o), (o, e, o), (o, o, e), (o, -z, y), (z, o, -x), (-y, x, o))], -1)
    return np.linalg.qr(rotation(np.stack([x, y, z])) @ M.reshape(-1, 6))[0]


class Join:
    """Two pieces with their shared cut plane eliminated. hold: the joint also carries the rigid motion of a part that nothing else holds."""
    def __init__(self, a, b, hold=None):
        self.a, self.b, self.nl = a, b, a.nl; i, j = a.nl, b.nl; A = a.S[i:, i:] + b.S[:j, :j]
        if hold is not None: A = A + np.diag(A).mean() * (hold @ hold.T)
        self.A = cho_factor(A, lower=True); self.B = np.hstack([a.S[i:, :i], b.S[:j, j:]]); self.X = cho_solve(self.A, self.B) if self.B.size else self.B
        m = i + len(b.S) - j; S = np.zeros((m, m)); S[:i, :i] = a.S[:i, :i]; S[i:, i:] = b.S[j:, j:]; S -= self.B.T @ self.X; self.S = 0.5 * (S + S.T)

    def up(self, ga, gb):
        i, j = self.a.nl, self.b.nl; y = cho_solve(self.A, ga[i:] + gb[:j]); return np.concatenate([ga[:i], gb[j:]]) - self.B.T @ y, y

    def down(self, u, y):
        s = y - self.X @ u; i = self.a.nl; return np.concatenate([u[:i], s]), np.concatenate([s, u[i:]])


class Row:
    """A row of condensed pieces. whole: free at both ends; otherwise it still has a cut plane on its left."""
    def __init__(self, pieces, whole=True):
        self.pieces, self.made = pieces, {}; runs, i = [], 0
        while i < len(pieces):
            j = i
            while j < len(pieces) and pieces[j] is pieces[i]: j += 1
            runs.append((i, j)); i = j
        if whole:                                                         # the joint in the middle takes the rigid motion
            n = len(pieces) // 2; a, b = self._runs([(a, min(b, n)) for a, b in runs if a < n]), self._runs([(max(a, n), b) for a, b in runs if b > n])
            self.tree = (Join(a[0], b[0], rigid(pieces[n-1].p, pieces[n-1].r)), a, b)
        else: self.tree = self._runs(runs)
        self.S = self.tree[0].S

    def _join(self, a, b):
        k = (id(a[0]), id(b[0]))
        if k not in self.made: self.made[k] = Join(a[0], b[0])
        return self.made[k], a, b

    def _run(self, a, b):
        if b - a == 1: return self.pieces[a], a
        k = 1 << ((b - a - 1).bit_length() - 1); return self._join(self._run(a, a + k), self._run(a + k, b))

    def _runs(self, runs):
        t = self._run(*runs[0])
        for r in runs[1:]: t = self._join(t, self._run(*r))
        return t

    def solve(self, g):
        """g: for every piece its reduced forces (m, k) or None. Returns the motion of every piece's cut planes (m, k)."""
        k = next(q.shape[1] for q in g if q is not None); out, ys = [None] * len(self.pieces), {}
        def up(t):
            if len(t) == 2: return np.zeros((len(t[0].S), k)) if g[t[1]] is None else g[t[1]]
            v, y = t[0].up(up(t[1]), up(t[2])); ys[id(t)] = y; return v
        def down(t, u):
            if len(t) == 2: out[t[1]] = u; return
            a, b = t[0].down(u, ys[id(t)]); down(t[1], a); down(t[2], b)
        up(self.tree); down(self.tree, np.zeros((0, k))); return out


def pieces(gm, ring, n, left_end=True, springs=None):
    """End piece, n toothed pitches, end piece as condensed leaves, and the mesh of the end piece (None when the part is cut in the gap)."""
    K = piece_stiffness(gm.p, gm.t, springs); L, R = plane_nodes(gm); no = L[:0]; end = None
    if ring.end_length:
        end = end_piece(gm, ring); E = Leaf(piece_stiffness(end.p, end.t, springs), end.p, end.edge, no); T = Leaf(K, gm.p, L, R) if n else None
        return ([Mirrored(E)] if left_end else []) + [T] * n + [E], end
    if n == 0: return [], None
    T = Leaf(K, gm.p, L, R) if n > (2 if left_end else 1) else None; first = [Leaf(K, gm.p, no, R)] if left_end else []
    return first + [T] * (n - 1 - len(first)) + [Leaf(K, gm.p, L, no)], None


def gap_ranks(order, N):
    """Time rank of the N + 1 gaps of a sector."""
    n = N + 1; seq = np.arange(n) if order == "sequential" else np.concatenate([np.arange(0, n, 2), np.arange(1, n, 2)]); r = np.empty(n, int); r[seq] = np.arange(n); return r


class SectorPart:
    """The free part on the mesh of the tooth gap. Takes the place of CyclicRing for sector gears."""
    def __init__(self, gm, ring):
        self.gm, self.ring, self.N = gm, ring, ring.arc_teeth; self.pieces, self.end = pieces(gm, ring, self.N); self.first = 1 if self.end else 0
        self.row = Row(self.pieces); self.Q = rotation(gm.p); self.m = mirror_nodes(gm); nc = gm.info["nc"]
        c = gm.node2d[gm.t].astype(int) % nc; self.left = c.max(0) <= (nc - 1) // 2                  # cells of the left half of the tooth pitch

    def mirror(self, f): g = f[self.m].copy(); g[:, 1] *= -1; return g

    def on_end(self, f):
        """Forces (n, 3) on the left half of the tooth pitch, moved to the end piece on the right."""
        s = self.end.same; ok = s >= 0; g = np.zeros((len(s), 3)); g[ok] = f[s[ok]]; rest = np.ones(len(f), bool); rest[s[ok]] = False; assert not np.any(f[rest]); return g

    def loads(self, two, one, order):
        """Force on every piece. two: of a finished pitch whose left gap was second; one: of the left half of a pitch with only its
        left gap hardened, which is what an end piece has. Both on the tooth pitch."""
        r = gap_ranks(order, self.N); m = self.mirror(two); f = [two if r[p] > r[p+1] else m for p in range(self.N)]
        if self.end: e = self.on_end(one); f = [e * FLIP] + f + [e]
        return f

    def _by_leaf(self):
        """Pieces ordered so that only one matrix factor is held at a time."""
        ids = {}; [ids.setdefault(id(getattr(q, "leaf", q)), []).append(i) for i, q in enumerate(self.pieces)]
        for v in ids.values():
            yield from v
            self.pieces[v[0]].close()

    def _reduce(self, f):
        g, made = [None] * len(f), {}
        for i in self._by_leaf():
            k = (id(self.pieces[i]), id(f[i])); made[k] = made[k] if k in made else self.pieces[i].reduced(f[i]); g[i] = made[k]
        return g

    def displacement(self, f):
        """f: force (n, 3) on every piece. Returns the displacement (arc_teeth, n, 3) of the toothed pitches and a list for the two ends."""
        e = self.row.solve([q[:, None] for q in self._reduce(f)]); u = [None] * len(f)
        for i in self._by_leaf(): u[i] = self.pieces[i].recover(e[i][:, 0], f[i])
        return np.stack(u[self.first:self.first + self.N]), ([u[0], u[-1]] if self.end else [])

    def earlier(self, two, one, order):
        """Mean elastic displacement (2, n, 3) of a toothed pitch caused by the gaps hardened before its first gap and before its
        second, in the frame of the first gap (on the left). As distortion.earlier_gap_displacement: the pieces next door are
        left out, and a pitch with one of its gaps finished counts half."""
        N, r, c = self.N, gap_ranks(order, self.N), self.first; own = np.sort(np.stack([r[:-1], r[1:]]), axis=0); second = r[:-1] > r[1:]
        g = self._reduce(self.loads(two, one, order)); W = np.zeros((len(g), 2 * N))
        for p in range(N):
            for m in (0, 1):
                w = 0.5 * (own < own[m, p]).sum(0); w[max(p - 1, 0):p + 2] = 0; W[c:c + N, 2*p + m] = w
                if c: W[0, 2*p + m], W[-1, 2*p + m] = float(p > 0 and r[0] < own[m, p]), float(p < N - 1 and r[N] < own[m, p])
        out = np.zeros((2, self.gm.p.shape[1], 3))
        if not W.any(): return out
        e = self.row.solve([np.outer(q, w) for q, w in zip(g, W)])
        for i in self._by_leaf():
            p = i - c
            if 0 <= p < N: made = [self.pieces[i].recover(e[i][:, 2*p + m]) / N for m in (0, 1)]; out += np.stack([self.mirror(q) for q in made] if second[p] else made)
        return out

    def angles(self):
        """Angle (rad) by which every toothed pitch is turned: that of its left gap."""
        return (np.arange(self.N) - self.N / 2) * 2 * np.pi / self.ring.teeth


def _mirror_order():
    """Corner order that keeps a mirrored cell right-handed: swap the two ends along the second local axis."""
    return [2, 4, 0, 6, 1, 7, 3, 5]


def end_meshes(ring, gm, end=None):
    """The two smooth ends, left then right, in their final position: nodes (n, 3) mm and cells (ne, 8) in the solver's
    corner order. Empty when the part is cut through the middle of its end gaps."""
    if not ring.end_length: return []
    end = end or end_piece(gm, ring); p = end.p * 1e3; b = ring.arc_teeth * np.pi / ring.teeth; c, s = np.cos(b), np.sin(b); q = np.stack([p[0]*c + p[1]*s, p[1]*c - p[0]*s, p[2]], 1)
    return [dict(nodes=q * np.array([-1, 1, 1]), cells=end.t[_mirror_order()].T), dict(nodes=q, cells=end.t.T)]


class SectorChain(Chain):
    """What resists a gap in the middle of the part: everything to its right as far as the free end, on a coarser mesh."""
    def __init__(self, ring, h=3.0, springs=None):
        self.ring = ring; self.gm = build_mesh(ring, h=h); self.L, self.R = plane_nodes(self.gm); q, _ = pieces(self.gm, ring, max(ring.arc_teeth // 2 - 1, 0), left_end=False, springs=springs)
        self.end = Row(q, whole=False).S if q else np.zeros((3 * len(self.L),) * 2)

    def symmetric(self, n): return self.end
