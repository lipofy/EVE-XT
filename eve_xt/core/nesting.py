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
    unit_name: str = "Sätze"               # Bezeichnung der Einheit („Sätze“, „Paare“)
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
            rot += f", davon {self.extra_count} in anderer Lage/Muster"
        use = f"{self.utilization * 100:.1f}".replace(".", ",")
        if self.per_unit > 1:
            return (f"{self.count} {self.unit_name} × {self.per_unit} Teile = {self.pieces} Stück – "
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


@dataclass
class _Pattern:
    """Ein gleichförmiges Muster: eine Lage des Teils, Reihen (oder Spalten) mit Abstand/Versatz."""
    name: str
    rot: float
    transposed: bool        # True: Reihen laufen senkrecht (Spalten)
    shape: BaseGeometry     # Teil in dieser Lage, linke untere Ecke auf (0,0), nicht gespiegelt
    w: float                # Breite/Höhe in Reihenrichtung (nach evtl. Spiegelung)
    h: float
    dx: float
    dy: float
    frac: float

    def size(self) -> Tuple[float, float]:
        """Breite × Höhe auf der Platte."""
        return (self.h, self.w) if self.transposed else (self.w, self.h)


def _period(frac: float) -> int:
    if not frac:
        return 1
    for q in range(1, 13):
        if abs(q * frac - round(q * frac)) < 1e-7:
            return q
    return 0


def _count(p: _Pattern, W: float, H: float) -> Tuple[int, float]:
    """Stückzahl des Musters in einem Bereich W × H (rein rechnerisch) und beste Startphase."""
    PW, PH = (H, W) if p.transposed else (W, H)
    if p.w > PW + 1e-9 or p.h > PH + 1e-9:
        return 0, 0.0
    rows = int((PH - p.h) / p.dy + 1e-9) + 1
    q = _period(p.frac)
    if q == 0:
        return len(_best_layout(p.w, p.h, PW, PH, p.dx, p.dy, p.frac)), 0.0
    best, best_ph = 0, 0.0
    phases = sorted({_row_start(0, -j * p.frac, 0.0) for j in range(q)}) if p.frac else [0.0]
    for ph in phases:
        n = 0
        for r in range(min(q, rows)):
            x0 = _row_start(r, p.frac, ph) * p.dx if p.frac else 0.0
            per = int((PW - p.w - x0) / p.dx + 1e-9) + 1 if x0 + p.w <= PW + 1e-9 else 0
            n += per * ((rows - 1 - r) // q + 1)
        if n > best:
            best, best_ph = n, ph
    return best, best_ph


def _positions(p: _Pattern, W: float, H: float, phase: float) -> List[Tuple[float, float]]:
    PW, PH = (H, W) if p.transposed else (W, H)
    pos = _layout(p.w, p.h, PW, PH, p.dx, p.dy, p.frac, phase)
    return [(y, x) for x, y in pos] if p.transposed else pos


_PATTERN_CACHE: dict = {}


def _patterns(outline: BaseGeometry, gap: float, rotations, offsets) -> List[_Pattern]:
    key = (outline.wkb, round(gap, 6), tuple(rotations), tuple(round(f, 9) for f in offsets))
    if key in _PATTERN_CACHE:
        return _PATTERN_CACHE[key]
    out: List[_Pattern] = []
    for rot in _rotations(outline, rotations):
        base = _normalize(outline, rot)
        for transposed in (False, True):
            shape = _transpose(base) if transposed else base
            _, _, w, h = shape.bounds
            qs = 16
            # Puffer leicht vergrößert, damit das Polygon den Rundungsbogen umschließt
            sb = (shape.buffer(gap / 2.0 / math.cos(math.pi / (4 * qs)), join_style="round",
                               quad_segs=qs) if gap > 0 else shape)
            dx, dy_grid = w + gap, h + gap
            suffix = " (Spalten)" if transposed else ""
            if not transposed or True:
                out.append(_Pattern("Raster", rot, transposed, base, w, h, dx, dy_grid, 0.0))
            for f in offsets:
                dy = _min_shift(sb, dx, dx * f, dy_grid)
                if dy < dy_grid - 1e-6:
                    out.append(_Pattern(f"Versatz {f * 100:.0f} %{suffix}", rot, transposed, base,
                                        w, h, dx, dy, f))
    if len(_PATTERN_CACHE) > 64:
        _PATTERN_CACHE.clear()
    _PATTERN_CACHE[key] = out
    return out


class _Solver:
    """Platte rekursiv in Blöcke teilen (Guillotine-Schnitte). Jeder Block bekommt das beste
    gleichförmige Muster – so entstehen z.B. 4 Spalten liegend + 2 Spalten stehend."""

    def __init__(self, pats: List[_Pattern], gap: float, depth: int):
        self.pats = pats
        self.gap = gap
        self.depth = depth
        self.memo: dict = {}
        dims = set()
        for p in pats:
            dims.update(p.size())
        self.dims = sorted(dims)
        self.maxdim = max(self.dims) if self.dims else 0.0

    def single(self, W, H):
        key = ("s", round(W, 4), round(H, 4))
        if key not in self.memo:
            best = (0, None, 0.0)
            for p in self.pats:
                n, ph = _count(p, W, H)
                if n > best[0]:
                    best = (n, p, ph)
            self.memo[key] = best
        return self.memo[key]

    def cuts(self, L):
        """Sinnvolle Schnittstellen entlang einer Kante der Länge L: Vielfache der Teilemaße,
        so dass der Rest höchstens etwa drei Teile breit ist."""
        g = self.gap
        out = set()
        for d in self.dims:
            k_max = int((L + g) / (d + g) + 1e-9)
            for k in range(1, k_max + 1):
                a = k * (d + g) - g
                rest = L - a - g
                if 0 < rest and rest <= 3 * (self.maxdim + g) and rest >= min(self.dims) - 1e-9:
                    out.add(round(a, 6))
                    out.add(round(rest, 6))          # auch die andere Seite als „Muster-Block“
        return sorted(a for a in out if 0 < a < L)

    def solve(self, W, H, depth):
        key = ("r", round(W, 4), round(H, 4), depth)
        if key in self.memo:
            return self.memo[key]
        n, p, ph = self.single(W, H)
        best = (n, ("pat", p, ph, W, H))
        if depth > 0 and n > 0 or depth > 0 and p is None:
            g = self.gap
            for a in self.cuts(W):            # senkrechter Schnitt: links | rechts
                l = self.solve(a, H, depth - 1)
                r = self.solve(W - a - g, H, depth - 1)
                if l[0] + r[0] > best[0]:
                    best = (l[0] + r[0], ("v", a, l[1], r[1]))
            for a in self.cuts(H):            # waagerechter Schnitt: unten / oben
                u = self.solve(W, a, depth - 1)
                o = self.solve(W, H - a - g, depth - 1)
                if u[0] + o[0] > best[0]:
                    best = (u[0] + o[0], ("h", a, u[1], o[1]))
        self.memo[key] = best
        return best

    def place(self, plan, x0=0.0, y0=0.0, out=None):
        """Plan → Liste (Muster, Positionen)."""
        out = [] if out is None else out
        kind = plan[0]
        if kind == "pat":
            _, p, ph, W, H = plan
            if p is not None:
                pos = _positions(p, W, H, ph)
                if pos:
                    out.append((p, [(x0 + x, y0 + y) for x, y in pos]))
        elif kind == "v":
            _, a, l, r = plan
            self.place(l, x0, y0, out)
            self.place(r, x0 + a + self.gap, y0, out)
        else:
            _, a, u, o = plan
            self.place(u, x0, y0, out)
            self.place(o, x0, y0 + a + self.gap, out)
        return out


def nest(outline: BaseGeometry, plate_w: float, plate_h: float,
         margin: float = 5.0, gap: float = 5.0,
         rotations: Tuple[float, ...] = (0.0, 90.0),
         offsets: Tuple[float, ...] = (0.5, 0.25, 1 / 3, 2 / 3, 0.75),
         fill_rest: bool = True, depth: int = 2, pairs: bool = True) -> NestResult:
    """Teile auf der Platte anordnen. fill_rest/depth: Platte in Blöcke mit unterschiedlicher
    Lage/Muster teilen (depth = Anzahl verschachtelter Schnitte, 0 = ein Muster)."""
    W = plate_w - 2 * margin
    H = plate_h - 2 * margin
    best = NestResult(0, "–", 0.0, 0, 0, 0, usable=(max(W, 0), max(H, 0)))
    if outline is None or outline.is_empty or W <= 0 or H <= 0:
        return best
    pats = _patterns(outline, gap, rotations, offsets)
    solver = _Solver(pats, gap, depth if fill_rest else 0)
    n, plan = solver.solve(W, H, depth if fill_rest else 0)
    if not n:
        return best
    groups = solver.place(plan)
    groups.sort(key=lambda g: -len(g[1]))
    main, pos = groups[0]
    res = NestResult(n, main.name, main.rot, main.dx, main.dy, main.dx * main.frac, pos,
                     main.shape, (W, H))
    res.extra = [(p.shape, ps) for p, ps in groups[1:]]
    if len(groups) > 1:
        res.strategy = f"{main.name}, {len(groups)} Blöcke"
    res.utilization = n * outline.area / (plate_w * plate_h)
    if fill_rest and pairs:
        pair = _pair(outline, gap)
        if pair is not None:
            rp = nest(pair, plate_w, plate_h, margin, gap, rotations, offsets, fill_rest, depth,
                      pairs=False)
            if rp.count * 2 > res.count:
                rp.per_unit, rp.unit_name = 2, "Paare"
                rp.strategy += ", Paare (ein Teil um 180° gedreht)"
                return rp
    return res


def _pair(g: BaseGeometry, gap: float) -> Optional[BaseGeometry]:
    """Zwei Teile, eines um 180° gedreht, so eng ineinander geschoben, dass das umschließende
    Rechteck möglichst klein ist (Dreiecke, Trapeze, L-Formen …). None, wenn das Teil
    punktsymmetrisch ist (dann bringt das nichts)."""
    from shapely.ops import unary_union
    a = _normalize(g, 0.0)
    b = _normalize(affinity.rotate(a, 180, origin=(0, 0)), 0.0)
    if a.symmetric_difference(b).area < 1e-3 * a.area:
        return None
    _, _, w, h = a.bounds
    need = gap - 1e-6 if gap > 0 else 0.0

    def ok(dx, dy):
        m = affinity.translate(b, dx, dy)
        return (a.distance(m) >= need) if gap > 0 else not _collides(a, m)

    best, best_area = None, None
    for side in ("x", "y"):
        for k in range(-4, 5):
            # b rechts (bzw. oben) neben a, quer dazu um k/8 der Kante verschoben,
            # dann so weit heranschieben wie möglich
            if side == "x":
                off = k / 8 * h
                hi, lo = w + gap + 1e-6, 0.0
                if not ok(hi, off):
                    continue
                for _ in range(30):
                    mid = (lo + hi) / 2
                    lo, hi = (lo, mid) if ok(mid, off) else (mid, hi)
                m = affinity.translate(b, hi, off)
            else:
                off = k / 8 * w
                hi, lo = h + gap + 1e-6, 0.0
                if not ok(off, hi):
                    continue
                for _ in range(30):
                    mid = (lo + hi) / 2
                    lo, hi = (lo, mid) if ok(off, mid) else (mid, hi)
                m = affinity.translate(b, off, hi)
            u = unary_union([a, m])
            x0, y0, x1, y1 = u.bounds
            area = (x1 - x0) * (y1 - y0)
            if best_area is None or area < best_area - 1e-9:
                best, best_area = u, area
    if best is None or best_area >= 2 * (w + gap) * (h + gap) * 0.98:
        return None                                   # Paar bringt keinen Platzgewinn
    return best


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
    r.per_unit *= len(parts)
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
