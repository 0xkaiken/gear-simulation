"""Where does the mesh error of the ring result come from? The heat history of one mesh is carried over to
another mesh for the stress and ring step, so both parts can be refined on their own.
  python check_mesh.py heat 2.0 folder           heat history of both gaps on mesh 2.0
  python check_mesh.py stress 2.0 3.0 folder     stress and ring on mesh 3.0 with the heat of mesh 2.0"""
import json, pickle, sys, time
from pathlib import Path
import numpy as np, scipy.sparse as sp
from scipy.spatial import Delaunay, cKDTree
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ringsim import distortion as D
from ringsim.geometry import Ring, build_mesh
from ringsim.materials import Material
from ringsim.mechanics import State
from ringsim.measure import measure, table
from ringsim.process import Process
from ringsim.ring import CyclicRing
from ringsim.solver import simulate


MESH = None                     # a fixed mesh for the stress step, if set


def transfer(a, b):
    """Matrix that carries nodal values from mesh a to mesh b: linear in the section, linear in height."""
    pa, pb = a.p2d * 1e3, b.p2d * 1e3; tri = Delaunay(pa); s = tri.find_simplex(pb); near = cKDTree(pa).query(pb)[1]; W = sp.lil_matrix((len(pb), len(pa)))
    for i, k in enumerate(s):
        if k < 0: W[i, near[i]] = 1; continue
        T = tri.transform[k]; c = T[:2] @ (pb[i] - T[2]); W[i, tri.simplices[k]] = np.append(c, 1 - c.sum())
    W = W.tocsr(); fa = -np.ones((len(a.z), len(pa)), int); fa[a.layer, a.node2d] = np.arange(a.p.shape[1]); R, C, V = [], [], []
    for n in range(b.p.shape[1]):
        z = b.p[2, n]; k = int(np.clip(np.searchsorted(a.z, z) - 1, 0, len(a.z) - 2)); w = (z - a.z[k]) / (a.z[k+1] - a.z[k]); r = W[b.node2d[n]]
        for lay, f in ((k, 1 - w), (k + 1, w)):
            for j, v in zip(r.indices, r.data):
                if abs(f * v) > 1e-9 and fa[lay, j] >= 0: R.append(n); C.append(fa[lay, j]); V.append(f * v)
    M = sp.csr_matrix((V, (R, C)), shape=(b.p.shape[1], a.p.shape[1])); s = np.asarray(M.sum(1)).ravel()
    if s.min() < 0.3: raise RuntimeError("A node found no partner.")
    return sp.diags(1 / s) @ M


def heat(h, folder, name=None, dz=1.5, depth=None, along=None, dt=0.1):
    ring, pr, mat = Ring(), Process(), Material("42CrMo4 Q+T"); gm = build_mesh(ring, h=h, dz=dz, depth=depth, along=along); t = time.time(); rec = D.Recorder(0.3); r1 = simulate(ring, mat, pr, dt=dt, mesh=gm, record=rec)
    q = np.array([[-np.cos(2*np.pi/ring.teeth), np.sin(2*np.pi/ring.teeth), 0], [np.sin(2*np.pi/ring.teeth), np.cos(2*np.pi/ring.teeth), 0], [0, 0, 1]]); mi = cKDTree(gm.p.T).query(gm.p.T @ q.T)[1]
    ph = {k: v[mi] for k, v in r1.phases.items()}; rec2 = D.Recorder(0.3)
    r2 = simulate(ring, mat, pr, dt=dt, mesh=gm, record=rec2, state0=dict(phases=ph, HP=r1.HP[mi], vr700=r1.vr0[mi], T=r1.T[mi]))
    vol = lambda r: float((r.phases["M"] * r.fem.vol).sum() * 1e9) if hasattr(r.fem, "vol") else None
    pickle.dump(dict(gm=gm, a=rec.out, b=rec2.out, ph=ph), open(Path(folder) / f"heat_{name or format(h, 'g')}.pkl", "wb")); print(f"heat {name or h}: {gm.info['nodes']} nodes, {time.time()-t:.0f} s, martensite {vol(r1)} {vol(r2)} mm3")


def stress(hh, h, folder, depth=None, dz=1.5, along=None, hr=3.5):
    tag = f'_d{depth:g}_z{dz:g}_a{along or h:g}' if depth else ''; t = time.time(); k = pickle.load(open(Path(folder) / f"heat_{hh}.pkl", "rb")); ring, mat, setup = Ring(), Material("42CrMo4 Q+T"), D.Setup(); g = D.GapModel(ring, setup, mesh=MESH, h=h, dz=dz, depth=depth, along=along, h_ring=hr); W = transfer(k["gm"], g.gm)
    ex = lambda o: [(t_, W @ T, {q: W @ v for q, v in p.items()}, W @ HP) for t_, T, p, HP in o]; n = g.gm.p.shape[1]
    p0 = {q: np.zeros(n) for q in "AFPBM"}; p0["O"] = np.ones(n); m1 = D.stress_history(g, mat, ex(k["a"]), State(g.fem), None, p0)
    m2 = D.stress_history(g, mat, ex(k["b"]), g.mirror_state(m1["state"], m1["eps"]), g.fem.force(g.mirror_tensor(m1["stress"])), {q: W @ v for q, v in k["ph"].items()})
    cr = CyclicRing(g.gm, g.fem, ring, holes=setup.bolt_holes, hole_d=setup.bolt_hole_d); U = cr.influence((cr.Q @ D.inherent_force(g.fem, m2).ravel()).reshape(-1, 3)); v = {a: b for a, b, _ in table(measure(g.gm, ring, D.superpose(cr, U, "sequential")))}
    json.dump(v, open(Path(folder) / f"heat{hh}_stress{h:g}{tag}.json", "w")); s = list(v.values()); print(f"heat {hh} stress {h:g}{tag} ({g.gm.info['nodes']} nodes): C {s[0]:.4f} root {s[3]:.4f} DL {s[6]:.4f} flat {s[12]:.4f} warp {s[13]:.4f} thick {s[-1]:.4f} [{time.time()-t:.0f} s]")


if __name__ == "__main__":
    a = sys.argv; heat(float(a[2]), a[3], a[4], *map(float, a[5:])) if a[1] == "heat" else stress(a[2], float(a[3]), a[4], *map(float, a[5:]))
