import math

import pytest

from eve_xt.core.geometry import Arc, Bezier, Ellipse, Line
from tests.helpers import KAPPA


def test_line():
    assert Line((0, 0), (3, 4)).length() == pytest.approx(5.0, abs=1e-12)


def test_circle_and_arc():
    assert Arc((0, 0), 12.5, 0, 2 * math.pi).length() == pytest.approx(math.pi * 25, abs=1e-12)
    a = Arc((0, 0), 10, 0, -math.pi / 2)   # im Uhrzeigersinn
    assert a.length() == pytest.approx(5 * math.pi, abs=1e-12)
    assert a.end == pytest.approx((0, -10), abs=1e-12)


def test_ellipse_ramanujan_reference():
    # Umfang Ellipse a=2, b=1 (Referenzwert, hochgenau)
    e = Ellipse((0, 0), (2, 0), (0, 1))
    assert e.length() == pytest.approx(9.688448220547675, abs=1e-9)


def test_ellipse_quarter():
    e = Ellipse((0, 0), (2, 0), (0, 1), 0, math.pi / 2)
    assert e.length() == pytest.approx(9.688448220547675 / 4, abs=1e-9)


def test_bezier_straight_and_circle():
    b = Bezier([(0, 0), (1, 0), (2, 0), (3, 0)])
    assert b.length() == pytest.approx(3.0, abs=1e-10)
    r = 12.5
    k = KAPPA * r
    q = Bezier([(r, 0), (r, k), (k, r), (0, r)])
    # Bézier-Viertelkreis ist 0,027 % zu groß im Radius -> Länge minimal größer
    assert q.length() == pytest.approx(math.pi * r / 2, rel=3e-4)


def test_flatten_close_to_exact():
    a = Arc((0, 0), 50, 0.3, 2.0)
    pts = a.flatten(0.001)
    poly = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
    assert poly == pytest.approx(a.length(), rel=1e-4)
