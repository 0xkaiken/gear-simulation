"""Work that only SOLIDWORKS itself can do, done by the SOLIDWORKS of this computer, in a process of its own.
Run as: python solidworks.py JOB in out [properties.json]
  drawing  DXF to SLDDRW          part  STEP to SLDPRT, with the texts of properties.json as custom properties
  dxf      SLDDRW to DXF          solid SLDPRT or STEP to NPZ: v = triangles in mm (n, 3, 3), texts = properties as JSON"""
import csv, io, json, os, shutil, subprocess, sys, tempfile, time, uuid
from pathlib import Path

ENDS = dict(drawing=(".dxf", ".SLDDRW"), part=(".step", ".SLDPRT"), solid=(".SLDPRT", ".npz"), dxf=(".SLDDRW", ".dxf"))


def installed():
    """Is SOLIDWORKS registered on this computer?"""
    if os.name != "nt": return False
    import winreg
    try: winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"SldWorks.Application\CLSID")); return True
    except OSError: return False


def convert(data, job="drawing", properties=None, end=None, timeout=600):
    """The bytes of the new file, made by SOLIDWORKS. end: ending of the input, for example .step for the job solid. Raises RuntimeError with a readable reason."""
    if not installed(): raise RuntimeError("SOLIDWORKS was not found on this computer.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        a, b, p = Path(d) / ("in" + (end or ENDS[job][0])), Path(d) / ("out" + ENDS[job][1]), Path(d) / "properties.json"; a.write_bytes(data)
        if properties: p.write_text(json.dumps(properties), encoding="utf-8")
        try: r = subprocess.run([sys.executable, str(Path(__file__)), job, str(a), str(b)] + ([str(p)] if properties else []), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired: raise RuntimeError("SOLIDWORKS did not answer in time. Look whether it shows a message, close it and try again.")
        if r.returncode or not b.exists(): raise RuntimeError((r.stderr.strip().splitlines() or ["SOLIDWORKS did not save the file."])[-1])
        return b.read_bytes()


def triangles(data, end):
    """Surface of a part (SLDPRT or STEP) as triangles in mm, shape (n, 3, 3), and the texts stored in it."""
    import numpy as np
    with np.load(io.BytesIO(convert(data, "solid", end=end))) as z: return z["v"], json.loads(str(z["texts"]))


# --- below: runs in its own process ----------------------------------------------------------------------------------
PART, DRAWING, TO_DRAWING, MM, A3, SILENT, READ_ONLY, DETAILING, NOT_FOUND, NO_REBUILD, SOLID, TEXT = 1, 3, 1, 0, 8, 1, 2, 1024, 2, 1, 0, 30      # values from SOLIDWORKS' own list, swconst.tlb
# user settings that would open a window or change the result: kind, number, value for the time of the call
IMPORT = [("Toggle", 691, False), ("Toggle", 690, False), ("Toggle", 291, False), ("Toggle", 639, False), ("Toggle", 111, True)]      # 3D Interconnect (would keep a link to the STEP file), import diagnostics (3), default templates
MESH = [("Toggle", 69, True), ("Toggle", 70, False), ("Toggle", 191, False), ("Toggle", 71, True), ("Toggle", 72, True), ("IntegerValue", 211, MM), ("IntegerValue", 78, 3), ("DoubleValue", 2, 5e-6), ("DoubleValue", 3, .0873)]      # STL: binary, no message, no preview, keep the position, one file, mm, custom quality, deviation in m, angle
DXF = [("Toggle", 8, False), ("Toggle", 21, True), ("Toggle", 453, False), ("IntegerValue", 0, 6), ("IntegerValue", 1, 0), ("IntegerValue", 253, 0), ("IntegerValue", 136, 0)]      # no map file, no map window, no warning on hidden layers, R2010, TrueType, active sheet only, sheet scale as it is
KEEP = Path(tempfile.gettempdir()) / "ringsim-solidworks-settings.json"      # the user's settings while they are changed, in case this process is stopped


def running():
    """Process numbers of every SOLIDWORKS that runs now, or None if Windows does not say."""
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq SLDWORKS.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace")
    if r.returncode or not r.stdout.strip(): return None
    return {int(q[1]) for q in csv.reader(r.stdout.splitlines()) if len(q) > 1 and q[0].lower() == "sldworks.exe"}


def ours(before, pid):
    """True only if this SOLIDWORKS surely was started by this process. In doubt it is the user's and stays open."""
    return before is not None and bool(pid) and pid not in before


def main(job, src, out, properties=None, wait=180):
    """A SOLIDWORKS that is already open stays open, with its documents."""
    import pythoncom, pywintypes
    import win32com.client as w32
    from win32com.client.dynamic import CDispatch, Dispatch as late
    if job not in ENDS: raise RuntimeError(f"Unknown job {job}.")
    src, out = Path(src).resolve(), Path(out).resolve(); NONE = w32.VARIANT(pythoncom.VT_DISPATCH, None)
    if not src.exists(): raise RuntimeError(f"File not found: {src.name}")
    ref = lambda t=pythoncom.VT_I4, v=0: w32.VARIANT(pythoncom.VT_BYREF | t, v)

    def val(o, name):
        """A member without arguments: late binding gives it as a value or as a method."""
        v = getattr(o, name); return v() if callable(v) and not isinstance(v, CDispatch) else v

    def put(o, name, *a):
        """Set a property that takes the sheet name first; '' is the model space of the DXF."""
        o = o._oleobj_; o.Invoke(o.GetIDsOfNames(name), 0, pythoncom.DISPATCH_PROPERTYPUT, 0, *a)

    pythoncom.CoInitialize()
    before = running()
    try: sw = late(w32.GetActiveObject("SldWorks.Application"))
    except pywintypes.com_error: sw = late(w32.Dispatch("SldWorks.Application"))      # joins a running SOLIDWORKS too, so only the process number tells whose it is
    mine = ours(before, val(sw, "GetProcessID"))
    doc = title = front = None

    def setting(kind, n, v): getattr(sw, "SetUserPreference" + kind)(n, v)

    def restore():
        if KEEP.exists():
            for q in json.loads(KEEP.read_text()): setting(*q)
            KEEP.unlink()

    def remember(rows):
        restore(); KEEP.write_text(json.dumps([(k, n, getattr(sw, "GetUserPreference" + k)(n)) for k, n, _ in rows]))

    def took(d, kind, what):
        nonlocal doc, title
        if d is None: raise RuntimeError(f"SOLIDWORKS could not read the file (error {err.value}).")
        doc = late(d); title = val(doc, "GetTitle")
        if val(doc, "GetType") != kind: raise RuntimeError(f"The file did not open as a {what}.")

    def fail(t): raise RuntimeError(t)

    def save(p):
        e, w = ref(), ref(); ok = late(doc.Extension).SaveAs(str(p), 0, SILENT, NONE, e, w)
        return ok and p.exists() or fail(f"SOLIDWORKS could not save the file (error {e.value}).")

    def bodies():
        b = [late(q) for q in doc.GetBodies2(SOLID, False) or ()]
        return b or fail("The file holds no solid body, only surfaces or nothing.")

    def texts():
        t = {}; c = val(late(late(doc.ConfigurationManager).ActiveConfiguration), "Name")
        for k in ("", c):                                                   # values of the configuration win over those of the file
            m = late(late(doc.Extension).CustomPropertyManager(k))
            for n in val(m, "GetNames") or ():
                a, b, y, z = ref(pythoncom.VT_BSTR, ""), ref(pythoncom.VT_BSTR, ""), ref(pythoncom.VT_BOOL, False), ref(pythoncom.VT_BOOL, False); m.Get6(n, False, a, b, y, z); t[n] = b.value or a.value
        t["Material"] = doc.GetMaterialPropertyName2(c, ref(pythoncom.VT_BSTR, "")) or t.get("Material", ""); return t

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        a = Path(d) / f"ringsim-{uuid.uuid4().hex[:10]}{src.suffix}"; b = a.with_suffix(ENDS[job][1]); shutil.copyfile(src, a); err = ref()      # a copy with a name of its own: a document of the user is never opened, saved or closed
        try:
            end = time.time() + wait
            while not val(sw, "StartupProcessCompleted"):
                if time.time() > end: raise RuntimeError("SOLIDWORKS did not finish starting. It may be showing a message.")
                time.sleep(.5)
            f = sw.ActiveDoc; front = val(f, "GetTitle") if f else None; step = a.suffix.lower() in (".step", ".stp")
            rows = (IMPORT if step else []) + (DXF if job == "dxf" else []); remember(rows + (MESH if job == "solid" else [])); [setting(*q) for q in rows]
            if job == "drawing":
                data = sw.GetImportFileData(str(a))
                if data is None: raise RuntimeError("SOLIDWORKS gave no import settings for the DXF file.")
                data = late(data); put(data, "ImportMethod", "", TO_DRAWING); put(data, "LengthUnit", "", MM)
                if not data.SetPaperSize("", A3, 0.0, 0.0): raise RuntimeError("SOLIDWORKS refused the A3 sheet.")
                data.SetSheetScale("", 1.0, 1.0); put(data, "ImportDimensions", "", True); put(data, "ImportHatch", "", True)
                took(sw.LoadFile4(str(a), "", data, err), DRAWING, "drawing"); save(b)
            elif job == "dxf":
                x = sw.OpenDoc6(str(a), DRAWING, SILENT | READ_ONLY | DETAILING, "", err, ref())      # detailing mode takes the views and dimensions stored in the drawing, so its part may be missing
                if x is None: x = sw.OpenDoc6(str(a), DRAWING, SILENT | READ_ONLY, "", err, ref())
                took(x, DRAWING, "drawing")
                if err.value & NOT_FOUND: raise RuntimeError("The part of this drawing is missing and the drawing keeps no copy of its views. Save it as DXF or PDF where the part is.")
                save(b)
            else:
                took(sw.LoadFile4(str(a), "", NONE, err) if step else sw.OpenDoc6(str(a), PART, SILENT | READ_ONLY, "", err, ref()), PART, "single part"); B = bodies()
                if job == "part":
                    m = late(late(doc.Extension).CustomPropertyManager(""))
                    for k, v in (json.loads(Path(properties).read_text(encoding="utf-8")) if properties else {}).items(): m.Add3(str(k), TEXT, str(v), 1)
                    save(b)
                else:
                    import numpy as np
                    t = texts(); [q.HideBody(False) for q in B]; s = a.with_suffix(".stl"); [setting(*q) for q in MESH]; save(s)      # set now: SOLIDWORKS keeps the deviation in proportion to the size of the document in front
                    raw = s.read_bytes(); v = np.frombuffer(raw, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("c", "<u2")]), int.from_bytes(raw[80:84], "little"), 84)["v"].astype(float)
                    np.savez_compressed(b, v=v, texts=json.dumps(t, ensure_ascii=False))
        finally:
            try:
                if title: sw.CloseDoc(val(doc, "GetTitle"))
                if front:
                    try: sw.ActivateDoc3(front, False, NO_REBUILD, ref())
                    except pywintypes.com_error: pass
                restore()                                                   # after the user's document is in front again, for the same reason
            finally:
                doc = None
                if mine:
                    if val(sw, "GetDocumentCount"): sw.Visible = True       # somebody opened a file in it meanwhile: it is theirs now
                    else: sw.ExitApp()
        shutil.copyfile(b, out)


if __name__ == "__main__":
    sys.stderr.reconfigure(encoding="utf-8")
    try: main(*sys.argv[1:5])
    except Exception as e: print(str(e).replace("\n", " "), file=sys.stderr); sys.exit(1)
