"""Read the gear's values from the text of a technical drawing: PDF or DXF (SLDDRW comes as DXF from SOLIDWORKS).

Only written text is read. A value is taken when its name stands beside it (Turkish, English or German) or when it is written in the usual
short form such as m=14, z=68. Everything stays on this computer. What is not found stays None; nothing is guessed."""
import io, re
import numpy as np

NUM = r"([-+]?\d{1,5}(?:[.,]\d{1,4})?)"
# name on the page: patterns for its label, allowed range
LABELS = {
    "module": (r"normal ?mod[uü]le?|mod[uü]l[eü]?|mod(?:ü|u)l\s*\(m\)|m[_ ]?n?", .8, 40),
    "teeth": (r"di[sş] ?say[iı]s[iı]|number of teeth|no\.? of teeth|teeth number|teeth|z[aä]hnezahl|z[_ ]?[12]?", 10, 400),
    "pressure_angle": (r"kavrama a[cç][iı]s[iı]|bas[iı]n[cç] a[cç][iı]s[iı]|pressure angle|(?:normal)?eingriffs?winkel|α[_ ]?n?|alpha", 14, 30),
    "tip": (r"di[sş] ?[uü]st[uü] (?:daire(?:si)? )?[cç]ap[iı]|ba[sş] (?:daire(?:si)? )?[cç]ap[iı]|tooth tip diameter|tip (?:circle )?(?:diameter|dia\.?)|addendum circle diameter|kopfkreis(?:durchmesser)?|[øØ⌀]? ?d[_ ]?a[_ ]?[12]?", 30, 6000),
    "root": (r"di[sş] ?dib[iı] (?:daire(?:si)? )?[cç]ap[iı]|taban (?:daire(?:si)? )?[cç]ap[iı]|tooth root diameter|root (?:circle )?(?:diameter|dia\.?)|fu[sß]s?kreis(?:durchmesser)?|[øØ⌀]? ?d[_ ]?f[_ ]?[12]?", 30, 6000),
    "face": (r"di[sş] geni[sş]li[gğ]i|di[sş]li geni[sş]li[gğ]i|face ?width|tooth width|zahnbreite|b", 4, 500),
    "pitch": (r"b[oö]l[uü]m (?:daire(?:si)? )?[cç]ap[iı]|reference (?:circle )?diameter|pitch (?:circle )?diameter|teilkreis(?:durchmesser)?", 30, 6000),
    "fillet": (r"di[sş] ?dib[iı] (?:rad[yi][uü]s[uü]|yar[iı][cç]ap[iı])|root (?:fillet )?radius|fu[sß]s?radius", .1, 40),
    "shift": (r"profile ?shift(?:ing)? (?:coefficient|factor)|addendum modification (?:coefficient|factor)|profil kayd[iı]rma (?:fakt[oö]r[uü]|katsay[iı]s[iı])|profilverschiebungs(?:faktor|beiwert)", -1.5, 1.5),
    "thin": (r"tooth thinning|di[sş] inceltme(?:si)?", 0, 8),
    "wall": (r"steel behind the (?:tooth )?root", 1, 1000), "shoulder": (r"shoulder at the scan (?:end|start), thickness", 1, 500), "depth": (r"shoulder above the tips", .5, 2000),
    # a sector gear: a separate arc-shaped part, described by radii
    "arc": (r"teeth on the (?:part|sector|segment)|(?:sekt[oö]r|segment|par[cç]a) di[sş] ?say[iı]s[iı]", 2, 2000), "full": (r"teeth on the full circle|tam (?:daire|tur|[cç]ember) di[sş] ?say[iı]s[iı]", 8, 2000),
    "tipr": (r"tooth tip radius|di[sş] ?[uü]st[uü] yar[iı][cç]ap[iı]", 10, 9000), "rootr": (r"tooth root radius", 10, 9000), "rim": (r"rim behind the tooth root|rim thickness", 1, 1000), "smooth": (r"smooth length at each end", 0, 1000)}
