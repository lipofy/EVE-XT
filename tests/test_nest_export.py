from shapely.geometry import Point, box

from eve_xt.core.nest_export import export, placed_rings
from eve_xt.core.nesting import nest


def test_export_all_formats(tmp_path):
    ring = box(0, 0, 20, 20).difference(Point(10, 10).buffer(4))
    r = nest(ring, 100, 60, 5, 5)
    rings = placed_rings(r, 5)
    assert len(rings) == 2 * r.count                     # Außenkontur + Loch je Teil
    for ext in ("dxf", "cad", "pdf", "eps", "ps"):
        f = tmp_path / f"b.{ext}"
        assert export(str(f), r, (100, 60), 5) == r.count
        assert f.stat().st_size > 200
    import ezdxf
    doc = ezdxf.readfile(str(tmp_path / "b.dxf"))
    assert len(doc.modelspace().query("LWPOLYLINE[layer=='TEILE']")) == len(rings)
    from eve_xt.core.importers import load_drawing as load
    d = load(str(tmp_path / "b.pdf"))
    assert d is not None
