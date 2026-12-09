"""Hilfen zum Erzeugen von Testdateien mit bekannten Sollwerten."""
from __future__ import annotations

import math

MM = 72.0 / 25.4   # mm -> pt

# Kappa für Kreis aus 4 kubischen Béziers
KAPPA = 4 * (math.sqrt(2) - 1) / 3


def circle_ops(cx: float, cy: float, r: float) -> str:
    k = KAPPA * r
    return (f"{cx + r} {cy} m "
            f"{cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} c "
            f"{cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} c "
            f"{cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} c "
            f"{cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} c S\n")


def write_pdf(path: str, content: str, text: str | None = None,
              width_pt: float = 595, height_pt: float = 842) -> None:
    """Minimal-PDF mit einem Content-Stream schreiben."""
    stream = content
    if text:
        stream += f"BT /F1 10 Tf 20 20 Td ({text}) Tj ET\n"
    data = stream.encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width_pt} {height_pt}] "
         f"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>").encode(),
        b"<< /Length " + str(len(data)).encode() + b" >>\nstream\n" + data + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").encode()
    with open(path, "wb") as fh:
        fh.write(out)
