"""Moving-coil heating and following spray quench of one tooth gap."""
import time
import numpy as np
import scipy.sparse as sp
from scipy.interpolate import LinearNDInterpolator, PchipInterpolator
from scipy.special import erf
from .fem import HeatFEM, SIGMA
from .geometry import Ring, build_mesh
from .materials import Material
from .metallurgy import Kinetics, astm, grain_size, grain_step, hardness
from .process import Process


class InductionSource:
    """Volumetric heat from one coil in gap A.

    Along the surface: root and flank weights, faded out above the coverage limit.
    Along z: the coil length with edges smoothed over the air gap.
    Into the depth: dP/dx = -2 P / delta(T, H), integrated along the shortest line
    to the surface, so hot non-magnetic steel over cold magnetic steel is handled.
    """
    NS = 10

    def __init__(self, gm, fem, mat, pr, depth_max=0.030):
        self.gm, self.mat, self.pr, self.fem = gm, mat, pr, fem
        kz0, kz1 = gm.info["gear_layers"]
        ids = np.where(gm.solid2d_gear & (gm.d2d < depth_max))[0]
        self.n2, self.nz = gm.info["n2"], len(gm.z)
        full = -np.ones((self.nz, self.n2), int); full[gm.layer, gm.node2d] = np.arange(fem.n)
        self.full = full
        self.layers = np.arange(kz0, kz1 + 1)
        self.ids = ids
        self.map3 = full[np.ix_(self.layers, ids)]                 # (nl, ni)
        ph = (np.arange(self.NS) + 0.5) / self.NS                   # midpoints of the ray
        a, b = gm.ray0[ids], gm.p2d[ids]
        pts = a[:, None] + ph[None, :, None] * (b - a)[:, None]
        # interpolation weights from in-plane nodes
        nodes = np.where(gm.solid2d_gear)[0]
        lin = LinearNDInterpolator(gm.p2d[nodes], np.zeros(len(nodes)))
        tri = lin.tri; q = pts.reshape(-1, 2)
        sx = tri.find_simplex(q)
        from scipy.spatial import cKDTree
        bad = sx < 0
        X = tri.transform[sx, :2]; Y = q - tri.transform[sx, 2]
        bc = np.einsum("ijk,ik->ij", X, Y); W = np.c_[bc, 1 - bc.sum(1)]; I = nodes[tri.simplices[sx]]
        if bad.any():
            near = nodes[cKDTree(gm.p2d[nodes]).query(q[bad])[1]]
            W[bad] = [1, 0, 0]; I[bad] = near[:, None]
        r = np.repeat(np.arange(len(q)), 3)
        self.W = sp.csr_matrix((W.ravel(), (r, I.ravel())), shape=(len(q), self.n2))
        self.d = gm.d2d[ids]
        # surface weights
        s = gm.s2d[ids]; arc_corner = gm.info["nA"]
        nr, nc = gm.info["nr"], gm.info["nc"]
        corner = gm.info["j_root"] * nc + gm.info["nA"]
        sc = gm.s2d[corner]
        blend = np.clip((s - 0.5*sc) / max(sc, 1e-9), 0, 1)
        w = (1 - blend) * pr.root_weight + blend * pr.flank_weight
        L = gm.info["profile_length_mm"]; fade = max(pr.air_gap, 0.5)
        self.ws = w * 0.5 * (1 - erf((s - pr.coverage) * L / fade))
        self.sid = np.array([np.argmin(np.hypot(*(gm.p2d - r0).T)) for r0 in gm.ray0[ids]])
        self.V = fem.vol[self.map3]
        self.dA_dz = None

    def axial(self, zc):
        z = self.gm.z[self.layers] * 1e3; e = max(self.pr.air_gap, 0.3)
        h = self.pr.coil_length / 2
        return 0.5 * (erf((z - zc + h) / e) - erf((z - zc - h) / e))

    def unit(self, zc, T, P_guess):
        """Nodal heat source [W/m3] for 1 W total, using P_guess for the field strength."""
        ax = self.axial(zc); act = np.where(ax > 1e-4)[0]
        Q = np.zeros(self.fem.n)
        if len(act) == 0:
            return Q
        T2 = np.full((len(act), self.n2), 25.0)
        f = self.full[self.layers[act]]; ok = f >= 0
        T2[ok] = T[f[ok]]
        Ts = (self.W @ T2.T).T.reshape(len(act), len(self.ids), self.NS)
        # surface power density for the present power
        area = getattr(self, "_area", None)
        if area is None:
            prof = np.linspace(0, 1, 2001); L = self.gm.info["profile_length_mm"] * 1e-3
            i = np.argsort(self.gm.s2d[self.ids]); wprof = np.interp(prof, self.gm.s2d[self.ids][i], self.ws[i])
            area = self._area = np.trapezoid(wprof, prof) * L
        q0 = P_guess / (area * self.pr.coil_length * 1e-3 + 1e-12)
        q = np.maximum(q0 * ax[act, None] * self.ws[None], 1.0)
        f_hz = self.pr.frequency * 1e3
        Tsurf = Ts[..., 0]
        rho = self.mat.resistivity(Tsurf); H = np.full_like(q, 5e4)
        for _ in range(12):
            H = np.sqrt(H * np.sqrt(2 * q * self.mat.skin_depth(Tsurf, H, f_hz) / rho))
        ds = self.d[None] / self.NS; I = np.zeros_like(q)
        for j in range(self.NS):
            dl = self.mat.skin_depth(Ts[..., j], H * np.exp(-I), f_hz)
            I = I + ds / dl
        Tn = T2[:, self.ids]
        dl = self.mat.skin_depth(Tn, H * np.exp(-I), f_hz)
        D = 2 / dl * np.exp(-2 * I)
        val = D * self.ws[None] * ax[act, None]
        m = self.map3[act]
        Q[m] = val
        tot = (Q * self.fem.vol).sum()
        return Q / tot if tot > 0 else Q


