"""Phase transformations, grain growth and hardness."""
import numpy as np
from scipy.integrate import quad
from .materials import KB_EV

R = 8.314462
KM_ALPHA = 0.011
Q_LI = 115060.0


def _S(X):
    return quad(lambda x: 1 / (x**(0.4*(1-x)) * (1-x)**(0.4*x)), 0, X)[0]


S1, S99 = _S(0.01), _S(0.99)
# JMAK exponent that reproduces the 1 % and 99 % times of the Li-type model.
N_DIFF = np.log(np.log(100) / -np.log(0.99)) / np.log(S99 / S1)


class Kinetics:
    def __init__(self, mat):
        self.m, c = mat, mat.comp
        self.FC = np.exp(1.00 + 6.31*c["C"] + 1.78*c["Mn"] + 0.31*c["Si"] + 1.12*c["Ni"] + 2.70*c["Cr"] + 4.06*c["Mo"])
        self.PC = np.exp(-4.25 + 4.12*c["C"] + 4.36*c["Mn"] + 0.44*c["Si"] + 1.71*c["Ni"] + 3.33*c["Cr"] + 5.19*np.sqrt(c["Mo"]))
        self.BC = np.exp(-10.23 + 10.18*c["C"] + 0.85*c["Mn"] + 0.55*c["Ni"] + 0.90*c["Cr"] + 0.36*c["Mo"])

    # --- isothermal 1 % times on cooling -------------------------------------
    def t1(self, T, G):
        """Times to 1 % ferrite, pearlite and bainite at T [C] for ASTM grain size G."""
        T = np.asarray(T, float)
        E = np.exp(Q_LI / (R * (T + 273.15)))
        out = []
        for F, a, n, T0 in ((self.FC, .41, 3, self.m.Ae3), (self.PC, .32, 3, self.m.Ae1), (self.BC, .29, 2, self.m.Bs)):
            dT = T0 - T
            with np.errstate(divide="ignore", over="ignore"):
                out.append(np.where(dT > 0.5, F / 2**(a*G) * E / np.maximum(dT, 0.5)**n * S1, np.inf))
        return out

    @staticmethod
    def jmak_step(f, ftot, rate_t, n, dt):
        """Additive JMAK step: f' = ftot (1 - exp(-(b t)^n)), b = rate_t."""
        X = np.where(ftot > 1e-9, np.clip(f / np.maximum(ftot, 1e-9), 0, 1 - 1e-9), 0)
        th = (-np.log1p(-X)) ** (1 / n) + rate_t * dt
        return np.where(ftot > 1e-9, np.maximum(ftot * -np.expm1(-th**n), f), f)

    def step(self, ph, T0, T1, dt, G):
        """Advance phase fractions from T0 to T1 [C] over dt.
        ph: dict of A, F, P, B, M, O (O = original structure). Returns a new dict."""
        m, new = self.m, {k: v.copy() for k, v in ph.items()}
        Tm = 0.5 * (T0 + T1)
        # austenite formation
        up = (Tm > m.Ac1) & (new["A"] < 1 - 1e-9)
        if up.any():
            A, Tu = new["A"][up], Tm[up]
            feq = np.clip((Tu - m.Ac1) / max(m.Ac3 - m.Ac1, 1), 0, 1)
            b = m.aus["C"] * np.exp(-m.aus["dH_eV"] / (KB_EV * (Tu + 273.15)))
            A1 = np.where(A < feq, self.jmak_step(A, feq, b, m.aus["n"], dt), A)
            s = (1 - A1) / np.maximum(1 - A, 1e-12)
            for k in "FPBMO":
                new[k][up] *= s
            new["A"][up] = A1
        cool = (T1 < T0) & (new["A"] > 1e-6)
        # diffusional products
        dif = cool & (Tm < m.Ae3) & (Tm > m.Ms)
        if dif.any():
            A = new["A"][dif]; t1 = self.t1(Tm[dif], G[dif]); d = {}
            base = (-np.log(0.99)) ** (1 / N_DIFF)
            c = m.comp["C"]
            lever = np.clip((0.77 - c) / (0.77 - 0.02), 0, 1) * np.clip((m.Ae3 - Tm[dif]) / max(m.Ae3 - m.Ae1, 1), 0, 1)
            for k, t in zip("FPB", t1):
                f = new[k][dif]; tot = f + A
                if k == "F":
                    tot = np.minimum(tot, np.maximum(lever, f))
                d[k] = self.jmak_step(f, tot, base / t, N_DIFF, dt) - f
            s = sum(d.values()); lim = np.where(s > A, A / np.maximum(s, 1e-12), 1)
            for k in d:
                new[k][dif] += d[k] * lim
            new["A"][dif] = A - s * lim
        # martensite
        mar = cool & (T1 < m.Ms)
        if mar.any():
            A = new["A"][mar]
            r = np.exp(-KM_ALPHA * (np.minimum(T0[mar], m.Ms) - T1[mar]))
            new["M"][mar] += A * (1 - r); new["A"][mar] = A * r
        return new


GRAIN_M, GRAIN_N = 3.015, 0.823


def grain_step(Y, T, dt):
    """Advance Y = d^m - d0^m [um^m] by dt at T [C] (Wang 2013, additive form)."""
    K = 1.154e13 * np.exp(-236317.26 / (R * (T + 273.15)))
    return K * ((np.maximum(Y, 0) / K) ** (1 / GRAIN_N) + dt) ** GRAIN_N


def grain_size(Y, d0):
    return (d0**GRAIN_M + Y) ** (1 / GRAIN_M)


def astm(d_um):
    """ASTM E112 grain size number from mean diameter (taken as mean intercept)."""
    return -3.2877 - 6.6439 * np.log10(np.maximum(d_um, 1e-3) * 1e-3)


def hardness(mat, ph, vr700, HP=None):
    """Mixture hardness [HV]. vr700: cooling rate at 700 C in K/s; HP: tempering parameter."""
    c = mat.comp; L = np.log10(np.maximum(vr700, 1e-3) * 3600)
    HM = 127 + 949*c["C"] + 27*c["Si"] + 11*c["Mn"] + 8*c["Ni"] + 16*c["Cr"] + 21*L
    HB = -323 + 185*c["C"] + 330*c["Si"] + 153*c["Mn"] + 65*c["Ni"] + 144*c["Cr"] + 191*c["Mo"] \
        + (89 + 53*c["C"] - 55*c["Si"] - 22*c["Mn"] - 10*c["Ni"] - 20*c["Cr"] - 33*c["Mo"]) * L
    HF = 42 + 223*c["C"] + 53*c["Si"] + 30*c["Mn"] + 12.6*c["Ni"] + 7*c["Cr"] + 19*c["Mo"] \
        + (10 - 19*c["Si"] + 4*c["Ni"] + 8*c["Cr"] + 130*c["V"]) * L
    if HP is not None:
        HM = np.minimum(HM, np.maximum(mat.tempered_hardness(HP), mat.HV0))
    return ph["M"]*HM + ph["B"]*HB + (ph["F"] + ph["P"])*HF + ph["O"]*mat.HV0 + ph["A"]*100.0
