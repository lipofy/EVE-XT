"""EPS (und alte PostScript-basierte AI-Dateien) über Ghostscript nach PDF.

Ghostscript (AGPL) wird NICHT mitgeliefert. Ist es installiert, wird es
automatisch gefunden (PATH oder Standard-Installationsordner unter Windows).
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile

from ..drawing import Drawing
from .pdf_import import load_pdf


class GhostscriptMissing(RuntimeError):
    pass


def find_ghostscript() -> str | None:
    # 1. mitgeliefert im Programmordner (ghostscript\bin\gswin64c.exe)
    from ..params import program_dir
    for exe in ("gswin64c.exe", "gswin32c.exe"):
        p = os.path.join(program_dir(), "ghostscript", "bin", exe)
        if os.path.exists(p):
            return p
    for name in ("gswin64c", "gswin32c", "gs"):
        p = shutil.which(name)
        if p:
            return p
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        hits = sorted(glob.glob(os.path.join(base, "gs", "gs*", "bin", "gswin*c.exe")))
        if hits:
            return hits[-1]
    return None


def load_eps(path: str, fmt: str = "EPS") -> Drawing:
    gs = find_ghostscript()
    if not gs:
        raise GhostscriptMissing(
            "Diese EPS/PS-Datei braucht Ghostscript (kostenlos, ghostscript.com) – EPS aus "
            "CorelDRAW und Illustrator gehen auch ohne. "
            "Nach der Installation die Datei erneut öffnen – oder die Datei als PDF/DXF exportieren.")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "konvertiert.pdf")
        cmd = [gs, "-dNOPAUSE", "-dBATCH", "-dSAFER", "-dQUIET", "-sDEVICE=pdfwrite",
               "-dEPSCrop", "-dNOCACHE", f"-sOutputFile={out}", path]
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120, **kwargs)
        if res.returncode != 0 or not os.path.exists(out):
            raise RuntimeError("Ghostscript konnte die Datei nicht umwandeln:\n"
                               + (res.stderr or res.stdout)[-800:])
        d = load_pdf(out, fmt=fmt)
    d.path = path
    return d