class Result:
    pass


def temper(HP, T, dt, C):
    """Advance the tempering parameter T (C + log10 t) by dt seconds at T [C], using the
    time at T that would have given the same parameter (additivity)."""
    K = np.asarray(T, float) + 273.15
    te = 10.0 ** np.clip(HP / K - C, -30, 12)
    return np.maximum(HP, K * (C + np.log10(te + dt)))


def tempered(mat, hv_m, HP):
    """Martensite hardness after tempering; never above the as-quenched value."""
    return np.minimum(hv_m, np.maximum(mat.tempered_hardness(HP), mat.HV0))


def simulate(ring=None, material=None, process=None, h=1.4, h0=0.3, dz=1.5, dt=0.1, dt_max=2.0,
             tol=0.25, max_iter=15, verbose=False, mesh=None, progress=None, snapshots=(), state0=None, record=None):
    """Run one gap. Returns a Result with fields on the mesh nodes (T in C).

    state0: optional start fields {T, phases, HP} (a neighbour hardened earlier).
    record(t, T, phases, HP): called after every step; used by the distortion model."""
    ring, pr = ring or Ring(), process or Process()
    mat = material if isinstance(material, Material) else Material(material or "42CrMo4 Q+T")
    t_wall = time.time()
    gm = mesh or build_mesh(ring, h=h, h0=h0, dz=dz)
    fem = HeatFEM(gm.p, gm.t); src = InductionSource(gm, fem, mat, pr); kin = Kinetics(mat)
    n = fem.n; z = gm.p[2] * 1e3
    Agear = {k: fem.nodal_area(gm.facets[k]) for k in ("rootA", "flankA", "tip", "flankB", "rootB")}
    Aother = fem.nodal_area(gm.facets["other"])
    Aall = Aother + sum(Agear.values())
    Aspray = Agear["rootA"] + Agear["flankA"]
    z0, z1 = ring.gear_zone; blk = ring.blocked; hl = pr.coil_length / 2
    if z1 - z0 < pr.coil_length and any(blk):
        raise ValueError("The coil is longer than the toothed length next to a flange.")
    za = z0 + hl + (pr.end_clearance if blk[0] else 0) if (z1 - z0) >= pr.coil_length else 0.5*(z0+z1)
    zb = z1 - hl - pr.end_clearance if blk[1] else z1 + (hl if (z1-z0) >= pr.coil_length else 0.0)
    zb = max(za, zb)
    t_scan = (zb - za) / pr.scan_speed; t_go = pr.heat_up_time + pr.start_dwell; t_off = t_go + t_scan + pr.end_dwell
    t_end = t_off + pr.end_quench_delay + pr.end_quench_time

    def coil(t): return za + pr.scan_speed * np.clip(t - t_go, 0, t_scan)
    def power_factor(zc):
        d = zb - zc
        if pr.end_reduction_length <= 0 or d >= pr.end_reduction_length:
            return 1.0
        return pr.end_power_factor + (1 - pr.end_power_factor) * d / pr.end_reduction_length
    def spray(t):
        """Heat transfer coefficient on the gap-A surface nodes."""
        if t >= t_off + pr.end_quench_delay:
            return np.full(n, pr.quench_htc)
        top = min(coil(t), zb) - hl - pr.quench_distance
        e = 1.0
        return pr.quench_htc * 0.5 * (erf((top - z) / e) + 1) * 0.5 * (erf((z - top + pr.quench_length) / e) + 1)

    T = np.full(n, float(pr.initial_temperature)); T_amb = pr.initial_temperature if pr.initial_temperature < 60 else 25.0
    ph = {k: np.zeros(n) for k in "AFPBM"}; ph["O"] = np.ones(n)
    HP = np.zeros(n); C_hj = mat.data["tempering"]["value"]["C"]       # tempering parameter of the martensite
    if state0 is not None:
        T = state0["T"].copy(); ph = {k: v.copy() for k, v in state0["phases"].items()}; HP = state0["HP"].copy()
        if "vr700" in state0:
            vr0 = state0["vr700"].copy()
    Y = np.zeros(n); vr = np.zeros(n) if state0 is None or "vr700" not in state0 else vr0; Tmax = T.copy(); t_aus = np.zeros(n)
    E_in = E_out = E_sens = E_lat = 0.0
    P = pr.coil_power * 1e3 * pr.efficiency if pr.control == "power" else 5e3
    Plim = pr.power_limit * 1e3 * pr.efficiency
    hist = {k: [] for k in ("t", "zc", "P", "Tsurf", "T_nb", "iters", "resid")}
    # probes on the gap-A surface and below it, at mid length of the gear
    kmid = int(np.argmin(np.abs(gm.z * 1e3 - 0.5 * (z0 + z1))))
    nc, jr, nA, jt = gm.info["nc"], gm.info["j_root"], gm.info["nA"], gm.info["j_tip"]
    n2 = gm.info["n2"]; full = src.full
    pitch_j = jr + int(np.argmin(np.abs(np.linalg.norm(gm.p2d.reshape(-1, nc, 2)[jr:jt+1, nA], axis=1)*1e3 - ring.r_pitch)))
    probes = {"root": full[kmid, jr*nc], "flank": full[kmid, pitch_j*nc + nA],
              "neighbour flank": full[kmid, pitch_j*nc + nA + gm.info["nT"]]}
    body_cols = np.arange(jr, -1, -1) * nc
    dep = np.linalg.norm(gm.p2d[body_cols] - gm.p2d[jr*nc], axis=1) * 1e3
    for dd in (2, 4, 8):
        probes[f"{dd} mm below root"] = full[kmid, body_cols[np.argmin(abs(dep - dd))]]
    pr_T = {k: [] for k in probes}; snaps = {}
    surfA = np.where(Aspray > 0)[0]; surfB = np.where((Agear["flankB"] + Agear["rootB"]) > 0)[0]
    Tu = np.zeros(n); Ta = T.copy()
    t = 0.0; Tmax = T.copy(); on_edges = [pr.heat_up_time, t_go, t_go + t_scan, t_off, t_off + pr.end_quench_delay, t_end]
    snaps_left = sorted(snapshots)
    while t < t_end - 1e-9:
        # time step: short while the coil or spray moves, then growing
        step = dt if t < t_off + pr.end_quench_delay + 2 else min(dt_max, dt + 0.08 * (t - t_off - pr.end_quench_delay - 2))
        nxt = min([e for e in on_edges + snaps_left if e > t + 1e-9])
        step = min(step, nxt - t); tm = t + step
        heating = t < t_off - 1e-9
        zc = coil(t + 0.5*step)
        hs = spray(t + 0.5*step) * Aspray
        G = astm(grain_size(Y, pr.initial_grain))

        def stored(Tn):
            """Heat stored in the step [J/m3], latent heat included, and the new phases."""
            new = kin.step(ph, T, Tn, step, G)
            gone = np.maximum(sum(ph[k] - new[k] for k in "OFPBM"), 0)
            dD = np.maximum(sum(new[k] - ph[k] for k in "FPB"), 0)
            lat = mat.L_A * gone - mat.L_D * dD - mat.L_M * np.maximum(new["M"] - ph["M"], 0)
            sens = mat.rho * mat.cp(0.5 * (T + Tn), new["A"]) * (Tn - T)
            return sens, lat, new

        Tk = T.copy(); sens, lat, new = stored(Tk)
        q1 = src.unit(zc, T, max(P, 500.0)) if heating else None
        for it in range(max_iter):
            # Newton step on the stored heat: slope by a small temperature change
            up = stored(Tk + 0.5); S = sens + lat
            slope = np.maximum((up[0] + up[1] - S) / 0.5, 0.4 * mat.rho * mat.cp(Tk, new["A"]))
            C = slope * fem.vol / step
            Qexp = (slope * (Tk - T) - S) * fem.vol / step
            hr = pr.emissivity * SIGMA * ((Tk+273.15)**2 + (T_amb+273.15)**2) * (Tk + T_amb + 546.3)
            ha = (pr.air_htc + hr) * Aall
            A = fem.matrix(mat.k(Tk, new["A"]), C + hs + ha)
            b = C * T + hs * pr.quench_temperature + ha * T_amb + Qexp
            if heating:
                fz = power_factor(zc); ramp = min(1.0, tm / pr.heat_up_time)
                if pr.control == "temperature":
                    Ta = fem.solve(A, b, Tk if it == 0 else Ta); Tu = fem.solve(A, 1e4 * q1 * fem.vol, 1e4 * Tu) / 1e4
                    s_ = surfA[Tu[surfA] > 1e-3 * Tu[surfA].max()]
                    goal = pr.initial_temperature + ramp * (pr.target_temperature - pr.initial_temperature)
                    Pn = np.clip(np.min((goal - Ta[s_]) / Tu[s_]), 0, Plim) * fz
                    Tn = Ta + Pn * Tu
                else:
                    Pn = pr.coil_power * 1e3 * pr.efficiency * fz * ramp
                    Tn = fem.solve(A, b + Pn * q1 * fem.vol, Tk)
            else:
                Pn = 0.0; Tn = fem.solve(A, b, Tk)
            err = np.abs(Tn - Tk).max()
            Tk = Tn if it < 6 else Tk + 0.6 * (Tn - Tk)
            sens, lat, new = stored(Tk)
            if err < tol and it > 0:
                break
        # energy bookkeeping (J) with the converged state
        E_in += Pn * step
        E_out += ((hs * (Tk - pr.quench_temperature) + ha * (Tk - T_amb)).sum()) * step
        E_sens += (sens * fem.vol).sum(); E_lat += (lat * fem.vol).sum()
        cross = (T > 700) & (Tk <= 700); vr[cross] = (T - Tk)[cross] / step
        hot = new["A"] > 0.5
        if hot.any():
            Y[hot] = grain_step(Y[hot], np.maximum(Tk[hot], 500), step); t_aus[hot] += step
        T, ph, t = Tk, new, tm; P = Pn if heating else P
        HP[ph["A"] > 0.5] = 0.0
        w = (T > 80) & (ph["M"] > 0.01)
        if w.any():
            HP[w] = temper(HP[w], T[w], step, C_hj)
        if record:
            record(t, T, ph, HP)
        np.maximum(Tmax, T, out=Tmax)
        hist["t"].append(t); hist["zc"].append(zc); hist["P"].append(Pn); hist["Tsurf"].append(T[surfA].max())
        hist["T_nb"].append(T[surfB].max()); hist["iters"].append(it + 1); hist["resid"].append(err)
        for k, i in probes.items():
            pr_T[k].append(T[i])
        if snaps_left and abs(t - snaps_left[0]) < 1e-6:
            snaps[snaps_left.pop(0)] = (T.copy(), {k: v.copy() for k, v in ph.items()})
        if progress:
            progress(t / t_end)
        if verbose and len(hist["t"]) % 20 == 0:
            print(f"t={t:6.2f} s zc={zc:5.1f} P={Pn/1e3:5.1f} kW Tsurf={T[surfA].max():6.0f} it={it+1} A={ph['A'].max():.2f} [{time.time()-t_wall:.0f} s]", flush=True)
    r = Result()
    r.ring, r.process, r.material, r.mesh, r.fem, r.source = ring, pr, mat, gm, fem, src
    r.T, r.Tmax, r.phases, r.vr700 = T, Tmax, ph, vr
    r.grain = np.where(Y > 0, grain_size(Y, pr.initial_grain), 0.0)
    r.HP, r.vr0 = HP, vr
    r.HV = hardness(mat, ph, np.where(vr > 0, vr, 1.0), HP)
    r.hist = {k: np.array(v) for k, v in hist.items()}
    r.probes = {k: np.array(v) for k, v in pr_T.items()}
    r.energy = dict(input=E_in, output=E_out, sensible=E_sens, latent=E_lat,
                    error=(E_in - E_out - E_sens - E_lat) / max(E_in, 1e-9))
    r.neighbour_Tmax = Tmax[surfB].max(); r.snapshots = snaps; r.timing = dict(t_off=t_off, t_end=t_end, za=za, zb=zb)
    r.wall = time.time() - t_wall
    r.warnings = warnings(r)
    return r


