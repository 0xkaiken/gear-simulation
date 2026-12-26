"""Formulas, symbols and units, set the way LaTeX sets them. No LaTeX program is needed.

EQ gives the LaTeX of every formula on the Evidence page. It keeps to commands that both KaTeX (web page, GitHub) and
matplotlib (PDF report) know. A line that starts with @ is plain text. For text, md() is for the web page, html() for the PDF, rich() for Excel and uni() where a
place takes plain characters only. LaTeX itself can't be shown in Excel."""
import re

SUB, SUP, END = "\x01", "\x02", "\x03"
w = lambda t: r"\mathrm{" + t.replace(" ", r"\ ") + "}"
EQ = {
    "rho cp dT/dt = div(k grad T) + Q + heat of transformation": [r"\rho\,c_p\,\dfrac{\partial T}{\partial t} = \nabla\cdot\left(k\,\nabla T\right) + Q + Q_{" + w("transformation") + "}"],
    "Q(x, y, z, t) = P w(profile) a(z - z_coil) d(depth), scaled so that its volume integral is P": [r"Q(x,y,z,t) = P\;w(" + w("profile") + r")\;a(z - z_{" + w("coil") + r"})\;d(" + w("depth") + ")", r"\int_V Q\,dV = P"],
    "delta = sqrt(rho_e / (pi f mu0 mu_r))": [r"\delta = \sqrt{\dfrac{\rho_e}{\pi\,f\,\mu_0\,\mu_r}}"],
    "B = mu0 H + (2 Bs/pi) atan(pi mu0 (mu_r0 - 1) H / (2 Bs)) (1 - exp((T - Tc)/C)); Bs 1.32 T, mu_r0 1860, C 33.6 C, Tc 783 C":
        [r"B = \mu_0 H + \dfrac{2B_s}{\pi}\,\arctan\left(\dfrac{\pi\,\mu_0\,(\mu_{r0}-1)\,H}{2B_s}\right)\left(1 - e^{(T-T_c)/C}\right)", r"B_s = 1.32\ \mathrm{T},\quad \mu_{r0} = 1860,\quad C = 33.6\ ^{\circ}\mathrm{C},\quad T_c = 783\ ^{\circ}\mathrm{C}"],
    "dq/dx = -2 q / delta(T, H)": [r"\dfrac{dq}{dx} = -\dfrac{2\,q}{\delta(T,H)}"],
    "H = sqrt(2 q delta / rho_e), repeated until H and delta agree": [r"H = \sqrt{\dfrac{2\,q\,\delta(T,H)}{\rho_e}}", "@repeated until H and delta agree"],
    "q = h (T - T_spray); h = 5000 W/m2K unless entered": [r"q = h\,(T - T_{" + w("spray") + r"}),\quad h = 5000\ \dfrac{\mathrm{W}}{\mathrm{m^2\,K}}", "@h is this value unless another one is entered"],
    "q = h_air (T - T_air) + eps sigma (T^4 - T_air^4), sigma = 5.670374e-8 W/m2K4": [r"q = h_{" + w("air") + r"}\,(T - T_{" + w("air") + r"}) + \varepsilon\,\sigma\,(T^4 - T_{" + w("air") + r"}^4)", r"\sigma = 5.670374 \times 10^{-8}\ \dfrac{\mathrm{W}}{\mathrm{m^2\,K^4}}"],
    "f = f_eq (1 - exp(-(b t)^n)), b = C exp(-dH / kT); C 2.84e20 1/s, n 1.525, dH 4.225 eV": [r"f = f_{" + w("eq") + r"}\left(1 - e^{-(b\,t)^n}\right),\quad b = C\,e^{-\Delta H/(k_B T)}", r"C = 2.84 \times 10^{20}\ \mathrm{s^{-1}},\quad n = 1.525,\quad \Delta H = 4.225\ \mathrm{eV}"],
    "sum of dt / tau(T) = 1": [r"\sum_i \dfrac{\Delta t_i}{\tau(T_i)} = 1"],
    "tau = F(composition) S(X) / (2^(a G) (T0 - T)^n exp(-115060 / RT)); a 0.41, 0.32, 0.29; n 3, 3, 2": [r"\tau = \dfrac{F(" + w("composition") + r")\;S(X)}{2^{aG}\,(T_0 - T)^n\,e^{-115060/(RT)}}", r"a = 0.41,\ 0.32,\ 0.29;\quad n = 3,\ 3,\ 2", "@for ferrite, pearlite and bainite"],
    "Ae3 = (1570 - 323C - 25Mn + 80Si - 32Ni - 3Cr - 32) 5/9; Ae1 = (1333 - 25Mn + 40Si - 26Ni + 42Cr - 32) 5/9; Bs = 637 - 58C - 35Mn - 15Ni - 34Cr - 41Mo":
        [r"A_{e3} = \dfrac{5}{9}\,\left(1570 - 323\,\mathrm{C} - 25\,\mathrm{Mn} + 80\,\mathrm{Si} - 32\,\mathrm{Ni} - 3\,\mathrm{Cr} - 32\right)", r"A_{e1} = \dfrac{5}{9}\,\left(1333 - 25\,\mathrm{Mn} + 40\,\mathrm{Si} - 26\,\mathrm{Ni} + 42\,\mathrm{Cr} - 32\right)", r"B_s = 637 - 58\,\mathrm{C} - 35\,\mathrm{Mn} - 15\,\mathrm{Ni} - 34\,\mathrm{Cr} - 41\,\mathrm{Mo}"],
    "f_max = (C_g - C) / (C_g - 0.03); C_g on the Ae3 line of the steel, at most the carbon where Ae3 and Ae1 meet (42CrMo4: 0.615 %)": [r"f_{\max} = \dfrac{C_g - C}{C_g - 0.03}", "@C_g on the Ae3 line of the steel, at most the carbon where Ae3 and Ae1 meet (42CrMo4: 0.615 %)"],
    "f_M = f_A (1 - exp(-0.011 (Ms - T)))": [r"f_M = f_A\left(1 - e^{-0.011\,(M_s - T)}\right)"],
    "Ms = 565 - 600 (1 - exp(-0.96C)) - 31Mn - 13Si - 18Ni - 10Cr - 12Mo": [r"M_s = 565 - 600\left(1 - e^{-0.96\,\mathrm{C}}\right) - 31\,\mathrm{Mn} - 13\,\mathrm{Si} - 18\,\mathrm{Ni} - 10\,\mathrm{Cr} - 12\,\mathrm{Mo}"],
    "d^3.015 = d0^3.015 + 1.154e13 t^0.823 exp(-236317 / RT)": [r"d^{\,3.015} = d_0^{\,3.015} + 1.154 \times 10^{13}\;t^{\,0.823}\;e^{-236317/(RT)}"],
    "HV_M = 127 + 949C + 27Si + 11Mn + 8Ni + 16Cr + 21 log10(Vr); bainite and ferrite-pearlite alike; Vr in C/h at 700 C; mixed by phase share": [r"\mathrm{HV}_M = 127 + 949\,\mathrm{C} + 27\,\mathrm{Si} + 11\,\mathrm{Mn} + 8\,\mathrm{Ni} + 16\,\mathrm{Cr} + 21\,\log_{10} V_r", "@Vr in C/h at 700 C; bainite and ferrite-pearlite have formulas of the same kind; mixed by phase share"],
    "HP = T (C + log10 t), C 18.78; HV = 1079.8 - 0.0396 HP": [r"H_P = T\,(C + \log_{10} t),\quad C = 18.78", r"\mathrm{HV} = 1079.8 - 0.0396\,H_P"],
    "eps = eps_el + eps_pl + eps_th + eps_tr + eps_tp; von Mises yield, linear work hardening": [r"\varepsilon = \varepsilon_{" + w("el") + r"} + \varepsilon_{" + w("pl") + r"} + \varepsilon_{" + w("th") + r"} + \varepsilon_{" + w("tr") + r"} + \varepsilon_{" + w("tp") + "}", "@von Mises yield, linear work hardening"],
    "eps = (rho_0 / rho_phase)^(1/3) (1 + alpha (T - 20)) - 1": [r"\varepsilon = \left(\dfrac{\rho_0}{\rho_{" + w("phase") + r"}}\right)^{1/3}\left(1 + \alpha\,(T - 20\ ^{\circ}\mathrm{C})\right) - 1"],
    "d eps_tp = 3/2 K s df, K = 5.2e-5 per MPa": [r"d\varepsilon_{" + w("tp") + r"} = \dfrac{3}{2}\,K\,s\,df,\quad K = 5.2 \times 10^{-5}\ \mathrm{MPa^{-1}}"],
    "Rp = 2.88 HV - 90.7 (MPa) at room temperature, times a factor that falls with temperature": [r"R_p = \left(2.88\,\mathrm{HV} - 90.7\right)\,\varphi(T)\ \mathrm{MPa}", "@φ(T) falls with temperature; it is 1 at room temperature"],
    "87.8 + 254C + 15.1Si + 2.5Cr + 14.5Mo + 10.5/sqrt(d), times a cubic in temperature (MPa)": [r"\sigma_{y,A} = \left(87.8 + 254\,\mathrm{C} + 15.1\,\mathrm{Si} + 2.5\,\mathrm{Cr} + 14.5\,\mathrm{Mo} + \dfrac{10.5}{\sqrt{d}}\right) p_3(T)\ \mathrm{MPa}", "@p_3(T) is a cubic in temperature"],
    "K u = force of the permanent strain, elastic ring": [r"K\,u = \int_V B^{\mathsf{T}}\,D\,\varepsilon^{*}\,dV", "@elastic ring, loaded by the permanent strain ε*"],
    "each tooth pitch and each smooth end condensed to its cut planes, S = K_bb - K_bi K_ii^-1 K_ib, then joined; permanent strain of the gaps as load": [r"S = K_{bb} - K_{bi}\,K_{ii}^{-1}\,K_{ib}", "@each tooth pitch and each smooth end condensed to its cut planes, then joined; permanent strain of the gaps as load"],
    "addendum 1 m, dedendum 1.25 m, root fillet 0.38 m, pressure angle 20° (start values)": [r"h_a = 1\,m,\quad h_f = 1.25\,m,\quad \rho_f = 0.38\,m,\quad \alpha = 20^{\circ}", "@start values"],
    "G = -3.2877 - 6.6439 log10(d in mm)": [r"G = -3.2877 - 6.6439\,\log_{10}\left(\dfrac{d}{\mathrm{mm}}\right)"],
    "f_p = max |f_pi|": [r"f_p = \max_i\,|f_{pi}|"],
    "largest minus smallest diameter": [r"d_{\max} - d_{\min}"],
    "half width = square root of the sum of the squared parts": [r"U = \sqrt{\sum_i u_i^2}", "@half width of the range"],
    "f(0) = f1 + (f1 - f2) / (r^p - 1)": [r"f(0) = f_1 + \dfrac{f_1 - f_2}{r^p - 1}"],
    "largest size change / 2 + ovality / 2 + taper / 4": [r"\dfrac{" + w("largest size change") + r"}{2} + \dfrac{" + w("ovality") + r"}{2} + \dfrac{" + w("taper") + "}{4}"],
    "involute flanks; tooth thickness on the reference circle = m (pi/2 + 2 x tan alpha) - thinning, x > 0 thicker on bore gears too": [r"s = m\left(\dfrac{\pi}{2} + 2\,x\,\tan\alpha\right) - \Delta s", "@involute flanks; x > 0 means thicker teeth, on bore gears too"],
    "minimise (y - f(x))' S^-1 (y - f(x)) + x' x, x in units of the prior spread": [r"\min_x\;\left(y - f(x)\right)^{\mathsf{T}} S^{-1} \left(y - f(x)\right) + x^{\mathsf{T}} x", "@x in units of the prior spread"],
    "J_new = J + (df - J dx) dx' / (dx' dx)": [r"J_{" + w("new") + r"} = J + \dfrac{(\Delta f - J\,\Delta x)\,\Delta x^{\mathsf{T}}}{\Delta x^{\mathsf{T}}\,\Delta x}"],
}
PHRASE = {"J = Js exp(-x/delta)": r"J = J_s\,e^{-x/\delta}", "exp(-2x/delta)": r"e^{-2x/\delta}", "Q = J^2 / (2 sigma)": r"Q = J^2/(2\sigma)", "(T - Ac1)/(Ac3 - Ac1)": r"(T - A_{c1})/(A_{c3} - A_{c1})", "f(2 - f)": r"f\,(2 - f)", "HV = a - b T (C + log10 t)": r"\mathrm{HV} = a - b\,T\,(C + \log_{10} t)", "S(X)": "S(X)"}      # short formulas inside the remarks
UNITS = {"C": "°C", "um": "µm", "W/m2K": "W/(m²·K)", "W/mK": "W/(m·K)", "J/kgK": "J/(kg·K)", "ohm m": "Ω·m", "-": ""}
FIX = [(r"W/m2K4\b", "W/(m²·K⁴)"), (r"W/m2K\b", "W/(m²·K)"), (r"W/mK\b", "W/(m·K)"), (r"J/kgK\b", "J/(kg·K)"), (r"\bohm m\b", "Ω·m"), (r"\b(k?[gJ])/m3\b", r"\1/m³"), (r"\bmm2\b", "mm²"), (r"\bum\b", "µm"), (r"\+-", "±"), (r"(?<=\d) C\b(?!r)", " °C"), (r"\b(?<!°)C/([hs])\b", r"°C/\1"),
       (r"\b(\d+(?:\.\d+)?)e([+-]?\d+)\b", lambda m: f"{m[1]}×10{SUP}{int(m[2])}{END}".replace("-", "−")), (r"\blog10\b", f"log{SUB}10{END}"), (r"\bsqrt\(", "√("), (r"\bmu0\b", f"µ{SUB}0{END}"), (r"\bmu_(\w+)", rf"µ{SUB}\1{END}"), (r"\bd eps_", "dε_"), (r"\bdH\b", "ΔH"), (r"\bcp\b", f"c{SUB}p{END}"),
       (r"\bA([ce])([1-3m])\b", rf"A{SUB}\1\2{END}"), (r"\b([MB])s\b", rf"\1{SUB}s{END}"), (r"\bTc\b", f"T{SUB}c{END}"), (r"\bJs\b", f"J{SUB}s{END}"), (r"\bVr\b", f"V{SUB}r{END}"), (r"\bT0\b", f"T{SUB}0{END}"), (r"\bf([12])\b", rf"f{SUB}\1{END}"), (r"\bd0\b", f"d{SUB}0{END}"), (r"\bRp\b", f"R{SUB}p{END}")]
