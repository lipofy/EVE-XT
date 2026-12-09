"""Datenmodell einer importierten Zeichnung."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .geometry import Segment


@dataclass
class ScaleHint:
    """Ein Vorschlag für den Maßstab. factor = reale Länge / Zeichnungslänge."""
    factor: float
    reason: str
    confidence: str = "Vorschlag"  # "Sicher" | "Vorschlag"


@dataclass
class Drawing:
    path: str
    fmt: str                         # "DXF", "PDF", "AI", "EPS"
    segments: List[Segment] = field(default_factory=list)
    unit_name: str = "mm"            # Ursprungseinheit
    unit_known: bool = True          # False bei DXF $INSUNITS=0 oder PDF (Punkte)
    texts: List[str] = field(default_factory=list)
    # Beschriftung als Text (nicht als Kurven): (Text, x, y Grundlinie links, Höhe, Winkel °)
    # in Zeichnungseinheiten – wird nur angezeigt, nie geschnitten
    labels: List[tuple] = field(default_factory=list)
    scale_hints: List[ScaleHint] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    # Bei PDF/AI/EPS ist der Maßstab grundsätzlich nicht maschinenlesbar.
    scale_reliable: bool = True

    @property
    def layers(self) -> List[str]:
        seen = []
        for s in self.segments:
            if s.layer not in seen:
                seen.append(s.layer)
        return seen

    def extents(self) -> Optional[Tuple[float, float, float, float]]:
        xs, ys = [], []
        for s in self.segments:
            for p in s.flatten(0.1):
                xs.append(p[0])
                ys.append(p[1])
        if not xs:
            return None
        return min(xs), min(ys), max(xs), max(ys)
