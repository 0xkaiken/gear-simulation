"""Elastic model of the whole ring.

One tooth pitch is repeated around the ring. Two uses:
* chain_stiffness: how strongly the rest of the ring resists the sector that is being
  hardened (repeated condensation of a coarser sector mesh).
* CyclicRing: exact response of the full 360 degree ring to loads in any of its pitches,
  by discrete Fourier transform around the circumference.
Bolt holes are not meshed: their effect is a lower stiffness of the flange band they sit in.
"""
import numpy as np
import scipy.sparse as sp
from .geometry import build_mesh
from .mechanics import Factor, MechFEM

E_RT, NU_RT = 210e9, 0.29


def lame(E=E_RT, nu=NU_RT): return E / (3 * (1 - 2*nu)), E / (2 * (1 + nu))   # bulk, shear


def plane_nodes(gm):
    """Node numbers on the left and right cut planes, matched pairwise."""
    nc = gm.info["nc"]; col, row = gm.node2d % nc, gm.node2d // nc
    L, R = np.where(col == 0)[0], np.where(col == nc - 1)[0]
    L = L[np.lexsort((row[L], gm.layer[L]))]; R = R[np.lexsort((row[R], gm.layer[R]))]
    assert np.array_equal(row[L], row[R]) and np.array_equal(gm.layer[L], gm.layer[R])
    return L, R


def rotation(p):
    """Sparse Q with cylindrical (r, theta, z) components = Q @ cartesian; x = r sin, y = r cos."""
    th = np.arctan2(p[0], p[1]); s, c = np.sin(th), np.cos(th); n = len(th); i = np.arange(n) * 3
    r = np.concatenate([i, i, i+1, i+1, i+2]); k = np.concatenate([i, i+1, i, i+1, i+2])
    return sp.csr_matrix((np.concatenate([s, c, c, -s, np.ones(n)]), (r, k)), shape=(3*n, 3*n))


def mirror_nodes(gm):
    """Node number of each node's mirror image about the tooth centre line."""
    nc = gm.info["nc"]; col, row = gm.node2d % nc, gm.node2d // nc
    full = -np.ones((len(gm.z), gm.info["n2"]), int); full[gm.layer, gm.node2d] = np.arange(gm.p.shape[1])
    m = full[gm.layer, row * nc + nc - 1 - col]
    assert m.min() >= 0
    return m


def hole_factor(ring, gm, holes, hole_d):
    """Stiffness factor per element: solid share of the flange band around the bolt circle."""
    f = np.ones(gm.t.shape[1])
    if holes <= 0:
        return f
    c = gm.p[:, gm.t].mean(1) * 1e3; r = np.hypot(c[0], c[1])
    rb = (ring.Li if ring.internal else ring.Le) / 2
    zf = (ring.height - ring.flange, ring.height) if ring.internal else (0.0, ring.flange)
    band = (abs(r - rb) < hole_d) & (c[2] > zf[0]) & (c[2] < zf[1])
    if band.any():
        share = holes * np.pi / 4 * hole_d**2 / (2 * np.pi * rb * 2 * hole_d)   # hole area in the band
        f[band] = max(1 - 3 * share, 0.05)              # plate with few round holes: E falls by 3 x area share
    return f


def sector_stiffness(gm, fem, ring, fixture=None, holes=0, hole_d=14.0):
    """Elastic stiffness of one pitch, with fixture springs on the drawing's upper face.
    fixture: axial spring stiffness per ring [N/m], or None."""
    Kb, G = lame(); f = hole_factor(ring, gm, holes, hole_d)
    K = fem.stiffness(np.full(fem.ne, Kb) * f, np.tile(2 * G * f, (8, 1))).tocsr()
    if fixture:
        K = K + fixture_springs(gm, ring, fixture)
    return K


def fixture_springs(gm, ring, k_total):
    """Axial springs spread evenly over the face z = 0."""
    a = face_area(gm, 0.0); d = np.zeros(3 * len(a)); d[2::3] = a / a.sum() * k_total / ring.teeth
    return sp.diags(d).tocsr()


def face_area(gm, z):
    n = gm.p.shape[1]; a = np.zeros(n)
    for f in ([0, 2, 6, 3], [1, 4, 7, 5]):
        q = gm.t[f]; on = np.all(np.abs(gm.p[2][q] - z) < 1e-9, 0); q = q[:, on]
        if q.size:
            X = gm.p[:2, q]; A = 0.5 * np.abs((X[0, 2]-X[0, 0])*(X[1, 3]-X[1, 1]) - (X[0, 3]-X[0, 1])*(X[1, 2]-X[1, 0]))
            for k in q:
                np.add.at(a, k, A / 4)
    return a