SHORT = {"m", "z", "b", "da", "df", "α", "alpha", "mn", "z1", "z2", "da1", "da2", "df1", "df2"}      # these need an = or : or their own table cell
STEELS = {"42CrMo4": r"42 ?cr ?mo ?4|1\.7225|1\.7227|aisi 4140|sae 4140|\b4140\b", "50Mn": r"\b50 ?mn\b", "C45": r"\bc ?45\w?\b|1\.0503|1\.1191|\b1045\b"}
SPUR = r"helix angle|helis a[cç][iı]s[iı]|schr[aä]gungswinkel|β|beta"


PLAIN = str.maketrans("İıŞşĞğÇçÖöÜü", "iiSsGgCcOoUu")


def number(t): return float(t.replace(",", "."))


def pdf(b):
    """Pieces of text with their place: [(text, x, y, height, page)], y upwards, and the number of pages."""
    import pypdfium2 as P
    d = P.PdfDocument(b); out = []
    try:
        for n in range(len(d)):
            tp = d[n].get_textpage()
            for i in range(tp.count_rects()):
                l, u, r, o = tp.get_rect(i); t = tp.get_text_bounded(l, u, r, o).strip()
                if t: out.append((" ".join(t.split()), l, (u + o) / 2, max(o - u, 1.0), n + 1, r))
        return out, len(d)
    finally: d.close()


def dxf(b):
    """The same from a DXF file, with the texts of its dimensions, blocks and title block."""
    import ezdxf
    from ezdxf import recover
    d, _ = recover.read(io.BytesIO(b)); out = []

    def take(e, page, deep=0):
        k = e.dxftype()
        if k in ("TEXT", "ATTRIB", "ATTDEF"): t, h, p = e.plain_text(), e.dxf.height, e.dxf.insert
        elif k == "MTEXT": t, h, p = e.plain_text(), e.dxf.char_height, e.dxf.insert
        elif k == "DIMENSION":
            shown = [q for q in (e.get_geometry_block() or ()) if q.dxftype() in ("TEXT", "MTEXT")]      # what the drawing really shows comes first
            if shown: [take(q, page, deep + 1) for q in shown]; return
            try: v = e.get_measurement() * e.override().get("dimlfac", 1.0)
            except Exception: return
            v = v if isinstance(v, (int, float)) else abs(v); s = f"{v:.3f}".rstrip("0").rstrip("."); kind = e.dimtype & 7; t = (e.dxf.text or "<>").replace("<>", {3: "⌀", 4: "R"}.get(kind, "") + s); p = e.dxf.get("text_midpoint", e.dxf.defpoint); h = 2.5; t = re.sub(r"\\[A-Za-z][^;]*;|[{}]", "", t)
        elif k in ("INSERT", "ACAD_TABLE") and deep < 4:
            for q in getattr(e, "attribs", ()): take(q, page, deep + 1)
            for q in e.virtual_entities(): take(q, page, deep + 1)
            return
        else: return
        for i, line in enumerate(t.replace("%%c", "⌀").replace("%%C", "⌀").replace("%%d", "°").replace("%%p", "±").splitlines()):
            if line.strip(): out.append((" ".join(line.split()), p[0], p[1] - 1.6 * h * i, h, page, p[0] + .6 * h * len(line)))
    for n, l in enumerate(d.layouts):
        for e in l: take(e, n + 1)
    return out, len(d.layouts), d.header.get("$INSUNITS", 4) in (0, 4)


def lines(T):
    """Pieces that stand on one line, from left to right."""
    out = []
    for t in sorted(T, key=lambda t: (t[4], -t[2], t[1])):
        for L in out[-60:][::-1]:
            if L[0][4] == t[4] and abs(L[0][2] - t[2]) < .45 * max(L[0][3], t[3]): L.append(t); break
        else: out.append([t])
    return [sorted(L, key=lambda t: t[1]) for L in out]


def joined(L):
    """The same lines with the pieces of a word put together again: a PDF cuts a word where the font changes, often at ş, ı, ğ or ff."""
    out = []
    for q in L:
        h = max(t[3] for t in q); n = [q[0]]
        for t in q[1:]:
            a = n[-1]; gap = t[1] - a[5]
            if -.5 * h < gap < .8 * h: n[-1] = (a[0] + (" " if gap > .3 * h else "") + t[0], a[1], a[2], max(a[3], t[3]), a[4], t[5])
            else: n.append(t)
        if len(n) < len(q): out.append(n)
    return out


