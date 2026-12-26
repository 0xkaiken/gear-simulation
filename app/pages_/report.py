"""Reports: write one, and open or download every report made before."""
import time
import streamlit as st
import store, ui

st.title("Report"); S = st.session_state; done = [r for r in store.runs() if r["state"] == "done"]; by = {r["id"]: r for r in done}; saved = store.reports()
if not done and not saved: st.info("Nothing calculated yet."); st.stop()
when = lambda t: time.strftime("%d.%m.%Y %H:%M", time.localtime(t)); name = lambda r: f"{r['title']}, {ui.KIND.get(r['kind'], r['kind']).lower()}"


def write(n, info=None, margin=1.0):
    with st.spinner("Writing the report"): S.shown = store.save_report(n, info, margin)


a, b = st.columns([1.15, 1], gap="large")
with a:
    st.subheader("Saved reports"); st.caption("Kept on this computer in the folder “reports”, also when the run is deleted. Nothing is downloaded until you press a button.")
    find = st.text_input("Search", placeholder="Name, number or date", label_visibility="collapsed") if len(saved) > 6 else ""; rows = [r for r in saved if find.lower() in f"{r['title']} {r['number']} {when(r['time'])}".lower()]
    if not rows: st.write("No report found." if find else "No report yet. Make one below.")
    with st.container(height=430 if len(rows) > 4 else "content", border=False):
        for r in rows:
            with st.container(border=True):
                st.markdown(f"**{name(r).replace('*', '')}**  \n{when(r['time'])}" + (f", number {r['number']}" if r["number"] else "")); c = st.columns([1, 1, 1, 1, .6])
                if c[0].button("Show", key="s" + r["id"], width="stretch", type="primary" if S.get("shown") == r["id"] else "secondary", help="Show it on this page"): S.shown = r["id"]; st.rerun()
                if c[1].button("Open", key="o" + r["id"], width="stretch", help="Open the PDF in this computer's own program"): store.open_file(r["pdf"])
                c[2].download_button("PDF", lambda r=r: r["pdf"].read_bytes(), f"{r['id']}.pdf", key="p" + r["id"], width="stretch", icon=":material/download:", on_click="ignore"); c[3].download_button("Excel", lambda r=r: r["xlsx"].read_bytes(), f"{r['id']}.xlsx", key="x" + r["id"], width="stretch", icon=":material/download:", on_click="ignore")
                with c[4].popover("", icon=":material/delete:", width="stretch", help="Delete this report"):
                    st.write("Delete this report from the computer?")
                    if st.button("Delete", key="d" + r["id"], type="primary"): store.remove_report(r["id"]); st.rerun()
    if saved and st.button("Open the folder", icon=":material/folder_open:"): store.open_file(store.REPORTS)
    have = {r["run"] for r in saved}; rest = [r for r in done if r["id"] not in have]
    if rest:
        st.subheader("Past runs without a report")
        for r in rest:
            c = st.columns([3, 1.2], vertical_alignment="center"); c[0].write(f"{name(r)}, {when(r['time'])}" + (", example" if r["example"] else ""))
            if c[1].button("Make report", key="m" + r["id"], width="stretch"): write(r["id"]); st.rerun()
        if len(rest) > 1 and st.button(f"Make all {len(rest)} reports"):
            bar = st.progress(0.0)
            for i, r in enumerate(rest): bar.progress(i / len(rest), name(r)); S.shown = store.save_report(r["id"])
            st.rerun()
    if done:
        with st.expander("New report with name, number and comment", expanded=not saved):
            if S.get("run") not in by: S.run = done[0]["id"]
            S.run = st.selectbox("Run", list(by), list(by).index(S.run), format_func=lambda i: name(by[i])); run = store.load(S.run)
            c1, c2 = st.columns(2); info = dict(author=c1.text_input("Prepared by"), number=c2.text_input("Report number"), note=st.text_area("Comment in the report", height=110)); margin = st.number_input("Safety factor of the machining allowance", 1.0, 5.0, 1.0, .1); st.caption("Multiplies the stock that covers the calculated change. 1 adds nothing.")
            if st.button("Make and save the report", type="primary", width="stretch", icon=":material/description:"): write(S.run, info, margin); st.rerun()
            st.markdown("**Pictures in the report**")
            if not run["pictures"]: st.write("The report draws its own pictures. To add your own view, open Result, turn the gear, and choose “Add picture to the report”.")
            for q in run["pictures"]:
                st.image(str(q["file"]), q["caption"])
                if st.button("Remove", key=str(q["file"])): q["file"].unlink(); q["file"].with_suffix(".json").unlink(); st.rerun()
with b:
    r = next((r for r in saved if r["id"] == S.get("shown")), None)
    if r:
        import pypdfium2 as pdfium
        st.subheader(r["title"]); d = pdfium.PdfDocument(r["pdf"].read_bytes()); t = st.container(height=900)
        for i in range(len(d)): t.image(d[i].render(scale=1.5).to_pil(), width="stretch")
        d.close()
    else: st.info("Press Show beside a report to read it here.")