def condense(K, keep):
    """Schur complement of K on the unknowns `keep` (dense)."""
    n = K.shape[0]; ins = np.setdiff1d(np.arange(n), keep); K = K.tocsr()
    F = Factor(K[ins][:, ins]); B = K[ins][:, keep].toarray(); X = F.solve(B); F.free()
    S = K[keep][:, keep].toarray() - B.T @ X
    return 0.5 * (S + S.T)


def join(S1, S2):
    """Two pieces in a row, each with (left, right) unknowns; the shared face is eliminated."""
    m = len(S1) // 2; A = S1[m:, m:] + S2[:m, :m]
    B = np.hstack([S1[m:, :m], S2[:m, m:]])
    S = np.zeros_like(S1); S[:m, :m] = S1[:m, :m]; S[m:, m:] = S2[m:, m:]
    S = S - B.T @ np.linalg.solve(A, B)
    return 0.5 * (S + S.T)


class Chain:
    """Stiffness of a run of pitches seen from its two end faces (cylindrical components)."""
    def __init__(self, ring, h=3.0, **kw):
        self.ring = ring; self.gm = build_mesh(ring, h=h); fem = MechFEM(self.gm.p, self.gm.t)
        Q = rotation(self.gm.p); K = (Q @ sector_stiffness(self.gm, fem, ring, **kw) @ Q.T).tocsr()
        self.L, self.R = plane_nodes(self.gm); d = lambda n: (n[:, None] * 3 + np.arange(3)).ravel()
        self.one = condense(K, np.concatenate([d(self.L), d(self.R)]))
        self.cache = {}

    def pitches(self, n):
        if n not in self.cache:
            S, P, k = None, self.one, n
            while k:
                if k & 1:
                    S = P if S is None else join(S, P)
                k >>= 1
                if k:
                    P = join(P, P)
            self.cache[n] = S
        return self.cache[n]

    def symmetric(self, n):
        """Stiffness at the first face when the last face moves as its mirror image."""
        S = self.pitches(n); m = len(S) // 2; f = np.tile([1.0, -1.0, 1.0], m // 3)
        return S[:m, :m] + 0.5 * (S[:m, m:] * f + (S[:m, m:] * f).T)

    def interpolation(self, gm, nodes):
        """Weights of the chain's face nodes at the given nodes of a finer mesh (3 components each)."""
        nc = self.gm.info["nc"]; row = self.gm.node2d[self.L] // nc; lay = self.gm.layer[self.L]
        tab = -np.ones((len(self.gm.z), row.max() + 1), int); tab[lay, row] = np.arange(len(self.L))
        rr = np.zeros(row.max() + 1); rr[row] = np.hypot(*self.gm.p[:2, self.L])
        o = np.argsort(rr); r = np.hypot(*gm.p[:2, nodes]); z = gm.p[2, nodes]; Z = self.gm.z; I, J, V = [], [], []
        for q, (a, b) in enumerate(zip(r, z)):
            i = np.clip(np.searchsorted(rr[o], a) - 1, 0, len(o) - 2); best = None
            for k in (np.clip(np.searchsorted(Z, b) - 1, 0, len(Z) - 2), np.clip(np.searchsorted(Z, b), 0, len(Z) - 2)):
                for ii in (i, max(i - 1, 0), min(i + 1, len(o) - 2)):
                    n4 = [tab[k, o[ii]], tab[k, o[ii+1]], tab[k+1, o[ii]], tab[k+1, o[ii+1]]]
                    x = (a - rr[o[ii]]) / (rr[o[ii+1]] - rr[o[ii]]); y = (b - Z[k]) / (Z[k+1] - Z[k])
                    out = max(-x, x - 1, -y, y - 1, 0)
                    if min(n4) >= 0 and (best is None or out < best[0] - 1e-9):
                        best = (out, n4, [(1-x)*(1-y), x*(1-y), (1-x)*y, x*y])
            if best is None or best[0] > 1e-3:
                raise RuntimeError("Cut plane of the ring mesh does not cover the sector mesh.")
            I += [q] * 4; J += best[1]; V += best[2]
        W = sp.csr_matrix((V, (I, J)), shape=(len(nodes), len(self.L)))
        return sp.kron(W, sp.identity(3)).tocsr()


def plane_area(gm, nodes):
    """Area of the cut plane that belongs to each of its nodes."""
    pos = -np.ones(gm.p.shape[1], int); pos[nodes] = np.arange(len(nodes)); a = np.zeros(len(nodes))
    for f in ([0,1,4,2],[3,5,7,6],[0,1,5,3],[2,4,7,6]):
        q = pos[gm.t[f]]; q = q[:, np.all(q >= 0, 0)]
        if q.size:
            X = gm.p[:, nodes]; r = np.hypot(X[0], X[1]); z = X[2]
            A = 0.5 * np.abs((r[q[2]]-r[q[0]])*(z[q[3]]-z[q[1]]) - (r[q[3]]-r[q[1]])*(z[q[2]]-z[q[0]]))
            for k in q:
                np.add.at(a, k, A / 4)
    return a


