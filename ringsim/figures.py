"""Phase 1 figures. Each one carries the calibration label."""
import numpy as np
from matplotlib.tri import Triangulation
from . import LABEL
from .solver import depth_lines, shd_along

COL = {"root": "#0B5FA5", "flank": "#C2540A"}


def temperature_history(r, plt):
    fig, ax = plt.subplots(1, 2, figsize=(9, 4), gridspec_kw=dict(width_ratios=[1.7, 1]), layout="constrained")
    t = r.hist["t"]; style = {"root": ("#0B5FA5", "-"), "flank": ("#C2540A", "-"), "2 mm below root": ("#0B5FA5", "--"),
                              "4 mm below root": ("#0B5FA5", "-."), "8 mm below root": ("#0B5FA5", ":"),
                              "neighbour flank": ("#5B5B5B", "--")}
    name = {"root": "root surface", "flank": "flank surface", "neighbour flank": "flank of next gap"}
    for a in ax:
        for k, v in r.probes.items():
            a.plot(t, v, color=style[k][0], ls=style[k][1], lw=1.6, label=name.get(k, k))
        a.set_xlabel("Time (s)"); a.margins(0.03)
    ax[0].set_ylabel("Temperature (°C)"); ax[0].set_xlim(0, min(r.timing["t_off"] + 15, t[-1])); ax[0].set_ylim(0, None)
    ax[1].set_xlim(0, t[-1]); ax[1].set_ylim(0, None)
    ax[0].set_title("Temperature at mid height of the gear", loc="left"); ax[1].set_title("Full cycle", loc="left")
    fig.legend(*ax[0].get_legend_handles_labels(), loc="outside lower center", ncols=3, frameon=False); return fig


def _grid(gm):
    """Triangles of the gear cross-section, both sides of the heated gap."""
    nr, nc, jr, jt, nA, nT = (gm.info[k] for k in ("nr", "nc", "j_root", "j_tip", "nA", "nT"))
    R, C = np.meshgrid(np.arange(jt), np.arange(nc - 1), indexing="ij")
    ok = (R < jr) | ((C >= nA) & (C < nA + nT)); i = (R*nc + C)[ok]
    return np.concatenate([np.c_[i, i+nc, i+nc+1], np.c_[i, i+nc+1, i+1]])


def hardness_map(r, plt, zmm=None, limit=550.0):
    gm = r.mesh; z = gm.z * 1e3; z0, z1 = r.ring.gear_zone
    zmm = 0.5 * (z0 + z1) if zmm is None else zmm; k = int(np.argmin(abs(z - zmm)))
    full = r.source.full; tri = _grid(gm); P = gm.p2d * 1e3; cm = "cividis"
    v = np.zeros(len(P)); f = full[k]; v[f >= 0] = r.HV[f[f >= 0]]; lev = np.linspace(250, 750, 21)
    fig, ax = plt.subplots(1, 2, figsize=(10, 5), layout="constrained", gridspec_kw=dict(width_ratios=[1.35, 1]))
    r0 = r.ring.r_root; s = 1 if not r.ring.internal else -1
    for sgn in (1, -1):
        T = Triangulation(sgn * P[:, 0], s * (P[:, 1] - r0), tri)
        c = ax[0].tricontourf(T, v, levels=lev, cmap=cm, extend="both")
        ax[0].tricontour(T, v, levels=[limit], colors="white", linewidths=1.4)
    h = abs(r.ring.r_tip - r0); ax[0].set_ylim(-0.6*h, 1.06*h); ax[0].set_aspect("equal"); w = np.pi * r0 / r.ring.teeth * 2.1
    ax[0].set_xlim(-w, w)
    ax[0].set_xlabel("Along the circumference (mm)"); ax[0].set_ylabel("Height above tooth root (mm)")
    ax[0].set_title(f"Cross-section, {z[k]:.0f} mm from the start face", loc="left")
    nc, jr = gm.info["nc"], gm.info["j_root"]; line = np.arange(jr, -1, -1) * nc
    d = np.linalg.norm(P[line] - P[line[0]], axis=1); kk = [i for i in range(len(z)) if z0 - 1e-6 <= z[i] <= z1 + 1e-6]
    H = np.array([r.HV[full[i][line]] for i in kk]); D, Z = np.meshgrid(d, z[kk])
    ax[1].contourf(D, Z, H, levels=lev, cmap=cm, extend="both"); ax[1].contour(D, Z, H, levels=[limit], colors="white", linewidths=1.4)
    ax[1].set_xlim(0, 0.6*h); ax[1].set_ylim(z1, z0); ax[1].set_xlabel("Depth below tooth root (mm)")
    ax[1].set_ylabel("Distance from the start face (mm)"); ax[1].set_title("Section along the scan, tooth root", loc="left")
    fig.colorbar(c, ax=ax, label=f"Hardness (HV); white line = {limit:.0f} HV", shrink=0.85, ticks=np.arange(250, 751, 100)); return fig


def hardness_depth(r, plt, limit=550.0):
    z0, z1 = r.ring.gear_zone; L = z1 - z0
    fig, ax = plt.subplots(1, 2, figsize=(9, 4), sharey=True, layout="constrained")
    for z, ls, n in ((z0 + 0.1*L, "--", "near start"), (z0 + 0.5*L, "-", "middle"), (z1 - 0.1*L, ":", "near end")):
        q = depth_lines(r, z, limit)
        for a, k in zip(ax, ("root", "flank")):
            a.plot(q[k][0], q[k][1], ls=ls, marker="o", ms=3, lw=1.6, color=COL[k], label=f"{n} ({z:.0f} mm)")
            if n == "middle" and q[k][2] > 0:
                a.plot(q[k][2], limit, "D", ms=7, mfc="white", mec=COL[k], mew=1.6, zorder=5, ls="none", label=f"depth, middle: {q[k][2]:.2f} mm")
    for a, k in zip(ax, ("Tooth root", "Flank at the pitch circle")):
        a.axhline(limit, color="#6B6B6B", lw=1); a.set_title(k, loc="left"); a.set_xlabel("Depth below surface (mm)"); a.legend(frameon=False)
        a.set_xlim(-0.2, 8)
    ax[0].set_ylabel("Hardness (HV)"); ax[0].set_ylim(200, 760); return fig


def depth_along(r, plt, limit=550.0):
    z, d = shd_along(r, limit); fig, ax = plt.subplots(figsize=(6.5, 4), layout="constrained")
    for k, m in (("root", "o"), ("flank", "s")):
        ax.plot(z, d[k], marker=m, ms=4, lw=1.6, color=COL[k], label={"root": "tooth root", "flank": "flank, pitch circle"}[k])
    ax.set_xlabel("Distance from the start face (mm)"); ax.set_ylabel(f"Hardened depth at {limit:.0f} HV (mm)")
    ax.set_ylim(-0.1, None); ax.margins(x=0.03); ax.set_title("Hardened depth along the tooth", loc="left"); ax.legend(frameon=False); return fig


ALL = dict(temperature_history=temperature_history, hardness_map=hardness_map, hardness_depth=hardness_depth, depth_along_tooth=depth_along)
def save_all(r, folder, limit=550.0):
    import matplotlib.pyplot as plt
    from pathlib import Path
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True); out = []
    with plt.rc_context({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 200}):
        for n, f in ALL.items():
            fig = f(r, plt) if n == "temperature_history" else f(r, plt, limit=limit)
            fig.suptitle(LABEL, fontsize=9, color="#6B6B6B", x=0.99, ha="right"); fig.savefig(folder / f"{n}.png"); plt.close(fig); out.append(folder / f"{n}.png")
    return out
