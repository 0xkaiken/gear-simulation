"""Direct check of the gap-to-ring shortcut:  python check_multigap.py [h] [out.json]

Three pitches in one mesh, tied to the rest of the ring at both ends. Two neighbouring gaps are
hardened one after the other with the full stress model. The change in ring size they cause is
compared with the shortcut used by the tool, where the strain of each pitch comes from the
one-pitch model."""
import json, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scipy.sparse as sp
from scipy.spatial import cKDTree
from ringsim.distortion import GapModel, Recorder, Setup, element_props, inherent_force, stress_history
from ringsim.geometry import Ring
from ringsim.materials import Material
from ringsim.mechanics import MechFEM, Model, State
from ringsim.process import Process
from ringsim.ring import CyclicRing, lame, plane_area, plane_nodes, rotation, E_RT
from ringsim.solver import simulate
from ringsim.measure import surfaces


def main(h=3.0, out="multigap.json", dt=0.2, mech_dt=0.4):
    t0 = time.time(); ring, pr, mat = Ring(), Process(), Material("42CrMo4 Q+T"); g = GapModel(ring, Setup(mech_dt=mech_dt, bolt_holes=0), h=h)
    gm, fem, z = g.gm, g.fem, ring.teeth; n = gm.p.shape[1]; al = 2*np.pi/z; rec = Recorder(mech_dt); r1 = simulate(ring, mat, pr, dt=dt, mesh=gm, record=rec)
    mi = g.nm; ph0 = {k: np.zeros(n) for k in "AFPBM"}; ph0["O"] = np.ones(n)
    m1 = stress_history(g, mat, rec.out, State(fem), None, ph0)
    start = dict(phases={k: v[mi] for k, v in r1.phases.items()}, HP=r1.HP[mi], vr700=r1.vr0[mi], T=np.full(n, 25.0))
    rec2 = Recorder(mech_dt); simulate(ring, mat, pr, dt=dt, mesh=gm, record=rec2, state0=start)
    m2 = stress_history(g, mat, rec2.out, g.mirror_state(m1["state"], m1["eps"]), fem.force(g.mirror_tensor(m1["stress"])), start["phases"])
    print(f"one-pitch model done [{time.time()-t0:.0f} s]", flush=True)
    # three-pitch mesh
    R = lambda a: np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1.0]])      # x = r sin, y = r cos
    P = np.hstack([R(k*al) @ gm.p for k in range(3)]); key, first, inv = np.unique(np.round(P.T*1e7).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    d, inv = cKDTree(P[:, first].T).query(P.T); assert d.max() < 1e-8 and len(first) == 3*n - 2*len(g.L)
    loc = [inv[k*n:(k+1)*n] for k in range(3)]; p3 = P[:, first]; t3 = np.hstack([loc[k][gm.t] for k in range(3)]); f3 = MechFEM(p3, t3); N3 = p3.shape[1]
    # both ends tied to the remaining z - 3 pitches
    S = g.chain.pitches(z - 3); m = len(S)//2; nodes = np.concatenate([loc[2][g.R], loc[0][g.L]]); W1 = g.chain.interpolation(gm, g.L); W = sp.block_diag([W1, W1])
    a = np.concatenate([plane_area(gm, g.R), plane_area(gm, g.L)]); k = sp.diags(np.repeat(a, 3) * E_RT / 1e-3); Q = rotation(p3[:, nodes])
    A = Q @ sp.csr_matrix((np.ones(3*len(nodes)), (np.arange(3*len(nodes)), (nodes[:, None]*3 + np.arange(3)).ravel())), shape=(3*len(nodes), 3*N3))
    X = sp.bmat([[A.T@k@A, -A.T@k@W], [-W.T@k@A, W.T@k@W + sp.csr_matrix(S)]]).tocsr(); X = X + sp.identity(X.shape[0]) * 1.0      # weak hold for rigid motion
    mod = Model(f3, [], X); Kb, G = lame(); mod.refactor(f3.stiffness(np.full(f3.ne, Kb), np.full((8, f3.ne), 2*G)))
    st, v = State(f3), np.zeros(mod.nu); cold = dict(T=np.full(n, 25.0, np.float32), ph=ph0, HP=np.zeros(n)); hv0 = mat.martensite_hardness()
    def put(left, mid, right):
        out = np.empty((N3,)); out[loc[0]], out[loc[2]] = left, right; out[loc[1]] = mid; return out
    prev = {q: f3.to_gauss(np.tile(1.0 if q == "O" else 0.0, N3)) for q in "AFPBMO"}
    def march(snaps, field):
        nonlocal v, st, prev
        for s, w in [(s, 1.0) for s in snaps] + [(snaps[-1], .5), (snaps[-1], 0.)]:      # last two: cool everything to 20 C
            T, ph, HP = field(s); T = 20 + (T - 20) * w; q, prev, keep = element_props(f3, mat, T, ph, HP, prev, hv0)
            st.kappa *= keep; v, sig, st = mod.step(v, st, q)
        return q
    # gap 1 lies between pitches 0 and 1, gap 2 between pitches 1 and 2
    march(rec.out, lambda s: (put(s[1][mi], s[1], cold["T"]), {q: put(s[2][q][mi], s[2][q], ph0[q]) for q in "AFPBMO"}, put(s[3][mi], s[3], cold["HP"])))
    e1 = rec.out[-1]; print(f"gap 1 done [{time.time()-t0:.0f} s]", flush=True)
    q = march(rec2.out, lambda s: (put(cold["T"], s[1][mi], rec_first(rec, s)[1]), {q_: put(e1[2][q_][mi], s[2][q_][mi], rec_first(rec, s)[2][q_]) for q_ in "AFPBMO"}, put(e1[3][mi], s[3][mi], rec_first(rec, s)[3])))
    print(f"gap 2 done [{time.time()-t0:.0f} s]", flush=True)
    direct = inherent_pitch(st, q, f3, fem, R, al)
    # shortcut: pitch 0 = mirrored first-gap state, pitch 1 = mirrored second-gap state, pitch 2 = first-gap state
    short = [g.mirror_tensor(full_strain(m1)), g.mirror_tensor(full_strain(m2)), full_strain(m1)]
    np.savez_compressed(str(out).replace('.json', '.npz'), direct=np.array(direct, np.float32), short=np.array(short, np.float32))
    cr = CyclicRing(gm, fem, ring); Sf = surfaces(gm, ring); res = {}
    for name, fields in (("direct", direct), ("shortcut", short)):
        u = 0
        for e in fields:
            s = 2*G*e; s[..., :3] += ((3*Kb - 2*G) * e[..., :3].sum(-1)/3)[..., None]
            u = u + cr.uniform((cr.Q @ fem.force(s).ravel()).reshape(-1, 3))
        res[name] = {k: float(2*(u[i, 0] @ w)*1e3 / z) for k, (i, w) in Sf.items() if "face" not in k}
        i, w = Sf["upper face"]; r = np.hypot(*gm.p[:2, i]); res[name]["warp"] = float((u[i, 2][r > np.quantile(r, .85)].mean() - u[i, 2][r < np.quantile(r, .15)].mean())*1e3/z)
    res["h"] = h; res["seconds"] = time.time() - t0; json.dump(res, open(out, "w"), indent=1); print(json.dumps(res, indent=1)); return res


def rec_first(rec, s):
    """Snapshot of the first-gap run closest in time (used on the side that is not hardened yet)."""
    return min(rec.out, key=lambda q: abs(q[0] - s[0]))


def full_strain(m):
    e = m["state"].ep.copy(); e[..., :3] += m["eiso"][None, :, None]; return e


def inherent_pitch(st, q, f3, fem, R, al):
    """Permanent strain of each pitch, turned back into the first pitch's axes."""
    e = st.ep.copy(); e[..., :3] += q["eiso"][None, :, None]; out = []
    for k in range(3):
        a = e[:, k*fem.ne:(k+1)*fem.ne]; Q = R(-k*al); A = np.empty(a.shape[:2] + (3, 3))
        for c, (i, j) in enumerate(((0,0),(1,1),(2,2),(0,1),(1,2),(2,0))): A[..., i, j] = A[..., j, i] = a[..., c]
        A = Q @ A @ Q.T; out.append(np.stack([A[..., i, j] for i, j in ((0,0),(1,1),(2,2),(0,1),(1,2),(2,0))], -1))
    return out


if __name__ == "__main__":
    a = sys.argv[1:]; main(float(a[0]) if a else 3.0, a[1] if len(a) > 1 else "multigap.json")
