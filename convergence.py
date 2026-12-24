"""Mesh and time-step convergence of the reference case.
Usage: python convergence.py h dt outfile.json"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ringsim.solver import depth_lines, shd_along, simulate


def one(h, dt, out):
    r = simulate(h=h, dt=dt, dt_max=max(0.5, 10*dt), verbose=True); z0, z1 = r.ring.gear_zone; L = z1 - z0
    d = {n: {k: v[2] for k, v in depth_lines_at(r, z0 + f*L).items()} for n, f in (("start", .1), ("middle", .5), ("end", .85))}
    zz, a = shd_along(r)
    json.dump(dict(h=h, dt=dt, nodes=r.mesh.info["nodes"], wall_s=r.wall, energy_error=r.energy["error"], depth=d,
                   z=zz.tolist(), root=a["root"].tolist(), flank=a["flank"].tolist(), P=float(r.hist["P"].max()),
                   Tmax=float(r.Tmax.max()), Tnb=float(r.neighbour_Tmax), t=r.hist["t"].tolist(),
                   probes={k: v.tolist() for k, v in r.probes.items()}), open(out, "w"), default=float)


def depth_lines_at(r, z):
    """Depths interpolated to height z, so meshes with other layers compare fairly."""
    import numpy as np
    zz, a = shd_along(r)
    return {k: (None, None, float(np.interp(z, zz, v))) for k, v in a.items()}


if __name__ == "__main__":
    one(float(sys.argv[1]), float(sys.argv[2]), sys.argv[3])
