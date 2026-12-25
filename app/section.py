"""The gear along the tooth, from the scan start to the scan end, in the plane through the middle of a tooth gap.

The values are those of the calculated mesh nodes in that plane. x is the distance from the scan start, depth is measured from the tooth root into the steel."""
import numpy as np
import fields

MAPS = {"HV": ("Hardness", "HV", 1), "Tmax": ("Peak temperature", "°C", 1), "hoop": ("Hoop stress left after hardening", "MPa", 1), "axial": ("Axial stress left after hardening", "MPa", 1)}


def load(run):
    """Nodes, cells and lines of the section."""
    h, a = fields.unpack((run["folder"] / "view.bin").read_bytes()); p = a["p"].astype(float); s = 1 if h["internal"] else -1; g0, g1 = h["info"]["gear_layers"]; z0 = h["gear_zone"][0]; lim = run["case"].get("hardness_limit_HV", 550)
    r = np.hypot(p[:, 0], p[:, 1]); on = (a["side"] == 1) & (a["layer"] >= g0) & (a["layer"] <= g1); q = a["hex"][a["cgear"] > 0]
    F = np.concatenate([q[:, f] for f in ([0, 1, 4, 2], [3, 5, 7, 6], [0, 1, 5, 3], [2, 4, 7, 6], [0, 2, 6, 3], [1, 4, 7, 5])]); F = F[on[F].all(1)]
    x, d = p[:, 2] - z0, np.maximum(s * (r - h["r_root"]), 0); lay = np.arange(g0, g1 + 1); v = {k: a["f_" + k].astype(float) for k in MAPS if "f_" + k in a}
    prof = np.array(h["profile"]); f = prof[np.argmin(abs(np.hypot(*prof[:, :2].T) - h["r_pitch"]))]
    out = dict(x=np.array([x[a["layer"] == l].mean() for l in lay]), faces=F, nx=x, nd=d, v=v, length=h["gear_zone"][1] - z0, band=h["band"], limit=lim, root={}, sub={}, flank={})
    for l in lay:
        i = np.flatnonzero(on & (a["layer"] == l)); i = i[np.argsort(d[i])]; j = np.flatnonzero(a["layer"] == l); j = j[np.argmin(np.hypot(p[j, 0] - f[0], p[j, 1] - f[1]))]
        for k, w in v.items(): out["root"].setdefault(k, []).append(w[i[0]]); out["sub"].setdefault(k, []).append(w[i[np.argmin(abs(d[i] - 2))]]); out["flank"].setdefault(k, []).append(w[j])
        out["below"] = float(d[i][np.argmin(abs(d[i] - 2))])
    z = run["series"]; out["depth"] = np.interp(out["x"], z["z"] - z["z"][0], z["depth_root"]); out["step"] = float(np.diff(out["x"]).max())     # the depth of the Result page: read with the peak temperature, not straight between two nodes
    for k in ("root", "sub", "flank"): out[k] = {n: np.array(w) for n, w in out[k].items()}
    out["zone"] = zone(out["x"], out["root"]["HV"], lim); return out


def zone(x, hv, lim):
    """Start and end of the length whose surface reaches the hardness limit, or None. Straight line between two mesh layers."""
    i = np.flatnonzero(hv >= lim)
    if not len(i): return None
    a, b = i[0], i[-1]; cut = lambda m, n: float(x[m] + (x[n] - x[m]) * (lim - hv[m]) / (hv[n] - hv[m]))
    return (float(x[0]) if a == 0 else cut(a - 1, a), float(x[-1]) if b == len(x) - 1 else cut(b, b + 1))


def outline(s):
    """Lower edge of the hardened zone, closed at both ends of the hardened length."""
    if not s["zone"]: return [], []
    a, b = s["zone"]; x = s["x"]; i = (x > a) & (x < b); q = np.r_[a, x[i], b]; return q, np.r_[0 if a > 0 else s["depth"][0], s["depth"][i], 0 if b < s["length"] else s["depth"][-1]]


