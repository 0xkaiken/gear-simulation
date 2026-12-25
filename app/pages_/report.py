"""PDF and Excel report of one run."""
import streamlit as st
import report as rep
import store, ui

st.title("Report"); S = st.session_state; done = [r for r in store.runs() if r["state"] == "done"]; by = {r["id"]: r for r in done}
if not done: st.info("Nothing calculated yet."); st.stop()
if S.get("run") not in by: S.run = done[0]["id"]
a, b = st.columns([1, 1.15], gap="large")
with a:
    S.run = st.selectbox("Run", list(by), list(by).index(S.run), format_func=lambda i: f"{by[i]['title']}, {ui.KIND[by[i]['kind']].lower()}"); run = store.load(S.run)
    c1, c2 = st.columns(2); info = dict(author=c1.text_input("Prepared by"), number=c2.text_input("Report number"), note=st.text_area("Comment in the report", height=110)); margin = st.number_input("Safety factor of the machining allowance", 1.0, 5.0, 1.0, .1)
    if st.button("Make the report", type="primary", width="stretch", icon=":material/description:"):
        with st.spinner("Writing the report"): f = run["folder"] / "report"; f.mkdir(exist_ok=True); rep.pdf(run, f / "report.pdf", info, margin); rep.excel(run, f / "report.xlsx", info, margin)
    p, x = run["folder"] / "report" / "report.pdf", run["folder"] / "report" / "report.xlsx"; n = store.slug(run["case"]["title"])
    if p.exists():
        c1, c2 = st.columns(2); c1.download_button("Download PDF", p.read_bytes(), f"{n}.pdf", width="stretch", icon=":material/download:"); c2.download_button("Download Excel", x.read_bytes(), f"{n}.xlsx", width="stretch", icon=":material/download:")
    st.subheader("Pictures in the report")
    if not run["pictures"]: st.write("The report draws its own pictures. To add your own view, open Result, turn the gear, and choose “Add picture to the report”.")
    for q in run["pictures"]:
        st.image(str(q["file"]), q["caption"])
        if st.button("Remove", key=str(q["file"])): q["file"].unlink(); q["file"].with_suffix(".json").unlink(); st.rerun()
with b:
    if p.exists():
        import pypdfium2 as pdfium
        d = pdfium.PdfDocument(p.read_bytes()); t = st.container(height=900)
        for i in range(len(d)): t.image(d[i].render(scale=1.5).to_pil(), width="stretch")
        d.close()
    else: st.info("The finished report appears here.")
