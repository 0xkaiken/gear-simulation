"""Mesh, time-step and sensitivity runs of the ring distortion model.
Usage: python study.py name '{"h": 3.0, "setup": {...}, "ring": {...}, "process": {...}, "material": {...}}' folder"""
import json, pickle, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ringsim.distortion import Setup, run_distortion
from ringsim.geometry import Ring
from ringsim.materials import Material
from ringsim.measure import table
from ringsim.process import Process


def one(name, c, folder):
    o = run_distortion(Ring(**c.get("ring", {})), Material(c.get("name", "42CrMo4 Q+T"), c.get("material")), Process(**c.get("process", {})),
                       Setup(**c.get("setup", {})), h=c.get("h", 3.0), dt=c.get("dt", 0.1), h_ring=c.get("h_ring", 3.5), dz=c.get("dz", 1.0), depth=c.get("depth"), verbose=True)
    rows = table(o["measures"]); f = Path(folder); f.mkdir(parents=True, exist_ok=True)
    json.dump(dict(name=name, case=c, nodes=o["model"].gm.info["nodes"], wall=o["wall"], warnings=o["warnings"], values={k: v for k, v, _ in rows},
                   residual=[o[g]["residual"] for g in ("gap1", "gap2")], peeq=float(o["gap2"]["state"].peeq.max())), open(f / f"{name}.json", "w"), indent=1, default=float)
    g = o["model"].gm; k = dict(p=g.p, t=g.t, node2d=g.node2d, layer=g.layer, z=g.z, info=g.info, p2d=g.p2d, measures=o["measures"],
         u=o["u"].astype(np.float32), HV=o["heat2"].HV, u1=o["gap1"]["u"], u2=o["gap2"]["u"], stress=o["gap2"]["stress"].mean(0).astype(np.float32), peeq=o["gap2"]["state"].peeq.mean(0))
    pickle.dump(k, open(f / f"{name}.pkl", "wb"))
    for r in rows: print(f"{r[0]:60s} {r[1]:9.4f}")


if __name__ == "__main__":
    one(sys.argv[1], json.loads(sys.argv[2]), sys.argv[3])
