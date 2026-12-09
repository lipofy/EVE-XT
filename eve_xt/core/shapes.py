"""Konturen beschreiben (Kreis Ø, Rechteck a × b, Langloch …) und gleiche Konturen zählen."""
from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .geometry import Arc, Ellipse, Line, Segment
from .topology import Contour


def de(x: float, d: int = 2) -> str:
    s = f"{x:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def segment_info(seg: Segment, f: float) -> str:
    """Kurzbeschreibung eines Einzelelements in realen mm (Faktor f)."""
    L = seg.length() * f
    if isinstance(seg, Arc):
        r = seg.radius * f
        if seg.is_circle:
            return f"Kreis Ø {de(2 * r, 3)} · R {de(r, 3)} · Umfang {de(L, 3)} mm"
        return (f"Bogen R {de(r, 3)} (Ø {de(2 * r, 3)}) · {de(math.degrees(abs(seg.sweep)), 1)}° · "
                f"Länge {de(L, 3)} mm")
    if isinstance(seg, Ellipse):
        a = math.hypot(*seg.major) * f
        b = math.hypot(*seg.minor) * f
        return f"Ellipse {de(2 * a, 3)} × {de(2 * b, 3)} · Länge {de(L, 3)} mm"
    if isinstance(seg, Line):
        return f"Linie · Länge {de(L, 3)} mm"
    return f"Kurve · Länge {de(L, 3)} mm"


def fitted_circle(pts: List[Tuple[float, float]], rel_tol: float = 0.003) -> Optional[Tuple[float, float, float]]:
    """Prüfen, ob Punkte auf einem Kreis liegen (z.B. Kreis aus 4 Bézierkurven in PDF/EPS/AI).
    Rückgabe (cx, cy, r) oder None."""
    if len(pts) < 8:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    rs = [math.hypot(x - cx, y - cy) for x, y in pts]
    r = sum(rs) / len(rs)
    if r <= 0:
        return None
    if max(rs) - min(rs) > max(rel_tol * r, 1e-4):
        return None
    return cx, cy, r


def _is_axis_ellipse(pts, rel_tol: float = 0.004) -> bool:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    a, b = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    if len(pts) < 8 or a <= 0 or b <= 0:
        return False
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return all(abs(math.hypot((x - cx) / a, (y - cy) / b) - 1) < rel_tol for x, y in pts)


def contour_label(segs: List[Segment], c: Contour, f: float) -> str:
    """Menschlich lesbarer Name einer Kontur."""
    items = [segs[i] for i in c.segment_ids]
    if len(items) == 1:
        s = items[0]
        if isinstance(s, Arc):
            r = s.radius * f
            return f"Kreis Ø {de(2 * r)}" if s.is_circle else f"Bogen R {de(r)}"
        if isinstance(s, Ellipse):
            ax = sorted((2 * math.hypot(*s.major) * f, 2 * math.hypot(*s.minor) * f), reverse=True)
            return f"Ellipse {de(ax[0])} × {de(ax[1])}"
        if isinstance(s, Line):
            return f"Linie {de(s.length() * f)}"
    if c.closed and c.polygon is not None:
        pts = [p for s in items for p in s.flatten(0.0005)]
        w = (max(p[0] for p in pts) - min(p[0] for p in pts)) * f
        h = (max(p[1] for p in pts) - min(p[1] for p in pts)) * f
        n_lines = sum(isinstance(s, Line) for s in items)
        n_arcs = sum(isinstance(s, Arc) for s in items)
        if n_lines == 0:
            circ = fitted_circle(pts)
            if circ:
                return f"Kreis Ø {de(2 * circ[2] * f)}"
            if _is_axis_ellipse(pts):
                return f"Ellipse {de(max(w, h))} × {de(min(w, h))}"
        rect = c.polygon.minimum_rotated_rectangle
        if n_lines == 4 and len(items) == 4 and abs(rect.area - c.polygon.area) < 1e-6 * max(rect.area, 1):
            xs = list(rect.exterior.coords)
            a = math.dist(xs[0], xs[1]) * f
            b = math.dist(xs[1], xs[2]) * f
            a, b = max(a, b), min(a, b)
            return f"Quadrat {de(a)}" if abs(a - b) < 1e-6 else f"Rechteck {de(a)} × {de(b)}"
        if n_lines == 2 and n_arcs == 2 and len(items) == 4:
            arcs = [s for s in items if isinstance(s, Arc)]
            if abs(arcs[0].radius - arcs[1].radius) < 1e-6 and all(abs(abs(a.sweep) - math.pi) < 1e-6 for a in arcs):
                B = 2 * arcs[0].radius * f
                L = [s for s in items if isinstance(s, Line)][0].length() * f + B
                return f"Langloch {de(L)} × {de(B)}"
        return f"Kontur {de(w)} × {de(h)}"
    return f"Offene Linie ({len(items)} Elemente)"


@dataclass
class SameGroup:
    label: str
    count: int
    length_each: float
    contour_ids: List[int] = field(default_factory=list)

    @property
    def length_total(self) -> float:
        return self.length_each * self.count


def identical_groups(segs: List[Segment], contours: List[Contour], f: float,
                     only: set = None) -> List[SameGroup]:
    """Gleiche Konturen zusammenfassen (Länge, Fläche, Elementanzahl – drehungsunabhängig)."""
    groups: "OrderedDict[Tuple, SameGroup]" = OrderedDict()
    for c in contours:
        if only is not None and c.index not in only:
            continue
        L = sum(segs[i].length() for i in c.segment_ids) * f
        area = c.polygon.area * f * f if (c.closed and c.polygon is not None) else 0.0
        key = (round(L, 3), round(area, 2), len(c.segment_ids), c.closed)
        g = groups.get(key)
        if g is None:
            g = groups[key] = SameGroup(contour_label(segs, c, f), 0, L)
        g.count += 1
        g.contour_ids.append(c.index)
    return sorted(groups.values(), key=lambda g: (-g.count, -g.length_each))
