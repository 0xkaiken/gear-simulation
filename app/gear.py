"""The gear as the page describes it, and the full set of dimensions the solver needs.

Only the gear is heat treated. The page therefore asks for the gear and for the little that the steel around it
adds: how thick it is behind the teeth and the shoulder that ends the scan. Every other dimension of the bearing is filled in here and
has no part in the calculation."""
from ringsim.geometry import Ring

KINDS = {"C": "Internal gear", "A": "External gear on the body", "De": "External gear on a flange"}
START = {"C": dict(module=14.0, teeth=68, face=54.0, wall=56.5, shoulder=10.0, depth=50.0), "A": dict(module=8.0, teeth=148, face=54.0, wall=32.0, shoulder=10.0, depth=30.0),
         "De": dict(module=8.0, teeth=148, face=10.0, wall=32.0, shoulder=54.0, depth=12.0)}
# settings that the calculation needs but that do not change the hardened gear noticeably; kept at their standard value and off the page
SHAPE = ("module", "teeth", "pressure_angle", "addendum", "dedendum", "fillet", "profile_shift", "tooth_thinning")
ZERO = dict(profile_shift=0.0, tooth_thinning=0.0)      # not in designs made before solver 0.7.0
HIDDEN = {"emissivity", "air_htc", "end_quench_time", "quench_length"}


def radii(module, teeth, internal, addendum=1.0, dedendum=1.25):
    s = -1 if internal else 1; r = module * teeth / 2
    return r + s * addendum * module, r - s * dedendum * module


def from_ring(q):
    """Page values of a stored ring."""
    q = ZERO | q; k = q["gear_location"]; tip, root = radii(q["module"], q["teeth"], k == "C", q["addendum"], q["dedendum"]); g = {n: q[n] for n in SHAPE}; wall = abs(q["DL"] / 2 - root)
    if k == "C": g.update(face=q["Hi"] - q["flange"], shoulder=q["flange"], depth=tip - q["Di"] / 2)
    elif k == "A": g.update(face=q["He"] - q["flange"], shoulder=q["flange"], depth=q["De"] / 2 - tip)
    else: g.update(face=q["flange"], shoulder=q["He"] - q["flange"], depth=root - q["A"] / 2)
    return dict(g, kind=k, wall=wall, **{}) | {n: round(float(v), 4) for n, v in dict(wall=wall, face=g["face"], shoulder=g["shoulder"], depth=g["depth"]).items()}


def to_ring(g):
    """Solver dimensions; raises ValueError with a sentence for the page when the gear can't exist."""
    g = ZERO | g; k = g["kind"]; m, z = g["module"], g["teeth"]; tip, root = radii(m, z, k == "C", g["addendum"], g["dedendum"]); sh, fa = g["shoulder"], g["face"]; q = {n: g[n] for n in SHAPE}
    if k == "C":
        DL = 2 * (root + g["wall"]); Di = 2 * (tip - g["depth"])
        if Di <= 10: raise ValueError("The shoulder reaches past the centre. Make it lower.")
        q.update(C=2 * tip, DL=DL, Di=Di, Li=tip - g["depth"] + tip, Hi=fa + sh, He=fa + sh, flange=sh, A=DL + 40, Le=DL + 70, De=DL + 100)
    else:
        DL = 2 * (root - g["wall"])
        if DL <= 60: raise ValueError("The steel behind the teeth is thicker than the gear's radius.")
        q.update(DL=DL, C=DL - 40, Li=DL - 45, Di=DL - 50)
        if k == "A": De = 2 * (tip + g["depth"]); q.update(A=2 * tip, De=De, Le=tip + De / 2, He=sh + fa, Hi=sh + fa, flange=sh)
        else:
            A = 2 * (root - g["depth"])
            if A <= DL + 4: raise ValueError("The step behind the flange is deeper than the steel behind the teeth.")
            q.update(De=2 * tip, A=A, Le=A / 2 + tip, He=sh + fa, Hi=sh + fa, flange=fa)
    q.update(gear_location=k, H=fa + sh + 16.0); q = {n: v if isinstance(v, (str, int)) else round(float(v), 6) for n, v in q.items()}; Ring(**q); return q


def text(q):
    g = from_ring(q); return f"{KINDS[g['kind']]}, module {g['module']:g}, {g['teeth']} teeth, face width {g['face']:g} mm"


def rows(q):
    """(name, value, unit) of the gear for the report and for comparisons."""
    g = from_ring(q); tip, root = radii(g["module"], g["teeth"], g["kind"] == "C", g["addendum"], g["dedendum"]); L = LABELS[g["kind"]]
    return [("Gear", KINDS[g["kind"]], ""), ("Module", g["module"], "mm"), ("Number of teeth", g["teeth"], ""), ("Tooth tip diameter", 2 * tip, "mm"), ("Tooth root diameter", 2 * root, "mm"), ("Face width", g["face"], "mm"), ("Pressure angle", g["pressure_angle"], "°"),
            ("Tooth head height", g["addendum"], "× module"), ("Tooth foot height", g["dedendum"], "× module"), ("Root radius", g["fillet"], "× module"), ("Profile shift", g["profile_shift"], "× module"), ("Tooth thinning", g["tooth_thinning"], "mm"), ("Steel behind the tooth root", g["wall"], "mm"), (L[0], g["shoulder"], "mm"), (L[1], g["depth"], "mm")]


LABELS = {"C": ("Shoulder at the scan end, thickness", "Shoulder at the scan end, height above the tips"), "A": ("Shoulder at the scan start, thickness", "Shoulder at the scan start, height above the tips"), "De": ("Body beside the gear, width", "Step from the tooth root to the body")}


def unused(process, kind):
    """Process inputs that do nothing with the other settings as they are. They are neither shown nor reported."""
    out = set(HIDDEN) | ({"coil_power"} if process["control"] == "temperature" else {"target_temperature", "power_limit"})
    if not process.get("end_reduction_length"): out.add("end_power_factor")
    if kind == "De": out.add("end_clearance")                  # nothing stands in the coil's way at the scan end
    return out
