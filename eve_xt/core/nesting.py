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
    per_unit: int = 1                      # Teile je angeordneter Einheit (Satz verschiedener Teile)
    # zusätzlich in Reststreifen gelegte Teile: (Umriss, Positionen)
    extra: List[Tuple[BaseGeometry, List[Tuple[float, float]]]] = field(default_factory=list)

    @property
    def pieces(self) -> int:
        return self.count * self.per_unit

    @property
    def extra_count(self) -> int:
        return sum(len(p) for _, p in self.extra)

    def describe(self) -> str:
        if self.count == 0:
            return "Teil passt nicht auf die Platte"
        rot = f", gedreht {round(self.rotation, 1):g}°" if self.rotation else ""
        if self.extra_count:
            rot += f", davon {self.extra_count} im Reststreifen"
        use = f"{self.utilization * 100:.1f}".replace(".", ",")
        if self.per_unit > 1:
            return (f"{self.count} Sätze × {self.per_unit} Teile = {self.pieces} Stück – "
                    f"{self.strategy}{rot}, Flächennutzung {use} %")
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
               iters: int = 22) -> float:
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


def _row_start(j: int, frac: float, phase: float) -> float:
    """Startversatz der Reihe j als Anteil des Rasterabstands (0..1), rundungssicher."""
    v = (phase + j * frac) % 1.0
    return 0.0 if v > 1.0 - 1e-7 or v < 1e-7 else v


def _layout(w: float, h: float, W: float, H: float, dx: float, dy: float,
            frac: float, phase: float = 0.0) -> List[Tuple[float, float]]:
    pos = []
    if w > W + 1e-9 or h > H + 1e-9 or dx <= 0 or dy <= 0:
        return pos
    j = 0
    while True:
        y = j * dy
        if y + h > H + 1e-9:
            break
        x = _row_start(j, frac, phase) * dx if frac else 0.0
        while x + w <= W + 1e-9:
            pos.append((x, y))
            x += dx
        j += 1
    return pos


