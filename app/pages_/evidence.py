"""Evidence: the standard, paper or assumption behind every calculation and every reported number."""
import io
import pandas as pd
import streamlit as st
import evidence as ev
import tex
from ringsim.materials import Material, names

st.title("Evidence"); I = ev.items(); n = {b: sum(q["basis"] == b for q in I) for b in ev.BASIS}
st.write("The standard, paper or assumption behind every calculation and every reported number. A source supports the method. It does not prove that a result is right for your gear; only measured parts can do that.")
for c, (b, t) in zip(st.columns(3), ev.BASIS.items()): c.metric(t, n[b])
if ev.missing(): st.warning("The entries for the solver and the calibration are missing from this copy (app/evidence_solver.json).")
a, b = st.columns([2, 1], vertical_alignment="bottom"); find = a.text_input("Search", placeholder="for example: hardness, ISO 1328, flatness").lower().strip()
pick = b.segmented_control("Show", ["all"] + list(ev.BASIS), default="all", format_func=lambda k: {"all": "All", "published": "Published", "adapted": "Changed by us", "own assumption": "Own assumption"}[k]) or "all"
S = [q for q in I if (pick == "all" or q["basis"] == pick) and find in " ".join([q["what"], q["formula"], q["used_for"], q["note"], q["group"], *(s["cite"] for s in q["sources"])]).lower()]
if not S: st.info("Nothing found. Try another word.")
say = lambda t: tex.md((t[0].upper() + t[1:] if t[1:2] not in "_(" else t) + ".")
colour = {"published": "green", "adapted": "blue", "own assumption": "orange"}
for g in dict.fromkeys(q["group"] for q in S):
    st.subheader(g)
    for q in (q for q in S if q["group"] == g):
        with st.container(border=True):
            l, r = st.columns([1, 1], gap="large")
            l.markdown(f"**{tex.md(q['what'])}** :{colour[q['basis']]}-badge[{ev.BASIS[q['basis']]}]")
            for f in tex.EQ.get(q["formula"], ()): l.markdown(say(f[1:])) if f[0] == "@" else l.latex(f)
            if q["formula"] and q["formula"] not in tex.EQ: l.markdown(say(q["formula"]))
            l.caption(f"Used for: {q['used_for']}. Program file: {q['code']}")
            r.markdown("\n".join(f"- [{s['cite']}](<{s['url']}>) · read: {s['checked']}" if s["url"] else f"- {s['cite']}" for s in q["sources"]) or ("" if q["note"].startswith("No source") else "No source."))
            if q["note"]: r.markdown(tex.md(q["note"]))
with st.expander("Symbols in the formulas"): st.markdown("| Symbol | Meaning | Unit |\n|---|---|---|\n" + "\n".join(f"| ${a}$ | {b} | {c} |" for a, b, c in tex.SYMBOLS))
st.subheader("Material values"); st.write("Every value of the chosen steel with its source.")
c = st.session_state.get("case"); N = names(); own = c["material"]["name"] if c else N[0]; m = st.selectbox("Steel", N, index=N.index(own) if own in N else 0)
t = pd.DataFrame(Material(m, (c["material"].get("overrides") or {}) if c and own == m else {}).table()); f = st.segmented_control("Status", ["all"] + sorted(t.status.unique()), default="all")
if f and f != "all": t = t[t.status == f]
show = t.copy(); show[["property", "value", "unit"]] = [[tex.uni(v) for v in tex.prop(q)] for q in t.to_dict("records")]; show["note"] = show["note"].map(tex.uni)
st.dataframe(show.rename(columns=dict(property="Property", value="Value", unit="Unit", status="Status", source="Source", url="Link", note="Note")), hide_index=True, width="stretch", height=520, column_config={"Link": st.column_config.LinkColumn(display_text="open")})
st.caption("Published: taken from the cited source for this grade. Estimated: calculated with a cited formula. Unverified: borrowed from another steel or assumed.")
st.caption("How the sources were read: every reference was looked up and its title, author and year compared with the record. Texts were read as automatic summaries, and most standards only in their free preview or catalogue pages, because the full text must be bought. Check a number against the original before you rely on it.")
buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as x:
    pd.DataFrame(ev.rows()).to_excel(x, sheet_name="Evidence", index=False); t.assign(**dict(zip(("property", "value", "unit"), zip(*(tex.prop(q) for q in t.to_dict("records")))))).to_excel(x, sheet_name="Material values", index=False)
    for ws, cols in ((x.sheets["Evidence"], "CI"), (x.sheets["Material values"], "ABCG")):
        for q in (q for k in cols for q in ws[k][1:] if isinstance(q.value, str)): q.value = tex.rich(q.value)
st.download_button("Download as Excel", lambda b=buf.getvalue(): b, "evidence.xlsx", icon=":material/download:", on_click="ignore")
