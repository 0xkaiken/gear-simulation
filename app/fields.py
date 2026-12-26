"""Pack the solver's 3D fields into one compact file for the 3D view.

File layout: 4-byte little-endian header length, JSON header, then the arrays one after the other,
each starting on a multiple of 8 bytes. header["arrays"][name] = {dtype, shape, offset}.
Lengths in mm, temperatures in C, stress in MPa. float16 carries about three to four digits.
"""
import json
from contextlib import contextmanager
import numpy as np

MAX_FRAMES = 72


def pack(header, arrays):
    head = dict(header, arrays={}); blobs = []; off = 0
    for k, a in arrays.items():
        a = np.ascontiguousarray(a); b = a.tobytes()
        head["arrays"][k] = dict(dtype=str(a.dtype), shape=list(a.shape), offset=off)
        pad = -len(b) % 8; blobs.append(b + b"\0" * pad); off += len(b) + pad
    h = json.dumps(head).encode(); h += b" " * (-(len(h) + 4) % 8)
    return len(h).to_bytes(4, "little") + h + b"".join(blobs)


def unpack(blob):
    n = int.from_bytes(blob[:4], "little"); head = json.loads(blob[4:4 + n]); out = {}
    for k, a in head["arrays"].items():
        cnt = int(np.prod(a["shape"])); out[k] = np.frombuffer(blob, a["dtype"], cnt, 4 + n + a["offset"]).reshape(a["shape"])
    return head, out


@contextmanager
def keep_snapshots():
    """Collect the temperature histories that run_distortion records for its stress model."""
    from ringsim import distortion as d
    kept = []; old = d.Recorder

    class Kept(old):
        def __init__(self, *a, **k):
            super().__init__(*a, **k); kept.append(self)
    d.Recorder = Kept
    try:
        yield kept
    finally:
        d.Recorder = old


def _frames(out):
    """Pick at most MAX_FRAMES snapshots, evenly in number; always the first and last."""
    i = np.unique(np.linspace(0, len(out) - 1, min(MAX_FRAMES, len(out))).round().astype(int))
    return np.array([out[k][0] for k in i]), np.stack([out[k][1] for k in i])


def nodal(fem, q):
    """Volume-weighted average of integration-point values (8, ne) at the nodes."""
    v = q.mean(0) * fem.vol; n = fem.p.shape[1] if hasattr(fem, "p") else fem.t.max() + 1
    a, b = np.zeros(n), np.zeros(n)
    for k in fem.t:
        np.add.at(a, k, v); np.add.at(b, k, fem.vol)
    return a / b


def stress_fields(fem, s):
    """von Mises, hoop, axial and radial stress [MPa] at the nodes."""
    P = fem.gauss_points(); th = np.arctan2(P[..., 0], P[..., 1]); S, C = np.sin(th), np.cos(th)
    xx, yy, zz, xy, yz, zx = (s[..., k] / 1e6 for k in range(6))
    vm = np.sqrt(0.5 * ((xx-yy)**2 + (yy-zz)**2 + (zz-xx)**2) + 3 * (xy**2 + yz**2 + zx**2))
    hoop = xx*C*C + yy*S*S - 2*xy*S*C; rad = xx*S*S + yy*C*C + 2*xy*S*C
    return dict(mises=nodal(fem, vm), hoop=nodal(fem, hoop), axial=nodal(fem, zz), radial=nodal(fem, rad))


def heat_fields(r, HV=None):
    ph = r.phases
    return dict(HV=r.HV if HV is None else HV, Tmax=r.Tmax, M=100*ph["M"], B=100*ph["B"], FP=100*(ph["F"] + ph["P"]), A=100*ph["A"], grain=r.grain)


def is_sector(ring): return hasattr(ring, "teeth_on")
def band_mm(ring): return float(ring.rim) if is_sector(ring) else max(1.6 * ring.module, 12.0)      # a sector gear is shown whole


def cut_planes(gm):
    """1 for nodes on the cut plane in the heated gap, 2 in the next gap, else 0 (one value per 2D node)."""
    side = np.zeros(gm.p2d.shape[0], np.uint16)
    if hasattr(gm, "lines"): side[np.asarray(gm.lines["left"])] = 1; side[np.asarray(gm.lines["right"])] = 2
    else: nc = gm.info["nc"]; c = np.arange(len(side)) % nc; side[c == 0] = 1; side[c == nc - 1] = 2
    return side


