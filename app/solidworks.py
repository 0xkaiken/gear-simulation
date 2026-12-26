"""Turn the DXF drawing into a real SOLIDWORKS drawing (SLDDRW). Only SOLIDWORKS itself can write that format, so this
starts the SOLIDWORKS of this computer, has it import the DXF as a drawing and save it. Run as: python solidworks.py in.dxf out.slddrw"""
import os, subprocess, sys, tempfile, time
from pathlib import Path


def installed():
    """Is SOLIDWORKS registered on this computer?"""
    if os.name != "nt": return False
    import winreg
    try: winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"SldWorks.Application\CLSID")); return True
    except OSError: return False


def convert(dxf_bytes, timeout=300):
    """The drawing as SLDDRW, written by SOLIDWORKS. Raises RuntimeError with a readable reason."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        a, b = Path(d) / "drawing.dxf", Path(d) / "drawing.SLDDRW"; a.write_bytes(dxf_bytes)
        try: r = subprocess.run([sys.executable, str(Path(__file__)), str(a), str(b)], capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired: raise RuntimeError("SOLIDWORKS did not answer in time. Look whether it shows a message, close it and try again.")
        if r.returncode or not b.exists(): raise RuntimeError((r.stderr.strip().splitlines() or ["SOLIDWORKS did not save the drawing."])[-1])
        return b.read_bytes()


DRAWING, TO_DRAWING, MM, A3, SILENT, NO_REBUILD = 3, 1, 0, 8, 1, 1      # values from SOLIDWORKS' own list, swconst.tlb


def main(dxf, out, wait=180):
    """Runs in its own process. A SOLIDWORKS that is already open stays open, with its documents."""
    import pythoncom, pywintypes
    import win32com.client as w32
    from win32com.client.dynamic import CDispatch, Dispatch as late
    dxf, out = os.path.abspath(dxf), os.path.abspath(out); ref = lambda: w32.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)

    def val(o, name):
        """A member without arguments: late binding gives it as a value or as a method."""
        v = getattr(o, name); return v() if callable(v) and not isinstance(v, CDispatch) else v

    def put(o, name, *a):
        """Set a property that takes the sheet name first; '' is the model space of the DXF."""
        o = o._oleobj_; o.Invoke(o.GetIDsOfNames(name), 0, pythoncom.DISPATCH_PROPERTYPUT, 0, *a)

    pythoncom.CoInitialize()
    try: sw, was_open = late(w32.GetActiveObject("SldWorks.Application")), True
    except pywintypes.com_error: sw, was_open = late(w32.Dispatch("SldWorks.Application")), False
    title = front = None
    try:
        end = time.time() + wait
        while not was_open and not val(sw, "StartupProcessCompleted"):
            if time.time() > end: raise RuntimeError("SOLIDWORKS did not finish starting. It may be showing a message.")
            time.sleep(.5)
        a = sw.ActiveDoc; front = val(a, "GetTitle") if a else None; data = sw.GetImportFileData(dxf)
        if data is None: raise RuntimeError("SOLIDWORKS gave no import settings for the DXF file.")
        data = late(data); put(data, "ImportMethod", "", TO_DRAWING); put(data, "LengthUnit", "", MM)
        if not data.SetPaperSize("", A3, 0.0, 0.0): raise RuntimeError("SOLIDWORKS refused the A3 sheet.")
        data.SetSheetScale("", 1.0, 1.0); put(data, "ImportDimensions", "", True); put(data, "ImportHatch", "", True)
        err = ref(); doc = sw.LoadFile4(dxf, "", data, err)
        if doc is None: raise RuntimeError(f"SOLIDWORKS could not read the DXF file (error {err.value}).")
        doc = late(doc); title = val(doc, "GetTitle")
        if val(doc, "GetType") != DRAWING: raise RuntimeError("SOLIDWORKS did not import the file as a drawing.")
        e = doc.SaveAs3(out, 0, SILENT); title = val(doc, "GetTitle")
        if e or not os.path.exists(out): raise RuntimeError(f"SOLIDWORKS could not save the drawing (error {e}).")
    finally:
        if title: sw.CloseDoc(title)
        if front:
            try: sw.ActivateDoc3(front, False, NO_REBUILD, ref())
            except pywintypes.com_error: pass
        if not was_open: sw.ExitApp()


if __name__ == "__main__":
    try: main(*sys.argv[1:3])
    except Exception as e: print(str(e).replace("\n", " "), file=sys.stderr); sys.exit(1)
