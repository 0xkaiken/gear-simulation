"""Phase 2 figures: ring and tooth shape after hardening. Each one carries the calibration label.

All take `o`, a dict with ring, gm (mesh), u (z, n, 3) [m, cylindrical], measures. run_distortion's
result works after `view(o)`."""
import numpy as np
from . import LABEL
from .measure import surfaces

NAME = dict(De="De", A="A", C="C (tooth tips)", root="Tooth root", DL="DL (raceway)", Di="Di")
BLUE, ORANGE, GREY = "#0B5FA5", "#C2540A", "#6B6B6B"


def view(o): return dict(ring=o["ring"], gm=o["model"].gm, u=o["u"], measures=o["measures"], ends=o.get("ends"))


def _outline(gm, ring):
    """Closed outline of the ring section in the middle of the tooth: node numbers in order."""
    nc = gm.info["nc"]; col, row = gm.node2d % nc, gm.node2d // nc; c = gm.info["nA"] + gm.info["nT"] // 2
    on = np.where(col == c)[0]; lay = gm.layer[on]; rw = row[on]; grid = {(l, r): n for l, r, n in zip(lay, rw, on)}
    edges = {}
    for (l, r) in grid:                                              # boundary edges of the cells in this plane
        if all(k in grid for k in ((l+1, r), (l, r+1), (l+1, r+1))):
            for a, b in (((l, r), (l+1, r)), ((l+1, r), (l+1, r+1)), ((l+1, r+1), (l, r+1)), ((l, r+1), (l, r))):
                if (b, a) in edges: del edges[(b, a)]
                else: edges[(a, b)] = 1
    nxt = dict(edges.keys()); start = next(iter(nxt)); path = [start]; k = nxt[start]
    while k != start and len(path) < 10000:
        path.append(k); k = nxt[k]
    return np.array([grid[q] for q in path + [start]])


def section_shape(o, plt):
    """Ring section before and after, change magnified."""
    gm, ring, u = o["gm"], o["ring"], o["u"].mean(0) * 1e3; i = _outline(gm, ring)
    r, z = np.hypot(*gm.p[:2, i]) * 1e3, gm.p[2, i] * 1e3; w = np.hypot(np.ptp(r), np.ptp(z)); big = np.abs(u[i][:, [0, 2]]).max()
    uz = u[i, 2] - u[i, 2][z < 1e-6].mean(); f = float(f"{0.10*w/max(big, 1e-6):.0e}")
    fig, ax = plt.subplots(figsize=(6, 5), layout="constrained")
    ax.plot(r, z, "--", color=GREY, lw=1.4, label="before"); ax.fill(r + f*u[i, 0], z + f*uz, color=BLUE, alpha=.12, lw=0)
    ax.plot(r + f*u[i, 0], z + f*uz, "-", color=BLUE, lw=1.8, label=f"after, change drawn {f:.0f} times larger")
    ax.set_aspect("equal"); ax.invert_yaxis(); ax.set_xlabel("Radius (mm)"); ax.set_ylabel("Height from the drawing's upper face (mm)"); ax.margins(.05)
    fig.legend(*ax.get_legend_handles_labels(), loc="outside lower center", ncols=2, frameon=False); ax.set_title("Ring section through a tooth", loc="left"); return fig


def around_ring(o, plt):
    """Radius change around the ring at the raceway and tooth tips."""
    M = o["measures"]; a = M["angle_deg"]; tip = o["ring"].gear_location; keys = [k for k in (tip, "DL") if k in M["diameters"]]
    S = surfaces(o["gm"], o["ring"]); fig, ax = plt.subplots(len(keys), 1, figsize=(6.5, 4.6), sharex=True, layout="constrained")
    for x, k, c in zip(np.atleast_1d(ax), keys, (ORANGE, BLUE)):
        i, w = S[k]; v = o["u"][:, i, 0] @ w * 1e6; x.plot(a, v, "-o", ms=3, lw=1.4, color=c); x.margins(.04)
        x.set_title(NAME.get(k, k), loc="left"); x.set_ylabel("Radius change (µm)"); x.grid(axis="y", color="#E4E4E4", lw=.7)
    x.set_xlabel("Angle from the first hardened gap (degrees)"); x.set_xticks(np.arange(0, 361, 45)); return fig


