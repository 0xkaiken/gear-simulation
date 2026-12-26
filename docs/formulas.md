# Formulas and sources

[Back to the overview](../README.md)

Every calculation of the program with its formula and source, as on the Evidence page of the program. A source supports the method; it does not prove a result. **Every result is uncalibrated, trend only.**

## Heating

### Heat conduction with temperature-dependent properties and transformation heat

*Published method.*

```math
\rho\,c_p\,\dfrac{\partial T}{\partial t} = \nabla\cdot\left(k\,\nabla T\right) + Q + Q_{\mathrm{transformation}}
```

Same heat equation as the source, without its small term for heat from plastic work. Conductivity, heat capacity and latent heats are from the same report.

- [Montalvo-Urquizo, Liu, Schmidt (2013), Simulation of quenching involved in induction hardening including mechanical effects, ZeTeM Report 13-02, University of Bremen](<https://www.math.uni-bremen.de/zetem/cms/media.php/262/ZeTeM_Report_13_02.pdf>) (read: full text)
- [Montalvo-Urquizo, Liu, Schmidt (2013), the same work in Computational Materials Science](<https://doi.org/10.1016/j.commatsci.2013.06.058>) (read: record only)

### Moving volume heat source in place of an electromagnetic field calculation

*Published, changed by us.*

```math
Q(x,y,z,t) = P\;w(\mathrm{profile})\;a(z - z_{\mathrm{coil}})\;d(\mathrm{depth})
```

```math
\int_V Q\,dV = P
```

The source replaces the field calculation in the same way for scanned bearing rings and found good agreement with thermocouples after fitting. It fitted its source to measurements; ours is not fitted yet.

- [Stephan, Reich, Keßler (2026), Simulation of Induction Surface Hardening of Large Bearing Rings Using Volume Heat Sources, Part 1, HTM Journal of Heat Treatment and Materials 81(1), 3-21](<https://doi.org/10.1515/htm-2026-0003>) (read: full text)

### Skin depth

*Published method.*

```math
\delta = \sqrt{\dfrac{\rho_e}{\pi\,f\,\mu_0\,\mu_r}}
```

- [Areitioaurtena, Segurajauregi, Akujärvi et al. (2021), A semi-analytical coupled simulation approach for induction heating, Advanced Modeling and Simulation in Engineering Sciences 8, 14](<https://doi.org/10.1186/s40323-021-00199-0>) (read: full text)
- [Rudnev, Loveless, Cook (2017), Handbook of Induction Heating, CRC Press](<https://doi.org/10.1201/9781315117485>) (read: record only)

### Permeability that falls with field strength and temperature

*Published method.*

```math
B = \mu_0 H + \dfrac{2B_s}{\pi}\,\arctan\left(\dfrac{\pi\,\mu_0\,(\mu_{r0}-1)\,H}{2B_s}\right)\left(1 - e^{(T-T_c)/C}\right)
```

```math
B_s = 1.32\ \mathrm{T},\quad \mu_{r0} = 1860,\quad C = 33.6\ ^{\circ}\mathrm{C},\quad T_c = 783\ ^{\circ}\mathrm{C}
```

Constants fitted by the source for 42CrMo4. For other steels they are borrowed and marked unverified.

- [Areitioaurtena, Segurajauregi, Akujärvi et al. (2021), A semi-analytical coupled simulation approach for induction heating, Advanced Modeling and Simulation in Engineering Sciences 8, 14](<https://doi.org/10.1186/s40323-021-00199-0>) (read: full text)
- [Areitioaurtena, Segurajauregi, Urresti et al. (2020), Predicting the induction hardened case in 42CrMo4 cylinders, Procedia CIRP 87, 545-550](<https://doi.org/10.1016/j.procir.2020.02.034>) (read: record only)

### Heat falls off with depth, through hot and cold layers

*Published, changed by us.*

```math
\dfrac{dq}{dx} = -\dfrac{2\,q}{\delta(T,H)}
```

The source gives current density $`J = J_s\,e^{-x/\delta}`$ and heat proportional to J squared, so heat falls with $`e^{-2x/\delta}`$. Our step: δ changes along the way from hot non-magnetic to cold magnetic steel.

- [Areitioaurtena, Segurajauregi, Akujärvi et al. (2021), A semi-analytical coupled simulation approach for induction heating, Advanced Modeling and Simulation in Engineering Sciences 8, 14](<https://doi.org/10.1186/s40323-021-00199-0>) (read: full text)

### Field strength at the surface from the power density

*Published, changed by us.*

```math
H = \sqrt{\dfrac{2\,q\,\delta(T,H)}{\rho_e}}
```

Repeated until H and δ agree.

Follows from the source's $`Q = J^2/(2\sigma)`$ integrated over depth. The steps in between are ours.

- [Areitioaurtena, Segurajauregi, Akujärvi et al. (2021), A semi-analytical coupled simulation approach for induction heating, Advanced Modeling and Simulation in Engineering Sciences 8, 14](<https://doi.org/10.1186/s40323-021-00199-0>) (read: full text)

### Share of heat on root and flanks, coil length, air gap and coverage

*Own assumption.*

Weight on the root 1.3, on the flanks 1.0; edges smoothed with the error function over one air gap.

No source. These values stand in for the real inductor and must be fitted to hardness sections or thermocouples.

### Power follows a held peak surface temperature

*Own assumption.*

P chosen in every time step so that the hottest heated point reaches the target.

Stands for a well-tuned recipe. With fixed power the calculation uses the entered generator power times efficiency.

### Spray following the coil

*Published method.*

```math
q = h\,(T - T_{\mathrm{spray}}),\quad h = 5000\ \dfrac{\mathrm{W}}{\mathrm{m^2\,K}}
```

H is this value unless another one is entered.

The first source uses the same constant value for a slewing bearing of 42CrMo4; its calculated hardened depth was 6.38 mm, measured 6.20 mm. The value was chosen there, not measured. Measured for water-air spray on 42CrMo4: 6700 to 9100 (second source). The fourth source measured a polymer shower: h depends strongly on the surface temperature and reaches several 10 000 below about 200 °C; its curves are only drawn, so they are not used. A real shower should be entered or fitted.

- [An, Hong, Jin et al. (2026), Prediction of Induction Hardening Depth of Wind Turbine Slewing Bearing with Magnetic Flux Concentrators, Metals 16, 868](<https://doi.org/10.3390/met16080868>) (read: full text)
- [Stark, Schüttenberg, Fritsching (2011), Spray quenching of specimen for ring heat treatment, WIT Transactions on Engineering Sciences 70, 201-212](<https://doi.org/10.2495/MPF110171>) (read: full text)
- [Areitioaurtena, Segurajauregi, Fisk et al. (2022), Numerical and experimental investigation on the residual stresses generated by scanning induction hardening, Procedia CIRP 108, 827-832](<https://doi.org/10.1016/j.procir.2022.03.127>) (read: full text)
- [Kadanik, Burgschat, Reich et al. (2021), Experimental Determination of Heat Transfer using a Polymer Solution Shower during Induction Hardening, HTM 76(4), 249-260](<https://doi.org/10.1515/htm-2021-0007>) (read: full text)

### Heat loss to air and radiation

*Published method.*

```math
q = h_{\mathrm{air}}\,(T - T_{\mathrm{air}}) + \varepsilon\,\sigma\,(T^4 - T_{\mathrm{air}}^4)
```

```math
\sigma = 5.670374 \times 10^{-8}\ \dfrac{\mathrm{W}}{\mathrm{m^2\,K^4}}
```

Air coefficient and emissivity are fixed values of ours without a source.

- [Tiesinga, Mohr, Newell et al. (2021), CODATA recommended values of the fundamental physical constants: 2018, Reviews of Modern Physics 93, 025010](<https://doi.org/10.1103/RevModPhys.93.025010>) (read: record only)

## Phases and hardness

### Austenite formation during fast heating

*Published, changed by us.*

```math
f = f_{\mathrm{eq}}\left(1 - e^{-(b\,t)^n}\right),\quad b = C\,e^{-\Delta H/(k_B T)}
```

```math
C = 2.84 \times 10^{20}\ \mathrm{s^{-1}},\quad n = 1.525,\quad \Delta H = 4.225\ \mathrm{eV}
```

Constants for AISI 4140 Q+T at 30 HRC from the source. Our addition: between $`A_{\mathrm{c1}}`$ and $`A_{\mathrm{c3}}`$ only the share $`(T - A_{c1})/(A_{c3} - A_{c1})`$ can form.

- [Frerichs, Lu, Lübben, Radel (2021), Process Signature for Laser Hardening, Metals 11, 465](<https://doi.org/10.3390/met11030465>) (read: full text)
- [Avrami (1939), Kinetics of Phase Change. I General Theory, Journal of Chemical Physics](<https://doi.org/10.1063/1.1750380>) (read: record only)

### Adding up transformation over a changing temperature

*Published method.*

```math
\sum_i \dfrac{\Delta t_i}{\tau(T_i)} = 1
```

- [Scheil (1935), Anlaufzeit der Austenitumwandlung, Archiv für das Eisenhüttenwesen](<https://doi.org/10.1002/srin.193500186>) (read: record only)
- [Collins, Piemonte, Taylor et al. (2023), A Rapid, Open-Source CCT Predictor for Low-Alloy Steels, Metals 13, 1168](<https://doi.org/10.3390/met13071168>) (read: full text)

### Ferrite, pearlite and bainite on cooling

*Published, changed by us.*

```math
\tau = \dfrac{F(\mathrm{composition})\;S(X)}{2^{aG}\,(T_0 - T)^n\,e^{-115060/(RT)}}
```

```math
a = 0.41,\ 0.32,\ 0.29;\quad n = 3,\ 3,\ 2
```

For ferrite, pearlite and bainite.

All composition factors were compared with the printed equations and agree. Our simplification: the $`S(X)`$ curve is replaced by an Avrami curve through its 1 % and 99 % points.

- [Collins, Piemonte, Taylor et al. (2023), A Rapid, Open-Source CCT Predictor for Low-Alloy Steels, Metals 13, 1168](<https://doi.org/10.3390/met13071168>) (read: full text)
- [Li, Niebuhr, Meekisho, Atteridge (1998), A computational model for the prediction of steel hardenability, Metallurgical and Materials Transactions B](<https://doi.org/10.1007/s11663-998-0101-3>) (read: record only)

### Temperatures Ae₁, Ae₃ and Bₛ from the composition

*Published method.*

```math
A_{e3} = \dfrac{5}{9}\,\left(1570 - 323\,\mathrm{C} - 25\,\mathrm{Mn} + 80\,\mathrm{Si} - 32\,\mathrm{Ni} - 3\,\mathrm{Cr} - 32\right)
```

```math
A_{e1} = \dfrac{5}{9}\,\left(1333 - 25\,\mathrm{Mn} + 40\,\mathrm{Si} - 26\,\mathrm{Ni} + 42\,\mathrm{Cr} - 32\right)
```

```math
B_s = 637 - 58\,\mathrm{C} - 35\,\mathrm{Mn} - 15\,\mathrm{Ni} - 34\,\mathrm{Cr} - 41\,\mathrm{Mo}
```

The source names Grange ($`A_{\mathrm{e1}}`$, $`A_{\mathrm{e3}}`$) and Li ($`B_{s}`$). $`A_{\mathrm{c1}}`$ and $`A_{\mathrm{c3}}`$ of the main steels come from data sheets.

- [Collins, Piemonte, Taylor et al. (2023), A Rapid, Open-Source CCT Predictor for Low-Alloy Steels, Metals 13, 1168](<https://doi.org/10.3390/met13071168>) (read: full text)

### Largest ferrite share

*Published, changed by us.*

```math
f_{\max} = \dfrac{C_g - C}{C_g - 0.03}
```

$`C_{g}`$ on the $`A_{\mathrm{e3}}`$ line of the steel, at most the carbon where $`A_{\mathrm{e3}}`$ and $`A_{\mathrm{e1}}`$ meet (42CrMo4: 0.615 %).

$`A_{\mathrm{e3}}`$ and $`A_{\mathrm{e1}}`$ after Grange and 0.03 % carbon in ferrite are from the source. Our simplification: the eutectoid point is where $`A_{\mathrm{e3}}`$ meets $`A_{\mathrm{e1}}`$; the source uses $`A_{\mathrm{e3}}`$ and $`A_{\mathrm{cm}}`$. Until 25 December 2026 the plain iron-carbon diagram was used (limit 0.47 instead of 0.33 for 42CrMo4); the example ring does not change, because it forms no ferrite.

- [Collins, Piemonte, Taylor et al. (2023), A Rapid, Open-Source CCT Predictor for Low-Alloy Steels, Metals 13, 1168](<https://doi.org/10.3390/met13071168>) (read: full text)

### Martensite on quenching

*Published method.*

```math
f_M = f_A\left(1 - e^{-0.011\,(M_s - T)}\right)
```

- [Koistinen, Marburger (1959), A general equation prescribing the extent of the austenite-martensite transformation, Acta Metallurgica 7, 59-60](<https://doi.org/10.1016/0001-6160(59)90170-1>) (read: record only)
- [Goñi, Segurajauregi, Areitioaurtena et al. (2024), Influence of Material Composition and Quenching Severity on Numerical Prediction of Residual Stresses and Hardness in Induction-Hardened Cylinders, Processes 12, 2783](<https://doi.org/10.3390/pr12122783>) (read: full text)

### Martensite start temperature

*Published method.*

```math
M_s = 565 - 600\left(1 - e^{-0.96\,\mathrm{C}}\right) - 31\,\mathrm{Mn} - 13\,\mathrm{Si} - 18\,\mathrm{Ni} - 10\,\mathrm{Cr} - 12\,\mathrm{Mo}
```

Read from a collection of $`M_{s}`$ formulas, not from the paper. For 42CrMo4 it agrees with the 321 ± 16 °C measured in the second source.

- [van Bohemen (2012), Bainite and martensite start temperature calculated with exponential carbon dependence, Materials Science and Technology](<https://doi.org/10.1179/1743284711y.0000000097>) (read: record only)
- [Frerichs, Lu, Lübben, Radel (2021), Process Signature for Laser Hardening, Metals 11, 465](<https://doi.org/10.3390/met11030465>) (read: full text)

### Growth of austenite grains

*Published, changed by us.*

```math
d^{\,3.015} = d_0^{\,3.015} + 1.154 \times 10^{13}\;t^{\,0.823}\;e^{-236317/(RT)}
```

Measured on AISI 4140 heated at 5 K/s and held for 0 to 480 s at 800 to 1100 °C. Induction heating is much faster, so this is an estimate. The 1000 °C warning limit is our own provisional value.

- [Wang, Qian, Guo, Pan (2013), Austenite Grain Growth Behavior of AISI 4140 Alloy Steel, Advances in Mechanical Engineering, 762890](<https://doi.org/10.1155/2013/762890>) (read: full text)

### Hardness from composition and cooling rate

*Published method.*

```math
\mathrm{HV}_M = 127 + 949\,\mathrm{C} + 27\,\mathrm{Si} + 11\,\mathrm{Mn} + 8\,\mathrm{Ni} + 16\,\mathrm{Cr} + 21\,\log_{10} V_r
```

$`V_{r}`$ in °C/h at 700 °C; bainite and ferrite-pearlite have formulas of the same kind; mixed by phase share.

The original book was not available. The formulas were compared with the first source, the unit of $`V_{r}`$ with the second. Austenite is set to 100 HV, our assumption.

- [Mori, Kubo, Okamura (2025), Simulation of hot stamping considering self-tempering, MATEC Web of Conferences 408, 01003 (prints the three Maynier formulas)](<https://www.matec-conferences.org/articles/matecconf/pdf/2025/02/matecconf_iddrg2025_01003.pdf>) (read: full text)
- [Goñi, Segurajauregi, Areitioaurtena et al. (2024), Influence of Material Composition and Quenching Severity on Numerical Prediction of Residual Stresses and Hardness in Induction-Hardened Cylinders, Processes 12, 2783](<https://doi.org/10.3390/pr12122783>) (read: full text)
- [Maynier, Jungmann, Dollet (1978), in Hardenability Concepts with Applications to Steels, eds. Doane and Kirkaldy, TMS-AIME, 518-545](<https://www.phase-trans.msm.cam.ac.uk/map/steel/programs/hardp-b.html>) (read: record only)

### Softening of martensite when it is heated again

*Published method.*

```math
H_P = T\,(C + \log_{10} t),\quad C = 18.78
```

```math
\mathrm{HV} = 1079.8 - 0.0396\,H_P
```

Varying temperature is added up with the equivalent time, as in the second source. The time unit, seconds, is our reading; it reproduces a steel maker's tempering table within about 60 HV.

- [Hollomon, Jaffe (1945), Time-Temperature Relations in Tempering Steel, AIME](<https://onemine.org/documents/time-temperature-relations-in-tempering-steel>) (read: abstract)
- [Dollhofer, Schüßler, Dietrich, Schulze (2026), J. Materials Research and Technology 44, 2181-2198 (AISI 4140, tempering hardness and austenite strength)](<https://publikationen.bibliothek.kit.edu/1000196264/188408264>) (read: full text)

### Steel grades

*Published method.*

Covers alloy grades such as 42CrMo4. The sources of the property values are listed below for the chosen steel.

- [ISO 683-2:2016, Alloy steels for quenching and tempering](<https://www.iso.org/standard/70643.html>) (read: catalogue page)

## Stress and distortion

### Stress model: elastic, plastic, thermal, transformation and transformation-plastic strain

*Published method.*

```math
\varepsilon = \varepsilon_{\mathrm{el}} + \varepsilon_{\mathrm{pl}} + \varepsilon_{\mathrm{th}} + \varepsilon_{\mathrm{tr}} + \varepsilon_{\mathrm{tp}}
```

Von Mises yield, linear work hardening.

Small strains. The temperature acts on the stress, not the other way round.

- [Goñi, Segurajauregi, Areitioaurtena et al. (2024), Influence of Material Composition and Quenching Severity on Numerical Prediction of Residual Stresses and Hardness in Induction-Hardened Cylinders, Processes 12, 2783](<https://doi.org/10.3390/pr12122783>) (read: full text)
- [Montalvo-Urquizo, Liu, Schmidt (2013), Simulation of quenching involved in induction hardening including mechanical effects, ZeTeM Report 13-02, University of Bremen](<https://www.math.uni-bremen.de/zetem/cms/media.php/262/ZeTeM_Report_13_02.pdf>) (read: full text)
- [Li, Xu, Wang et al. (2025), A Novel Model for Transformation-Induced Plasticity and Its Performance in Predicting Residual Stress in Quenched AISI 4140 Steel Cylinders, Metals 15, 450](<https://doi.org/10.3390/met15040450>) (read: full text)

### Volume change when the steel transforms

*Published method.*

```math
\varepsilon = \left(\dfrac{\rho_0}{\rho_{\mathrm{phase}}}\right)^{1/3}\left(1 + \alpha\,(T - 20\ ^{\circ}\mathrm{C})\right) - 1
```

The source uses the linear form of the same expression. Densities and expansion of each phase are from its table.

- [Montalvo-Urquizo, Liu, Schmidt (2013), Simulation of quenching involved in induction hardening including mechanical effects, ZeTeM Report 13-02, University of Bremen](<https://www.math.uni-bremen.de/zetem/cms/media.php/262/ZeTeM_Report_13_02.pdf>) (read: full text)

### Transformation plasticity

*Published method.*

```math
d\varepsilon_{\mathrm{tp}} = \dfrac{3}{2}\,K\,s\,df,\quad K = 5.2 \times 10^{-5}\ \mathrm{MPa^{-1}}
```

The linear form is that of the second source. Measured on AISI 4140 in the third source: $`3.6\times 10^{-5}`$ per MPa in tension, $`6.8\times 10^{-5}`$ in compression; our value is their mean. The fourth uses $`4.2\times 10^{-5}`$ per MPa and the factor $`f\,(2 - f)`$. The calibration may change K.

- [Greenwood, Johnson (1965), The deformation of metals under small stresses during phase transformations, Proc. Royal Society A](<https://doi.org/10.1098/rspa.1965.0029>) (read: record only)
- [Montalvo-Urquizo, Liu, Schmidt (2013), Simulation of quenching involved in induction hardening including mechanical effects, ZeTeM Report 13-02, University of Bremen](<https://www.math.uni-bremen.de/zetem/cms/media.php/262/ZeTeM_Report_13_02.pdf>) (read: full text)
- [Behrens, Brunotte, Wester, Kock (2022), Methodology to Investigate the Transformation Plasticity for Numerical Modelling of Hot Forging Processes, Key Engineering Materials 926, 547-558](<https://doi.org/10.4028/p-51lv37>) (read: full text)
- [Goñi, Segurajauregi, Areitioaurtena et al. (2024), Influence of Material Composition and Quenching Severity on Numerical Prediction of Residual Stresses and Hardness in Induction-Hardened Cylinders, Processes 12, 2783](<https://doi.org/10.3390/pr12122783>) (read: full text)

### Yield strength from hardness

*Published method.*

```math
R_p = \left(2.88\,\mathrm{HV} - 90.7\right)\,\varphi(T)\ \mathrm{MPa}
```

φ(T) falls with temperature; it is 1 at room temperature.

Above 500 °C, and for the other steels, the factors with temperature come from a damaged table copy and are marked unverified in the material list. For 42CrMo4 up to 500 °C they come from EN 10269 since solver 0.6.0 (read from a steel maker's card, not from the standard itself); this lowers the change in diameter by about 3 %.

- [Goñi, Segurajauregi, Areitioaurtena et al. (2024), Influence of Material Composition and Quenching Severity on Numerical Prediction of Residual Stresses and Hardness in Induction-Hardened Cylinders, Processes 12, 2783](<https://doi.org/10.3390/pr12122783>) (read: full text)
- [Pavlina, Van Tyne (2008), Correlation of Yield Strength and Tensile Strength with Hardness for Steels, J. Materials Engineering and Performance](<https://doi.org/10.1007/s11665-008-9225-5>) (read: record only)
- [EN 10269:2001, 42CrMo4 +QT, lowest proof strength at 20 to 500 C, as printed in Lucefin Group's technical card](<https://www.lucefin.com/wp-content/files_mf/0242crmo472.pdf>) (read: abstract)

### Yield strength of austenite

*Published method.*

```math
\sigma_{y,A} = \left(87.8 + 254\,\mathrm{C} + 15.1\,\mathrm{Si} + 2.5\,\mathrm{Cr} + 14.5\,\mathrm{Mo} + \dfrac{10.5}{\sqrt{d}}\right) p_3(T)\ \mathrm{MPa}
```

$`p_{3}`$(T) is a cubic in temperature.

The source takes it from van Bohemen (2018), which we did not read. It hardly changes the ring's result.

- [Dollhofer, Schüßler, Dietrich, Schulze (2026), J. Materials Research and Technology 44, 2181-2198 (AISI 4140, tempering hardness and austenite strength)](<https://publikationen.bibliothek.kit.edu/1000196264/188408264>) (read: full text)

### Work hardening is lost when steel changes phase

*Published, changed by us.*

Kept share = share of the old phase that remains.

Simple version of the idea; not the paper's equation.

- [Leblond (1989), Mathematical modelling of transformation plasticity in steels II: Coupling with strain hardening phenomena, Int. J. Plasticity](<https://doi.org/10.1016/0749-6419(89)90002-8>) (read: record only)

### Implicit stress update with consistent tangent

*Published method.*

Radial return: scale the trial stress back to the yield surface.

Extended by us with transformation plasticity in closed form. Checked against exact solutions for a pressurised cylinder and a clamped bar.

- [Simo, Taylor (1985), Consistent tangent operators for rate-independent elastoplasticity, Computer Methods in Applied Mechanics and Engineering](<https://doi.org/10.1016/0045-7825(85)90070-2>) (read: record only)
- [Simo, Hughes (1998), Computational Inelasticity, Springer](<https://doi.org/10.1007/b98904>) (read: record only)

### Hexahedra that do not lock

*Published method.*

Mean dilatation (B-bar), 8 corner nodes, 8 integration points.

- [Hughes (1980), Generalization of selective integration procedures to anisotropic and nonlinear media, Int. J. Numerical Methods in Engineering](<https://doi.org/10.1002/nme.1620150914>) (read: record only)

### The rest of the ring holds the gap being hardened

*Published, changed by us.*

Stiffness of the other pitches condensed to the two cut planes.

Static condensation, repeated pitch by pitch. Checked: strain next to the gap agrees with the complete ring within 0.22 %.

- [Guyan (1965), Reduction of stiffness and mass matrices, AIAA Journal](<https://doi.org/10.2514/3.2874>) (read: record only)

### From one gap to the whole ring by permanent (inherent) strain

*Published, changed by us.*

```math
K\,u = \int_V B^{\mathsf{T}}\,D\,\varepsilon^{*}\,dV
```

Elastic ring, loaded by the permanent strain ε\*.

Known from welding: a detailed local model first, then an elastic model of the whole part. Checked on tooth gaps: three pitches hardened directly agree with the shortcut within 2 % (solver 0.4.0).

- [Deng, Ma, Murakawa (2011), Finite Element Analysis of Welding Distortion in a Large Thin-plate Panel Structure, Transactions of JWRI 40(1), 89-100](<https://ir.library.osaka-u.ac.jp/repo/ouka/all/5503/jwri40_01_089.pdf>) (read: full text)
- [Ueda, Fukuda, Tanigawa (1979), New Measuring Method of 3-Dimensional Residual Stresses Based on Theory of Inherent Strain](<https://doi.org/10.2534/jjasnaoe1968.1979.203>) (read: record only)

### Response of the 360 degree ring

*Published method.*

Discrete Fourier transform over the pitches.

The paper treats vibration of repeated sectors; the static case used here is simpler.

- [Thomas (1979), Dynamics of rotationally periodic structures, Int. J. Numerical Methods in Engineering](<https://doi.org/10.1002/nme.1620140107>) (read: record only)

### Gaps hardened earlier leave stress for the later ones

*Published, changed by us.*

Elastic stress of all earlier gaps, averaged over the ring, added before a pitch's first gap and before its second.

Our own step on top of the inherent-strain method of the sources. Before solver 0.6.0 every gap after the first was simply taken to behave like the second. On the example ring the new step lowers the change in the four mean diameters by 3 to 7 % and the flatness by 9 to 19 %, in both hardening orders. A direct five-pitch model shows the same direction: the second and third gap change these diameters 3 to 4 % and 3 to 6 % less (mesh 6 mm). All gaps share the mean effect. The warming of the whole ring is not included and must be measured.

- [Ueda, Fukuda, Tanigawa (1979), New Measuring Method of 3-Dimensional Residual Stresses Based on Theory of Inherent Strain](<https://doi.org/10.2534/jjasnaoe1968.1979.203>) (read: record only)
- [Deng, Ma, Murakawa (2011), Finite Element Analysis of Welding Distortion in a Large Thin-plate Panel Structure, Transactions of JWRI 40(1), 89-100](<https://ir.library.osaka-u.ac.jp/repo/ouka/all/5503/jwri40_01_089.pdf>) (read: full text)

### Sector gear: a separate arc that is free at both ends

*Published, changed by us.*

```math
S = K_{bb} - K_{bi}\,K_{ii}^{-1}\,K_{ib}
```

Each tooth pitch and each smooth end condensed to its cut planes, then joined; permanent strain of the gaps as load.

The same inherent-strain method as for the ring, on an open arc. The two smooth ends take the heat and hardness of a normal gap. Checked: agrees with the same part meshed in one piece within 1 in 1,000,000 for six shapes and both hardening orders; even growth is exact; and an exact bending solution of our own (strain A + B ln r in all directions of the plane bends an open arc without stress, ur = r (A + B ln r − B), ut = B r a) is met within 1 %.

- [Guyan (1965), Reduction of stiffness and mass matrices, AIAA Journal](<https://doi.org/10.2514/3.2874>) (read: record only)
- [Ueda, Fukuda, Tanigawa (1979), New Measuring Method of 3-Dimensional Residual Stresses Based on Theory of Inherent Strain](<https://doi.org/10.2534/jjasnaoe1968.1979.203>) (read: record only)
- [Deng, Ma, Murakawa (2011), Finite Element Analysis of Welding Distortion in a Large Thin-plate Panel Structure, Transactions of JWRI 40(1), 89-100](<https://ir.library.osaka-u.ac.jp/repo/ouka/all/5503/jwri40_01_089.pdf>) (read: full text)

### Sector gear: change of shape not compared with measurements

*Own assumption.*

We found no published values for sector gears hardened gap by gap. The two sources only treat related parts: brass racks that curve when their teeth are cut, and small full gears hardened by induction. Both were read as abstracts.

- [Aono, Sato, Inoue et al. (2022), Process of Straightening by Three-Point and Four-Point Bending for Curved Brass Rack, International Journal of Automation Technology 16(5), 598-608](<https://doi.org/10.20965/ijat.2022.p0598>) (read: abstract)
- [Takeda (1961), Distortions of Comparatively Small-Sized Gears Caused by Induction Hardening, 1st Report, Transactions of the Japan Society of Mechanical Engineers 27(182), 1585-1594](<https://doi.org/10.1299/kikai1938.27.1585>) (read: abstract)

### Size changes not yet compared with measurements

*Own assumption.*

These papers treat the same process on smaller gears. We found no published distortion values for slewing rings, so our size changes have not been compared with any measurement yet.

- [Fechte-Heinen, Surm, Babb, Steinbacher (2025), Distortion of gears due to induction hardening with the gap-to-gap technique, 6th Int. Conf. Quenching and Control of Distortion](<https://studio.m-anage.com/asm/qde2025/webprogram/Paper62786.html>) (read: abstract)
- [Saputro, Chiang, Huang et al. (2023), Origin of non-uniform tooth flank hardening distribution in SCM440 mobile induction heat-treated steel spur gears, Int. J. Advanced Manufacturing Technology](<https://doi.org/10.1007/s00170-023-12859-z>) (read: abstract)

## Reported gear values

### Gear tooth shape

*Published method.*

```math
h_a = 1\,m,\quad h_f = 1.25\,m,\quad \rho_f = 0.38\,m,\quad \alpha = 20^{\circ}
```

Start values.

Start values are those of basic rack type A. All of them can be changed on the Design page.

- [ISO 53:1998, Cylindrical gears. Standard basic rack tooth profile, Table A.1](<https://cdn.standards.iteh.ai/samples/22643/bc9977c6641d4a3b883221c74374c557/ISO-53-1998.pdf>) (read: free preview pages)
- [ISO 21771-1:2024, Cylindrical involute gears and gear pairs, Part 1: Concepts and geometry](<https://committee.iso.org/standard/84949.html>) (read: catalogue page)

### Hardened depth

*Published, changed by us.*

Distance from the surface to the hardness limit, measured at right angles to the surface.

For surface hardening (SHD) the standard sets the limit at usually 0.80 times the minimum surface hardness. The program starts with 550 HV, which is the standard's limit for case hardening (CHD). Set the limit on your drawing's terms on the Design page. The 2026 text was not read.

- [ISO 18203:2016, Steel. Determination of the thickness of surface-hardened layers, 3.1 and 3.2 (replaced by the 2026 edition)](<https://cdn.standards.iteh.ai/samples/61748/ab74a64bc9984dbaa3bcb83ec1615e93/ISO-18203-2016.pdf>) (read: free preview pages)
- [ISO 18203:2026, second edition](<https://www.iso.org/standard/89021.html>) (read: catalogue page)

### Hardened length

*Own assumption.*

Length of the root surface at or above the hardness limit, straight line between two mesh layers.

Our own definition: no standard's rule for the length was used. Each end is known to about the distance of the mesh layers.

### Hardness scale

*Published method.*

The values are calculated, not measured. The standard describes how a real part would be tested.

- [ISO 6507-1:2023, Metallic materials. Vickers hardness test, Part 1](<https://www.iso.org/standard/83898.html>) (read: catalogue page)

### Grain size number

*Published, changed by us.*

```math
G = -3.2877 - 6.6439\,\log_{10}\left(\dfrac{d}{\mathrm{mm}}\right)
```

The standard's formula uses the mean intercept length. The program puts its calculated grain size in its place.

- [ASTM E112, Standard test methods for determining average grain size, Table 6 and Annex A1](<https://mse.engin.umich.edu/internal/lab-modules/microscopy-and-microstructure-analysis/grain-size-determination>) (read: copy on a university page)

### Single pitch deviation

*Published, changed by us.*

```math
f_p = \max_i\,|f_{pi}|
```

Only the change caused by hardening is given, less the mean change of all pitches. It is taken at the reference circle as the mean over the tooth length; the standard measures at one measuring diameter.

- [ISO 1328-1:2013, Cylindrical gears. ISO system of flank tolerance classification, Part 1, 3.2 and 3.3](<https://cdn.standards.iteh.ai/samples/45309/8a24a83984a54ebf8c82b6cacce453d4/ISO-1328-1-2013.pdf>) (read: free preview pages)

### Total pitch deviation

*Published, changed by us.*

Largest minus smallest position error of the flanks over all teeth.

Same idea as $`F_{p}`$ in the standard. Its exact definition is not in the preview pages we could read.

- [ISO 1328-1:2013, Cylindrical gears. ISO system of flank tolerance classification, Part 1, 3.2 and 3.3](<https://cdn.standards.iteh.ai/samples/45309/8a24a83984a54ebf8c82b6cacce453d4/ISO-1328-1-2013.pdf>) (read: free preview pages)

### Profile slope and lead slope

*Published, changed by us.*

Straight line fitted to the change of the flank.

The evaluation lengths are our own: the profile runs from the tip to one module past the reference circle, the lead is fitted over the middle 80 % of the tooth. They differ from the standard's lengths, so do not compare them directly with a tolerance class.

- [ISO 1328-1:2013, Cylindrical gears. ISO system of flank tolerance classification, Part 1, 3.2 and 3.3](<https://cdn.standards.iteh.ai/samples/45309/8a24a83984a54ebf8c82b6cacce453d4/ISO-1328-1-2013.pdf>) (read: free preview pages)

### Tip and root diameter, mean tooth thickness

*Own assumption.*

Mean change over all teeth; diameters through opposite points.

Plain geometry, not a measuring method of a standard.

### Dimension over or between two balls

*Published, changed by us.*

Both balls touch the two flanks of their gap near the reference circle; tooth thickness calculated from the ball dimension.

Only the change caused by hardening is given, in the middle of the tooth height. The program chooses the ball size. The standard's text was not read.

- [ISO 21771-2:2025, Cylindrical involute gears and gear pairs, Part 2: Calculation and measurement of tooth thickness and backlash](<https://www.iso.org/standard/78378.html>) (read: record only)

## Reported values of the steel behind the gear

### Flatness

*Published, changed by us.*

Largest minus smallest height above the least squares plane.

The plane is fitted with each point weighted by its area. The definition of the least squares plane is not in the preview pages we could read.

- [ISO 12781-1:2011, Geometrical product specifications. Flatness, Part 1, 3.2.3](<https://cdn.standards.iteh.ai/samples/53624/8530375d01094a6b87e8287843ab63c6/ISO-12781-1-2011.pdf>) (read: free preview pages)

### Roundness

*Published, changed by us.*

Peak to valley from the least squares circle, on the radius.

Unfiltered change of shape at each height; the largest value is given. The standard measures a real surface through a filter.

- [ISO 12181-1:2011, Geometrical product specifications. Roundness, Part 1, 3.3 and 3.6](<https://cdn.standards.iteh.ai/samples/53620/8707a715cd944f0f8d2454be731995bd/ISO-12181-1-2011.pdf>) (read: free preview pages)

### Ovality

*Own assumption.*

```math
d_{\max} - d_{\min}
```

Measured across the diameter. The roundness of ISO 12181 is given beside it.

### Taper and axial warp

*Own assumption.*

Difference between both ends, or between outer and inner edge.

Our own definitions, written beside each value.

### Shape of a sector gear

*Own assumption.*

Radius of the back surface: least squares circle through its points; distance between the ends and height of the arc: from the same points.

A sector gear is a separate arc-shaped part. It has no closed ring that holds its shape, so the hardened teeth can bend it open or closed. No standard for the distortion of sector gears was found. The change is given for the free part after hardening.

## Ranges and allowance

### Range for a sector gear

*Own assumption.*

Coarse runs of the same design, plus the mesh part of an example sector gear.

The error of the mesh comes from five runs of one example sector gear (module 14, 12 of 60 teeth, outside) and is carried over to other parts in per cent. It is about twice as large as for a full ring.

### 90 % range of a result

*Published, changed by us.*

```math
U = \sqrt{\sum_i u_i^2}
```

Half width of the range.

The parts are added as the guide describes. How far each input may vary is partly our own estimate, and the parts are treated as independent.

- [Taylor and Kuyatt, NIST Technical Note 1297, sections 5 and 6](<https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-6-expanded-uncertainty>) (read: sections 5 and 6)
- [JCGM 100:2008, Guide to the expression of uncertainty in measurement (GUM)](<https://bipm.org/documents/20126/2071204/JCGM_GUM-1.pdf>) (read: record only)

### Mesh part of the range

*Published, changed by us.*

```math
f(0) = f_1 + \dfrac{f_1 - f_2}{r^p - 1}
```

The order p = 2 is assumed, not measured. The correction comes from runs of the reference gear and is carried over to other gears in per cent.

- [Roache (1994), Perspective: A method for uniform reporting of grid refinement studies, Journal of Fluids Engineering](<https://doi.org/10.1115/1.2910291>) (read: record only)
- [NASA Glenn Research Center, Examining spatial (grid) convergence](<https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html>) (read: full text)

### Machining allowance

*Own assumption.*

```math
\dfrac{\mathrm{largest\ size\ change}}{2} + \dfrac{\mathrm{ovality}}{2} + \dfrac{\mathrm{taper}}{4}
```

No standard was used. Check it against your own practice before cutting metal.

## Mesh and accuracy

### Shape of the teeth

*Published method.*

```math
s = m\left(\dfrac{\pi}{2} + 2\,x\,\tan\alpha\right) - \Delta s
```

Involute flanks; x > 0 means thicker teeth, on bore gears too.

The source settles the sign of the profile shift for internal gears and says that the older AGMA 913-A98 has it the other way round. The thickness formula is the usual textbook one. Profile shift and thinning are 0 unless entered.

- [AGMA Nomenclature and Accuracy Committee, Interpretation RFI 25-01 on ANSI/AGMA 2002-D19: profile shift and tooth thickness of internal gears](<https://www.agma.org/?p=3074>) (read: full text)

### Limits for cell shape

*Published method.*

Aspect ratio 1 to 4 and scaled Jacobian 0.5 to 1 are called acceptable.

The mesh has hexahedra only; that is a requirement for this tool, not an assumption. The third source compares hexahedra and tetrahedra. Eight test gears, mesh 2 to 4: at least 96 % of the cells have an aspect ratio up to 4, the worst 4.8. At most 0.15 % of the cells fall below 0.5 in scaled Jacobian (worst 0.21); they lie where the tooth gap meets a flange.

- [Sandia National Laboratories, Cubit 15.8 user documentation, Metrics for Hexahedral Elements](<https://www.sandia.gov/files/cubit/15.8/help_manual/WebHelp/mesh_generation/mesh_quality_assessment/hexahedral_metrics.htm>) (read: full text)
- [Knupp (2001), Algebraic Mesh Quality Metrics, SIAM Journal on Scientific Computing](<https://doi.org/10.1137/S1064827500371499>) (read: record only)
- [Schneider, Hu, Gao et al. (2022), A Large-Scale Comparison of Tetrahedral and Hexahedral Elements for Solving Elliptic PDEs with the Finite Element Method, ACM Transactions on Graphics](<https://doi.org/10.1145/3508372>) (read: record only)

### Mesh and time-step check

*Published, changed by us.*

Same case on finer meshes; straight-line fit against h or $`h^{2}`$.

Follows the idea of the sources: exact solutions first, then refinement, then measurements. No conformity with the standards is claimed, and the last step waits for real rings.

- [Roache (1994), Perspective: A Method for Uniform Reporting of Grid Refinement Studies, J. Fluids Engineering](<https://doi.org/10.1115/1.2910291>) (read: record only)
- [ASME V&V 20-2009 (R2021), Standard for Verification and Validation in Computational Fluid Dynamics and Heat Transfer](<https://www.asme.org/codes-standards/find-codes-standards/standard-for-verification-and-validation-in-computational-fluid-dynamics-and-heat-transfer>) (read: record only)
- [ASME V&V 10-2006, Guide for Verification and Validation in Computational Solid Mechanics](<https://webstore.ansi.org/preview-pages/ASME/preview_VV-10_2006_R2016.pdf>) (read: record only)

### Comparison with exact solutions of heat flow

*Published method.*

Half space with constant flux, with convection, with skin-depth heating, and with a moving source.

The first three are standard solutions (Carslaw and Jaeger, Conduction of Heat in Solids; book not read here).

- [Cline, Anthony (1977), Heat treating and melting material with a scanning laser or electron beam, J. Applied Physics](<https://doi.org/10.1063/1.324261>) (read: record only)

### Comparison with exact solutions of stress

*Published method.*

Heated thick ring, pressurised elastic-plastic cylinder, clamped bar, transformation under constant stress.

Classical textbook solutions, written out in the test file.

- [Simo, Hughes (1998), Computational Inelasticity, Springer](<https://doi.org/10.1007/b98904>) (read: record only)

### Equation solvers

*Published method.*

Conjugate gradients (heat); direct factorisation (stress).

- [Hestenes, Stiefel (1952), Methods of conjugate gradients for solving linear systems, J. Research of the National Bureau of Standards](<https://doi.org/10.6028/jres.049.044>) (read: record only)
- [Schenk, Gärtner (2004), Solving unsymmetric sparse systems of linear equations with PARDISO, Future Generation Computer Systems](<https://doi.org/10.1016/j.future.2003.07.011>) (read: record only)

## Calibration

### Fit of seven uncertain values to measured rings

*Published method.*

```math
\min_x\;\left(y - f(x)\right)^{\mathsf{T}} S^{-1} \left(y - f(x)\right) + x^{\mathsf{T}} x
```

X in units of the prior spread.

The prior spreads are our own; each is listed with its reason in calibrate.py.

- [Tarantola (2005), Inverse Problem Theory and Methods for Model Parameter Estimation, SIAM](<https://doi.org/10.1137/1.9780898717921>) (read: record only)

### Updating the slopes between full runs

*Published method.*

```math
J_{\mathrm{new}} = J + \dfrac{(\Delta f - J\,\Delta x)\,\Delta x^{\mathsf{T}}}{\Delta x^{\mathsf{T}}\,\Delta x}
```

- [Broyden (1965), A class of methods for solving nonlinear simultaneous equations, Mathematics of Computation](<https://doi.org/10.1090/S0025-5718-1965-0198670-6>) (read: record only)

### Error on rings the fit has not seen

*Published method.*

Each ring left out once and predicted from the others.

The conditions (at least 3 real rings, left-out error up to 30 %) are our own.

- [Stone (1974), Cross-Validatory Choice and Assessment of Statistical Predictions, J. Royal Statistical Society B](<https://doi.org/10.1111/j.2517-6161.1974.tb00994.x>) (read: record only)

## Symbols

| Symbol | Meaning | Unit |
|---|---|---|
| $`T,\ t`$ | temperature, time | °C (K in exponents and in the radiation formula), s |
| $`\rho,\ c_p,\ k`$ | density, heat capacity, thermal conductivity | kg/m³, J/(kg·K), W/(m·K) |
| $`Q,\ P`$ | heat placed in the steel per volume, power in the steel | W/m³, W |
| $`q`$ | heat flow per area | W/m² |
| $`\delta,\ f`$ | skin depth, frequency (in the coil formulas) | m, Hz |
| $`\rho_e`$ | electrical resistivity | Ω·m |
| $`H,\ B,\ B_s`$ | magnetic field strength, flux density, its saturation value | A/m, T, T |
| $`\mu_0,\ \mu_r`$ | magnetic constant, relative permeability | H/m, 1 |
| $`T_c`$ | Curie temperature | °C |
| $`h,\ \varepsilon,\ \sigma`$ | heat transfer coefficient, emissivity, Stefan-Boltzmann constant (in the heat formulas) | W/(m²·K), 1, W/(m²·K⁴) |
| $`f_A,\ f_M,\ f_{\mathrm{eq}}`$ | share of austenite, of martensite, and the share possible at a temperature | 1 |
| $`\tau`$ | time a transformation takes at a constant temperature | s |
| $`k_B,\ R`$ | Boltzmann constant, gas constant | eV/K, J/(mol·K) |
| $`A_{c1},\ A_{c3}`$ | austenite starts to form, is complete, on heating | °C |
| $`A_{e1},\ A_{e3}`$ | the same two temperatures in equilibrium | °C |
| $`M_s,\ B_s`$ | martensite, bainite start to form on cooling | °C |
| $`\mathrm{C},\ \mathrm{Mn},\ \mathrm{Si},\ \ldots`$ | content of the element in the steel | weight % |
| $`G,\ d`$ | grain size number, grain size | 1, mm or µm |
| $`\mathrm{HV},\ V_r`$ | Vickers hardness, cooling rate at 700 °C | HV, °C/h |
| $`\varepsilon`$ | strain; el elastic, pl plastic, th thermal, tr transformation, tp transformation plasticity | 1 |
| $`s,\ K`$ | stress deviator, constant of transformation plasticity (in the strain formula) | MPa, 1/MPa |
| $`R_p,\ \sigma_{y,A}`$ | yield strength, yield strength of austenite | MPa |
| $`K,\ u,\ S`$ | stiffness matrix, displacements, condensed stiffness; b cut planes, i inside | N/mm, mm, N/mm |
| $`m,\ \alpha,\ x`$ | module, pressure angle, profile shift coefficient | mm, °, 1 |
| $`h_a,\ h_f,\ \rho_f`$ | tooth head height, tooth foot height, root radius | mm |
| $`s,\ \Delta s`$ | tooth thickness on the reference circle, tooth thinning (in the tooth formula) | mm |
| $`f_{pi},\ f_p`$ | pitch deviation of one tooth, the largest of all | mm |
| $`f_1,\ f_2,\ r,\ p`$ | result on the finer and the coarser mesh, ratio of the mesh sizes, order | as the result, 1, 1 |
| $`u_i,\ U`$ | part of the uncertainty, half width of the range | mm |
| $`x,\ y,\ f(x),\ S,\ J`$ | fitted values, measured values, calculated values, their covariance, slopes (in the calibration) |  |
