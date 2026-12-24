"""Thermo-elastic-plastic finite elements for the tooth gap.

Eight-node hexahedra with a mean-dilatation (B-bar) formulation, J2 plasticity with
isotropic hardening, transformation strain and transformation plasticity. Small strains.
Tensors are stored in the order xx, yy, zz, xy, yz, zx (true shear components, not doubled).
SI units: m, Pa, N.
"""
import numpy as np
import scipy.sparse as sp

_RC = np.array([[0,0,0],[0,0,1],[0,1,0],[1,0,0],[0,1,1],[1,0,1],[1,1,0],[1,1,1]], float)
_IJ = ((0, 0), (1, 1), (2, 2), (0, 1), (1, 2), (2, 0))
_W2 = np.array([1, 1, 1, 2, 2, 2.0])          # weights for a double contraction

CG_REFACTOR = 25                               # renew the factor when the iteration needs more steps than this


class Factor:
    """Factor of a symmetric positive definite matrix: MKL Pardiso when it is
    installed (pypardiso), otherwise SciPy's SuperLU, which is much slower."""
    def __init__(self, A):
        A = A.tocsr(); A.sort_indices()
        try:
            from pypardiso import PyPardisoSolver
            self.U = sp.triu(A, format="csr"); self.kind = "pardiso"
            for kind in (2, -2):                                       # positive definite, else indefinite
                self.s = PyPardisoSolver(mtype=kind)
                try:
                    self.s.factorize(self.U); break
                except Exception:
                    if kind == -2:
                        raise
        except (ImportError, OSError):
            self.s = sp.linalg.splu(A.tocsc(), diag_pivot_thresh=0.0, options=dict(SymmetricMode=True)); self.kind = "superlu"

    def solve(self, b):
        if self.kind == "superlu":
            return self.s.solve(np.asarray(b))
        return self.s.solve(self.U, np.asfortranarray(b))

    def free(self):
        if self.kind == "pardiso":
            self.s.free_memory(everything=True)


