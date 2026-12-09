import math

import pytest

from eve_xt.core.importers import load_drawing
from eve_xt.core.project import Project
from tests.helpers import MM, circle_ops, write_pdf


def test_pdf_rectangle_and_circle_in_mm(tmp_path):
    p = tmp_path / "t.pdf"
    # Koordinaten in mm, per CTM auf pt skaliert (prüft Transformationsmatrix)
    content = (f"q {MM} 0 0 {MM} 0 0 cm 0.1 w "
               "10 10 100 50 re S "
               + circle_ops(60, 35, 12.5) + "Q\n")
    write_pdf(str(p), content, text="M 1:1")
    d = load_drawing(str(p))
    assert not d.scale_reliable
    assert any(abs(h.factor - 1.0) < 1e-12 for h in d.scale_hints)
    pr = Project(d)
    total = sum(s.length for s in pr.stats())
    assert total == pytest.approx(300 + 25 * math.pi, rel=3e-4)
    kinds = sorted(c.kind for c in pr.contours)
    assert kinds == ["außen", "innen"]


def test_pdf_line_exact(tmp_path):
    p = tmp_path / "l.pdf"
    write_pdf(str(p), f"q {MM} 0 0 {MM} 0 0 cm 0 0 m 123.456 0 l S Q\n")
    d = load_drawing(str(p))
    assert sum(s.length() for s in d.segments) == pytest.approx(123.456, abs=1e-6)


def test_ai_with_pdf_content(tmp_path):
    p = tmp_path / "x.ai"
    write_pdf(str(p), f"q {MM} 0 0 {MM} 0 0 cm 0 0 m 10 0 l 10 10 l 0 10 l h S Q\n")
    d = load_drawing(str(p))
    assert d.fmt == "AI"
    assert sum(s.length() for s in d.segments) == pytest.approx(40, abs=1e-6)


def test_fill_only_file_is_cut(tmp_path):
    p = tmp_path / "f.pdf"
    write_pdf(str(p), f"q {MM} 0 0 {MM} 0 0 cm 0 0 m 10 0 l 10 10 l 0 10 l h f Q\n")
    pr = Project(load_drawing(str(p)))
    assert sum(s.length for s in pr.stats()) == pytest.approx(40, abs=1e-6)


def test_svg_mm_units_and_arcs(tmp_path):
    p = tmp_path / "t.svg"
    p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="100mm" '
                 'viewBox="0 0 200 100">'
                 '<rect x="10" y="10" width="100" height="50" fill="none" stroke="black"/>'
                 '<circle cx="60" cy="35" r="12.5" fill="none" stroke="black"/>'
                 '<text x="5" y="95">M 1:1</text></svg>')
    d = load_drawing(str(p))
    assert d.fmt == "SVG" and d.scale_reliable
    pr = Project(d)
    assert sum(s.length for s in pr.stats()) == pytest.approx(300 + 25 * math.pi, abs=1e-6)
    assert sorted(c.kind for c in pr.contours) == ["außen", "innen"]


def test_cad_extension_with_dxf_content(tmp_path):
    import ezdxf
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    doc.modelspace().add_circle((0, 0), 5)
    p = tmp_path / "teil.cad"
    doc.saveas(p)
    d = load_drawing(str(p))
    assert d.fmt.startswith("CAD") and sum(s.length() for s in d.segments) == pytest.approx(10 * math.pi)


def test_deleted_segments_excluded(tmp_path):
    p = tmp_path / "l.pdf"
    write_pdf(str(p), f"q {MM} 0 0 {MM} 0 0 cm 0 0 m 10 0 l S 0 5 m 10 5 l S Q\n")
    pr = Project(load_drawing(str(p)))
    pr.deleted.add(0)
    pr.analyze()
    assert sum(s.length for s in pr.stats()) == pytest.approx(10, abs=1e-6)