GREEK = dict(alpha="α", delta="δ", eps="ε", rho="ρ", sigma="σ", tau="τ", pi="π")
UP, DOWN = str.maketrans("0123456789+-−()nixT", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁽⁾ⁿⁱˣᵀ"), str.maketrans("0123456789+-−()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₋₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")


def mark(t):
    """Text with real symbols and marked sub- and superscripts, from the way it is typed in the sources of this program."""
    t = str(t)
    for a, b in FIX: t = re.sub(a, b, t)
    t = re.sub(r"(?<![A-Za-z_])(" + "|".join(GREEK) + r")(?![A-Za-z])", lambda m: GREEK[m[1]], t)
    t = re.sub(r"(?<![A-Za-z_])([A-Za-zεδρσµτ]{1,2})_([A-Za-z]{1,7}|\d+)(?![\w.]*\w)", rf"\1{SUB}\2{END}", t)
    t = re.sub(r"\^(\((?:[^()]|\([^()]*\))*\)|[-−]?[A-Za-z]\b|[-−]?\d+(?:\.\d+)?)", lambda m: SUP + (m[1][1:-1] if m[1][0] == "(" and "/" not in m[1] else m[1]).replace("-", "−") + END, t)
    return re.sub(r"(?<![\w)])-(?=[\d.(])|(?<=\()-|(?<= )-(?= )", "−", t)


def _runs(t): return [(b, {SUB: "sub", SUP: "sup"}.get(a, "")) for a, b in re.findall(f"([{SUB}{SUP}{END}]?)([^{SUB}{SUP}{END}]*)", t) if b]


def uni(t):
    def one(b, k):
        if k == "sub":
            if re.fullmatch(r"[ce]\d", b): return b[0] + b[1].translate(DOWN)
            return b.translate(DOWN) if len(b) < 3 and not set(b) - set(map(chr, DOWN)) else "_" + b
        if k == "sup": return b.translate(UP) if not set(b) - set(map(chr, UP)) else "^" + (b if re.fullmatch(r"[\w.]+|\(.*\)", b) else f"({b})")
        return b
    return "".join(one(b, k) for b, k in _runs(mark(t)))


def html(t):
    from xml.sax.saxutils import escape
    T = dict(sub=("sub rise='1.8' size='5.6'", "sub"), sup=("super rise='2.8' size='5.6'", "super")); return "".join(f"<{T[k][0]}>{escape(b)}</{T[k][1]}>" if k else escape(b) for b, k in _runs(mark(t)))


def rich(t, size=11):
    """Cell value for Excel, with real sub- and superscripts."""
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    R = _runs(mark(t))
    if not any(k for _, k in R): return "".join(b for b, _ in R)
    return CellRichText([TextBlock(InlineFont(rFont="Calibri", sz=size, vertAlign=dict(sub="subscript", sup="superscript").get(k)), b) for b, k in R])


def md(t):
    """Markdown for the web page, with symbols that have an index or a power set as LaTeX."""
    L = {v: "\\" + (k if k != "eps" else "varepsilon") for k, v in GREEK.items()} | {"µ": r"\mu", "Δ": r"\Delta ", "√": r"\sqrt"}; tx = lambda b: "".join(L.get(c, c) + (" " if c in L else "") for c in b).replace("−", "-").replace("×", r"\times ")
    def one(m):
        base, rest = m[1], m[2]; b = tx(base) if len(base) == 1 or not base.isalpha() else w(base) if base not in ("dε",) else r"d\varepsilon "
        return "$" + (b or "{}") + "".join(("_{" if a == SUB else "^{") + (tx(s) if a == SUP or len(s) == 1 else w(s)) + "}" for a, s in re.findall(f"([{SUB}{SUP}])([^{END}]*){END}", rest)) + "$"
    hold = []
    for k, v in PHRASE.items():
        if k in t: t = t.replace(k, f"\x04{len(hold)}\x05"); hold.append(v)
    t = mark(t).replace("$", r"\$").replace("~", r"\~").replace("*", r"\*")
    t = re.sub(rf"((?:\d+(?:\.\d+)?×)?\w*)((?:[{SUB}{SUP}][^{END}]*{END})+)", one, t)
    return re.sub("\x04(\\d+)\x05", lambda m: f"${hold[int(m[1])]}$", t)


SYMBOLS = [  # LaTeX, meaning, unit
    ("T,\\ t", "temperature, time", "°C (K in exponents and in the radiation formula), s"), ("\\rho,\\ c_p,\\ k", "density, heat capacity, thermal conductivity", "kg/m³, J/(kg·K), W/(m·K)"), ("Q,\\ P", "heat placed in the steel per volume, power in the steel", "W/m³, W"), ("q", "heat flow per area", "W/m²"),
    ("\\delta,\\ f", "skin depth, frequency (in the coil formulas)", "m, Hz"), ("\\rho_e", "electrical resistivity", "Ω·m"), ("H,\\ B,\\ B_s", "magnetic field strength, flux density, its saturation value", "A/m, T, T"), ("\\mu_0,\\ \\mu_r", "magnetic constant, relative permeability", "H/m, 1"), ("T_c", "Curie temperature", "°C"),
    ("h,\\ \\varepsilon,\\ \\sigma", "heat transfer coefficient, emissivity, Stefan-Boltzmann constant (in the heat formulas)", "W/(m²·K), 1, W/(m²·K⁴)"), ("f_A,\\ f_M,\\ f_{\\mathrm{eq}}", "share of austenite, of martensite, and the share possible at a temperature", "1"), ("\\tau", "time a transformation takes at a constant temperature", "s"), ("k_B,\\ R", "Boltzmann constant, gas constant", "eV/K, J/(mol·K)"),
    ("A_{c1},\\ A_{c3}", "austenite starts to form, is complete, on heating", "°C"), ("A_{e1},\\ A_{e3}", "the same two temperatures in equilibrium", "°C"), ("M_s,\\ B_s", "martensite, bainite start to form on cooling", "°C"), ("\\mathrm{C},\\ \\mathrm{Mn},\\ \\mathrm{Si},\\ \\ldots", "content of the element in the steel", "weight %"), ("G,\\ d", "grain size number, grain size", "1, mm or µm"),
    ("\\mathrm{HV},\\ V_r", "Vickers hardness, cooling rate at 700 °C", "HV, °C/h"), ("\\varepsilon", "strain; el elastic, pl plastic, th thermal, tr transformation, tp transformation plasticity", "1"), ("s,\\ K", "stress deviator, constant of transformation plasticity (in the strain formula)", "MPa, 1/MPa"), ("R_p,\\ \\sigma_{y,A}", "yield strength, yield strength of austenite", "MPa"),
    ("K,\\ u,\\ S", "stiffness matrix, displacements, condensed stiffness; b cut planes, i inside", "N/mm, mm, N/mm"), ("m,\\ \\alpha,\\ x", "module, pressure angle, profile shift coefficient", "mm, °, 1"), ("h_a,\\ h_f,\\ \\rho_f", "tooth head height, tooth foot height, root radius", "mm"), ("s,\\ \\Delta s", "tooth thickness on the reference circle, tooth thinning (in the tooth formula)", "mm"),
    ("f_{pi},\\ f_p", "pitch deviation of one tooth, the largest of all", "mm"), ("f_1,\\ f_2,\\ r,\\ p", "result on the finer and the coarser mesh, ratio of the mesh sizes, order", "as the result, 1, 1"), ("u_i,\\ U", "part of the uncertainty, half width of the range", "mm"), ("x,\\ y,\\ f(x),\\ S,\\ J", "fitted values, measured values, calculated values, their covariance, slopes (in the calibration)", "")]

PROP = dict(composition="Composition", base_hardness="Hardness before hardening", Ac1="Ac1, austenite starts to form", Ac3="Ac3, austenite is complete", k_ferritic="Thermal conductivity k, all phases but austenite", k_austenite="Thermal conductivity k, austenite", cp="Heat capacity cp", density="Density rho", latent_austenite="Transformation heat, austenite", latent_diffusional="Transformation heat, ferrite, pearlite, bainite",
            latent_martensite="Transformation heat, martensite", resistivity="Electrical resistivity rho_e", magnetic="Magnetic values", austenitization="Austenite formation", Ms="Ms, martensite starts to form", phase_density="Density of each phase", phase_expansion="Thermal expansion alpha of each phase", youngs_ferritic="Young's modulus E, all phases but austenite", youngs_austenite="Young's modulus E, austenite",
            poisson_ferritic="Poisson's ratio, all phases but austenite", poisson_austenite="Poisson's ratio, austenite", yield_from_hardness="Yield strength Rp from hardness", yield_factor_ferritic="Yield strength with temperature, all phases but austenite and martensite", yield_factor_martensite="Yield strength with temperature, martensite", yield_austenite="Yield strength, austenite", hardening_ferritic="Work hardening, all phases but austenite and martensite",
            hardening_austenite="Work hardening, austenite", hardening_martensite="Work hardening, martensite", trip="Transformation plasticity K", tempering="Softening of martensite", tempering_strain="Strain on tempering")
KEY = dict(mu0r="mu_r0", dH_eV="dH", O="structure before hardening", A="austenite", F="ferrite", P="pearlite", B="bainite", M="martensite", slope="slope", offset="offset")


def num(v):
    """A number for reading: four digits, powers of ten where it is very large or small."""
    if not isinstance(v, (int, float)): return str(v)
    return f"{v:g}" if v == 0 or 1e-3 <= abs(v) < 1e5 else re.sub(r"\.?0+e", "e", f"{v:.3e}")


def prop(q):
    """One row of the material list in words: name, value and unit as typed formulas."""
    import ast
    n, v, u = q["property"], q["value"], q["unit"]
    try: v = ast.literal_eval(v) if isinstance(v, str) else v
    except (ValueError, SyntaxError): pass
    k = 1.0
    if u == "Pa": k, u = 1e-6, "MPa"
    s = lambda x: num(x * k) if k != 1 and isinstance(x, (int, float)) else num(x)
    if isinstance(v, dict) and "T" in v: t = "; ".join(f"{s(b)} at {a:g} C" for a, b in zip(v["T"], v["v"]))
    elif isinstance(v, dict) and "poly" in v: t = " + ".join(num(b) + ("" if i == 0 else " T" if i == 1 else f" T^{i}") for i, b in enumerate(v["poly"])).replace("+ -", "- ") + ", T in °C"
    elif isinstance(v, dict) and u.count(",") == len(v) - 1 > 0: t = "; ".join(f"{KEY.get(a, a)} {s(b)}" + ("" if c == "-" else " " + c) for (a, b), c in zip(v.items(), u.split(", "))); u = "-"
    elif isinstance(v, dict): t = (", " if n == "composition" else "; ").join(f"{KEY.get(a, a) if n != 'composition' else a} {s(b)}" for a, b in v.items())
    else: t = {"montalvo": "formula of the source, with temperature", "hardness": "follows the hardness"}.get(v, s(v))
    return PROP.get(n, n.replace("_", " ")), t, ("weight %" if n == "composition" else UNITS.get(u, u))


def flow(lines, size=9.5, width=None):
    """Formula for the PDF report, drawn as outlines so that it needs no font there."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    from reportlab.platypus import Flowable
    P = [TextPath((0, 0), f"${q}$", size=size, prop=FontProperties(math_fontfamily="cm"), usetex=False) for q in lines]
    class Eq(Flowable):
        def wrap(self, aw, ah):
            self.B = [p.get_extents() for p in P]; self.K = [min(1, (width or aw) / b.x1) for b in self.B]; self.width = aw; self.height = sum(b.height * k + 5 for b, k in zip(self.B, self.K)) + 3; return aw, self.height
        def draw(self):
            c = self.canv; y = self.height
            for p, b, k in zip(P, self.B, self.K):
                y -= b.height * k + 5; q = c.beginPath(); X = lambda v: (v[0] * k, (v[1] - b.y0) * k + y + 2); at = (0, 0)
                for v, code in p.iter_segments(curves=True, simplify=False):
                    if code == 1: at = v[:2]; q.moveTo(*X(at))
                    elif code == 2: at = v[:2]; q.lineTo(*X(at))
                    elif code == 3: a, e = v[:2], v[2:]; q.curveTo(*X(at + 2 / 3 * (a - at)), *X(e + 2 / 3 * (a - e)), *X(e)); at = e
                    elif code == 4: q.curveTo(*X(v[:2]), *X(v[2:4]), *X(v[4:])); at = v[4:]
                    else: q.close()
                c.drawPath(q, stroke=0, fill=1)
    return Eq()
