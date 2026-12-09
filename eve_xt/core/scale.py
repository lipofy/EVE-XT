"""Maßstab: Normmaßstäbe, Text-Erkennung, Kalibrierung."""
from __future__ import annotations

import re
from typing import Iterable, List, Optional, Tuple

from .drawing import ScaleHint

# (Anzeige, Faktor = reale Länge / Zeichnungslänge)
STANDARD_SCALES: List[Tuple[str, float]] = [
    ("1:1", 1.0),
    ("2:1", 1 / 2),
    ("5:1", 1 / 5),
    ("10:1", 1 / 10),
    ("20:1", 1 / 20),
    ("1:2", 2.0),
    ("1:5", 5.0),
    ("1:10", 10.0),
    ("1:20", 20.0),
]

_SCALE_RE = re.compile(
    r"(?:\bM\b|Ma(?:ß|ss)stab|MST|Scale|SCALE|Maßst\.|Masst\.)\s*[\.:=]?\s*"
    r"(\d+(?:[.,]\d+)?)\s*:\s*(\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)


def scale_label(factor: float) -> str:
    """Faktor -> Maßstabsangabe nach Zeichnungsnorm (Zeichnung : Realität)."""
    for label, f in STANDARD_SCALES:
        if abs(f - factor) / f < 1e-9:
            return label
    if factor <= 0:
        return "?"
    if factor < 1:
        return f"{1 / factor:.4g}:1"
    return f"1:{factor:.4g}"


def factor_from_ratio(drawing: float, real: float) -> float:
    """'M drawing:real' -> Faktor real/drawing."""
    return real / drawing


def detect_from_texts(texts: Iterable[str]) -> List[ScaleHint]:
    hints: List[ScaleHint] = []
    seen = set()
    for t in texts:
        for m in _SCALE_RE.finditer(t or ""):
            a = float(m.group(1).replace(",", "."))
            b = float(m.group(2).replace(",", "."))
            if a <= 0 or b <= 0:
                continue
            f = factor_from_ratio(a, b)
            key = round(f, 9)
            if key in seen:
                continue
            seen.add(key)
            hints.append(ScaleHint(f, f"Text in der Zeichnung: „{m.group(0).strip()}“"))
    return hints


def snap_to_standard(factor: float, rel_tol: float = 0.005) -> Optional[Tuple[str, float]]:
    """Liegt ein kalibrierter Faktor nahe an einem Normmaßstab, diesen zurückgeben."""
    for label, f in STANDARD_SCALES:
        if abs(factor - f) / f <= rel_tol:
            return label, f
    return None
