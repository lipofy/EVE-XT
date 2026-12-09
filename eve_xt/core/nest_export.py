"""Export der Plattenbelegung (Schachtelung) als DXF/CAD, PDF, EPS und PS – Maßstab 1:1 in mm."""
from __future__ import annotations

import os
from typing import List, Tuple

from shapely import affinity

Ring = List[Tuple[float, float]]
EXPORT_FILTER = ("DXF (*.dxf);;PDF (*.pdf);;EPS (*.eps);;PostScript (*.ps);;CAD (DXF-Inhalt) (*.cad)")
PT = 72 / 25.4          # mm -> Punkt


def placed_rings(res, margin: float) -> List[Ring]:
    """Alle Konturen (außen + Löcher) aller platzierten Teile in Plattenkoordinaten."""
    rings: List[Ring] = []
    if res is None or res.shape is None:
        return rings
    for shape, positions in [(res.shape, res.positions)] + list(res.extra):
        polys = [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon"]
        for x, y in positions:
            for p in polys:
                q = affinity.translate(p, margin + x, margin + y)
                rings.append(list(q.exterior.coords))
                rings += [list(i.coords) for i in q.interiors]
    return rings


def export(path: str, res, plate: Tuple[float, float], margin: float) -> int:
    """Schreibt die Belegung; gibt die Zahl der Teile zurück."""
    W, H = plate
    rings = placed_rings(res, margin)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".dxf", ".cad"):
        _dxf(path, rings, W, H)
    elif ext == ".pdf":
        _pdf(path, rings, W, H)
    elif ext in (".eps", ".ps"):
        _ps(path, rings, W, H, eps=ext == ".eps")
    else:
        raise ValueError(f"Unbekanntes Format: {ext}")
    return res.count if res else 0


def _dxf(path, rings, W, H):
    import ezdxf
    doc = ezdxf.new("R2010", setup=False)
    doc.units = ezdxf.units.MM
    doc.layers.add("PLATTE", color=8)
    doc.layers.add("TEILE", color=5)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H)], close=True, dxfattribs={"layer": "PLATTE"})
    for r in rings:
        msp.add_lwpolyline(r[:-1] if r[0] == r[-1] else r, close=True, dxfattribs={"layer": "TEILE"})
    doc.saveas(path)


def _ops(rings, W, H) -> List[str]:
    """Pfadbefehle in Punkt (PDF und PostScript nutzen dieselbe Geometrie)."""
    f = lambda v: f"{v * PT:.3f}"
    out = ["0.5 0.5 0.5 RG", "0.3 w", f"0 0 {f(W)} {f(H)} re S", "0 0 0.8 RG", "0.1 w"]
    for r in rings:
        out.append(f"{f(r[0][0])} {f(r[0][1])} m " + " ".join(f"{f(x)} {f(y)} l" for x, y in r[1:]) + " h S")
    return out


def _pdf(path, rings, W, H):
    content = "\n".join(_ops(rings, W, H)).encode("ascii")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W * PT:.3f} {H * PT:.3f}] "
            f"/Contents 4 0 R >>".encode("ascii"),
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream"]
    data, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(data))
        data += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    data += b"".join(b"%010d 00000 n \n" % o for o in offs)
    data += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    with open(path, "wb") as fh:
        fh.write(data)


def _ps(path, rings, W, H, eps):
    w, h = W * PT, H * PT
    head = ["%!PS-Adobe-3.0 EPSF-3.0" if eps else "%!PS-Adobe-3.0",
            f"%%BoundingBox: 0 0 {int(w + 0.999)} {int(h + 0.999)}",
            f"%%HiResBoundingBox: 0 0 {w:.3f} {h:.3f}", "%%Creator: Schneiden-Kalkulation", "%%EndComments"]
    if not eps:
        head.append(f"<< /PageSize [{w:.3f} {h:.3f}] >> setpagedevice")
    # PDF-Operatoren auf PostScript abbilden
    head += ["/RG { setrgbcolor } def", "/w { setlinewidth } def", "/m { newpath moveto } def",
             "/l { lineto } def", "/h { closepath } def", "/S { stroke } def",
             "/re { 4 dict begin /hh exch def /ww exch def /yy exch def /xx exch def "
             "newpath xx yy moveto ww 0 rlineto 0 hh rlineto ww neg 0 rlineto closepath end } def"]
    with open(path, "w", encoding="ascii") as fh:
        fh.write("\n".join(head + _ops(rings, W, H) + ["showpage", "%%EOF", ""]))