class MechFEM:
    def __init__(self, p, t):
        self.p, self.t = p, t; self.n, self.ne = p.shape[1], t.shape[1]
        g = np.array([0.5 - 0.5/np.sqrt(3), 0.5 + 0.5/np.sqrt(3)])
        gp = np.array([[a, b, c] for a in g for b in g for c in g])
        X = p[:, t]                                                    # (3, 8, ne)
        f = lambda q, c: np.where(c > 0, q, 1 - q); s = np.where(_RC > 0, 1.0, -1.0)
        self.N = np.array([[np.prod(f(q, c)) for c in _RC] for q in gp])   # (gp, 8)
        self.b, self.w = [], []
        for q in gp:
            F = f(q, _RC)
            dN = np.stack([s[:, 0]*F[:, 1]*F[:, 2], s[:, 1]*F[:, 0]*F[:, 2], s[:, 2]*F[:, 0]*F[:, 1]], 1)
            J = np.einsum("iae,aj->eij", X, dN)
            det = np.linalg.det(J)
            if det.min() * det.max() <= 0:                             # one handedness everywhere
                raise RuntimeError("Distorted element in the mechanical mesh.")
            det = np.abs(det)
            self.b.append(np.einsum("aj,eji->eai", dN, np.linalg.inv(J))); self.w.append(det / 8)
        self.b, self.w = np.array(self.b), np.array(self.w)            # (gp, ne, 8, 3), (gp, ne)
        self.vol = self.w.sum(0)
        self.bm = np.einsum("geai,ge->eai", self.b, self.w) / self.vol[:, None, None]
        # block sparsity
        I = np.repeat(t.T, 8, axis=1).ravel(); J = np.tile(t.T, (1, 8)).ravel()
        key, self.inv = np.unique(I.astype(np.int64) * self.n + J, return_inverse=True)
        r = key // self.n; self.indices = (key % self.n).astype(np.int32)
        self.indptr = np.searchsorted(r, np.arange(self.n + 1)).astype(np.int32); self.nb = len(key)

    # --- strain and internal force -------------------------------------------
    def strain(self, u):
        """(gp, ne, 6) tensor strain with mean dilatation; u is (n, 3)."""
        ue = u[self.t.T]                                               # (ne, 8, 3)
        th = np.einsum("eai,eai->e", self.bm, ue)
        out = np.empty((8, self.ne, 6))
        for g in range(8):
            G = np.matmul(ue.transpose(0, 2, 1), self.b[g])            # du_i/dx_j
            d = (th - G[:, 0, 0] - G[:, 1, 1] - G[:, 2, 2]) / 3
            for k, (i, j) in enumerate(_IJ):
                out[g, :, k] = 0.5 * (G[:, i, j] + G[:, j, i]) + (d if k < 3 else 0)
        return out

    def force(self, s, absolute=False):
        """Nodal forces (n, 3) of the stress field s (gp, ne, 6)."""
        fe = np.zeros((self.ne, 8, 3))
        for g in range(8):
            q = s[g] * self.w[g][:, None]; pm = q[:, :3].sum(1) / 3
            S = np.empty((self.ne, 3, 3))
            for k, (i, j) in enumerate(_IJ):
                S[:, i, j] = S[:, j, i] = q[:, k] - (pm if k < 3 else 0)
            fe += np.matmul(self.b[g], S) + self.bm * pm[:, None, None]
        if absolute:
            fe = np.abs(fe)
        i = self.t.T.ravel()
        return np.stack([np.bincount(i, fe[:, :, k].ravel(), self.n) for k in range(3)], 1)

    def stiffness(self, Kb, a, c=None, nv=None):
        """BSR stiffness for the tangent  Kb 1x1 + a Idev - c nv x nv.
        Kb: (ne,), a: (gp, ne), c: (gp, ne), nv: (gp, ne, 6) unit deviators."""
        Ke = np.zeros((self.ne, 24, 24)); E = np.zeros((self.ne, 6, 24)); ix = np.arange(8) * 3
        bm = self.bm.reshape(self.ne, 24)
        for g in range(8):
            b = self.b[g]; E[:] = 0                                    # deviatoric strain operator, tensor shear
            for i in range(3):
                for k in range(3):
                    E[:, k, ix + i] = b[:, :, i] * ((1.0 if i == k else 0.0) - 1/3)
            for k, (i, j) in ((3, (0, 1)), (4, (1, 2)), (5, (2, 0))):
                E[:, k, ix + i] = 0.5 * b[:, :, j]; E[:, k, ix + j] = 0.5 * b[:, :, i]
            Ew = E * (_W2[None, :, None] * (a[g] * self.w[g])[:, None, None])
            Ke += np.matmul(E.transpose(0, 2, 1), Ew)
            if c is not None:
                m = np.where(c[g] != 0)[0]
                if len(m):
                    q = np.einsum("ekj,ek->ej", E[m], nv[g][m] * _W2)
                    Ke[m] -= (c[g][m] * self.w[g][m])[:, None, None] * q[:, :, None] * q[:, None, :]
        Ke += (Kb * self.vol)[:, None, None] * bm[:, :, None] * bm[:, None, :]
        D = np.empty((self.nb, 3, 3)); Ke = Ke.reshape(self.ne, 8, 3, 8, 3)
        for i in range(3):
            for j in range(3):
                D[:, i, j] = np.bincount(self.inv, Ke[:, :, i, :, j].ravel(), self.nb)
        return sp.bsr_matrix((D, self.indices, self.indptr), shape=(3*self.n, 3*self.n))

    def to_elements(self, v): return v[self.t].mean(0)
    def to_gauss(self, v): return self.N @ v[self.t]
    def gauss_points(self): return np.einsum("ga,iae->gei", self.N, self.p[:, self.t])


def dev(e):
    m = e[..., :3].sum(-1) / 3; d = e.copy(); d[..., :3] -= m[..., None]; return d, m


class State:
    """Inelastic state at the integration points and reference strain."""
    def __init__(self, fem):
        self.ep = np.zeros((8, fem.ne, 6))      # plastic + transformation-plastic strain (deviatoric)
        self.kappa = np.zeros((8, fem.ne))      # equivalent plastic strain that hardens
        self.peeq = np.zeros((8, fem.ne))       # accumulated plastic strain
        self.e0 = np.zeros((8, fem.ne, 6))      # total strain at the start of the current stage

    def copy(self):
        s = object.__new__(State)
        for k in ("ep", "kappa", "peeq", "e0"):
            setattr(s, k, getattr(self, k).copy())
        return s


def update(eps, st, G, Kb, sy, H, eiso, c):
    """Implicit stress update. eps: total strain (gp, ne, 6); Kb and eiso per element
    (the volume change is constant in a B-bar element), the rest per element or integration point.
    c: transformation-plastic compliance 3/2 K dphi [1/Pa] in this step.
    Returns stress, new ep, plastic increment and the tangent parts (a, c, n)."""
    ed, em = dev(eps); G = np.broadcast_to(G, em.shape)
    str_ = 2 * G[..., None] * (ed - st.ep)
    q = np.sqrt(1.5 * (str_**2 * _W2).sum(-1)); g = 1 + 2 * G * c
    y = sy + H * st.kappa
    pl = q > g * y
    dg = np.where(pl, (q - g * y) / (3 * G + g * H), 0.0)
    qn = np.where(pl, y + H * dg, q / g)
    beta = qn / np.maximum(q, 1e-9)
    beta = np.where(q > 1e-6, beta, 1 / g)
    s = beta[..., None] * str_
    ep = st.ep + (str_ - s) / (2 * G[..., None])
    theta = np.where(pl, H / (3 * G + g * H), 1 / g)
    a = 2 * G * beta; cc = np.where(pl, 2 * G * (beta - theta), 0.0)
    n = str_ / np.maximum(np.sqrt((str_**2 * _W2).sum(-1)), 1e-9)[..., None]
    s[..., :3] += (3 * Kb * (em - eiso))[..., None]
    return s, ep, dg, a, cc, n


