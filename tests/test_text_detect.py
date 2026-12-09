"""Erkennung von Beschriftung, die als Kurven gezeichnet ist (nicht schneiden)."""
from eve_xt.core.drawing import Drawing
from eve_xt.core.geometry import Arc, Bezier, Line
from eve_xt.core.project import Project


def _rect(x0, y0, x1, y1):
    return [Line((x0, y0), (x1, y0)), Line((x1, y0), (x1, y1)),
            Line((x1, y1), (x0, y1)), Line((x0, y1), (x0, y0))]


def _blob(x, y, w, h, bulge=0.3):
    """Geschlossene Form aus 4 kubischen Bézierkurven (wie ein Buchstabe aus der Schrift)."""
    k = bulge
    p = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    out = []
    for a, b in zip(p, p[1:] + p[:1]):
        mx, my = (b[1] - a[1]) * k, -(b[0] - a[0]) * k
        c1 = (a[0] + (b[0] - a[0]) / 3 + mx, a[1] + (b[1] - a[1]) / 3 + my)
        c2 = (a[0] + 2 * (b[0] - a[0]) / 3 + mx, a[1] + 2 * (b[1] - a[1]) / 3 + my)
        out.append(Bezier([a, c1, c2, b]))
    return out


def _project(segs):
    p = Project(Drawing(path="t.dxf", fmt="DXF", segments=segs))
    return p


def test_text_row_is_detected_and_not_cut():
    segs = _rect(0, 0, 100, 60)
    text = []
    x = 10.0
    for w, h in ((1.0, 2.8), (1.9, 2.8), (2.8, 2.1), (2.8, 2.1)):   # „12mm“
        text += _blob(x, 40, w, h, bulge=0.1 + 0.05 * len(text) / 4)
        x += w + 0.5
    segs += text
    p = _project(segs)
    ids = set(range(4, len(segs)))
    assert p.text_segs == ids
    assert not (ids & set(p.active))
    assert ids <= set(p.ignored)                        # anklickbar
    p.forced |= ids                                     # „Doch schneiden“
    p.analyze()
    assert ids <= set(p.active)


def test_identical_small_shapes_are_not_text():
    segs = _rect(0, 0, 100, 60)
    for k in range(6):                                  # Lochbild aus gleichen Formen
        segs += _blob(10 + k * 4, 30, 2.5, 2.5)
    p = _project(segs)
    assert not p.text_segs


def test_small_rectangles_and_circles_are_not_text():
    segs = _rect(0, 0, 100, 60)
    segs += _rect(10, 30, 12, 33) + _rect(13, 30, 16, 32.5) + _rect(17, 30, 18.5, 33)
    for k in range(4):
        segs.append(Arc((40 + k * 4, 30), 1.0 + 0.2 * k, 0.0, 6.283185307179586))
    p = _project(segs)
    assert not p.text_segs


def test_large_letters_are_cut():
    segs = _rect(0, 0, 400, 200)
    x = 20.0
    for w in (20, 35, 50):
        segs += _blob(x, 50, w, 60)
        x += w + 10
    p = _project(segs)
    assert not p.text_segs


def test_detection_can_be_switched_off():
    segs = _rect(0, 0, 100, 60)
    x = 10.0
    for w, h in ((1.0, 2.8), (1.9, 2.8), (2.8, 2.1)):
        segs += _blob(x, 40, w, h)
        x += w + 0.5
    p = _project(segs)
    assert p.text_segs
    p.detect_text = False
    p.analyze()
    assert not p.text_segs and len(p.active) == len(segs)


def test_free_standing_contours_are_separate_parts():
    from eve_xt.core.project import G_OUTER
    segs = [Arc((7, 7.5), 3.07, 0.0, 6.283185307179586), Arc((31, 7.5), 3.07, 0.0, 6.283185307179586)]
    p = _project(segs)
    assert [p.role[c.index] for c in p.contours] == [G_OUTER, G_OUTER]
    assert p.parts_in_drawing == 2 and len(p.parts()) == 2
