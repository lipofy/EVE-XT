import math

import ezdxf
import pytest

from eve_xt.core.importers import load_drawing
from eve_xt.core.project import G_INNER, G_OUTER, Project


def _doc(units=4):
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = units
    return doc


def test_ronde_d25_bohrung_2_5(tmp_path):
    doc = _doc()
    msp = doc.modelspace()
    msp.add_circle((50, 50), 12.5)
    msp.add_circle((50, 50), 1.25)
    p = tmp_path / "ronde.dxf"
    doc.saveas(p)
    pr = Project(load_drawing(str(p)))
    st = {s.group.id: s for s in pr.stats()}
    assert st[G_OUTER].length == pytest.approx(math.pi * 25, abs=1e-9)
    assert st[G_INNER].length == pytest.approx(math.pi * 2.5, abs=1e-9)
    assert st[G_OUTER].pierces == 1 and st[G_INNER].pierces == 1
    assert pr.scale_confirmed


def test_slot_with_bulges_and_rectangle(tmp_path):
    doc = _doc()
    msp = doc.modelspace()
    # Langloch 40 x 10: zwei Geraden à 30 mm + zwei Halbkreise R5 (Bulge 1)
    msp.add_lwpolyline([(0, 0, 0, 0, 0), (30, 0, 0, 0, 1), (30, 10, 0, 0, 0), (0, 10, 0, 0, 1)],
                       format="xyseb", close=True)
    msp.add_lwpolyline([(-10, -10), (50, -10), (50, 20), (-10, 20)], close=True)
    p = tmp_path / "slot.dxf"
    doc.saveas(p)
    pr = Project(load_drawing(str(p)))
    st = {s.group.id: s for s in pr.stats()}
    assert st[G_INNER].length == pytest.approx(60 + 10 * math.pi, abs=1e-9)
    assert st[G_OUTER].length == pytest.approx(2 * 60 + 2 * 30, abs=1e-9)
    assert len([c for c in pr.contours if c.closed]) == 2


def test_lines_chain_to_closed_contour_any_order(tmp_path):
    doc = _doc()
    msp = doc.modelspace()
    # Quadrat aus 4 Linien in wirrer Reihenfolge/Richtung + kleiner Fangfehler
    msp.add_line((10, 0), (10, 10))
    msp.add_line((0, 0), (10.000004, 0))
    msp.add_line((0, 10), (0, 0))
    msp.add_line((0, 10), (10, 10))
    p = tmp_path / "sq.dxf"
    doc.saveas(p)
    pr = Project(load_drawing(str(p)))
    assert len(pr.contours) == 1 and pr.contours[0].closed
    assert pr.stats()[0].pierces == 1


def test_inch_units_and_scaled_block(tmp_path):
    doc = _doc(units=1)  # Zoll
    blk = doc.blocks.new("LOCH")
    blk.add_circle((0, 0), 0.5)  # Ø1 Zoll
    msp = doc.modelspace()
    msp.add_blockref("LOCH", (0, 0), dxfattribs={"xscale": 2, "yscale": 2})
    p = tmp_path / "inch.dxf"
    doc.saveas(p)
    d = load_drawing(str(p))
    assert d.unit_name == "Zoll"
    assert sum(s.length() for s in d.segments) == pytest.approx(math.pi * 2 * 25.4, abs=1e-9)


def test_nonuniform_block_becomes_ellipse(tmp_path):
    doc = _doc()
    blk = doc.blocks.new("K")
    blk.add_circle((0, 0), 1)
    doc.modelspace().add_blockref("K", (0, 0), dxfattribs={"xscale": 2, "yscale": 1})
    p = tmp_path / "ell.dxf"
    doc.saveas(p)
    d = load_drawing(str(p))
    assert sum(s.length() for s in d.segments) == pytest.approx(9.688448220547675, abs=1e-7)