def rows(s):
    """(name, value in mm, meaning) of the lengths along the gear."""
    if not s["zone"]: return []
    a, b = s["zone"]; mid = float(np.interp(s["length"] / 2, s["x"], s["depth"]))
    return [("Face width", s["length"], "From the scan start to the scan end"), ("Hardened length at the root", b - a, f"Surface at {s['limit']:g} HV or more; ends known to about {s['step']:g} mm"), ("Soft at the scan start", a, "Surface below the limit"), ("Soft at the scan end", s["length"] - b, "Surface below the limit"), ("Hardened depth at mid length", mid, "Below the root, middle of the tooth gap"), ("Largest hardened depth", float(s["depth"].max()), f"At {s['x'][s['depth'].argmax()]:.1f} mm from the scan start")]


def figure(s, field="HV", size=(9.6, 3.5), mesh=False):
    """Map of the section to scale in both directions, with the hardened zone dimensioned."""
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.tri import Triangulation
    from report import RC, STEEL
    name, unit, _ = MAPS[field]; v = s["v"][field]; F = s["faces"]; L = s["length"]; deep = min(s["band"], max(12.0, 3 * s["depth"].max())); used = np.unique(F); lo, hi = v[used].min(), v[used].max(); stress = field in ("hoop", "axial"); m = max(abs(lo), abs(hi))
    tri = Triangulation(s["nx"], s["nd"], np.r_[F[:, [0, 1, 2]], F[:, [0, 2, 3]]])
    with plt.rc_context({**RC, "axes.grid": False}):
        fig, ax = plt.subplots(figsize=size, layout="constrained"); c = ax.tripcolor(tri, v, shading="gouraud", rasterized=True, **(dict(cmap="RdBu_r", vmin=-m, vmax=m) if stress else dict(cmap=STEEL if field == "HV" else "inferno", vmin=lo, vmax=hi)))
        if mesh: ax.add_collection(LineCollection(np.stack([s["nx"], s["nd"]], -1)[F[:, [0, 1, 2, 3, 0]]], colors="#10151a", linewidths=.35, alpha=.6))
        if s["depth"].max() > 0: ax.plot(*outline(s), color="#10151a" if stress else "#ffffff", lw=1.8, clip_on=False)
        dim = dict(arrowstyle="<|-|>", color="#1a2129", lw=.8, shrinkA=0, shrinkB=0, mutation_scale=8); u = deep * .085
        def h(a, b, y, t):
            for q in (a, b): ax.plot([q, q], [-.25 * u, y - .4 * u], color="#1a2129", lw=.6, clip_on=False)
            ax.annotate("", (a, y), (b, y), arrowprops=dim, annotation_clip=False); wide = b - a > .13 * L; ax.text((a + b) / 2 if wide else b + .006 * L if b < .9 * L else b + .01 * L, y - .25 * u if wide else y, t, ha="center" if wide else "left", va="bottom" if wide else "center", fontsize=8.5)
        h(0, L, -4.4 * u, f"Face width {L:g} mm")
        if s["zone"]:
            a, b = s["zone"]; h(a, b, -1.9 * u, f"Hardened {b - a:.0f} mm")
            if a > .3: h(0, a, -1.9 * u, "") ; ax.text(-.008 * L, -1.9 * u, f"Soft {a:.0f} mm", ha="right", va="center", fontsize=8.5)
            if L - b > .3: h(b, L, -1.9 * u, f"Soft {L - b:.0f} mm")
            d = float(np.interp(L / 2, s["x"], s["depth"])); ink = "#ffffff" if not stress else "#1a2129"
            if d > .2: ax.annotate("", (L / 2, 0), (L / 2, d), arrowprops=dict(dim, color="#1a2129")); ax.text(L / 2 + .008 * L, d + .9 * u, f"Depth {d:.2f} mm", color=ink, fontsize=8.5, va="center")
        ax.set_xlim(0, L); ax.set_ylim(deep, 0); ax.set_aspect("equal" if .2 < deep / L * size[0] / size[1] < 1.1 else "auto"); ax.set(xlabel="Distance from the scan start (mm)", ylabel="Depth (mm)")
        for q in ("top", "right"): ax.spines[q].set_visible(True)
        fig.colorbar(c, ax=ax, label=f"{name} ({unit})", pad=.1 if s["zone"] and L - s["zone"][1] > .3 else .02, shrink=.9)
    return fig
