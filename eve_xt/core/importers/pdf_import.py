"""PDF- und AI-Import (Adobe Illustrator speichert standardmäßig PDF-kompatibel).

Pfade werden mitsamt Transformationsmatrix (CTM) ausgelesen; Bézierkurven
bleiben als Kurven erhalten (keine Polygonnäherung), Längen werden numerisch
exakt integriert. Einheit: 1 pt = 25,4/72 mm.
"""
from __future__ import annotations

from collections import Counter
from typing import List

from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTChar, LTCurve, LTFigure, LTPage, LTTextContainer, LTTextLine

from ..drawing import Drawing
from ..geometry import Bezier, Line, Segment, dist
from ..scale import detect_from_texts

PT_TO_MM = 25.4 / 72.0


def _color_key(c) -> int:
    """Farbe grob auf eine Ganzzahl abbilden (für Layer-Gruppierung)."""
    if c is None:
        return 7
    try:
        if isinstance(c, (int, float)):
            return int(round(float(c) * 255))
        vals = [float(v) for v in c]
        return hash(tuple(round(v, 3) for v in vals)) & 0xFFFFFF
    except Exception:
        return 7


def _color_name(c) -> str:
    if c is None:
        return "ohne Farbe"
    try:
        if isinstance(c, (int, float)):
            g = float(c)
            return "Schwarz" if g < 0.05 else f"Grau {g:.2f}"
        vals = [float(v) for v in c]
        if len(vals) == 3:
            r, g, b = vals
            return f"RGB {int(r*255)},{int(g*255)},{int(b*255)}"
        if len(vals) == 4:
            return "CMYK " + ",".join(f"{v:.2f}" for v in vals)
    except Exception:
        pass
    return str(c)


def _segments_from_path(path, meta: dict, k: float) -> List[Segment]:
    out: List[Segment] = []
    cur = None
    start = None
    sc = lambda p: (p[0] * k, p[1] * k)
    for op in path:
        name = op[0]
        flat: List[float] = []
        for v in op[1:]:
            if isinstance(v, (tuple, list)):
                flat.extend(float(x) for x in v)
            else:
                flat.append(float(v))
        pts = [sc((flat[i], flat[i + 1])) for i in range(0, len(flat) - 1, 2)]
        if name == "m":
            cur = start = pts[0]
        elif name == "l" and cur is not None:
            if dist(cur, pts[0]) > 1e-9:
                out.append(Line(cur, pts[0], **meta))
            cur = pts[0]
        elif name == "c" and cur is not None:
            out.append(Bezier([cur, pts[0], pts[1], pts[2]], **meta))
            cur = pts[2]
        elif name == "v" and cur is not None:     # erster Kontrollpunkt = aktueller Punkt
            out.append(Bezier([cur, cur, pts[0], pts[1]], **meta))
            cur = pts[1]
        elif name == "y" and cur is not None:     # zweiter Kontrollpunkt = Endpunkt
            out.append(Bezier([cur, pts[0], pts[1], pts[1]], **meta))
            cur = pts[1]
        elif name == "h" and cur is not None and start is not None:
            if dist(cur, start) > 1e-9:
                out.append(Line(cur, start, **meta))
            cur = start
    return out


def load_pdf(path: str, fmt: str = "PDF") -> Drawing:
    d = Drawing(path=path, fmt=fmt, unit_name="pt (1/72 Zoll)", unit_known=True)
    d.scale_reliable = False
    k = PT_TO_MM
    texts: List[str] = []
    fill_only = 0
    pages = 0
    names: Counter = Counter()

    def walk(obj, page_no: int):
        nonlocal fill_only
        if isinstance(obj, LTCurve):
            if not obj.stroke and obj.fill:
                fill_only += 1
            color = obj.stroking_color if obj.stroke else obj.non_stroking_color
            layer = f"S{page_no} · " + ("Kontur " if obj.stroke else "Fläche ") + _color_name(color)
            dashed = bool(obj.dashing_style and obj.dashing_style[0])
            meta = dict(layer=layer, color=_color_key(color),
                        linetype="GESTRICHELT" if dashed else "CONTINUOUS",
                        source="PDF-Pfad", construction=dashed or not obj.stroke)
            path = obj.original_path or []
            d.segments.extend(_segments_from_path(path, meta, k))
            names[layer] += 1
        elif isinstance(obj, LTTextContainer):
            texts.append(obj.get_text())
            lines = [obj] if isinstance(obj, LTTextLine) else [x for x in obj if isinstance(x, LTTextLine)]
            for ln in lines:
                t = ln.get_text().strip()
                chars = [ch for ch in ln if isinstance(ch, LTChar)]
                if not t or not chars:
                    continue
                size = max(ch.size for ch in chars)
                base = min(ch.y0 for ch in chars) + 0.2 * size      # ungefähr die Grundlinie
                d.labels.append((t, ln.x0 * k, base * k, size * 0.72 * k, 0.0))
        elif isinstance(obj, (LTFigure, LTPage)) or hasattr(obj, "__iter__"):
            try:
                for child in obj:
                    walk(child, page_no)
            except TypeError:
                pass

    laparams = LAParams()
    for page_no, page in enumerate(extract_pages(path, laparams=laparams), start=1):
        pages += 1
        walk(page, page_no)

    # Enthält die Datei NUR gefüllte Flächen (typisch für Illustrator-Grafiken),
    # sind diese die Schneidkonturen -> nicht als Hilfslinien markieren.
    if d.segments and all(s.layer.split(" · ", 1)[-1].startswith("Fläche") for s in d.segments):
        for s in d.segments:
            if s.linetype == "CONTINUOUS":
                s.construction = False
        fill_only = 0

    d.texts = texts
    d.scale_hints = detect_from_texts(texts)
    d.warnings.append(f"{fmt}: Der Maßstab ist im Dateiformat nicht hinterlegt. "
                      "Bitte Maßstab prüfen/bestätigen oder kalibrieren.")
    if pages > 1:
        d.warnings.append(f"Die Datei hat {pages} Seiten – alle Seiten wurden übereinander "
                          "importiert (Layer „S1“, „S2“ …). Nicht benötigte Seiten-Layer abwählen.")
    if fill_only:
        d.warnings.append(f"{fill_only} nur gefüllte Flächen (keine Kontur) – meist Text oder "
                          "Schraffur, standardmäßig nicht geschnitten.")
    return d