def rest_of_ring(gm, chain, pitches, fine_side="right", symmetric=True, layer=1e-3):
    """Sparse stiffness of size 3n + m that ties a cut plane to the rest of the ring.
    The tie is a stiff elastic layer (`layer` thick) between the sector's nodes and the
    interpolated motion of the chain's end face. Unknowns of the chain are cylindrical."""
    n = gm.p.shape[1]; L, R = plane_nodes(gm); nodes = {"left": L, "right": R}[fine_side]
    S = chain.symmetric(pitches) if symmetric else None
    m = len(S); W = chain.interpolation(gm, nodes); Q = rotation(gm.p[:, nodes])
    if fine_side == "left":                                        # seen from the other end: theta changes sign
        W = W @ sp.diags(np.tile([1.0, -1.0, 1.0], m // 3))
    k = sp.diags(np.repeat(plane_area(gm, nodes), 3) * E_RT / layer)
    P = sp.csr_matrix((np.ones(3*len(nodes)), (np.arange(3*len(nodes)), (nodes[:, None]*3 + np.arange(3)).ravel())), shape=(3*len(nodes), 3*n))
    A = Q @ P
    return sp.bmat([[A.T @ k @ A, -A.T @ k @ W], [-W.T @ k @ A, W.T @ k @ W + sp.csr_matrix(S)]]).tocsr()


class CyclicRing:
    """Free 360 degree ring built from copies of one sector mesh. Forces and displacements
    are in cylindrical components on the sector's nodes."""
    def __init__(self, gm, fem, ring, **kw):
        self.gm, self.ring, self.z = gm, ring, ring.teeth; self.n = gm.p.shape[1]
        self.Q = rotation(gm.p); K = sector_stiffness(gm, fem, ring, **kw)
        self.K = (self.Q @ K @ self.Q.T).tocsr(); self.K = 0.5 * (self.K + self.K.T)
        L, R = plane_nodes(gm); d = lambda q: (q[:, None] * 3 + np.arange(3)).ravel()
        self.dl, self.dr = d(L), d(R); keep = np.ones(3*self.n, bool); keep[self.dr] = False
        self.red = np.where(keep)[0]; new = -np.ones(3*self.n, int); new[self.red] = np.arange(len(self.red))
        self.T0 = sp.csr_matrix((np.ones(len(self.red)), (self.red, np.arange(len(self.red)))), shape=(3*self.n, len(self.red)))
        self.T1 = sp.csr_matrix((np.ones(len(self.dr)), (self.dr, new[self.dl])), shape=self.T0.shape)
        self.soft = 1e-11 * self.K.diagonal().mean()                # holds rigid motions; loads are self-balanced
        self.m = mirror_nodes(gm)

    def uniform_matrix(self): return (self.T0 + self.T1).tocsr()

    def uniform(self, f):
        """Same force f (n, 3) in every pitch."""
        T = self.uniform_matrix(); A = T.T @ self.K @ T; A = A + sp.identity(A.shape[0]) * self.soft
        F = Factor(A); u = T @ F.solve(T.T @ f.ravel()); F.free()
        return u.reshape(-1, 3)

    def influence(self, f, progress=None):
        """Response (z, n, 3) of every pitch to the force f (n, 3) in pitch 0 alone."""
        z = self.z; U = np.zeros((z, 3*self.n)); f = f.ravel(); p = np.arange(z)
        a = self.T0.T @ self.K @ self.T0; b = self.T0.T @ self.K @ self.T1; c = self.T1.T @ self.K @ self.T1
        n = a.shape[0]; I = sp.identity(n) * self.soft
        for k in range(z // 2 + 1):
            ph = 2 * np.pi * k / z; C, S = np.cos(ph), np.sin(ph); w = 1.0 if k == 0 or 2*k == z else 2.0
            Re = a + c + C * (b + b.T) + I
            f0, f1 = self.T0.T @ f, self.T1.T @ f
            if abs(S) < 1e-12:
                F = Factor(Re); q = F.solve(f0 + C * f1).astype(complex)
            else:
                Im = S * (b - b.T)
                F = Factor(sp.bmat([[Re, -Im], [Im, Re]])); x = F.solve(np.concatenate([f0 + C*f1, -S*f1])); q = x[:n] + 1j*x[n:]
            F.free()
            u = self.T0 @ q + np.exp(1j*ph) * (self.T1 @ q)
            U += w / z * np.real(np.exp(1j * ph * p)[:, None] * u[None])
            if progress:
                progress((k + 1) / (z // 2 + 1))
        return U.reshape(z, self.n, 3)

    def mirror(self, f):
        """The same load or displacement (n, 3), reflected about the tooth centre line."""
        g = f[self.m].copy(); g[:, 1] *= -1; return g