def _best_layout(w, h, W, H, dx, dy, frac):
    """Bestes Reihenmuster: alle sinnvollen Startphasen ausprobieren (z.B. volle Reihe
    unten oder versetzte Reihe unten)."""
    if not frac:
        return _layout(w, h, W, H, dx, dy, 0.0)
    rows = int((H - h) // dy) + 1 if H >= h else 0
    phases = sorted({_row_start(0, -j * frac, 0.0) for j in range(min(max(rows, 1), 12))})
    best: List[Tuple[float, float]] = []
    for ph in phases:
        pos = _layout(w, h, W, H, dx, dy, frac, ph)
        if len(pos) > len(best):
            best = pos
    return best


def _transpose(g: BaseGeometry) -> BaseGeometry:
    return affinity.affine_transform(g, [0, 1, 1, 0, 0, 0])


def _rotations(outline: BaseGeometry, rotations: Tuple[float, ...]) -> List[float]:
    """Gewünschte Drehungen plus die Lage, in der das Teil das kleinste Rechteck braucht
    (z.B. schräg gezeichnete Teile gerade stellen)."""
    out = list(rotations)
    if len(rotations) > 1:
        try:
            mrr = outline.minimum_rotated_rectangle
            (x0, y0), (x1, y1) = list(mrr.exterior.coords)[:2]
            a = -math.degrees(math.atan2(y1 - y0, x1 - x0)) % 90.0
            if 0.5 < a < 89.5:
                def bbox_area(g):
                    x0_, y0_, x1_, y1_ = g.bounds
                    return (x1_ - x0_) * (y1_ - y0_)
                if bbox_area(affinity.rotate(outline, a, origin=(0, 0))) < 0.98 * bbox_area(outline):
                    out += [a, a + 90.0]
        except Exception:
            pass
    return out


def nest(outline: BaseGeometry, plate_w: float, plate_h: float,
         margin: float = 5.0, gap: float = 5.0,
         rotations: Tuple[float, ...] = (0.0, 90.0),
         offsets: Tuple[float, ...] = (0.5, 0.25, 1 / 3, 2 / 3, 0.75),
         fill_rest: bool = True) -> NestResult:
    W = plate_w - 2 * margin
    H = plate_h - 2 * margin
    best = NestResult(0, "–", 0.0, 0, 0, 0, usable=(max(W, 0), max(H, 0)))
    if outline is None or outline.is_empty or W <= 0 or H <= 0:
        return best
    part_area = outline.area

    for rot in _rotations(outline, rotations):
        base = _normalize(outline, rot)
        # Reihen waagerecht (normal) und senkrecht (gespiegelt an der Diagonale)
        for transposed in (False, True):
            shape = _transpose(base) if transposed else base
            PW, PH = (H, W) if transposed else (W, H)
            minx, miny, maxx, maxy = shape.bounds
            w, h = maxx - minx, maxy - miny
            # Puffer leicht vergrößert, damit das Polygon den Rundungsbogen umschließt
            # (garantiert Mindestabstand >= gap)
            qs = 16
            sb = (shape.buffer(gap / 2.0 / math.cos(math.pi / (4 * qs)), join_style="round",
                               quad_segs=qs) if gap > 0 else shape)
            dx = w + gap
            dy_grid = h + gap
            candidates = [("Raster", dy_grid, 0.0)]
            for f in offsets:
                dy = _min_shift(sb, dx, dx * f, dy_grid)
                if dy < dy_grid - 1e-6:
                    candidates.append((f"Versatz {f * 100:.0f} %", dy, f))
            for name, py, f in candidates:
                pos = _best_layout(w, h, PW, PH, dx, py, f)
                if len(pos) > best.count:
                    if transposed:
                        best = NestResult(len(pos), name + " (Spalten)", rot, py, dx, dx * f,
                                          [(y, x) for x, y in pos], base, (W, H))
                    else:
                        best = NestResult(len(pos), name, rot, dx, py, dx * f, pos, base, (W, H))
    if best.count and fill_rest:
        n, extra = _fill_rest(best, outline, W, H, gap, rotations, offsets)
        if n:
            best.extra = extra
            best.count += n
    if best.count:
        best.utilization = best.count * part_area / (plate_w * plate_h)
    return best


def _fill_rest(best: NestResult, outline, W, H, gap, rotations, offsets):
    """Freie Streifen rechts und oben (neben dem Muster) mit weiteren Teilen füllen –
    auch in anderer Drehung. Zwei Aufteilungen werden verglichen."""
    _, _, w, h = best.shape.bounds
    usedx = max(x for x, _ in best.positions) + w
    usedy = max(y for _, y in best.positions) + h
    layouts = ([(usedx + gap, 0.0, W, H), (0.0, usedy + gap, usedx, H)],   # rechts ganz, oben Rest
               [(0.0, usedy + gap, W, H), (usedx + gap, 0.0, W, usedy)])   # oben ganz, rechts Rest
    best_n, best_extra = 0, []
    for strips in layouts:
        n, extra = 0, []
        for x0, y0, x1, y1 in strips:
            if x1 - x0 <= 1e-6 or y1 - y0 <= 1e-6:
                continue
            r = nest(outline, x1 - x0, y1 - y0, 0.0, gap, rotations, offsets, fill_rest=False)
            if r.count:
                extra.append((r.shape, [(x0 + x, y0 + y) for x, y in r.positions]))
                n += r.count
        if n > best_n:
            best_n, best_extra = n, extra
    return best_n, best_extra


def _same_shape(a: BaseGeometry, b: BaseGeometry, tol: float = 0.005) -> bool:
    """Gleiche Form (verschoben/gedreht)? Vergleich über Fläche, Umfang und kleinstes Rechteck."""
    def close(x, y):
        return abs(x - y) <= tol * max(abs(x), abs(y), 1e-9)

    if not (close(a.area, b.area) and close(a.length, b.length)):
        return False
    def dims(g):
        r = g.minimum_rotated_rectangle
        c = list(r.exterior.coords)
        d1, d2 = math.dist(c[0], c[1]), math.dist(c[1], c[2])
        return sorted((d1, d2))
    da, db = dims(a), dims(b)
    return close(da[0], db[0]) and close(da[1], db[1])


def _upright(g: BaseGeometry) -> BaseGeometry:
    """Teil so drehen, dass es das kleinste Rechteck braucht (lange Seite waagerecht)."""
    try:
        (x0, y0), (x1, y1), (x2, y2) = list(g.minimum_rotated_rectangle.exterior.coords)[:3]
        if math.dist((x0, y0), (x1, y1)) >= math.dist((x1, y1), (x2, y2)):
            a = math.degrees(math.atan2(y1 - y0, x1 - x0))
        else:
            a = math.degrees(math.atan2(y2 - y1, x2 - x1))
        g = affinity.rotate(g, -a, origin=(0, 0))
    except Exception:
        pass
    minx, miny, _, _ = g.bounds
    return affinity.translate(g, -minx, -miny)


def _kit(parts: List[BaseGeometry], gap: float) -> BaseGeometry:
    """Verschiedene Teile eng zu einem Satz zusammenlegen (Regal-Packung), statt den
    Abstand aus der Zeichnung zu übernehmen. Gewählt wird der Satz mit dem kleinsten Rechteck."""
    from shapely.ops import unary_union
    items = []
    for g in parts:
        u = _upright(g)
        _, _, w, h = u.bounds
        items.append((u, w, h))
    items.sort(key=lambda t: -t[2])
    total = sum((w + gap) * (h + gap) for _, w, h in items)
    widest = max(w for _, w, _ in items)
    targets = {widest, sum(w + gap for _, w, _ in items)}
    for k in (0.7, 1.0, 1.4, 2.0, 3.0):
        targets.add(max(widest, math.sqrt(total) * k))
    best, best_area = None, None
    for target in sorted(targets):
        x = y = shelf = 0.0
        placed = []
        for g, w, h in items:
            if x > 0 and x + w > target + 1e-9:
                y += shelf + gap
                x, shelf = 0.0, 0.0
            placed.append(affinity.translate(g, x, y))
            x += w + gap
            shelf = max(shelf, h)
        u = unary_union(placed)
        minx, miny, maxx, maxy = u.bounds
        area = (maxx - minx) * (maxy - miny)
        if best_area is None or area < best_area - 1e-9:
            best, best_area = u, area
    return best


def nest_parts(parts: List[BaseGeometry], plate_w: float, plate_h: float,
               margin: float = 5.0, gap: float = 5.0, **kw) -> NestResult:
    """Einzelteile einer Zeichnung anordnen. Jede freistehende Kontur ist ein eigenes Teil.

    - Alle Teile gleich: das Einzelteil wird angeordnet (Stück = Anzahl Teile).
    - Verschiedene Teile: sie werden eng zu einem Satz gepackt und der Satz wird angeordnet
      (Stück = Sätze × Teile je Satz).
    """
    parts = [g for g in parts if g is not None and not g.is_empty]
    if not parts:
        return nest(None, plate_w, plate_h, margin, gap, **kw)
    if len(parts) == 1 or all(_same_shape(parts[0], g) for g in parts[1:]):
        return nest(parts[0], plate_w, plate_h, margin, gap, **kw)
    r = nest(_kit(parts, gap), plate_w, plate_h, margin, gap, **kw)
    r.per_unit = len(parts)
    return r


def gap_hint(parts, plate_w: float, plate_h: float, margin: float,
             gap: float, count: int, min_gap: float = 1.0, step: float = 0.5,
             stop=None, **kw) -> Optional[Tuple[float, int]]:
    """Größter kleinerer Abstand (Raster 0,5 mm, mindestens min_gap), mit dem mehr Teile
    auf die Platte passen. parts: ein Umriss oder eine Liste von Einzelteilen.
    count = bisherige Stückzahl (Teile). None, wenn auch der kleinste Abstand nichts bringt."""
    plist = parts if isinstance(parts, (list, tuple)) else [parts]
    hi_k = math.ceil((gap - 1e-9) / step) - 1          # größter Kandidat < gap
    lo_k = math.ceil((min_gap - 1e-9) / step)
    if hi_k < lo_k:
        return None
    cache = {}

    def n(k):
        if stop is not None and stop():
            raise InterruptedError
        if k not in cache:
            cache[k] = nest_parts(plist, plate_w, plate_h, margin, k * step, **kw).pieces
        return cache[k]

    if n(lo_k) <= count:
        return None
    lo, hi = lo_k, hi_k                                 # n(lo) > count
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if n(mid) > count:
            lo = mid
        else:
            hi = mid - 1
    return lo * step, n(lo)


def gap_options(parts, plate_w: float, plate_h: float, margin: float, gaps, stop=None,
                **kw) -> List[Tuple[float, int]]:
    """Stückzahl für mehrere Abstände (größter zuerst). Zurück nur die Abstände, ab denen
    sich die Stückzahl ändert – zum Auswählen durch den Benutzer."""
    plist = parts if isinstance(parts, (list, tuple)) else [parts]
    rows = []
    for g in sorted(set(gaps), reverse=True):
        if stop is not None and stop():
            raise InterruptedError
        rows.append((g, nest_parts(plist, plate_w, plate_h, margin, g, **kw).pieces))
    out = []
    for g, n in rows:
        if not out or n != out[-1][1]:
            out.append((g, n))
    return out
