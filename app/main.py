"""Gear hardening simulator. Start with start_app.bat, or:  streamlit run app/main.py"""
import os, sys
from pathlib import Path
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")       # passed on to every calculation; see worker.py
HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent)):
    if p not in sys.path: sys.path.insert(0, p)
import streamlit as st

st.set_page_config(page_title="Gear hardening simulator", page_icon=":material/settings:", layout="wide", initial_sidebar_state="collapsed")
st.markdown("""<style>.block-container{padding-top:4.2rem;padding-bottom:3rem;max-width:1720px}h1{font-size:1.7rem!important;padding:0 0 .2rem!important}h2{font-size:1.25rem!important}h3{font-size:1.05rem!important}
[data-testid=stMetricValue]{font-size:1.55rem;font-variant-numeric:tabular-nums}[data-testid=stMetricLabel] p{font-size:.88rem}</style>""", unsafe_allow_html=True)
P = HERE / "pages_"
st.navigation([st.Page(P / "design.py", title="Design", icon=":material/tune:", default=True), st.Page(P / "result.py", title="Result", icon=":material/deployed_code:", url_path="result"),
               st.Page(P / "compare.py", title="Compare", icon=":material/compare_arrows:", url_path="compare"), st.Page(P / "report.py", title="Report", icon=":material/description:", url_path="report"),
               st.Page(P / "calibration.py", title="Calibration", icon=":material/straighten:", url_path="calibration"), st.Page(P / "evidence.py", title="Evidence", icon=":material/fact_check:", url_path="evidence"),
               st.Page(P / "about.py", title="Model", icon=":material/menu_book:", url_path="model")], position="top").run()