def mesh_arrays(gm, mirror):
    """Nodes and cells. cgear marks the gear: the teeth and a band of steel below the tooth root, over the
    toothed length. All other cells are ring body, which is never treated and stays out of the picture."""
    ring = gm.ring; p = gm.p.T * 1e3; hx = gm.t.T; c = p[hx].mean(1); r = np.hypot(c[:, 0], c[:, 1]); s = 1 if ring.internal else -1; z0, z1 = ring.gear_zone
    behind = s * (r - ring.r_root); near = behind < band_mm(ring); nc = gm.info.get("nc")
    if nc:                                                # end the band on a line of the mesh, so that its back is smooth
        jr = gm.info["j_root"]; dn = s * (np.hypot(*gm.p2d.T) * 1e3 - ring.r_root).reshape(-1, nc).mean(1); k = int(np.argmin(np.abs(dn[:jr] - band_mm(ring)))); near = (gm.node2d[hx] // nc).min(1) >= k
    if is_sector(ring): near[:] = True
    th = np.arctan2(c[:, 0], c[:, 1]) * ring.teeth / (2 * np.pi)
    return dict(p=p.astype(np.float32), hex=hx.astype(np.uint32), layer=gm.layer.astype(np.uint16), side=cut_planes(gm)[gm.node2d], mirror=np.asarray(mirror).astype(np.uint32),
                clayer=gm.layer[hx].min(1).astype(np.uint16), cturn=np.clip(th, 0, 1).astype(np.float32), cgear=(near & (c[:, 2] > z0) & (c[:, 2] < z1)).astype(np.uint16))


def with_ends(arr, gm, ring, ends=None, heat=None, u=None):
    """Add the smooth ends of a sector gear to the arrays of its tooth pitch, and the displacement of every pitch and end.
    An end lies beside one tooth gap only. Its temperatures are those of the matching half of a gap; beyond half a tooth they are those of the tooth's middle.
    The ends are stored in the position of the first pitch, whose left gap is at angle 0."""
    if ends is None:
        from ringsim.sector import end_meshes
        ends = end_meshes(ring, gm)
    n0, al = len(arr["p"]), 2 * np.pi / ring.teeth; E = np.zeros((n0 + sum(len(e["nodes"]) for e in ends), 3)); arr["cend"] = np.zeros(len(arr["hex"]), np.uint16)
    if u is not None:                                     # few shapes that give every pitch, and one more that holds both ends
        z = len(u); D = u.reshape(z, -1) * 1e3; w, V = np.linalg.eigh(D @ D.T); V = V[:, np.argsort(w)[::-1]]; top = np.abs(D).max()
        for R in range(1, z + 1):
            B = V[:, :R].T @ D; err = np.abs(D - V[:, :R] @ B).max() / max(top, 1e-12)
            if err < 1e-3: break
    if ends:
        from scipy.spatial import cKDTree
        q = arr["p"].astype(float); r, a = np.hypot(q[:, 0], q[:, 1]), np.arctan2(q[:, 0], q[:, 1]); near = np.flatnonzero(a <= .5 * al + 1e-6); tree = cKDTree(np.c_[a[near] * ring.r_pitch, r[near], q[near, 2]]); zl = gm.z * 1e3; k = n0; add = {n: [] for n in ("p", "layer", "side", "mirror", "hex", "clayer", "cturn", "cgear", "cend")}; maps = []
        for i, e in enumerate(ends):
            q = np.asarray(e["nodes"], float); c = np.asarray(e["cells"]); r, a = np.hypot(q[:, 0], q[:, 1]), np.arctan2(q[:, 0], q[:, 1]); own = (a + ring.arc_teeth / 2 * al) if i == 0 else (a - ring.arc_teeth / 2 * al); own = (own + np.pi) % (2 * np.pi) - np.pi; pos = own if i == 0 else own + ring.arc_teeth * al
            m = near[tree.query(np.c_[np.clip(np.abs(own), 0, .5 * al) * ring.r_pitch, r, q[:, 2]])[1]]; maps.append(m); lay = np.abs(q[:, 2][:, None] - zl).argmin(1); add["p"].append(np.c_[r * np.sin(pos), r * np.cos(pos), q[:, 2]]); add["layer"].append(lay); add["side"].append(np.where(np.abs(own) * r < 1e-3, 2 - i, 0)); add["mirror"].append(k + np.arange(len(q)))
            add["hex"].append(c + k); add["clayer"].append(lay[c].min(1)); one = np.ones(len(c)); add["cturn"].append(one * .25); add["cgear"].append(one); add["cend"].append(one * (i + 1))
            if e.get("u") is not None: E[k:k + len(q)] = np.asarray(e["u"]) * 1e3
            k += len(q)
        for n, v in add.items(): arr[n] = np.concatenate([arr[n], np.concatenate(v).astype(arr[n].dtype)])
        m = np.concatenate(maps)
        for n in list(arr):
            if n in ("T1", "T2"): arr[n] = np.concatenate([arr[n], arr["T1"][:, m] if n == "T1" else arr[n][:, m]], 1)
            elif n == "hv1" or n.startswith("f_"): arr[n] = np.concatenate([arr[n], arr[n][m]])
        if heat is not None:                              # an end sees one gap being hardened, so it takes the state after the first gap
            for n, v in heat_fields(heat).items(): arr["f_" + n][n0:] = v[m]
        for n, own in (("HV", "HV"), ("Tmax", "Tmax")):
            if ends[0].get(own) is not None: arr["f_" + n][n0:] = np.concatenate([e[own] for e in ends])
        for n in ("mises", "hoop", "axial", "radial", "peeq"):
            if "f_" + n in arr: arr["f_" + n][n0:] = -9999   # not calculated there; the view draws it in grey
    if u is not None:
        C = np.zeros((z + 1, R + 1)); C[:z, :R] = V[:, :R]; C[z, R] = 1; Q = np.zeros((R + 1, len(E), 3)); Q[:R, :n0] = B.reshape(R, n0, 3); Q[R] = E; arr["B"], arr["cP"] = Q.astype(np.float32), C.astype(np.float32); return float(err)


def mesh_header(gm, ring):
    from ringsim.geometry import gap_profile
    x, y, s, _, _ = gap_profile(ring); i = np.linspace(0, len(x) - 1, 60).astype(int); z0, z1 = ring.gear_zone; z = gm.z * 1e3; g = np.where((z[:-1] > z0 - 1e-6) & (z[1:] < z1 + 1e-6))[0]
    more = dict(sector=dict(teeth=ring.arc_teeth, end=float(ring.end_length / ring.r_pitch), back=ring.r_back)) if is_sector(ring) else {}
    return dict(more, ring=ring.as_dict(), internal=ring.internal, height=ring.height, gear_zone=[z0, z1], r_tip=ring.r_tip, r_root=ring.r_root, r_pitch=ring.r_pitch, band=band_mm(ring),
                info=dict(gear_layers=[int(g[0]), int(g[-1]) + 1], nodes=int(gm.p.shape[1]), cells=int(gm.t.shape[1]), quality=gm.info.get("quality")),
                z=z.round(4).tolist(), profile=np.c_[x[i], y[i]].round(3).tolist())


def basis(U, Um, tol=2e-3, rmax=40):
    """Few shapes B (R, n, 3) and factors so that U = cU B and Um = cUm B, both (z, R).
    Kept until the largest error anywhere is below tol of the largest ring displacement."""
    z = len(U); D = np.concatenate([U.reshape(z, -1), Um.reshape(z, -1)]) * 1e3
    w, V = np.linalg.eigh(D @ D.T); o = np.argsort(w)[::-1]; V = V[:, o]; w = w[o]
    goal = tol * np.abs(U.sum(0)).max() * 1e3
    for R in list(range(4, rmax, 4)) + [rmax]:
        B = V[:, :R].T @ D
        # errors of single pitches can add up around the ring, so the sum of |error| counts
        e = max(np.abs(D[a:a + z] - V[a:a + z, :R] @ B).sum(0).max() for a in (0, z))
        if e < goal: break
    return B.reshape(R, -1, 3), V[:z, :R], V[z:, :R], float(e / (np.abs(U.sum(0)).max() * 1e3))


def from_distortion(o, recs):
    """Viewer file of a full ring run."""
    from ringsim.distortion import ranks
    from ringsim.ring import mirror_nodes
    from ringsim.measure import surfaces
    g = o["model"]; gm, fem, ring = g.gm, g.fem, o["ring"]; cr = o["cyclic"]; z = ring.teeth; mi = mirror_nodes(gm)
    U = o["influence"].copy(); i, w = surfaces(gm, ring)["upper face"]
    U[..., 2] -= (U[:, i, 2] @ w).mean()                 # heights count from the drawing's upper face
    Um = np.stack([cr.mirror(U[(-p) % z]) for p in range(z)])
    B, cU, cM, err = basis(U, Um)
    arr = mesh_arrays(gm, mi); HV, s = None, o["gap2"]["stress"]; tm = o.get("temper")
    if tm: HV, s = tm["HV"], tm["stress"]
    f = heat_fields(o["heat2"], HV); f.update(stress_fields(fem, s)); st = (tm or o["gap2"])["state"]; f["peeq"] = 100 * nodal(fem, st.peeq)
    t1, T1 = _frames(recs[0].out); t2, T2 = _frames(recs[1].out)
    arr.update({"f_" + k: v.astype(np.float16) for k, v in f.items()})
    arr.update(T1=T1.astype(np.float16), T2=T2.astype(np.float16), t1=t1.astype(np.float32), t2=t2.astype(np.float32), hv1=o["heat1"].HV.astype(np.float16))
    arr.update(B=B.astype(np.float32), cU=cU.astype(np.float32), cM=cM.astype(np.float32), ranks=ranks(o["setup"].order, z).astype(np.uint16))
    # mean diameter change after each hardened gap, from the same pitch responses the final shape is made of
    r = arr["ranks"].astype(int); done = np.maximum(r, np.roll(r, -1)); left = r > np.roll(r, -1); bu = {}
    for name, (j, wj) in surfaces(gm, ring).items():
        if "face" in name: continue
        a, b = (2e3 * (X[:, j, 0] @ wj).mean() for X in (U, Um)); step = np.zeros(z + 1)
        np.add.at(step, done + 1, np.where(left, a, b)); bu[name] = np.cumsum(step).tolist()
    if tm:
        du = tm["du"][0].copy() * 1e3; du[:, 2] -= du[i, 2] @ w; arr["temper"] = du.astype(np.float32)
    h = mesh_header(gm, ring); h.update(kind="ring", timing=o["heat2"].timing, process=o["process"].as_dict(), basis_error=err, buildup=bu, fields=list(f))
    return pack(h, arr)


def from_sector(o, recs):
    """Viewer file of a sector gear with its distortion. The displacement of every tooth pitch comes from the solver as it is."""
    from ringsim.distortion import ranks
    from ringsim.ring import mirror_nodes
    g = o["model"]; gm, fem, ring = g.gm, g.fem, o["ring"]; arr = mesh_arrays(gm, mirror_nodes(gm)); f = heat_fields(o["heat2"]); f.update(stress_fields(fem, o["gap2"]["stress"])); f["peeq"] = 100 * nodal(fem, o["gap2"]["state"].peeq)
    t1, T1 = _frames(recs[0].out); t2, T2 = _frames(recs[1].out); arr.update({"f_" + k: v.astype(np.float16) for k, v in f.items()})
    arr.update(T1=T1.astype(np.float16), T2=T2.astype(np.float16), t1=t1.astype(np.float32), t2=t2.astype(np.float32), hv1=o["heat1"].HV.astype(np.float16), ranks=ranks(o["setup"].order, ring.arc_teeth + 1).astype(np.uint16))
    err = with_ends(arr, gm, ring, o["ends"], o["heat1"], np.asarray(o["u"])); h = mesh_header(gm, ring); h.update(kind="ring", timing=o["heat2"].timing, process=o["process"].as_dict(), basis_error=err, fields=list(f)); return pack(h, arr)


def from_gear(r1, r2, recs, order):
    """Viewer file of a hardening-only run: two gaps heated one after the other, no stress, no distortion."""
    from ringsim.distortion import ranks
    from ringsim.ring import mirror_nodes
    gm = r1.mesh; f = heat_fields(r2); t1, T1 = _frames(recs[0].out); t2, T2 = _frames(recs[1].out); arr = mesh_arrays(gm, mirror_nodes(gm))
    arr.update({"f_" + k: v.astype(np.float16) for k, v in f.items()})
    arr.update(T1=T1.astype(np.float16), T2=T2.astype(np.float16), t1=t1.astype(np.float32), t2=t2.astype(np.float32), hv1=r1.HV.astype(np.float16), ranks=ranks(order, r1.ring.arc_teeth + 1 if is_sector(r1.ring) else r1.ring.teeth).astype(np.uint16))
    if is_sector(r1.ring): with_ends(arr, gm, r1.ring, heat=r1)
    h = mesh_header(gm, r1.ring); h.update(kind="gear", timing=r2.timing, process=r2.process.as_dict(), fields=list(f)); return pack(h, arr)


def from_heat(r, rec):
    """Viewer file of a single-gap heat run: no change of shape, no stress."""
    from ringsim.ring import mirror_nodes
    gm = r.mesh; f = heat_fields(r); t1, T1 = _frames(rec.out); arr = mesh_arrays(gm, mirror_nodes(gm))
    arr.update({"f_" + k: v.astype(np.float16) for k, v in f.items()}); arr.update(T1=T1.astype(np.float16), t1=t1.astype(np.float32), hv1=r.HV.astype(np.float16))
    h = mesh_header(gm, r.ring); h.update(kind="heat", timing=r.timing, process=r.process.as_dict(), fields=list(f))
    return pack(h, arr)


def from_geometry(ring, h=2.5):
    """Viewer file of the ring before any calculation, for the live preview."""
    from ringsim.geometry import build_mesh
    from ringsim.ring import mirror_nodes
    gm = build_mesh(ring, h=h); hd = mesh_header(gm, ring); hd.update(kind="geometry", fields=[])
    arr = mesh_arrays(gm, mirror_nodes(gm))
    if is_sector(ring): with_ends(arr, gm, ring)
    return pack(hd, arr)
