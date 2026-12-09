import math

import ezdxf
import pytest

from eve_xt.core.importers import load_drawing
from eve_xt.core.project import Project
from eve_xt.core.shapes import identical_groups


def test_identical_and_labels(tmp_path):
    p = "beispiele/flansch_100x50.dxf"
    pr = Project(load_drawing(p))
    groups = identical_groups(pr.drawing.segments, pr.contours, 1.0)
    by = {g.label: g for g in groups}
    assert by["Kreis Ø 5,500"].count == 4
    assert by["Kreis Ø 5,500"].length_total == pytest.approx(4 * math.pi * 5.5, abs=1e-9)
    assert by["Kreis Ø 20,000"].count == 1
    assert "Langloch 16,000 × 8,000" in by
    assert sum(g.count for g in groups) == 7


def test_rectangle_label(tmp_path):
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    for dx in (0, 50):
        m.add_lwpolyline([(dx, 0), (dx + 40, 0), (dx + 40, 20), (dx, 20)], close=True)
    f = tmp_path / "r.dxf"
    doc.saveas(f)
    pr = Project(load_drawing(str(f)))
    g = identical_groups(pr.drawing.segments, pr.contours, 1.0)
    assert len(g) == 1 and g[0].count == 2 and g[0].label == "Rechteck 40,000 × 20,000"
