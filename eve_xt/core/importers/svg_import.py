"""SVG-Import (svgelements). Kreisbögen/Ellipsenbögen bleiben exakte Ellipsen.

Einheiten: SVG rechnet in „px“ (96 pro Zoll). Hat die Datei eine physische
Breite (mm, cm, in, pt), ist der Maßstab gesichert. Ohne Einheit (typisch für
Illustrator, das 72 statt 96 px/Zoll verwendet) ist er es nicht.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from typing import List

import svgelements as S

from ..drawing import Drawing, ScaleHint
from ..geometry import Bezier, Ellipse, Line, Segment, dist
from ..scale import detect_from_texts

PX_TO_MM = 25.4 / 96.0


def _color_name(c) -> str:
    try:
        if c is None or c.value is None:
            return "ohne Farbe"
        return c.hex
    except Exception:
        return str(c)


def _has(c) -> bool:
    try:
        return c is not None and c.value is not None and c.alpha != 0
    except Exception:
        return False


def _root_info(path: str):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return "", False, False
    w = root.get("width") or ""
    physical = bool(re.search(r"(mm|cm|in|pt|pc)\s*$", w.strip()))
    with open(path, "rb") as fh:
        head = fh.read(4000).decode("utf-8", "ignore")
    return w, physical, "Illustrator" in head


def load_svg(path: str) -> Drawing:
    d = Drawing(path=path, fmt="SVG", unit_name="px (96/Zoll)", unit_known=True)
    width, physical, illustrator = _root_info(path)
    d.scale_reliable = physical
    svg = S.SVG.parse(path, reify=True, ppi=96.0)
    k = PX_TO_MM
    # svgelements rundet die mm->px-Umrechnung intern; bei physischer Breite
    # rechnen wir den Faktor exakt aus Breitenangabe und berechneter px-Breite.
    m = re.match(r"\s*([0-9.]+)\s*(mm|cm|in|pt|pc)\s*$", width or "")
    try:
        if m and float(svg.width) > 0:
            unit = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6}[m.group(2)]
            k = float(m.group(1)) * unit / float(svg.width)
    except Exception:
        pass
    flip = lambda p: (p[0] * k, -p[1] * k)   # SVG: y nach unten -> nach oben drehen
    texts: List[str] = []
    d_labels: list = []
    for el in svg.elements():
        if isinstance(el, S.Text):
            texts.append(el.text or "")
            try:
                if (el.text or "").strip():
                    x, y = flip((el.x, el.y))
                    size = float(el.font_size or 12) * k
                    d_labels.append(((el.text or "").strip(), x, y, size * 0.72, 0.0))
            except Exception:
                pass
            continue
        if not isinstance(el, S.Shape):
            continue
        try:
            if el.values.get("visibility") == "hidden" or el.values.get("display") == "none":
                continue
        except Exception:
            pass
        stroke, fill = _has(el.stroke), _has(el.fill)
        if not stroke and not fill:
            continue
        layer = ("Kontur " + _color_name(el.stroke)) if stroke else ("Fläche " + _color_name(el.fill))
        dash = str(el.values.get("stroke-dasharray", "none")).strip() not in ("none", "", "None")
        meta = dict(layer=layer, color=7, linetype="GESTRICHELT" if dash else "CONTINUOUS",
                    source="SVG", construction=dash or not stroke)
        path_obj = S.Path(el) if not isinstance(el, S.Path) else el
        for seg in path_obj:
            out: Segment | None = None
            if isinstance(seg, S.Move):
                continue
            if isinstance(seg, (S.Line, S.Close)):
                if seg.start is None or seg.end is None:
                    continue
                a, b = flip((seg.start.x, seg.start.y)), flip((seg.end.x, seg.end.y))
                if dist(a, b) > 1e-9:
                    out = Line(a, b, **meta)
            elif isinstance(seg, S.CubicBezier):
                out = Bezier([flip((p.x, p.y)) for p in (seg.start, seg.control1, seg.control2, seg.end)], **meta)
            elif isinstance(seg, S.QuadraticBezier):
                out = Bezier([flip((p.x, p.y)) for p in (seg.start, seg.control, seg.end)], **meta)
            elif isinstance(seg, S.Arc):
                rot = float(seg.get_rotation())
                maj = (seg.rx * math.cos(rot), seg.rx * math.sin(rot))
                mi = (-seg.ry * math.sin(rot), seg.ry * math.cos(rot))
                u0 = seg.get_start_t()
                e = Ellipse((seg.center.x, seg.center.y), maj, mi, u0, u0 + seg.sweep, **meta)
                out = e.transformed(flip)
            if out is not None:
                d.segments.append(out)
    if d.segments and all(s.layer.startswith("Fläche") for s in d.segments):
        for s in d.segments:
            if s.linetype == "CONTINUOUS":
                s.construction = False
    d.texts = texts
    d.labels = d_labels
    d.scale_hints = detect_from_texts(texts)
    if not physical:
        d.warnings.append("SVG ohne Maßeinheit – Maßstab bitte prüfen/bestätigen oder kalibrieren.")
        if illustrator:
            d.scale_hints.insert(0, ScaleHint(96.0 / 72.0, "Illustrator-SVG (72 statt 96 px/Zoll)"))
    return d
