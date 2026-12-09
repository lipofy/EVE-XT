"""Konturbildung, Innen/Außen-Erkennung und Duplikatprüfung."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from shapely.geometry import Point as SPoint, Polygon
from shapely.strtree import STRtree
from shapely.validation import make_valid

from .geometry import Arc, Ellipse, Line, Segment, dist

OUTER = "außen"
INNER = "innen"
OPEN = "offen"


@dataclass
class Contour:
    index: int
    items: List[Tuple[int, bool]]          # (Segmentindex, umgekehrt?)
    closed: bool
    points: List[Tuple[float, float]] = field(default_factory=list)
    depth: int = 0
    gap: float = 0.0                       # Abstand Ende-Anfang bei offenen Konturen
    polygon: Optional[Polygon] = None

    @property
    def segment_ids(self) -> List[int]:
        return [i for i, _ in self.items]

    @property
    def kind(self) -> str:
        if not self.closed:
            return OPEN
        return OUTER if self.depth % 2 == 0 else INNER


class _PointIndex:
    """Fasst Punkte innerhalb einer Toleranz zu Knoten zusammen."""

    def __init__(self, tol: float):
        self.tol = max(tol, 1e-9)
        self.cells: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        self.pts: List[Tuple[float, float]] = []

    def node(self, p: Tuple[float, float]) -> int:
        cx, cy = int(math.floor(p[0] / self.tol)), int(math.floor(p[1] / self.tol))
        best, bestd = None, None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for nid in self.cells.get((cx + dx, cy + dy), ()):
                    d = dist(self.pts[nid], p)
                    if d <= self.tol and (bestd is None or d < bestd):
                        best, bestd = nid, d
        if best is not None:
            return best
        nid = len(self.pts)
        self.pts.append(p)
        self.cells[(cx, cy)].append(nid)
        return nid


def _is_self_closed(seg: Segment, tol: float) -> bool:
    if isinstance(seg, Arc):
        return seg.is_circle
    if isinstance(seg, Ellipse):
        return abs(abs(seg.u1 - seg.u0) - 2 * math.pi) < 1e-9
    return seg.length() > tol * 2 and dist(seg.start, seg.end) <= tol


def build_contours(segments: Sequence[Segment], active: Iterable[int],
                   tol: float = 0.01, flat_tol: float = 0.01) -> List[Contour]:
    """Verkettet die aktiven Segmente zu Konturen."""
    active = [i for i in active]
    index = _PointIndex(tol)
    ends: Dict[int, Tuple[int, int]] = {}
    at_node: Dict[int, List[int]] = defaultdict(list)
    contours: List[Contour] = []
    chains: List[Tuple[List[Tuple[int, bool]], bool]] = []

    for i in active:
        seg = segments[i]
        if _is_self_closed(seg, tol):
            chains.append(([(i, False)], True))
            continue
        a = index.node(seg.start)
        b = index.node(seg.end)
        ends[i] = (a, b)
        at_node[a].append(i)
        at_node[b].append(i)

    visited: Set[int] = set()

    def take(node: int) -> Optional[Tuple[int, bool]]:
        for j in at_node[node]:
            if j not in visited:
                a, b = ends[j]
                visited.add(j)
                return (j, False) if a == node else (j, True)
        return None

    for i in active:
        if i not in ends or i in visited:
            continue
        visited.add(i)
        chain = [(i, False)]
        start_node, cur = ends[i]
        closed = False
        while True:
            if cur == start_node:
                closed = True
                break
            nxt = take(cur)
            if nxt is None:
                break
            chain.append(nxt)
            a, b = ends[nxt[0]]
            cur = a if nxt[1] else b
        if not closed:
            cur = start_node
            while True:
                prv = take(cur)
                if prv is None:
                    break
                j, starts_here = prv[0], not prv[1]
                # Das vorangestellte Segment muss im Knoten `cur` ENDEN.
                # Beginnt es dort, wird es umgekehrt durchlaufen.
                a, b = ends[j]
                chain.insert(0, (j, starts_here))
                cur = b if starts_here else a
        chains.append((chain, closed))

    for ci, (items, closed) in enumerate(chains):
        pts: List[Tuple[float, float]] = []
        for j, rev in items:
            fp = segments[j].flatten(flat_tol)
            if rev:
                fp = fp[::-1]
            if pts and dist(pts[-1], fp[0]) <= tol * 2:
                fp = fp[1:]
            pts.extend(fp)
        gap = 0.0
        if not closed and len(items) > 0:
            gap = dist(pts[0], pts[-1]) if pts else 0.0
        c = Contour(ci, items, closed, pts, gap=gap)
        if closed and len(pts) >= 3:
            poly = Polygon(pts)
            if not poly.is_valid:
                poly = make_valid(poly)
                if poly.geom_type != "Polygon":
                    polys = [g for g in getattr(poly, "geoms", []) if g.geom_type == "Polygon"]
                    poly = max(polys, key=lambda g: g.area) if polys else None
            c.polygon = poly
        contours.append(c)

    _assign_depth(contours)
    return contours


def _assign_depth(contours: List[Contour]) -> None:
    closed = [c for c in contours if c.polygon is not None and not c.polygon.is_empty]
    if not closed:
        return
    polys = [c.polygon for c in closed]
    tree = STRtree(polys)
    for c in contours:
        if not c.points:
            continue
        probe = SPoint(c.points[0])
        depth = 0
        own_area = c.polygon.area if c.polygon is not None else 0.0
        for k in tree.query(probe):
            other = closed[int(k)]
            if other is c:
                continue
            if other.polygon.area > own_area and other.polygon.contains(probe):
                depth += 1
        c.depth = depth


@dataclass
class DuplicateReport:
    duplicates: Set[int] = field(default_factory=set)   # exakt doppelte Segmente
    overlap_length: float = 0.0                          # Teilüberlappung kollinearer Linien
    overlap_pairs: int = 0


def find_duplicates(segments: Sequence[Segment], active: Iterable[int],
                    tol: float = 0.001) -> DuplicateReport:
    rep = DuplicateReport()
    seen: Dict[tuple, int] = {}
    q = lambda v: int(round(v / tol))

    lines: List[int] = []
    for i in active:
        s = segments[i]
        if isinstance(s, Arc) and s.is_circle:
            key = ("C", q(s.center[0]), q(s.center[1]), q(s.radius))
        else:
            samples = [s.point(t) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
            fw = tuple((q(x), q(y)) for x, y in samples)
            key = ("S", min(fw, fw[::-1]))
        if key in seen:
            rep.duplicates.add(i)
            continue
        seen[key] = i
        if isinstance(s, Line) and s.length() > tol:
            lines.append(i)

    # Kollineare Teilüberlappungen von Linien
    groups: Dict[tuple, List[Tuple[float, float]]] = defaultdict(list)
    for i in lines:
        s = segments[i]
        (x0, y0), (x1, y1) = s.p0, s.p1
        ang = math.atan2(y1 - y0, x1 - x0) % math.pi
        ux, uy = math.cos(ang), math.sin(ang)
        off = -uy * x0 + ux * y0
        a = ux * x0 + uy * y0
        b = ux * x1 + uy * y1
        groups[(round(ang, 6), q(off))].append((min(a, b), max(a, b)))
    for ivs in groups.values():
        if len(ivs) < 2:
            continue
        ivs.sort()
        total = sum(b - a for a, b in ivs)
        union = 0.0
        ca, cb = ivs[0]
        for a, b in ivs[1:]:
            if a < cb - tol:
                rep.overlap_pairs += 1
                cb = max(cb, b)
            else:
                union += cb - ca
                ca, cb = a, b
        union += cb - ca
        if total - union > tol:
            rep.overlap_length += total - union
    return rep


def part_outline(contours: Sequence[Contour], scale: float = 1.0):
    """Außenumriss des Teils (Vereinigung aller Außenkonturen) als shapely-Geometrie,
    skaliert auf reale mm. Gibt None zurück, wenn keine geschlossene Kontur existiert."""
    from shapely import affinity
    from shapely.ops import unary_union

    outer = [c.polygon for c in contours
             if c.closed and c.polygon is not None and c.depth == 0]
    if not outer:
        return None
    geom = unary_union(outer)
    if scale != 1.0:
        geom = affinity.scale(geom, xfact=scale, yfact=scale, origin=(0, 0))
    return geom
