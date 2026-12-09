from shapely.geometry import Point, box

from shapely import affinity

from eve_xt.core.nesting import _layout, gap_hint, nest


def _circle(d):
    return Point(0, 0).buffer(d / 2, quad_segs=64)


def test_ronde_d25_grid_matches_excel_54():
    r = nest(_circle(25), 300, 200, margin=5, gap=5, offsets=())
    assert r.count == 54  # entspricht dem Wert in der Excel


def test_ronde_d25_staggered_beats_grid():
    r = nest(_circle(25), 300, 200, margin=5, gap=5)
    # Reihenversatz: 63, Spaltenversatz (senkrechte Reihen) passt hier besser: 66
    assert r.count == 66
    assert r.strategy.startswith("Versatz")


def test_rectangles_use_rotation():
    # 70 x 30 auf 100 x 220 ohne Rand/Abstand: 0° -> 1*7=7, 90° -> 3*3=9
    r = nest(box(0, 0, 70, 30), 100, 220, margin=0, gap=0)
    assert r.count == 9 and r.rotation == 90


def test_positions_do_not_overlap():
    shape = _circle(25)
    r = nest(shape, 300, 200, margin=5, gap=5)
    from shapely import affinity
    placed = [affinity.translate(r.shape, x, y) for x, y in r.positions]
    for i in range(len(placed)):
        for j in range(i + 1, len(placed)):
            assert placed[i].distance(placed[j]) >= 5 - 1e-6
    for g in placed:
        minx, miny, maxx, maxy = g.bounds
        assert minx >= -1e-9 and miny >= -1e-9 and maxx <= 290 + 1e-9 and maxy <= 190 + 1e-9


def test_part_too_big():
    assert nest(box(0, 0, 400, 10), 300, 200).count == 0


def test_row_offset_has_no_rounding_gap():
    # 3 × 1/3 ergibt rechnerisch 0,999999… – die Reihe darf trotzdem bei 0 beginnen
    pos = _layout(10, 10, 100, 100, 12, 8, 1 / 3)
    starts = {}
    for x, y in pos:
        starts[y] = min(starts.get(y, x), x)
    assert all(s < 11 for s in starts.values())
    assert starts[3 * 8] == 0


def test_slanted_part_is_straightened():
    diamond = affinity.rotate(box(0, 0, 40, 40), 45)
    r = nest(diamond, 1000, 500, margin=5, gap=5)
    assert abs(r.rotation % 90 - 45) < 0.5
    assert r.count == 22 * 11


def test_gap_hint_finds_smaller_gap():
    r = nest(box(0, 0, 98, 98), 1000, 500, margin=0, gap=5)
    assert r.count == 9 * 4
    assert gap_hint(box(0, 0, 98, 98), 1000, 500, 0, 5, r.count) == (2.5, 9 * 5)
