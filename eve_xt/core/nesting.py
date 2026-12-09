"""Anordnung auf der Platte (Raster- und Versatz-Nesting).

Strategien je Drehung (0° / 90°):
  1. Raster: Teile in Reihen und Spalten.
  2. Versatz: jede Reihe um einen Teil des Rasterabstands verschoben und so
     dicht wie möglich an die vorige Reihe herangeschoben (bei Kreisen ergibt
     sich die dichteste Packung). Getestet werden mehrere Versatzwerte.

Abstände: `gap` = Mindestabstand zwischen zwei Teilen (Steg),
`margin` = Abstand zum Plattenrand. Kollisionen werden mit dem echten
Teileumriss geprüft (nicht nur mit der Bounding Box).

Echtes freies Nesting (beliebige Drehwinkel, Teile ineinander) bleibt Aufgabe
der CAM-Software; dies ist eine schnelle, reproduzierbare Abschätzung fürs Angebot.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from shapely import affinity
from shapely.geometry.base import BaseGeometry

_AREA_EPS = 1e-6


@dataclass
class NestResult:
    count: int
    strategy: str
    rotation: float
    pitch_x: float
    pitch_y: float
    row_offset: float
    positions: List[Tuple[float, float]] = field(default_factory=list)  # linke untere Ecke (bbox)
    shape: Optional[BaseGeometry] = None   # gedrehter, auf (0,0) normierter Umriss
    usable: Tuple[float, float] = (0.0, 0.0)
    utilization: float = 0.0               # Flächennutzung der Platte (0..1)

    def describe(self) -> str:
        if self.count == 0:
            return "Teil passt nicht auf die Platte"
        rot = f", gedreht {self.rotation:g}°" if self.rotation else ""
        use = f"{self.utilization * 100:.1f}".replace(".", ",")
        return f"{self.count} Stück – {self.strategy}{rot}, Flächennutzung {use} %"


def _normalize(geom: BaseGeometry, rotation: float) -> BaseGeometry:
    g = affinity.rotate(geom, rotation, origin=(0, 0)) if rotation else geom
    minx, miny, _, _ = g.bounds
    return affinity.translate(g, -minx, -miny)


def _collides(a: BaseGeometry, b: BaseGeometry) -> bool:
    if not a.intersects(b):
        return False
    return a.intersection(b).area > _AREA_EPS


def _min_shift(sb: BaseGeometry, dx: float, offset: float, hi: float,
               iters: int = 40) -> float:
    """Kleinster Reihenabstand dy, sodass die versetzte Reihe (offset) nicht mit der
    Grundreihe (Abstand dx) und der übernächsten Reihe kollidiert."""
    def ok(dy: float) -> bool:
        moved = affinity.translate(sb, offset, dy)
        for k in (-2, -1, 0, 1, 2):
            if _collides(moved, affinity.translate(sb, k * dx, 0)):
                return False
        moved2 = affinity.translate(sb, (2 * offset) % dx, 2 * dy)
        for k in (-2, -1, 0, 1, 2):
            if _collides(moved2, affinity.translate(sb, k * dx, 0)):
                return False
        return True

    if not ok(hi):
        return hi
    lo = 0.0
    if ok(lo):
        return lo
    for _ in range(iters):
        mid = (lo + hi) / 2
        if ok(mid):
            hi = mid
        else:
            lo = mid
    return hi


def _layout(w: float, h: float, W: float, H: float, dx: float, dy: float,
            offset: float) -> List[Tuple[float, float]]:
    pos = []
    if w > W + 1e-9 or h > H + 1e-9 or dx <= 0 or dy <= 0:
        return pos
    j = 0
    while True:
        y = j * dy
        if y + h > H + 1e-9:
            break
        x0 = (j * offset) % dx if offset else 0.0
        x = x0
        while x + w <= W + 1e-9:
            pos.append((x, y))
            x += dx
        j += 1
    return pos


def nest(outline: BaseGeometry, plate_w: float, plate_h: float,
         margin: float = 5.0, gap: float = 5.0,
         rotations: Tuple[float, ...] = (0.0, 90.0),
         offsets: Tuple[float, ...] = (0.5, 0.25, 0.333333, 0.75)) -> NestResult:
    W = plate_w - 2 * margin
    H = plate_h - 2 * margin
    best = NestResult(0, "–", 0.0, 0, 0, 0, usable=(max(W, 0), max(H, 0)))
    if outline is None or outline.is_empty or W <= 0 or H <= 0:
        return best
    part_area = outline.area

    for rot in rotations:
        shape = _normalize(outline, rot)
        minx, miny, maxx, maxy = shape.bounds
        w, h = maxx - minx, maxy - miny
        # Puffer leicht vergrößert, damit das Polygon den Rundungsbogen umschließt
        # (garantiert Mindestabstand >= gap)
        qs = 16
        sb = (shape.buffer(gap / 2.0 / math.cos(math.pi / (4 * qs)), join_style="round",
                           quad_segs=qs) if gap > 0 else shape)
        dx = w + gap
        dy_grid = h + gap
        candidates = [("Raster", dx, dy_grid, 0.0)]
        for f in offsets:
            off = dx * f
            dy = _min_shift(sb, dx, off, dy_grid)
            if dy < dy_grid - 1e-6:
                candidates.append((f"Versatz {f * 100:.0f} %", dx, dy, off))
        for name, px, py, off in candidates:
            pos = _layout(w, h, W, H, px, py, off)
            n = len(pos)
            if n > best.count:
                best = NestResult(n, name, rot, px, py, off, pos, shape, (W, H))
    if best.count:
        best.utilization = best.count * part_area / (plate_w * plate_h)
    return best