def warnings(r):
    out = []
    Tm = r.Tmax.max(); g = r.grain.max()
    if Tm > 1000:
        out.append(f"Grain growth: peak temperature {Tm:.0f} C is above 1000 C (provisional limit, unverified).")
    if g > 45:
        out.append(f"Grain growth: predicted austenite grain {g:.0f} um. The estimate uses furnace-heating data for AISI 4140.")
    if Tm < r.material.Ac3 + 30:
        out.append(f"Peak temperature {Tm:.0f} C is barely above Ac3; full austenite is unlikely.")
    if r.neighbour_Tmax > 200:
        out.append(f"The next gap's surface reaches {r.neighbour_Tmax:.0f} C. If it is already hardened, it can be tempered.")
    if r.phases["M"].max() < 0.5:
        out.append("No hardened layer formed (martensite stays below 50 %).")
    if r.hist["resid"].max() > 2:
        out.append(f"One time step left {r.hist['resid'].max():.1f} C unresolved. Use a smaller time step.")
    if abs(r.energy["error"]) > 0.01:
        out.append(f"Energy balance error {100*r.energy['error']:.1f} % is above 1 %.")
    return out


def depth_lines(r, zmm, limit=550.0):
    """Hardness against depth along the root centre line and normal to the flank at
    the pitch circle, at height zmm. Returns {name: (depth mm, HV, hardened depth mm)}.

    Hardness drops from hardened to core level across about one cell, so reading the
    limit straight off the nodes would jump with the mesh. Peak temperature varies
    smoothly. The peak temperature that gives the limit hardness is therefore found from
    the nodes around the line, and the depth is where the line's peak temperature crosses it."""
    gm = r.mesh; inf = gm.info; nc, jr, nA, jt = inf["nc"], inf["j_root"], inf["nA"], inf["j_tip"]
    z = gm.z * 1e3; k = int(np.argmin(np.abs(z - zmm))); P = gm.p2d * 1e3; out = {}
    g0, g1 = inf["gear_layers"]
    near = [i for i in range(g0, g1 + 1) if abs(i - k) <= 1]

    band = np.where(gm.solid2d_gear & (gm.d2d < 0.010))[0]; band = band[band % nc <= nA + inf["nT"] // 2]

    def shd(line, d):
        hv, tm = r.HV[r.source.full[k][line]], r.Tmax[r.source.full[k][line]]
        if hv[0] < limit:
            return 0.0
        below = np.where(hv < limit)[0]
        if len(below) == 0:
            return float(d[-1])
        i = below[0]; plain = d[i-1] + (hv[i-1]-limit)/(hv[i-1]-hv[i])*(d[i]-d[i-1])
        # every heated-gap node in the neighbouring layers whose peak lies in the transition
        n = np.concatenate([r.source.full[q][band] for q in near])
        x, y = r.Tmax[n], r.HV[n]; m = (x > tm[i] - 1) & (x < tm[i-1] + 1)
        x, y = x[m], y[m]; o = np.argsort(x); x, hard = x[o], y[o] >= limit
        if hard.all() or not hard.any() or tm[i-1] <= tm[i]:
            return float(plain)
        # the peak temperature that best separates hardened from soft nodes
        miss = np.concatenate([[0], np.cumsum(hard)]) + np.concatenate([np.cumsum(~hard[::-1])[::-1], [0]])
        c = np.where(miss == miss.min())[0]; e = np.concatenate([[tm[i]], x, [tm[i-1]]])
        ts = np.mean([0.5 * (e[q] + e[q+1]) for q in c])
        lo, hi = max(i - 3, 0), min(i + 3, len(d))
        f = PchipInterpolator(d[lo:hi], tm[lo:hi]); q = np.linspace(d[i-1], d[i], 201)
        return float(np.interp(-ts, -f(q), q))

    line = np.arange(jr, -1, -1) * nc; d = np.linalg.norm(P[line] - P[line[0]], axis=1)
    out["root"] = (d, r.HV[r.source.full[k][line]], shd(line, d))
    # the pitch circle lies between two mesh rows: interpolate the depth between them
    rr = np.abs(np.linalg.norm(P.reshape(-1, nc, 2)[jr:jt+1, nA], axis=1) - r.ring.r_root)
    pos = np.interp(abs(r.ring.r_pitch - r.ring.r_root), rr, np.arange(jr, jt + 1))
    j0 = min(int(pos), jt - 1); w = pos - j0; rows = []
    for j in (j0, j0 + 1):
        line = j*nc + np.arange(nA, nA + inf["nT"] // 2 + 1); d = gm.d2d[line] * 1e3
        rows.append((d, r.HV[r.source.full[k][line]], shd(line, d)))
    near_row = rows[int(round(w))]
    out["flank"] = (near_row[0], near_row[1], (1 - w) * rows[0][2] + w * rows[1][2])
    return out


def shd_along(r, limit=550.0):
    z0, z1 = r.ring.gear_zone
    zz = [z for z in r.mesh.z * 1e3 if z0 - 1e-6 <= z <= z1 + 1e-6]
    d = [depth_lines(r, z, limit) for z in zz]
    return np.array(zz), {k: np.array([q[k][2] for q in d]) for k in ("root", "flank")}
