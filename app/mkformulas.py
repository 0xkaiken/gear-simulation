"""Writes docs/formulas.md for GitHub from the same lists as the Evidence page. Run after a change of evidence.py, evidence_solver.json or tex.py."""
import re
from pathlib import Path
import evidence, tex

say = lambda t: re.sub(r"\$([^$]+)\$", r"$`\1`$", tex.md(t)); L = ["# Formulas and sources", "", "[Back to the overview](../README.md)", "", "Every calculation of the program with its formula and source, as on the Evidence page of the program. A source supports the method; it does not prove a result. **Every result is uncalibrated, trend only.**", ""]
I = evidence.items(); cap = lambda t: (t[0].upper() + t[1:] if t[1:2] not in "_(" else t) + "."
for g in dict.fromkeys(q["group"] for q in I):
    L += [f"## {g}", ""]
    for q in (q for q in I if q["group"] == g):
        L += [f"### {tex.uni(q['what'])}", "", f"*{evidence.BASIS[q['basis']]}.*", ""]
        for t in tex.EQ.get(q["formula"], ["@" + q["formula"]] if q["formula"] else []): L += [say(cap(t[1:])), ""] if t[0] == "@" else ["```math", t, "```", ""]
        L += ([say(q["note"]), ""] if q["note"] else []) + ([f"- [{s['cite']}](<{s['url']}>) (read: {s['checked']})" if s["url"] else f"- {s['cite']}" for s in q["sources"]] + [""] if q["sources"] else [])
L += ["## Symbols", "", "| Symbol | Meaning | Unit |", "|---|---|---|"] + [f"| $`{a}`$ | {b} | {c} |" for a, b, c in tex.SYMBOLS] + [""]
if __name__ == "__main__": f = Path(__file__).parents[1] / "docs" / "formulas.md"; f.parent.mkdir(exist_ok=True); f.write_text("\n".join(L), encoding="utf-8", newline="\n")
