"""Einheitlicher Einstieg: load_drawing(pfad) -> Drawing.

Das Format wird am Dateiinhalt erkannt, nicht nur an der Endung. So funktionieren
auch umbenannte Dateien (z.B. „.cad“, die in Wahrheit DXF oder PDF sind).
"""
from __future__ import annotations

import os

from ..drawing import Drawing

SUPPORTED = (".dxf", ".cad", ".pdf", ".ai", ".svg", ".eps", ".ps")
FILE_FILTER = ("Vektordateien (*.dxf *.cad *.pdf *.ai *.svg *.eps *.ps);;DXF (*.dxf);;CAD (*.cad);;"
               "PDF (*.pdf);;Illustrator (*.ai);;SVG (*.svg);;EPS/PostScript (*.eps *.ps);;"
               "Alle Dateien (*)")


class UnsupportedFormat(RuntimeError):
    pass


def sniff(path: str) -> str:
    """Format anhand des Inhalts: DXF, DWG, PDF, PS, SVG oder ''."""
    with open(path, "rb") as fh:
        head = fh.read(4096)
    if head.startswith(b"AutoCAD Binary DXF"):
        return "DXF"
    if head[:4] == b"AC10" or head[:2] == b"AC" and head[2:6].isdigit():
        return "DWG"
    if b"%PDF" in head[:1024]:
        return "PDF"
    if head.startswith(b"%!PS") or head[:4] == b"\xc5\xd0\xd3\xc6":
        return "PS"
    text = head.decode("latin-1", "ignore")
    low = text.lower()
    if "<svg" in low:
        return "SVG"
    lines = [l.strip() for l in text.splitlines()[:8]]
    if len(lines) >= 2 and lines[0] == "0" and lines[1].upper() in ("SECTION", "SECTION\r"):
        return "DXF"
    if "SECTION" in text[:300] and "HEADER" in text[:600]:
        return "DXF"
    return ""


def _load_ai_private(path: str):
    """AI-Datei mit leerer PDF-Seite (z.B. aus CorelDRAW): Illustrator-Daten selbst lesen."""
    from .ps_native import NativeNotPossible, ai_private_data, parse_paths
    try:
        data = ai_private_data(path)
    except NativeNotPossible as exc:
        raise UnsupportedFormat(
            f"Die AI-Datei nutzt ein Format, das nicht gelesen werden kann ({exc}). In Illustrator "
            "mit „PDF-kompatible Datei erstellen“ speichern oder als PDF/DXF/SVG exportieren.")
    if not data:
        return None
    try:
        return parse_paths(data, "AI", path)
    except NativeNotPossible:
        return None


def _load_postscript(path: str, fmt: str) -> Drawing:
    """EPS/PS/alte AI: Illustrator- und Corel-Dateien selbst lesen, sonst Ghostscript."""
    from .ps_native import NativeNotPossible, is_known_creator, parse_paths
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] == b"\xc5\xd0\xd3\xc6":       # DOS-EPS mit Vorschaubild: nur PostScript-Teil
        import struct
        off, length = struct.unpack("<II", data[4:12])
        data = data[off:off + length]
    if is_known_creator(data):
        try:
            d = parse_paths(data, fmt, path)
            if d.segments:
                return d
        except NativeNotPossible:
            pass
    from .eps_import import load_eps
    return load_eps(path, fmt=fmt)


def load_drawing(path: str) -> Drawing:
    ext = os.path.splitext(path)[1].lower()
    kind = sniff(path)
    if kind == "DWG":
        raise UnsupportedFormat(
            "Das ist eine DWG-Datei (geschlossenes AutoCAD-Format). Bitte im CAD als DXF "
            "exportieren oder mit dem kostenlosen „ODA File Converter“ umwandeln.")
    if kind == "DXF":
        from .dxf_import import load_dxf
        d = load_dxf(path)
    elif kind == "PDF":
        from .pdf_import import load_pdf
        fmt = {".ai": "AI", ".eps": "EPS", ".ps": "PS"}.get(ext, "PDF")
        d = load_pdf(path, fmt=fmt)
        if not d.segments and ext == ".ai":
            d = _load_ai_private(path) or d
    elif kind == "PS":
        d = _load_postscript(path, {".ai": "AI", ".ps": "PS"}.get(ext, "EPS"))
    elif kind == "SVG":
        from .svg_import import load_svg
        d = load_svg(path)
    elif ext == ".ai":
        raise UnsupportedFormat(
            "Die AI-Datei enthält keinen lesbaren PDF-Teil. In Illustrator mit „PDF-kompatible "
            "Datei erstellen“ speichern oder als PDF/DXF/SVG exportieren.")
    elif ext == ".cad":
        raise UnsupportedFormat(
            "„.cad“ ist kein einheitliches Format – jedes CAD-Programm meint damit etwas anderes. "
            "Diese Datei ist weder DXF noch PDF/SVG. Bitte im CAD-Programm als DXF exportieren.")
    else:
        raise UnsupportedFormat(f"Dateityp „{ext or 'ohne Endung'}“ wurde nicht erkannt. "
                                "Möglich: DXF, CAD (als DXF), PDF, AI, SVG, EPS, PS.")
    if ext == ".cad":
        d.fmt = f"CAD ({d.fmt})"
    _normalize(d)
    return d


def _normalize(d: Drawing) -> None:
    """Kreisförmige Ellipsen (z.B. aus SVG-Kreisen oder DXF-ELLIPSE) zu echten Kreisen machen."""
    from ..geometry import Ellipse, circle_from_ellipse
    for i, s in enumerate(d.segments):
        if isinstance(s, Ellipse):
            c = circle_from_ellipse(s)
            if c is not None:
                d.segments[i] = c
