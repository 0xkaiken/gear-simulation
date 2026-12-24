"""Transient heat conduction on hexahedra (scikit-fem element matrices)."""
import os
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import scipy.sparse as sp
from skfem import Basis, BilinearForm, ElementHex1, LinearForm, MeshHex
from skfem.helpers import dot, grad

SIGMA = 5.670374e-8


@BilinearForm
def _lap(u, v, w): return dot(grad(u), grad(v))


@LinearForm
def _one(v, w): return 1.0 * v


class _Rows:
    """Matrix-vector product split into row blocks; SciPy releases the GIL here."""
    pool = None

    def __init__(self, A, workers):
        n = A.shape[0]
        cut = [0] + [int(np.searchsorted(A.indptr, A.nnz * k / workers)) for k in range(1, workers)] + [n]
        self.parts = []
        for a, b in zip(cut[:-1], cut[1:]):
            i, j = A.indptr[a], A.indptr[b]
            self.parts.append((a, b, sp.csr_matrix((A.data[i:j], A.indices[i:j], A.indptr[a:b+1] - i), shape=(b - a, n), copy=False)))
        self.y = np.empty(n)
        if _Rows.pool is None:
            _Rows.pool = ThreadPoolExecutor(os.cpu_count() or 1)

    def _one(self, part, x):
        a, b, M = part; self.y[a:b] = M @ x

    def __matmul__(self, x):
        list(_Rows.pool.map(lambda q: self._one(q, x), self.parts)); return self.y.copy()


class HeatFEM:
    """Backward-Euler solver with lumped heat capacity.

    Element matrices are integrated once by scikit-fem; each step only rescales
    them with the element conductivity, so property updates are cheap.
    """
    def __init__(self, p, t):
        import logging; logging.getLogger("skfem").setLevel(logging.ERROR)
        self.p, self.t = p, t
        self.n, self.ne = p.shape[1], t.shape[1]
        basis = Basis(MeshHex(np.ascontiguousarray(p), np.ascontiguousarray(t)), ElementHex1())
        c = _lap.coo_data(basis)
        I, J = c.indices; V = c.data
        dofs = basis.element_dofs
        # element number of each entry
        nl = 8
        el = np.tile(np.arange(self.ne), nl * nl)
        ok = np.array_equal(np.sort(I[:self.ne]), np.sort(dofs[0])) and np.array_equal(I[:self.ne], dofs[0])
        if not ok:
            raise RuntimeError("Unexpected scikit-fem entry order")
        key = I.astype(np.int64) * self.n + J
        uniq, inv = np.unique(key, return_inverse=True)
        self.map = sp.csr_matrix((V, (inv, el)), shape=(len(uniq), self.ne))
        self.rows, self.cols = uniq // self.n, uniq % self.n
        self.indptr = np.searchsorted(self.rows, np.arange(self.n + 1))
        self.diag = np.where(self.rows == self.cols)[0]
        self.vol = _one.assemble(basis)            # nodal volumes
        self.e2n = sp.csr_matrix((np.full(8 * self.ne, .125), (np.repeat(np.arange(self.ne), 8), t.T.ravel())),
                                 shape=(self.ne, self.n))

    def nodal_area(self, facets):
        """Lumped surface area per node for (4, nf) quads."""
        a = np.zeros(self.n)
        if facets.size == 0:
            return a
        q = self.p[:, facets]
        g = np.array([-1, 1]) / np.sqrt(3)
        for xi in g:
            for et in g:
                N = 0.25*np.array([(1-xi)*(1-et), (1+xi)*(1-et), (1+xi)*(1+et), (1-xi)*(1+et)])
                dx = 0.25*np.array([-(1-et), (1-et), (1+et), -(1+et)])
                de = 0.25*np.array([-(1-xi), -(1+xi), (1+xi), (1-xi)])
                J = np.linalg.norm(np.cross(np.einsum("ijk,j->ik", q, dx), np.einsum("ijk,j->ik", q, de), axis=0), axis=0)
                for i in range(4):
                    np.add.at(a, facets[i], N[i] * J)
        return a

    def matrix(self, k_nodal, diag):
        """K(k) + diag as CSR."""
        d = self.map @ (self.e2n @ k_nodal)
        d[self.diag] += diag
        return sp.csr_matrix((d, self.cols, self.indptr), shape=(self.n, self.n))

    @staticmethod
    def solve(A, b, x0, tol=1e-7, maxiter=3000):
        """Jacobi-preconditioned conjugate gradients."""
        Mi = 1 / A.diagonal(); x = x0.copy()
        w = int(os.environ.get("RINGSIM_THREADS", min(4, os.cpu_count() or 1)))
        if w > 1 and len(b) > 100000:
            A = _Rows(A, w)
        r = b - A @ x; z = Mi * r; q = z.copy(); rz = r @ z
        ref = tol * np.sqrt(b @ (Mi * b)) + 1e-300
        for _ in range(maxiter):
            if np.sqrt(abs(rz)) < ref:
                return x
            Aq = A @ q; a = rz / (q @ Aq)
            x += a * q; r -= a * Aq; z = Mi * r
            rn = r @ z; q = z + (rn / rz) * q; rz = rn
        raise RuntimeError("Heat equation solver did not converge")