class Model:
    """Quasi-static problem on one mesh with fixed supports and linear springs.

    fixed: DOF numbers held at zero. extra: sparse stiffness of size 3n + m that adds
    springs and m further unknowns (the rest of the ring).
    reduce: optional matrix R, full displacement = R @ unknowns (cyclic symmetry)."""
    def __init__(self, fem, fixed=(), extra=None, reduce=None, verbose=False):
        self.fem = fem; self.N = 3 * fem.n; self.fixed = np.asarray(fixed, int)
        self.m = 0 if extra is None else extra.shape[0] - self.N
        self.X = extra if extra is not None else sp.csr_matrix((self.N, self.N))
        self.R = reduce; self.F = None; self.verbose = verbose; self.stats = []
        self.nu = self.N + self.m if reduce is None else reduce.shape[1]
        self.free = np.ones(self.nu); self.free[self.fixed] = 0

    def _full(self, v): return v if self.R is None else self.R @ v
    def _back(self, f): return f if self.R is None else self.R.T @ f

    def _matrix(self, K):
        A = K if self.m == 0 else sp.bmat([[K, None], [None, sp.csr_matrix((self.m, self.m))]])
        A = A.tocsr() + self.X
        if self.R is not None:
            A = (self.R.T @ A @ self.R).tocsr()
        d = np.zeros(self.nu); d[self.fixed] = 1e6 * A.diagonal().max()
        return (A + sp.diags(d)).tocsr()

    def refactor(self, K):
        if self.F is not None:
            self.F.free()
        self.F = Factor(self._matrix(K))

    def _pcg(self, K, r, tol, maxiter=60):
        def A(x):
            y = self._full(x); z = self.X @ y; z[:self.N] += K @ y[:self.N]
            return self._back(z) * self.free
        x = np.zeros_like(r); r = r * self.free; z = self.F.solve(r) * self.free; q = z.copy(); rz = r @ z; r0 = rz
        for k in range(maxiter):
            if rz <= tol**2 * r0 or rz == 0:
                break
            Aq = A(q); al = rz / (q @ Aq); x += al * q; r = r - al * Aq
            z = self.F.solve(r) * self.free; rn = r @ z; q = z + rn / rz * q; rz = rn
        return x, k

    def step(self, v, st, prop, fext=None, guess=None, tol=2e-4, maxit=25):
        """One load step. v: unknowns at the last step; prop: dict of G, Kb, sy, H, eiso, c per element.
        Returns new unknowns, stress and the updated state."""
        fem = self.fem; N = self.N; fe = 0 if fext is None else fext
        a = [prop[k] for k in ("G", "Kb", "sy", "H", "eiso", "c")]
        x = v + (guess if guess is not None else 0) if guess is not None else v.copy(); its = 0; best = np.inf
        def evaluate(x):
            y = self._full(x); u = y[:N].reshape(-1, 3)
            res = update(st.e0 + fem.strain(u), st, *a)
            f = np.zeros(N + self.m); f[:N] = -fem.force(res[0]).ravel(); f -= self.X @ y
            r = self._back(f + fe) * self.free
            return res, r, np.linalg.norm(r)
        res, r, nr = evaluate(x)
        ref = np.linalg.norm(fem.force(res[0], absolute=True)) + 1e-9
        for it in range(maxit):
            if nr < tol * ref:
                break
            K = fem.stiffness(a[1], res[3], res[4], res[5])
            if self.F is None:
                self.refactor(K)
            dx, k = self._pcg(K, r, 0.02 if it else 0.05); its += k + 1
            if k > CG_REFACTOR:
                self.refactor(K)
            s = 1.0
            for _ in range(5):                                         # backtrack if the residual grows
                new, rn, nn = evaluate(x + s * dx)
                if nn < 1.05 * nr or nn < tol * ref:
                    break
                s *= 0.5
            x = x + s * dx; res, r, nr = new, rn, nn
        self.stats.append((it, its, nr / ref))
        s, ep, dg = res[:3]; ns = State.__new__(State)
        ns.ep, ns.kappa, ns.peeq, ns.e0 = ep, st.kappa + dg, st.peeq + dg, st.e0
        return x, s, ns