def tooth_shape(o, plt):
    """Tooth section at mid height and flank line along the height."""
    from .measure import flank_lines
    gm, ring, u = o["gm"], o["ring"], o["u"].mean(0) * 1e3; F, zz = flank_lines(gm, ring); T = o["measures"]["teeth"]; nc = gm.info["nc"]
    fig, ax = plt.subplots(1, 2, figsize=(9.5, 4.4), layout="constrained", gridspec_kw=dict(width_ratios=[1.1, 1]))
    k = len(zz) // 2; al = np.pi / ring.teeth; row = gm.node2d // nc; col = gm.node2d % nc; lay = F["left"][0]
    L = gm.layer[lay[k, 0]]; jr, jt = gm.info["j_root"], gm.info["j_tip"]; nA, nT = gm.info["nA"], gm.info["nT"]
    sel = {(row[n], col[n]): n for n in np.where(gm.layer == L)[0]}
    path = [sel[(jr, c)] for c in range(nA + 1)] + [sel[(j, nA)] for j in range(jr + 1, jt + 1)] + [sel[(jt, c)] for c in range(nA + 1, nA + nT)] \
        + [sel[(j, nA + nT)] for j in range(jt, jr - 1, -1)] + [sel[(jr, c)] for c in range(nA + nT + 1, nc)]
    path = np.array(path); th = np.arctan2(gm.p[0, path], gm.p[1, path]) - al; r = np.hypot(*gm.p[:2, path]) * 1e3; s = -1 if ring.internal else 1
    d = u[path]; f = float(f"{0.15*abs(ring.r_tip-ring.r_root)/np.abs(d[:, :2]).max():.0e}")
    X = lambda r, th: (r*np.sin(th), s*(r*np.cos(th) - ring.r_root)); a, b = X(r, th); a2, b2 = X(r + f*d[:, 0], th + f*d[:, 1]/r)
    ax[0].plot(a, b, "--", color=GREY, lw=1.4, label="before"); ax[0].plot(a2, b2, color=BLUE, lw=1.8, label=f"after, {f:.0f} times larger"); ax[0].set_aspect("equal"); ax[0].margins(.05)
    ax[0].set_xlabel("Along the circumference (mm)"); ax[0].set_ylabel("Height above tooth root (mm)"); ax[0].set_title("Tooth at mid height", loc="left"); ax[0].legend(frameon=False, loc="upper right")
    y0, y1 = ax[0].get_ylim(); ax[0].set_ylim(y0, y1 + .28*(y1 - y0))
    for side, c, m in (("left", BLUE, "o"), ("right", ORANGE, "s")):
        ax[1].plot(T[side]["lead"].mean(0)*1e3, zz, "-", marker=m, ms=4, lw=1.6, color=c, label=f"{side} flank")
    ax[1].axvline(0, color=GREY, lw=1); ax[1].invert_yaxis(); ax[1].set_xlabel("Flank shift normal to its surface (µm)"); ax[1].set_ylabel("Height from the drawing's upper face (mm)")
    ax[1].set_title("Flank along the height, pitch circle", loc="left"); ax[1].legend(frameon=False); ax[1].margins(.06); return fig


def arc_shape(o, plt):
    """Sector gear seen from above, before and after, and the shift of its back surface along the arc."""
    B, ring = o["measures"]["back"], o["ring"]; a = np.radians(B["angle_deg"]); R = ring.r_back; fig, ax = plt.subplots(1, 2, figsize=(9.5, 3.9), layout="constrained", gridspec_kw=dict(width_ratios=[1.2, 1]))
    f = float(f"{0.06 * R * max(np.sin(min(a.max(), np.pi / 2)), .3) / max(np.abs(B['radial']).max(), 1e-9):.0e}"); s = 1 if ring.internal else -1; y0 = R * np.cos(a.max())
    for r, d, k in ((R, 0, dict(ls="--", color=GREY, lw=1.4, label="before")), (R, f * B["radial"], dict(color=BLUE, lw=1.8, label=f"after, change drawn {f:.0f} times larger"))):
        ax[0].plot((r + d) * np.sin(a), (r + d) * np.cos(a) - y0, **k)
    for r, n in ((ring.r_tip, "tip circle"), (ring.r_root, "root circle")): ax[0].plot(r * np.sin(a), r * np.cos(a) - y0, color=GREY, lw=.8, alpha=.6)
    ax[0].set_aspect("equal"); ax[0].margins(.05); ax[0].set_xlabel("Across the part (mm)"); ax[0].set_ylabel("Along its middle line (mm)"); ax[0].set_title("Back surface from above, tip and root circle thin", loc="left")
    fig.legend(*ax[0].get_legend_handles_labels(), loc="outside lower center", ncols=2, frameon=False)
    ax[1].plot(B["angle_deg"], B["radial"] * 1e3, color=BLUE, lw=1.6); ax[1].axhline(0, color=GREY, lw=.8); ax[1].margins(.04); ax[1].grid(axis="y", color="#E4E4E4", lw=.7)
    ax[1].set_xlabel("Angle from the middle, scan of gaps from left to right (degrees)"); ax[1].set_ylabel("Radial shift (µm)"); ax[1].set_title("Back surface along the arc", loc="left"); return fig


def along_teeth(o, plt):
    """Pitch and thickness of every tooth of a sector gear."""
    T = o["measures"]["teeth"]; n = np.arange(1, len(T["thickness"]) + 1); fig, ax = plt.subplots(2, 1, figsize=(6.5, 4.6), sharex=True, layout="constrained")
    for k, c, m in (("left", BLUE, "o"), ("right", ORANGE, "s")): ax[0].plot(n[:-1] + .5, T[k]["single_pitch"] * 1e3, "-", marker=m, ms=4, lw=1.4, color=c, label=f"{k} flanks")
    ax[0].legend(frameon=False, loc="best"); ax[0].set_ylabel("Pitch change (µm)"); ax[0].set_title("Distance to the next tooth, pitch circle", loc="left"); ax[1].plot(n, T["thickness"] * 1e3, "-o", ms=4, lw=1.4, color=BLUE)
    ax[1].set_ylabel("Thickness change (µm)"); ax[1].set_title("Tooth thickness, pitch circle", loc="left"); ax[1].set_xlabel("Tooth, counted from the gap hardened first")
    for x in ax: x.margins(.05, .12); x.grid(axis="y", color="#E4E4E4", lw=.7)
    ax[1].xaxis.get_major_locator().set_params(integer=True); return fig


SECTOR = dict(arc_shape=arc_shape, along_teeth=along_teeth, tooth_shape=tooth_shape)
ALL = dict(ring_section=section_shape, around_ring=around_ring, tooth_shape=tooth_shape)
def save_all(o, folder, tag=LABEL):
    import matplotlib.pyplot as plt
    from pathlib import Path
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True); out = []
    with plt.rc_context({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 200}):
        for n, f in (SECTOR if o.get("ends") is not None else ALL).items():
            fig = f(o, plt); fig.suptitle(tag, fontsize=9, color=GREY, x=0.99, ha="right"); fig.savefig(folder / f"{n}.png"); plt.close(fig); out.append(folder / f"{n}.png")
    return out
