"""Eigener Leser für Illustrator-/CorelDRAW-Zeichenbefehle und Kreiserkennung."""
import math

import pytest

from eve_xt.core.geometry import Arc, Ellipse, circle_from_ellipse
from eve_xt.core.importers import load_drawing
from eve_xt.core.importers.ps_native import NativeNotPossible, parse_paths
from eve_xt.core.project import Project
from eve_xt.core.shapes import identical_groups

PT = 25.4 / 72
K = 0.5522847498


def circle_ps(cx, cy, r, close=b"@c"):
    k = K * r
    return (f"{cx + r} {cy} m\n"
            f"{cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} c\n"
            f"{cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} c\n"
            f"{cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} c\n"
            f"{cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} c\n").encode() + close + b"\nS\n"


CORE = b"""%!PS-Adobe-3.0 EPSF-3.0
%%Creator: CorelDRAW 2020
%%BeginProlog
/@c { closepath } bind def
/x { 1 2 scale } def
%%EndProlog
%%EndSetup
@rax %Note: Object
[] 0 d
0 0 m
100 0 L
100 50 L
0 50 L
0 0 L
@c
S
"""


def test_corel_eps_native(tmp_path):
    data = CORE + circle_ps(25, 25, 10) + circle_ps(75, 25, 10)
    f = tmp_path / "t.eps"
    f.write_bytes(data)
    d = load_drawing(str(f))
    p = Project(d)
    p.analyze()
    total = sum(s.length for s in p.stats() if s.group.cut)
    # Rechteck 300 pt + 2 Kreise (Bézier-Näherung ~ 2*pi*10 pt)
    assert total == pytest.approx((300 + 2 * 2 * math.pi * 10) * PT, rel=3e-4)
    labels = {g.label: g.count for g in identical_groups(d.segments, p.contours, 1.0)}
    assert labels.get("Kreis Ø 7,057") == 2          # 20 pt = 7,056 mm (Bézier-Näherung)
    assert any(l.startswith("Rechteck 35,278 × 17,639") for l in labels)


def test_ai_native_with_layers_and_fill():
    data = b"""%AI5_BeginLayer
1 1 1 1 0 0 -1 43 42 41 Lb
(Kontur) Ln
[]0 d
0 0 m
72 0 L
72 72 L
0 72 L
s
(Text) Ln
10 10 m
20 10 l
20 20 l
f
%%EndSetup
"""
    d = parse_paths(b"%%EndSetup\n" + data, "AI")
    cut = [s for s in d.segments if not s.construction]
    fill = [s for s in d.segments if s.construction]
    assert len(cut) == 4 and len(fill) == 3
    assert {s.layer for s in cut} == {"Kontur · Kontur"}
    assert sum(s.length() for s in cut) == pytest.approx(4 * 25.4)


def test_transform_falls_back():
    with pytest.raises(NativeNotPossible):
        parse_paths(b"%%EndSetup\n2 2 scale\n0 0 m\n10 0 L\nS\n", "EPS")


def test_circular_ellipse_becomes_circle():
    e = Ellipse((5, 5), (3, 0), (0, 3))
    a = circle_from_ellipse(e)
    assert isinstance(a, Arc) and a.is_circle and a.radius == pytest.approx(3)
    assert a.length() == pytest.approx(e.length(), rel=1e-9)
    # gespiegelt (im Uhrzeigersinn) und Teilbogen
    b = circle_from_ellipse(Ellipse((0, 0), (2, 0), (0, -2), 0, math.pi / 2))
    assert b.sweep == pytest.approx(-math.pi / 2)
    assert b.point(1.0)[0] == pytest.approx(0) and b.point(1.0)[1] == pytest.approx(-2)
    assert circle_from_ellipse(Ellipse((0, 0), (3, 0), (0, 2))) is None
