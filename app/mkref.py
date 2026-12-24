"""Rebuild reference.json: python mkref.py <reference results.json> <mesh_band.json>
mesh_band.json comes from the solver's mesh series: correction and scatter of every result on every mesh, as shares."""
import json, sys
from pathlib import Path

r, m = (json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:3])
rel = {q["name"]: min(abs(w / q["value"]), 1.5) for q, w in zip(r["rows"], r["half_range"]) if q["value"]}
out = dict(about="Reference ring: placeholder internal gear, module 14, 42CrMo4 Q+T. relative: 90 % half range / value. mesh: " + m["about"], solver=r["version"], mesh={k: q["mesh"] for k, q in m["quantities"].items()}, relative=rel)
(Path(__file__).parent / "reference.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); print(len(rel), len(out["mesh"]))
