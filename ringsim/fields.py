"""3D fields of one ring run in a single .npz file, for viewers and later study.

  save(o, "fields.npz")      o = result of run_distortion
  f = load("fields.npz")     dict of arrays

One tooth pitch is stored; the ring is that pitch turned teeth times (see ring_points).
  nodes (n, 3) mm       x, y, z of one pitch, ring axis = z, z = 0 on the drawing's upper face
  hexes (ne, 8)         corners of each cell in VTK order (cell type 12)
  teeth, pitch_deg      number of pitches and their angle; pitch p is turned clockwise (x = r sin a, y = r cos a) by p * pitch_deg
  u (teeth, n, 3) mm    change of shape of every pitch: radial, along the circumference, axial
  time1, T1 (nt, n) C   temperature while the first gap is hardened; time2, T2 the same for the next gap
  Tmax (n) C            highest temperature of the second pass
  M B P F A O (n)       final shares of new martensite, bainite, pearlite, ferrite, austenite and unchanged steel
  HV (n)                hardness
  stress (n, 6) MPa     xx yy zz xy yz zx in the pitch after the second gap, before its later neighbours are hardened
  mises (n) MPa, plastic_strain (n)
  label                 how far the result can be trusted, to be shown with every picture"""
import numpy as np
from . import LABEL

VTK = [0, 2, 6, 3, 1, 4, 7, 5]


def _nodal(fem, v):
    """Volume-weighted mean at the nodes of values at the integration points (gp, ne, ...)."""
    w = fem.w.reshape(fem.w.shape + (1,) * (v.ndim - 2)); e = (v * w).sum(0); i = fem.t.T.ravel(); n = fem.n
    a = np.bincount(i, np.repeat(fem.vol, 8), n); e = np.repeat(e.reshape(fem.ne, -1), 8, 0)
    return np.stack([np.bincount(i, e[:, k], n) / a for k in range(e.shape[1])], 1).reshape((n,) + v.shape[2:])


def collect(o, label=LABEL):
    from .metallurgy import hardness
    g, r2 = o["model"], o["heat2"]; fem, gm, z = g.fem, g.gm, o["ring"].teeth; f32 = lambda a: np.asarray(a, np.float32)
    s = _nodal(fem, o["gap2"]["stress"]) / 1e6; m = s[:, :3].mean(1); d = s.copy(); d[:, :3] -= m[:, None]
    q = dict(nodes=gm.p.T * 1e3, hexes=gm.t[VTK].T.astype(np.int32), teeth=np.array(z), pitch_deg=np.array(360 / z), u=f32(o["u"] * 1e3))
    for k in (1, 2):
        q[f"time{k}"] = np.array([a[0] for a in o[f"snaps{k}"]]); q[f"T{k}"] = np.stack([f32(a[1]) for a in o[f"snaps{k}"]])
    q.update(Tmax=f32(r2.Tmax), HV=f32(hardness(o["material"], r2.phases, np.where(r2.vr0 > 0, r2.vr0, 1.0), r2.HP)), stress=f32(s),
             mises=f32(np.sqrt(1.5 * (d[:, :3]**2).sum(1) + 3 * (d[:, 3:]**2).sum(1))), plastic_strain=f32(_nodal(fem, o["gap2"]["state"].peeq[..., None])[:, 0]), label=np.array(label))
    q.update({k: f32(v) for k, v in r2.phases.items()}); return q


def save(o, path, label=LABEL): np.savez_compressed(path, **collect(o, label))


def load(path):
    with np.load(path) as f:
        return {k: f[k] for k in f.files}


def ring_points(f, pitches=None, scale=0.0):
    """Node positions (p, n, 3) mm of the chosen pitches; scale enlarges the change of shape."""
    p = np.arange(int(f["teeth"])) if pitches is None else np.asarray(pitches); x, y, z = f["nodes"].T
    r, a = np.hypot(x, y), np.arctan2(x, y); t = a[None] + np.radians(float(f["pitch_deg"])) * p[:, None]; u = f["u"][p] * scale
    R, c, s = r + u[..., 0], np.cos(t), np.sin(t); return np.stack([R * s + u[..., 1] * c, R * c - u[..., 1] * s, z + u[..., 2]], -1)
