"""What the model does and what it leaves out. Sources are on the Evidence page."""
import pandas as pd
import streamlit as st
import evidence, tex
from ranges import REF, mesh_error
from ringsim import __version__
st.title("Model"); st.write(f"Solver version {__version__}. Every result is uncalibrated and shows trends only until measured parts have been loaded.")
a, b = st.columns(2, gap="large")
a.subheader("What is calculated"); a.markdown("""- **Heating:** a moving coil heats the root and flanks of one tooth gap. Only the gear is heat treated, from the tooth gap down to the tooth root. The steel behind it is never heated on purpose; it only takes up heat that flows in from the teeth. Heat enters by a skin-depth formula that depends on temperature and field strength.
- **Phases and hardness:** austenite forms on heating; ferrite, pearlite and bainite follow JMAK, martensite follows Koistinen-Marburger. Hardness uses Maynier's formulas.
- **Stress:** elastic-plastic, with transformation strain and transformation plasticity. Two gaps are calculated in a row, held by the stiffness of the untreated steel behind the gear, and then once more with the mean stress that the gaps hardened before them leave in the ring.
- **Whole gear:** the permanent strain is placed in every pitch in the chosen order, and the free part is measured as an inspector would.
- **Sector gear:** a separate arc-shaped part. It is calculated like a gear on a ring, but nothing closes the circle: the hardened teeth can bend the arc open or closed. Its smooth ends are calculated without plastic strain of their own.""")
b.subheader("What is left out"); b.markdown("""- A full electromagnetic calculation of the coil. Its shape enters through weights for root and flank.
- Single clamps at fixed points.
- Tempering after hardening.
- Heat left from more than one gap back.
- The first and last gap are treated like all others.
- For sector gears: calibration on measured parts. The error of the mesh comes from one example.""")
st.subheader("Main formulas"); st.write("All formulas, their sources and a list of the symbols are on the Evidence page.")
Q = {q["what"]: q["formula"] for q in evidence.items()}
for i, (t, n) in enumerate((("Heat flow", "Heat conduction with temperature-dependent properties and transformation heat"), ("Skin depth of the coil heating", "Skin depth"), ("Cooling by the spray", "Spray following the coil"), ("Martensite on quenching", "Martensite on quenching"), ("Hardness of martensite", "Hardness from composition and cooling rate"), ("Strain", "Stress model: elastic, plastic, thermal, transformation and transformation-plastic strain"))):
    if n in Q:
        if i % 2 == 0: C = st.columns(2, gap="large")
        with C[i % 2]: st.markdown(f"**{t}**"); st.latex(tex.EQ[Q[n]][0])
st.subheader("Checks"); st.markdown("""- Exact solutions for heat and stress are met within 2 % and 0.2 %. Halving the time step changes results by about 1 %.""")
H = sorted(map(float, next(iter(REF["mesh"].values())))); cell = lambda h, n: "{:+.0f} % (±{:.0f} %)".format(*(100 * q for q in mesh_error(n, h)))
st.markdown("- Results still change with a finer mesh, pitch and flatness most. The table shows how much has to be added to reach an infinitely fine mesh, and in brackets how sure that is, estimated from five runs of the example gear. The planned limit was 5 %. The ranges include both; the main numbers are shown as calculated.")
st.dataframe(pd.DataFrame([{"Mesh": f"{h:g}", **{t: cell(h, n) for t, n in (("Tooth tip diameter", "C, tooth-tip diameter of the bore gear: mean change"), ("Raceway diameter", "DL, at the raceway: mean change"), ("Flatness, scan start", "Flatness of the upper face"), ("Axial warp, scan start", "Axial warp of the upper face"), ("Single pitch deviation", "Single pitch deviation, left flanks: largest"))}} for h in H]), hide_index=True, width="content")
st.caption("The source of every calculation is on the Evidence page.")