def find(T, cut_words=False):
    """{name: [(value, text it stands in, page)]} and the steels named in the drawing."""
    hits = {k: [] for k in LABELS}; steel = []; L = lines(T); L = (joined(L) if cut_words else []) + L; whole = "\n".join(" ".join(t[0] for t in q) for q in L).translate(PLAIN)
    def add(k, v, src, page):
        lo, hi = LABELS[k][1:]
        if lo <= v <= hi and (k != "teeth" or v == int(v)) and (v, src, page) not in hits[k]: hits[k].append((v, src, page))
    for q in L:
        for i, t in enumerate(q):
            for k, (pat, *_) in LABELS.items():
                for m in re.finditer(rf"(?<![\w.])({pat})(?![\w])\s*(?:\([^)]*\)|\[[^\]]*\])?\s*([:=]?)\s*(?:[øØ⌀]\s*)?(?:{NUM}(?!\s*[xX×]\s*\d)(?![\d.,]*\d))?", t[0].translate(PLAIN), re.I):
                    name = re.sub(r"[_ øØ⌀]", "", m[1]).lower(); short = name in SHORT; full = m.group(0).strip() == t[0].translate(PLAIN).strip()
                    if m[1] != m[1].lower() and name in ("m", "z", "b"): continue      # M14 is a thread, Z and B are section names
                    if m[m.lastindex] is not None and m.lastindex >= 3 and re.fullmatch(NUM, m[m.lastindex] or ""):
                        if not short or m[2]: add(k, number(m[m.lastindex]), t[0], t[4])
                    elif full or not short:                # the value stands in the next cell of the same line
                        for u in q[i + 1:i + 5]:
                            v = re.match(rf"^[=:]?\s*(?:[øØ⌀]\s*)?{NUM}\s*(?:mm|°)?(?:\s*[±(+hHjk-].*)?$", u[0])
                            if v: add(k, number(v[1]), f"{t[0]} {u[0]}", t[4]); break
                            if re.search(r"\w{4,}", u[0]): break
    for k, p in STEELS.items():
        m = re.search(p, whole, re.I)
        if m: steel.append((k, m[0]))
    helix = re.search(rf"(?:{SPUR})\s*[:=]?\s*{NUM}", whole, re.I); return hits, steel, (number(helix[1]) if helix else 0.0)


def others(T, used):
    """Sizes in the drawing whose meaning is not written beside them, for picking by hand."""
    out = {}
    for t, *_, page, _ in T:
        for m in re.finditer(rf"([øØ⌀R]?)\s*{NUM}(?![\d.,]*\d)", t):
            if len(t) < 24 and re.fullmatch(rf"(?:\d+\s*[xX×]\s*)?[øØ⌀R]?\s*{NUM}\s*(?:mm|°)?(?:\s*[±(+hHjk-].*)?", t): v = number(m[2]); s = ("⌀" if m[1] in "øØ⌀" and m[1] else m[1]) + f"{v:g}"; out.setdefault(s, (v, page)); break
    return {k: v for k, v in out.items() if v[0] not in used and v[0] >= 1}


