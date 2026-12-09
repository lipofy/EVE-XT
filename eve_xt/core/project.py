"""Projekt: Zeichnung + Maßstab + Schnittgruppen + Auswertung."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Set

from .drawing import Drawing
from .topology import (INNER, OPEN, OUTER, Contour, DuplicateReport, build_contours,
                       find_duplicates, part_outline)

G_OUTER = "aussen"
G_INNER = "innen"
G_SKIP = "skip"


@dataclass
class CutGroup:
    id: str
    name: str
    color: str
    param_id: Optional[str] = None      # None = Hauptmaterial der Kalkulation
    speed_override: Optional[float] = None
    cut: bool = True                    # False = wird nicht geschnitten


def default_groups() -> List[CutGroup]:
    return [
        CutGroup(G_OUTER, "Außenkontur", "#1f77b4"),
        CutGroup(G_INNER, "Innenkonturen", "#2ca02c"),
        CutGroup(G_SKIP, "Nicht schneiden", "#9e9e9e", cut=False),
    ]


GROUP_COLORS = ["#d62728", "#9467bd", "#ff7f0e", "#8c564b", "#e377c2", "#17becf", "#bcbd22"]


@dataclass
class GroupStats:
    group: CutGroup
    length: float = 0.0          # reale mm, ganze Zeichnung
    pierces: int = 0
    contours: int = 0
    segments: int = 0


class Project:
    def __init__(self, drawing: Drawing, snap_tol: float = 0.01):
        self.drawing = drawing
        self.snap_tol = snap_tol
        self.scale_factor = 1.0
        self.scale_confirmed = drawing.scale_reliable and drawing.unit_known
        self.layer_enabled: Dict[str, bool] = {l: True for l in drawing.layers}
        self.ignore_construction = True
        self.remove_duplicates = True
        self.groups: List[CutGroup] = default_groups()
        self.assignment: Dict[int, str] = {}     # manuelle Zuweisung Segment -> Gruppe
        self.parts_in_drawing = 1
        self.deleted: Set[int] = set()           # mit dem Werkzeug „Löschen“ entfernt
        self.contours: List[Contour] = []
        self.dups = DuplicateReport()
        self.active: List[int] = []
        self.seg_contour: Dict[int, int] = {}
        self.analyze()

    # ------------------------------------------------------------ Analyse
    def is_enabled(self, i: int) -> bool:
        if i in self.deleted:
            return False
        s = self.drawing.segments[i]
        if not self.layer_enabled.get(s.layer, True):
            return False
        if self.ignore_construction and s.construction:
            return False
        return True

    def analyze(self) -> None:
        segs = self.drawing.segments
        enabled = [i for i in range(len(segs)) if self.is_enabled(i)]
        self.dups = find_duplicates(segs, enabled)
        dup = self.dups.duplicates if self.remove_duplicates else set()
        tiny = {i for i in enabled if segs[i].length() < 1e-6}
        self.active = [i for i in enabled if i not in dup and i not in tiny]
        self.contours = build_contours(segs, self.active, tol=self.snap_tol)
        self.seg_contour = {}
        for c in self.contours:
            for i in c.segment_ids:
                self.seg_contour[i] = c.index

    # ------------------------------------------------------------ Gruppen
    def group(self, gid: str) -> Optional[CutGroup]:
        for g in self.groups:
            if g.id == gid:
                return g
        return None

    def group_of(self, i: int) -> str:
        if i in self.assignment and self.group(self.assignment[i]):
            return self.assignment[i]
        ci = self.seg_contour.get(i)
        if ci is None:
            return G_SKIP
        return G_INNER if self.contours[ci].kind == INNER else G_OUTER

    def assign(self, seg_ids, gid: str) -> None:
        for i in seg_ids:
            self.assignment[i] = gid

    def reset_assignment(self) -> None:
        self.assignment.clear()

    def stats(self) -> List[GroupStats]:
        res = {g.id: GroupStats(g) for g in self.groups}
        touched: Dict[str, Set[int]] = {g.id: set() for g in self.groups}
        for i in self.active:
            gid = self.group_of(i)
            st = res.get(gid)
            if st is None:
                continue
            st.length += self.drawing.segments[i].length() * self.scale_factor
            st.segments += 1
            ci = self.seg_contour.get(i)
            if ci is not None:
                touched[gid].add(ci)
        for gid, cs in touched.items():
            res[gid].contours = len(cs)
            res[gid].pierces = len(cs)
        return [res[g.id] for g in self.groups]

    # ------------------------------------------------------------ Kennzahlen
    def length_of(self, seg_ids) -> float:
        return sum(self.drawing.segments[i].length() for i in seg_ids) * self.scale_factor

    def warnings(self) -> List[str]:
        w = list(self.drawing.warnings)
        if self.dups.duplicates:
            act = "entfernt" if self.remove_duplicates else "NICHT entfernt"
            L = sum(self.drawing.segments[i].length() for i in self.dups.duplicates) * self.scale_factor
            w.append(f"{len(self.dups.duplicates)} doppelte Elemente ({L:.2f} mm) {act}.")
        if self.dups.overlap_length > 0:
            w.append(f"Überlappende Linien: {self.dups.overlap_length * self.scale_factor:.2f} mm "
                     "werden doppelt gezählt – bitte Zeichnung prüfen.")
        open_c = [c for c in self.contours if not c.closed]
        if open_c:
            gaps = max(c.gap for c in open_c) * self.scale_factor
            w.append(f"{len(open_c)} offene Kontur(en) (größter Spalt {gaps:.3f} mm). "
                     "Offene Linien werden mitgezählt, aber nicht fürs Nesting genutzt.")
        small = [c for c in self.contours if c.closed and c.polygon is not None
                 and max(c.polygon.bounds[2] - c.polygon.bounds[0],
                         c.polygon.bounds[3] - c.polygon.bounds[1]) * self.scale_factor < 3.0]
        if len(small) >= 4:
            w.append(f"{len(small)} sehr kleine Konturen (unter 3 mm) – evtl. Beschriftung oder Text. "
                     "Falls nicht zu schneiden: mit dem Löschen-Werkzeug anklicken.")
        if not self.scale_confirmed:
            w.insert(0, "MASSSTAB NICHT BESTÄTIGT – bitte prüfen (Außenmaß!) und bestätigen.")
        return w

    def extents(self, only_active: bool = True):
        ids = self.active if only_active else range(len(self.drawing.segments))
        xs, ys = [], []
        for i in ids:
            for p in self.drawing.segments[i].flatten(0.05):
                xs.append(p[0])
                ys.append(p[1])
        if not xs:
            return None
        f = self.scale_factor
        return min(xs) * f, min(ys) * f, max(xs) * f, max(ys) * f

    def outline(self):
        cut_contours = []
        for c in self.contours:
            if any(self.group(self.group_of(i)).cut for i in c.segment_ids):
                cut_contours.append(c)
        return part_outline(cut_contours, self.scale_factor)

    # ------------------------------------------------------------ Speichern
    def to_dict(self) -> dict:
        return dict(
            scale_factor=self.scale_factor, scale_confirmed=self.scale_confirmed,
            layer_enabled=self.layer_enabled, ignore_construction=self.ignore_construction,
            remove_duplicates=self.remove_duplicates,
            groups=[asdict(g) for g in self.groups],
            assignment={str(k): v for k, v in self.assignment.items()},
            parts_in_drawing=self.parts_in_drawing, deleted=sorted(self.deleted),
            segment_count=len(self.drawing.segments),
        )

    def apply_dict(self, d: dict) -> None:
        self.scale_factor = d.get("scale_factor", 1.0)
        self.scale_confirmed = d.get("scale_confirmed", False)
        self.layer_enabled.update(d.get("layer_enabled", {}))
        self.ignore_construction = d.get("ignore_construction", True)
        self.remove_duplicates = d.get("remove_duplicates", True)
        if d.get("groups"):
            self.groups = [CutGroup(**g) for g in d["groups"]]
        if d.get("segment_count") == len(self.drawing.segments):
            self.assignment = {int(k): v for k, v in d.get("assignment", {}).items()}
            self.deleted = set(d.get("deleted", []))
        self.parts_in_drawing = d.get("parts_in_drawing", 1)
        self.analyze()
