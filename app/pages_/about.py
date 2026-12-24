"""What the model does, what it leaves out, and where every value comes from."""
import pandas as pd
import streamlit as st
from ranges import REF, mesh_error
from ringsim import __version__
from ringsim.materials import Material, names
st.title("Model and sources"); st.write(f"Solver version {__version__}. Every result is uncalibrated and shows trends only until measured rings have been loaded.")
a, b = st.columns(2, gap="large")
a.subheader("What is calculated"); a.markdown("""- **Heating:** a moving coil heats the root and flanks of one tooth gap. Heat enters by a skin-depth formula that depends on temperature and field strength.
- **Phases and hardness:** austenite forms on heating; ferrite, pearlite and bainite follow JMAK, martensite follows Koistinen-Marburger. Hardness uses Maynier's formulas.
- **Stress:** elastic-plastic, with transformation strain and transformation plasticity. Two gaps are calculated in a row, held by the stiffness of the rest of the ring.
- **Whole ring:** the permanent strain is placed in every pitch in the chosen order, and the free ring is measured as an inspector would.""")
b.subheader("What is left out"); b.markdown("""- A full electromagnetic calculation of the coil. Its shape enters through weights for root and flank.
- Single clamps at fixed points, the balls, and the second ring.
- Bolt holes as holes. They only lower the stiffness of the flange.
- Creep during tempering, and heat left from more than one gap back.
- The first and last gap are treated like all others.""")
st.subheader("Checks"); st.markdown("""- Exact solutions for heat and stress are met within 2 % and 0.2 %. Halving the time step changes results by about 1 %.""")
H = sorted(map(float, next(iter(REF["mesh"].values())))); cell = lambda h, n: "{:+.0f} % (±{:.0f} %)".format(*(100 * q for q in mesh_error(n, h)))
st.markdown("- Results still change with a finer mesh, pitch and flatness most. The table shows how much has to be added to reach an infinitely fine mesh, and in brackets how sure that is, estimated from five runs of the example ring. The planned limit was 5 %. The ranges include both; the main numbers are shown as calculated.")
st.dataframe(pd.DataFrame([{"Mesh": f"{h:g}", **{t: cell(h, n) for t, n in (("C, tooth tips", "C, tooth-tip diameter of the bore gear: mean change"), ("DL, raceway", "DL, at the raceway: mean change"), ("Flatness, upper face", "Flatness of the upper face"), ("Axial warp, upper face", "Axial warp of the upper face"), ("Single pitch deviation", "Single pitch deviation, left flanks: largest"))}} for h in H]), hide_index=True, width="content")
st.subheader("Material values"); n = st.selectbox("Steel", names()); ov = {}
c = st.session_state.get("case")
if c and c["material"]["name"] == n: ov = c["material"].get("overrides") or {}
t = pd.DataFrame(Material(n, ov).table()); f = st.segmented_control("Status", ["all"] + sorted(t.status.unique()), default="all")
if f and f != "all": t = t[t.status == f]
st.dataframe(t.rename(columns=dict(property="Property", value="Value", unit="Unit", status="Status", source="Source", url="Link", note="Note")), hide_index=True, width="stretch", height=640, column_config={"Link": st.column_config.LinkColumn(display_text="open")})
st.caption("Published: taken from the cited source for this grade. Estimated: calculated with a cited formula. Unverified: borrowed from another steel or assumed. Sources were read as automatic summaries, so check a number against the original before relying on it.")