def read(data, ending):
    """(values, reasons, remarks, other sizes): like readgear.read, from a drawing."""
    T, pages, mm = (*pdf(data), True) if ending == ".pdf" else dxf(data)
    if not T: raise ValueError("This drawing holds no readable text. It is a scan or a picture, or its letters were turned into lines. Use the CAD file or a PDF saved from CAD.")
    hits, steel, helix = find(T, ending == ".pdf"); part = {q[1] for k in ("arc", "full", "rootr") for q in hits[k]}
    for k in ("teeth", "fillet"): hits[k] = [q for q in hits[k] if q[1] not in part]        # “teeth on the part” is not the number of teeth of a full gear
    got, why, say = {k: None for k in ("kind", "module", "teeth", "pressure_angle", "addendum", "dedendum", "fillet", "profile_shift", "tooth_thinning", "face", "wall", "shoulder", "depth")}, {}, []
    if abs(helix) > .01: raise ValueError(f"The drawing gives a helix angle of {helix:g}°. This program calculates straight teeth only.")
    if not mm: say.append("The unit of this drawing is not mm. Check every length.")
    def one(k, label=None):
        v = sorted({h[0] for h in hits[k]})
        if len(v) == 1: src = hits[k][0]; return v[0], f"“{src[1]}”" + (f", page {src[2]}" if pages > 1 else "")
        if len(v) > 1: say.append(f"{label or k}: the drawing gives several values ({', '.join(f'{q:g}' for q in v)}). Choose the right one.")
        return None, "Several values in the drawing" if v else "Not found in the drawing"
    names = dict(module="Module", teeth="Number of teeth", pressure_angle="Pressure angle", face="Face width", wall="Steel behind the root", shoulder="Shoulder thickness", depth="Shoulder height", tip="Tip diameter", root="Root diameter", pitch="Reference diameter", fillet="Root radius", shift="Profile shift", thin="Tooth thinning", arc="Teeth on the part", full="Teeth on the full circle", tipr="Tip radius", rootr="Root radius of the teeth", rim="Rim thickness", smooth="Smooth ends")
    v = {k: one(k, names[k]) for k in LABELS}
    for k in ("module", "teeth", "pressure_angle", "face", "wall", "shoulder", "depth"): got[k], why[k] = v[k]
    for k, q in (("profile_shift", "shift"), ("tooth_thinning", "thin")): got[k], why[k] = v[q]
    sector = v["arc"][0] is not None
    if sector:
        got.pop("shoulder"); got.pop("depth"); why.pop("shoulder"); why.pop("depth"); got["arc_teeth"], why["arc_teeth"] = int(v["arc"][0]), v["arc"][1]; got["teeth"], why["teeth"] = v["full"]; got["wall"], why["wall"] = v["rim"]; got["end_length"], why["end_length"] = v["smooth"]
        for a, b in (("tip", "tipr"), ("root", "rootr")): v[a] = (2 * v[b][0], v[b][1]) if v[b][0] else v[a]
    m, z = got["module"], got["teeth"]
    if m is None and z and v["pitch"][0]: got["module"] = m = round(v["pitch"][0] / z, 4); why["module"] = f"Reference diameter {v['pitch'][1]} divided by the number of teeth"
    if z: got["teeth"] = int(z)
    if m and z:
        rp = m * z / 2; tip, root = v["tip"][0], v["root"][0]
        if v["pitch"][0] and abs(v["pitch"][0] / 2 - rp) > .01 * rp: say.append(f"Module times teeth gives {2 * rp:g} mm, but the drawing's reference diameter is {v['pitch'][0]:g} mm. Check both.")
        s = (1 if tip > 2 * rp else -1) if tip else (-1 if root > 2 * rp else 1) if root else None
        if s:
            got["kind"] = "C" if s < 0 else "A"; why["kind"] = f"Tips {'inside' if s < 0 else 'outside'} the reference circle of {2 * rp:g} mm" + ("; check whether they stand on the body or on a flange" if s > 0 and not sector else "")
            if sector: got["kind"] = "SI" if s < 0 else "SO"
            for k, d, g in (("addendum", tip, s), ("dedendum", root, -s)):
                h = g * (d / 2 - rp) / m if d else None; ok = h is not None and .35 < h < 2.05; got[k] = round(h, 3) if ok else None; why[k] = f"From {v['tip' if k == 'addendum' else 'root'][1]}" if ok else "The diameter does not fit module and teeth" if d else "Not found in the drawing"
        if got["kind"] in ("C", "SI") and got["profile_shift"]: say.append("Profile shift of an internal gear: this program counts a positive value as thicker teeth. Some gear programs use the opposite sign. Check it with the tooth thickness in the drawing.")
        if got["profile_shift"] is None and got["addendum"] and got["dedendum"] and abs(got["addendum"] - 1) > .04 and abs(got["addendum"] + got["dedendum"] - 2.25) < .06: say.append(f"Tip and root diameter look like a profile shift of about {got['addendum'] - 1:+.2f} × module, but the drawing does not name one. Enter it if the gear has one.")
        if v["fillet"][0]: got["fillet"] = round(v["fillet"][0] / m, 3); why["fillet"] = v["fillet"][1]
    for k in got: why.setdefault(k, "Not found in the drawing")
    if len(steel) == 1: say.append(f"Steel in the drawing: {steel[0][1]}. Check that the Steel tab shows the same.")
    used = {h[0] for q in hits.values() for h in q}; return got, why, say, others(T, used)