def test_mirrored_arc_extrusion(tmp_path):
    doc = _doc()
    msp = doc.modelspace()
    msp.add_arc((0, 0), 10, 0, 90, dxfattribs={"extrusion": (0, 0, -1)})
    p = tmp_path / "mirr.dxf"
    doc.saveas(p)
    d = load_drawing(str(p))
    a = d.segments[0]
    assert a.length() == pytest.approx(5 * math.pi, abs=1e-12)
    assert a.start == pytest.approx((-10, 0), abs=1e-9)   # gespiegelt
    assert a.end == pytest.approx((0, 10), abs=1e-9)


def test_spline_length(tmp_path):
    doc = _doc()
    msp = doc.modelspace()
    # Spline exakt auf einer Geraden -> Länge bekannt
    msp.add_open_spline([(0, 0), (10, 0), (20, 0), (30, 0)], degree=3)
    p = tmp_path / "spl.dxf"
    doc.saveas(p)
    d = load_drawing(str(p))
    assert d.segments[0].length() == pytest.approx(30.0, abs=1e-8)


def test_duplicates_removed(tmp_path):
    doc = _doc()
    msp = doc.modelspace()
    msp.add_circle((0, 0), 5)
    msp.add_circle((0, 0), 5)
    msp.add_line((20, 0), (30, 0))
    msp.add_line((30, 0), (20, 0))
    p = tmp_path / "dup.dxf"
    doc.saveas(p)
    pr = Project(load_drawing(str(p)))
    assert len(pr.dups.duplicates) == 2
    total = sum(s.length for s in pr.stats())
    assert total == pytest.approx(10 * math.pi + 10, abs=1e-9)


def test_dashed_lines_ignored(tmp_path):
    doc = _doc()
    doc.linetypes.add("CENTER", pattern=[2.0, 1.25, -0.25, 0.25, -0.25])
    msp = doc.modelspace()
    msp.add_circle((0, 0), 5)
    msp.add_line((-8, 0), (8, 0), dxfattribs={"linetype": "CENTER"})
    p = tmp_path / "center.dxf"
    doc.saveas(p)
    pr = Project(load_drawing(str(p)))
    assert sum(s.length for s in pr.stats()) == pytest.approx(10 * math.pi, abs=1e-9)


def test_scale_text_hint(tmp_path):
    doc = _doc()
    msp = doc.modelspace()
    msp.add_circle((0, 0), 25)
    msp.add_text("Maßstab 2:1")
    p = tmp_path / "m21.dxf"
    doc.saveas(p)
    d = load_drawing(str(p))
    assert any(abs(h.factor - 0.5) < 1e-12 for h in d.scale_hints)


def test_dxf_text_becomes_label(tmp_path):
    import ezdxf
    from eve_xt.core.importers import load_drawing
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (100, 0), (100, 50), (0, 50)], close=True)
    msp.add_text("12 mm", dxfattribs={"height": 3.5, "insert": (10, 20)})
    f = tmp_path / "t.dxf"
    doc.saveas(f)
    d = load_drawing(str(f))
    assert d.labels and d.labels[0][0] == "12 mm"
    t, x, y, h, a = d.labels[0]
    assert (x, y, h) == (10, 20, 3.5)
    assert len(d.segments) == 4                      # Text wird nicht geschnitten


def test_deleted_labels_saved_in_project(tmp_path):
    import ezdxf
    from eve_xt.core.importers import load_drawing
    from eve_xt.core.project import Project
    doc = ezdxf.new()
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (100, 0), (100, 50), (0, 50)], close=True)
    m.add_text("Flansch 1:1", dxfattribs={"height": 5, "insert": (0, -15)})
    f = tmp_path / "t.dxf"
    doc.saveas(f)
    p = Project(load_drawing(str(f)))
    assert len(p.drawing.labels) == 1
    p.deleted_labels = {0}
    q = Project(load_drawing(str(f)))
    q.apply_dict(p.to_dict())
    assert q.deleted_labels == {0}
