"""Material library. Values, units, sources and status come from data/materials.json."""
import json
from copy import deepcopy
from pathlib import Path
import numpy as np

KB_EV = 8.617333e-5
MU0 = 4e-7 * np.pi
_DB = json.loads((Path(__file__).parent / "data" / "materials.json").read_text(encoding="utf-8"))
STATUS = ("published", "estimated", "unverified")


def names(): return list(_DB["materials"])


def _entry(name):
    e = deepcopy(_DB["materials"][name])
    b = e.pop("base", None)
    if b:
        base = _entry(b); base.update(e); return base
    return e


class Material:
    def __init__(self, name, overrides=None):
        """overrides: {property: value}; an overridden value is marked 'user'."""
        self.name, self.data = name, _entry(name)
        for k, v in (overrides or {}).items():
            if k not in self.data:
                raise KeyError(f"Unknown material property {k!r}")
            self.data[k].update(value=v, source="user", status="user input", note="")
        c = self.comp = self.data["composition"]["value"]
        g = lambda k: self.data[k]["value"]
        self.rho = g("density"); self.HV0 = g("base_hardness")
        F = lambda x: (x - 32) * 5 / 9
        self.Ae3 = F(1570 - 323*c["C"] - 25*c["Mn"] + 80*c["Si"] - 32*c["Ni"] - 3*c["Cr"])
        self.Ae1 = F(1333 - 25*c["Mn"] + 40*c["Si"] - 26*c["Ni"] + 42*c["Cr"])
        self.Ac1 = self.Ae1 if g("Ac1") == "formula" else g("Ac1")
        self.Ac3 = self.Ae3 if g("Ac3") == "formula" else g("Ac3")
        self.Bs = 637 - 58*c["C"] - 35*c["Mn"] - 15*c["Ni"] - 34*c["Cr"] - 41*c["Mo"]
        self.Ms = (565 - 600*(1 - np.exp(-0.96*c["C"])) - 31*c["Mn"] - 13*c["Si"]
                   - 18*c["Ni"] - 10*c["Cr"] - 12*c["Mo"]) if g("Ms") == "formula" else g("Ms")
        self.C_eut = c["C"] + (self.Ae3 - self.Ae1) * 9 / 5 / 323             # carbon at which Grange's Ae3 and Ae1 meet
        self.ferrite_rule = "alloy"
        self.L_A, self.L_D, self.L_M = g("latent_austenite"), g("latent_diffusional"), g("latent_martensite")
        self.aus = g("austenitization"); self.mag = g("magnetic")
        self._ka, self._kf, self._cp = g("k_austenite"), g("k_ferritic"), g("cp")
        self._rho_e = g("resistivity")

    def ferrite_limit(self, T):
        """Largest ferrite share at T [C] by the lever rule.
        "plain": iron-carbon steel, eutectoid carbon 0.77 %, ferrite 0.02 %.
        "alloy": eutectoid carbon from this steel's own Ae3 and Ae1 (Grange), ferrite 0.03 % (Collins 2023);
        between Ae3 and Ae1 the austenite's carbon follows the Ae3 line, below Ae1 the share stays constant."""
        c, T = self.comp["C"], np.asarray(T, float)
        if self.ferrite_rule == "plain":
            return np.clip((0.77 - c) / (0.77 - 0.02), 0, 1) * np.clip((self.Ae3 - T) / max(self.Ae3 - self.Ae1, 1), 0, 1)
        g = np.minimum(c + np.maximum(self.Ae3 - T, 0) * 9 / 5 / 323, max(self.C_eut, c))
        return np.clip((g - c) / np.maximum(g - 0.03, 1e-9), 0, 1)

    @staticmethod
    def _ev(f, T):
        if isinstance(f, dict) and "poly" in f:
            return np.polynomial.polynomial.polyval(T, f["poly"])
        if isinstance(f, dict):
            return np.interp(T, f["T"], f["v"])
        return np.full_like(np.asarray(T, float), float(f))

    def k(self, T, fa):
        """Conductivity of the austenite / ferritic mixture [W/mK]."""
        T = np.asarray(T, float)
        return fa * self._ev(self._ka, T) + (1 - fa) * np.maximum(self._ev(self._kf, np.minimum(T, 850)), 15)

    def cp(self, T, fa):
        """Specific heat without transformation heat [J/kgK]."""
        T = np.asarray(T, float)
        if self._cp != "montalvo":
            return self._ev(self._cp, T)
        g = 473.0 + 0.155 * T
        f = np.where(T <= 706.8, 1.10e-8*T**3 + 3.45e-4*T**2 + 0.494*T + 400.0,
                     np.where(T < 786.8, 973 + (T - 706.8) * (595 - 973) / 80, g))
        return fa * g + (1 - fa) * f

    def resistivity(self, T): return self._ev(self._rho_e, T)

    def mu_r(self, T, H):
        """Relative permeability B/(mu0 H) from the arctan saturation fit."""
        m = self.mag
        H = np.maximum(np.abs(H), 1.0)
        drop = np.maximum(1 - np.exp((np.asarray(T, float) - m["Tc"]) / m["C"]), 0)
        J = 2*m["Bs"]/np.pi * np.arctan(np.pi*MU0*(m["mu0r"] - 1)/(2*m["Bs"]) * H) * drop
        return 1 + J / (MU0 * H)

    def skin_depth(self, T, H, f):
        return np.sqrt(self.resistivity(T) / (np.pi * f * MU0 * self.mu_r(T, H)))

    # --- mechanical properties -------------------------------------------------
    def tempered_hardness(self, HP):
        """Hardness [HV] of martensite after the tempering parameter HP = T (C + log10 t)."""
        q = self.data["tempering"]["value"]
        return q["a"] - q["b"] * np.asarray(HP, float)

    def phase_strain(self, T, k):
        """Isotropic strain of phase k at T, measured from the start structure at 20 C."""
        r, a = self.data["phase_density"]["value"], self.data["phase_expansion"]["value"]
        return (r["O"] / r[k]) ** (1/3) * (1 + a[k] * (np.asarray(T, float) - 20.0)) - 1

    def mechanical(self, T, ph, HVM):
        """Mixture properties for phases ph at T [C]; HVM is the martensite hardness."""
        d = {k: self.data[k]["value"] for k in self.data}
        T = np.asarray(T, float); fa = ph["A"]; fm = ph["M"]; fo = 1 - fa - fm
        E = fa * self._ev(d["youngs_austenite"], T) + (1 - fa) * self._ev(d["youngs_ferritic"], T)
        nu = fa * self._ev(d["poisson_austenite"], T) + (1 - fa) * self._ev(d["poisson_ferritic"], T)
        y = d["yield_from_hardness"]; rt = lambda hv: (y["slope"] * hv + y["offset"]) * 1e6
        sy = (fa * self._ev(d["yield_austenite"], T) + fo * rt(self.HV0) * self._ev(d["yield_factor_ferritic"], T)
              + fm * rt(np.asarray(HVM, float)) * self._ev(d["yield_factor_martensite"], T))
        H = (fa * self._ev(d["hardening_austenite"], T) + fo * self._ev(d["hardening_ferritic"], T)
             + fm * self._ev(d["hardening_martensite"], T))
        hv0 = self.martensite_hardness()
        X = np.clip((hv0 - HVM) / max(hv0 - self.HV0, 1.0), 0, 1)       # tempered share of martensite's extra volume
        e = sum(ph[k] * self.phase_strain(T, k) for k in "OAFPB")
        e = e + fm * ((1 - X) * self.phase_strain(T, "M") + X * self.phase_strain(T, "O"))
        return dict(G=E / (2 * (1 + nu)), Kb=E / (3 * (1 - 2 * nu)), sy=np.maximum(sy, 5e6), H=H, eiso=e)

    def martensite_hardness(self, rate=100.0):
        """Untempered martensite [HV] (Maynier) at a cooling rate in K/s at 700 C."""
        c = self.comp
        return 127 + 949*c["C"] + 27*c["Si"] + 11*c["Mn"] + 8*c["Ni"] + 16*c["Cr"] + 21*np.log10(rate * 3600)

    def table(self):
        """Rows (property, value, unit, status, source, note) for the UI and report."""
        out = []
        for k, e in self.data.items():
            v = e["value"]
            if v == "formula":
                v = round(float(getattr(self, k)), 1)
            s = _DB["sources"].get(e["source"], {"cite": "User input", "url": ""})
            out.append(dict(property=k, value=json.dumps(v), unit=e.get("unit", ""), status=e["status"],
                            source=s["cite"], url=s["url"], note=e.get("note", "")))
        for k, src in (("Koistinen-Marburger constant 0.011", "KM1959"),
                       ("Cooling transformation times", "Collins2023"), ("Hardness formulas", "Maynier"),
                       ("Austenite grain growth", "Wang2013")):
            s = _DB["sources"][src]
            own = self.name.startswith("42CrMo4") or src != "Wang2013"
            out.append(dict(property=k, value="", unit="", status="estimated" if own else "unverified",
                            source=s["cite"], url=s["url"], note="General formula, not fitted to this heat."))
        return out
