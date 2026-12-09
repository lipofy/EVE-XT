"""Einheitlicher Einstieg: load_drawing(pfad) -> Drawing."""
from __future__ import annotations

import os

from ..drawing import Drawing

SUPPORTED = (".dxf", ".pdf", ".ai", ".eps", ".ps")
FILE_FILTER = ("Vektordateien (*.dxf *.pdf *.ai *.eps *.ps);;DXF (*.dxf);;PDF (*.pdf);;"
               "Illustrator (*.ai);;EPS (*.eps *.ps);;Alle Dateien (*)")


class UnsupportedFormat(RuntimeError):
    pass


def _sniff(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read(2048)


def load_drawing(path: str) -> Drawing:
    ext = os.path.splitext(path)[1].lower()
    head = _sniff(path)
    if ext == ".dwg" or head.startswith(b"AC10"):
        raise UnsupportedFormat(
            "DWG ist ein geschlossenes Format. Bitte im CAD als DXF exportieren "
            "(oder mit dem kostenlosen ODA File Converter umwandeln).")
    if ext == ".dxf":
        from .dxf_import import load_dxf
        return load_dxf(path)
    if ext in (".pdf", ".ai"):
        fmt = "AI" if ext == ".ai" else "PDF"
        if b"%PDF" in head[:1024]:
            from .pdf_import import load_pdf
            return load_pdf(path, fmt=fmt)
        if head.startswith(b"%!PS") or head[:4] == b"\xc5\xd0\xd3\xc6":
            from .eps_import import load_eps
            return load_eps(path, fmt=fmt)
        raise UnsupportedFormat(
            f"Die {fmt}-Datei enthält keinen lesbaren PDF-Teil. In Illustrator mit "
            "„PDF-kompatible Datei erstellen“ speichern oder als PDF/DXF exportieren.")
    if ext in (".eps", ".ps"):
        if b"%PDF" in head[:1024]:
            from .pdf_import import load_pdf
            return load_pdf(path, fmt="EPS")
        from .eps_import import load_eps
        return load_eps(path)
    raise UnsupportedFormat(f"Dateityp „{ext}“ wird nicht unterstützt. "
                            "Möglich: DXF, PDF, AI, EPS.")
