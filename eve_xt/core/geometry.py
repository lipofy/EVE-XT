"""Geometrie-Grundtypen mit exakter Längenberechnung.

Alle Koordinaten sind in Millimetern der *Zeichnung* (nach Einheitenumrechnung,
vor Maßstab). Der Maßstab wird erst bei Längen/Flächen multipliziert.

Genauigkeit:
- Linie, Kreis, Kreisbogen: analytisch exakt.
- Ellipse, Bézier, Spline: adaptive Gauß-Legendre-Integration der
  Bogenlänge, Ziel-Toleranz 1e-7 mm je Element.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

Point = Tuple[float, float]

# 10-Punkt Gauß-Legendre (Stützstellen auf [-1, 1])
_GL_X = (
    -0.9739065285171717, -0.8650633666889845, -0.6794095682990244,
    -0.4333953941292472, -0.1488743389816312, 0.1488743389816312,
    0.4333953941292472, 0.6794095682990244, 0.8650633666889845,
    0.9739065285171717,
)
_GL_W = (
    0.0666713443086881, 0.1494513491505806, 0.2190863625159820,
    0.2692667193099963, 0.2955242247147529, 0.2955242247147529,
    0.2692667193099963, 0.2190863625159820, 0.1494513491505806,
    0.0666713443086881,
)


def _gl(f: Callable[[float], float], a: float, b: float) -> float:
    h = (b - a) / 2.0
    m = (a + b) / 2.0
    return h * sum(w * f(m + h * x) for x, w in zip(_GL_X, _GL_W))


def integrate(f: Callable[[float], float], a: float, b: float,
              tol: float = 1e-9, depth: int = 0) -> float:
    """Adaptive Gauß-Legendre-Integration."""
    whole = _gl(f, a, b)
    m = (a + b) / 2.0
    left = _gl(f, a, m)
    right = _gl(f, m, b)
    if depth >= 18 or abs(left + right - whole) <= tol:
        return left + right
    return (integrate(f, a, m, tol / 2.0, depth + 1)
            + integrate(f, m, b, tol / 2.0, depth + 1))


def _de(x: float, d: int = 3) -> str:
    """Zahl mit Dezimalkomma für Anzeigetexte."""
    return f"{x:.{d}f}".replace(".", ",")


def dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


@dataclass
class Segment:
    """Basisklasse. Unterklassen implementieren point(t) für t in [0, 1]."""
    layer: str = field(default="0", kw_only=True)
    color: int = field(default=7, kw_only=True)        # ACI oder 7
    linetype: str = field(default="CONTINUOUS", kw_only=True)
    source: str = field(default="", kw_only=True)      # z.B. "LINE", "ARC", "PDF-Pfad"
    construction: bool = field(default=False, kw_only=True)  # Hilfs-/Strichlinie

    kind = "Segment"

    # --- abstrakt -------------------------------------------------------
    def point(self, t: float) -> Point:
        raise NotImplementedError

    def length(self) -> float:
        raise NotImplementedError

    def flatten(self, tol: float = 0.01) -> List[Point]:
        raise NotImplementedError

    def transformed(self, fn: Callable[[Point], Point]) -> "Segment":
        raise NotImplementedError

    # --- gemeinsam ------------------------------------------------------
    @property
    def start(self) -> Point:
        return self.point(0.0)

    @property
    def end(self) -> Point:
        return self.point(1.0)

    def describe(self) -> str:
        return self.kind

    def _meta(self) -> dict:
        return dict(layer=self.layer, color=self.color, linetype=self.linetype,
                    source=self.source, construction=self.construction)


@dataclass
class Line(Segment):
    p0: Point = (0.0, 0.0)
    p1: Point = (0.0, 0.0)
    kind = "Linie"

    def point(self, t: float) -> Point:
        return (self.p0[0] + (self.p1[0] - self.p0[0]) * t,
                self.p0[1] + (self.p1[1] - self.p0[1]) * t)

    def length(self) -> float:
        return dist(self.p0, self.p1)

    def flatten(self, tol: float = 0.01) -> List[Point]:
        return [self.p0, self.p1]

    def transformed(self, fn):
        return Line(fn(self.p0), fn(self.p1), **self._meta())


@dataclass
class Arc(Segment):
    """Kreisbogen. sweep > 0 = gegen den Uhrzeigersinn, < 0 = im Uhrzeigersinn.
    Ein Vollkreis hat |sweep| = 2*pi."""
    center: Point = (0.0, 0.0)
    radius: float = 1.0
    start_angle: float = 0.0   # Radiant
    sweep: float = 2 * math.pi  # Radiant, vorzeichenbehaftet
    kind = "Kreisbogen"

    @property
    def is_circle(self) -> bool:
        return abs(abs(self.sweep) - 2 * math.pi) < 1e-9

    def point(self, t: float) -> Point:
        a = self.start_angle + self.sweep * t
        return (self.center[0] + self.radius * math.cos(a),
                self.center[1] + self.radius * math.sin(a))

    def length(self) -> float:
        return abs(self.sweep) * self.radius

    def flatten(self, tol: float = 0.01) -> List[Point]:
        r = max(self.radius, 1e-12)
        if tol >= r:
            n = 8
        else:
            step = 2 * math.acos(max(-1.0, min(1.0, 1 - tol / r)))
            n = max(4, int(math.ceil(abs(self.sweep) / max(step, 1e-6))))
        n = min(n, 20000)
        return [self.point(i / n) for i in range(n + 1)]

    def describe(self) -> str:
        if self.is_circle:
            return f"Kreis Ø {_de(2 * self.radius)}"
        return f"Kreisbogen R {_de(self.radius)}, {_de(math.degrees(abs(self.sweep)), 3)}°"

    def transformed(self, fn):
        # Nur für Ähnlichkeitstransformationen (Verschiebung, Drehung,
        # gleichmäßige Skalierung, Spiegelung) gültig.
        c = fn(self.center)
        p0 = fn(self.point(0.0))
        pm = fn(self.point(0.5))
        r = dist(c, p0)
        a0 = math.atan2(p0[1] - c[1], p0[0] - c[0])
        am = math.atan2(pm[1] - c[1], pm[0] - c[0])
        # Richtung prüfen (Spiegelung kehrt um)
        d = (am - a0) % (2 * math.pi)
        half = abs(self.sweep) / 2
        ccw = abs(d - half) < abs((2 * math.pi - d) - half)
        sweep = abs(self.sweep) if ccw else -abs(self.sweep)
        return Arc(c, r, a0, sweep, **self._meta())


@dataclass
class Ellipse(Segment):
    """Ellipse(nbogen): P(u) = c + cos(u)*major + sin(u)*minor, u in [u0, u1]."""
    center: Point = (0.0, 0.0)
    major: Point = (1.0, 0.0)
    minor: Point = (0.0, 0.5)
    u0: float = 0.0
    u1: float = 2 * math.pi
    kind = "Ellipse"

    def _p(self, u: float) -> Point:
        c, s = math.cos(u), math.sin(u)
        return (self.center[0] + c * self.major[0] + s * self.minor[0],
                self.center[1] + c * self.major[1] + s * self.minor[1])

    def point(self, t: float) -> Point:
        return self._p(self.u0 + (self.u1 - self.u0) * t)

    def _speed(self, u: float) -> float:
        s, c = math.sin(u), math.cos(u)
        return math.hypot(-s * self.major[0] + c * self.minor[0],
                          -s * self.major[1] + c * self.minor[1])

    def length(self) -> float:
        # In Viertel aufteilen für gute Konvergenz
        a, b = self.u0, self.u1
        n = max(1, int(math.ceil(abs(b - a) / (math.pi / 4))))
        total = 0.0
        for i in range(n):
            ua = a + (b - a) * i / n
            ub = a + (b - a) * (i + 1) / n
            total += integrate(self._speed, ua, ub, 1e-10)
        return abs(total)

    def flatten(self, tol: float = 0.01) -> List[Point]:
        ra = math.hypot(*self.major)
        n = Arc(radius=max(ra, 1e-9), sweep=self.u1 - self.u0).flatten(tol)
        k = len(n) - 1
        return [self.point(i / k) for i in range(k + 1)]

    def describe(self) -> str:
        a = math.hypot(*self.major)
        b = math.hypot(*self.minor)
        return f"Ellipse {_de(2 * a)} × {_de(2 * b)}"

    def transformed(self, fn):
        c = fn(self.center)
        o = fn((0.0, 0.0))
        def vec(v):
            p = fn(v)
            return (p[0] - o[0], p[1] - o[1])
        return Ellipse(c, vec(self.major), vec(self.minor), self.u0, self.u1,
                       **self._meta())


@dataclass
class Bezier(Segment):
    """Bézierkurve beliebigen Grades (in der Praxis quadratisch/kubisch)."""
    ctrl: Sequence[Point] = ()
    kind = "Bézierkurve"

    def point(self, t: float) -> Point:
        pts = list(self.ctrl)
        while len(pts) > 1:
            pts = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1])
                   for a, b in zip(pts, pts[1:])]
        return pts[0]

    def _deriv(self, t: float) -> float:
        n = len(self.ctrl) - 1
        d = [(n * (b[0] - a[0]), n * (b[1] - a[1]))
             for a, b in zip(self.ctrl, self.ctrl[1:])]
        while len(d) > 1:
            d = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1])
                 for a, b in zip(d, d[1:])]
        return math.hypot(*d[0])

    def length(self) -> float:
        if len(self.ctrl) < 2:
            return 0.0
        cached = self.__dict__.get("_len")
        if cached is None:
            cached = self.__dict__["_len"] = integrate(self._deriv, 0.0, 1.0, 1e-10)
        return cached

    def flatten(self, tol: float = 0.01) -> List[Point]:
        poly = sum(dist(a, b) for a, b in zip(self.ctrl, self.ctrl[1:]))
        n = max(4, min(5000, int(math.ceil(math.sqrt(poly / max(tol, 1e-6)) * 2))))
        return [self.point(i / n) for i in range(n + 1)]

    def transformed(self, fn):
        return Bezier([fn(p) for p in self.ctrl], **self._meta())


@dataclass
class Spline(Segment):
    """B-Spline/NURBS (aus DXF). Hält ein ezdxf-BSpline-Objekt (2D genutzt)."""
    bspline: object = None
    kind = "Spline"

    def _pt(self, u: float) -> Point:
        v = self.bspline.point(u)
        return (v.x, v.y)

    def point(self, t: float) -> Point:
        return self._pt(t * self.bspline.max_t)

    def _speed(self, u: float) -> float:
        _, d1 = self.bspline.derivative(u, 1)
        return math.hypot(d1.x, d1.y)

    def length(self) -> float:
        cached = self.__dict__.get("_len")
        if cached is not None:
            return cached
        bs = self.bspline
        knots = sorted(set(k for k in bs.knots() if 0.0 <= k <= bs.max_t))
        if len(knots) < 2:
            knots = [0.0, bs.max_t]
        total = 0.0
        for a, b in zip(knots, knots[1:]):
            if b - a > 1e-14:
                total += integrate(self._speed, a, b, 1e-10)
        self.__dict__["_len"] = total
        return total

    def flatten(self, tol: float = 0.01) -> List[Point]:
        pts = [(v.x, v.y) for v in self.bspline.flattening(tol, segments=8)]
        return pts if len(pts) >= 2 else [self.start, self.end]

    def transformed(self, fn):
        # Für allgemeine Transformationen über Kontrollpunkte (affin exakt).
        from ezdxf.math import BSpline, Vec3
        cps = [Vec3(*fn((p.x, p.y)), 0) for p in self.bspline.control_points]
        w = self.bspline.weights() if self.bspline.is_rational else None
        bs = BSpline(cps, order=self.bspline.order, knots=self.bspline.knots(),
                     weights=w)
        return Spline(bs, **self._meta())


def polyline_length(pts: Sequence[Point]) -> float:
    return sum(dist(a, b) for a, b in zip(pts, pts[1:]))


def bbox(points: Sequence[Point]) -> Optional[Tuple[float, float, float, float]]:
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def circle_from_ellipse(e: "Ellipse") -> Optional["Arc"]:
    """Kreisförmige Ellipse (gleiche Halbachsen, rechtwinklig) als exakten Kreisbogen zurückgeben."""
    a = math.hypot(*e.major)
    b = math.hypot(*e.minor)
    if a <= 0 or abs(a - b) > 1e-6 * a:
        return None
    if abs(e.major[0] * e.minor[0] + e.major[1] * e.minor[1]) > 1e-6 * a * b:
        return None
    orient = 1.0 if (e.major[0] * e.minor[1] - e.major[1] * e.minor[0]) > 0 else -1.0
    p0 = e.point(0.0)
    start = math.atan2(p0[1] - e.center[1], p0[0] - e.center[0])
    sweep = (e.u1 - e.u0) * orient
    if abs(abs(sweep) - 2 * math.pi) < 1e-9:
        sweep = math.copysign(2 * math.pi, sweep)
    return Arc(e.center, (a + b) / 2, start, sweep, layer=e.layer, color=e.color,
               linetype=e.linetype, source=e.source, construction=e.construction)
