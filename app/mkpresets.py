"""Write the presets that come with the tool."""
import copy, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import store
fast = dict(scan_speed=8.0, heat_up_time=1.0, start_dwell=0.3, end_dwell=0.5)
for n, ring, pr, su, mat in (("Internal gear, module 14 (example ring)", {}, {}, {}, None), ("Internal gear, module 14, every second gap first", {}, {}, dict(order="skip"), None), ("Internal gear, module 14, clamped", {}, {}, dict(fixture_stiffness=1e10), None),
      ("Gear on the flange De, module 8", dict(gear_location="De", module=8.0, teeth=148), fast, {}, None), ("Gear on the body A, module 8", dict(gear_location="A", module=8.0, teeth=148, A=1200.0, De=1260.0, Le=1230.0), fast, {}, None),
      ("Internal gear, module 14, C45 normalized", {}, {}, {}, "C45 normalized"), ("Internal gear, module 14, 50Mn normalized", {}, {}, {}, "50Mn normalized")):
    c = copy.deepcopy(store.default_case()); c["ring"].update(ring); c["process"].update(pr); c["setup"].update(su)
    if mat: c["material"]["name"] = mat
    store.save_preset(n, c)
