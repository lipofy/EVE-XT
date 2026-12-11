"""Projekt: Zeichnung + Maßstab + Schnittgruppen + Auswertung."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Set

from shapely.geometry import Point

from .drawing import Drawing
from .geometry import Arc, Bezier, Ellipse, Line, Spline
from .shapes import fitted_circle
from .topology import (INNER, OPEN, OUTER, Contour, DuplicateReport, build_contours,
                       find_duplicates, part_outline)

G_OUTER = "aussen"
G_INNER = "innen"
G_SKIP = "skip"
G_MATERIAL = "material"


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
        CutGroup(G_MATERIAL, "Material (nicht schneiden)", "#8d6e63", cut=False),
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
        self.detect_text = True                  # Beschriftung (Schrift als Kurven) nicht schneiden
        self.text_segs: Set[int] = set()         # automatisch als Beschriftung erkannt
        self.groups: List[CutGroup] = default_groups()
        self.assignment: Dict[int, str] = {}     # manuelle Zuweisung Segment -> Gruppe
        self.parts_in_drawing = 1
        self.deleted: Set[int] = set()           # mit dem Werkzeug „Löschen“ entfernt
        self.deleted_labels: Set[int] = set()    # gelöschte Beschriftungen (Text aus der Datei)
        self.forced: Set[int] = set()            # ausgeblendete Elemente, die doch geschnitten werden
        self.plate_sizes: List[tuple] = []       # Plattenformate (B, H) zum Erkennen der Materialkontur
        self.ignored: List[int] = []             # ausgeblendet (Hilfslinie/Fläche), aber anklickbar
        self.ign_contours: List[Contour] = []
        self.ign_seg_contour: Dict[int, int] = {}
        self.role: Dict[int, str] = {}           # Kontur -> G_OUTER / G_INNER / G_MATERIAL
        self.material_size: Optional[tuple] = None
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
        if self.ignore_construction and s.construction and i not in self.forced:
            return False
        if i in self.text_segs and i not in self.forced:
            return False
        return True

    def analyze(self) -> None:
        self.text_segs = set()
        self._analyze()
        if self.detect_text:
            found = self._detect_text()
            if found - self.forced:
                self.text_segs = found
                self._analyze()

    def _analyze(self) -> None:
        self.__dict__.pop("_view_ext", None)
        self.__dict__.pop("_ext_cache", None)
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
        # ausgeblendete Elemente (Hilfslinien, nur gefüllte Flächen): anklickbar, nicht geschnitten
        self.ignored = [i for i in range(len(segs)) if i not in self.deleted and not self.is_enabled(i)
                        and self.layer_enabled.get(segs[i].layer, True) and segs[i].length() >= 1e-6]
        self.ign_contours = build_contours(segs, self.ignored, tol=self.snap_tol) if self.ignored else []
        self.ign_seg_contour = {i: c.index for c in self.ign_contours for i in c.segment_ids}
        self.assign_roles()

    # ------------------------------------------------------------ Beschriftung
    TEXT_MAX_MM = 15.0      # größere Zeichen gelten als gewollte Schnittkontur (z.B. Schilder)

    def _detect_text(self) -> Set[int]:
        """Beschriftung erkennen, die als Kurven gezeichnet ist (z.B. „12mm“ in DXF).

        Merkmale: kleine Konturen (keine Kreise), die wie Buchstaben in einer Zeile stehen –
        ähnliche Höhe, gleiche Zeilenlage, eng nebeneinander. Mindestens 3 Zeichen, oder 2,
        wenn beide aus Kurven bestehen. Reihen aus lauter gleichen Formen (Lochbilder,
        Schlitze) zählen nicht als Schrift.
        """
        segs = self.drawing.segments
        f = self.scale_factor
        cand = []
        for c in self.contours:
            if not c.segment_ids or not c.points:
                continue
            pts = [p for i in c.segment_ids for p in segs[i].flatten(0.01)]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            b = (min(xs), min(ys), max(xs), max(ys))
            w, h = b[2] - b[0], b[3] - b[1]
            size = max(w, h) * f
            if size > self.TEXT_MAX_MM or size < 0.3:
                continue
            items = [segs[i] for i in c.segment_ids]
            if any(isinstance(x, (Arc, Ellipse)) for x in items) and \
                    all(isinstance(x, (Arc, Ellipse, Line)) for x in items) and len(items) <= 4:
                continue                                 # Kreis, Bogen, Langloch, Ellipse
            if not any(isinstance(x, Line) for x in items) and fitted_circle(pts, 0.01):
                continue                                 # als Kurven gezeichneter Kreis
            label = (len(items), tuple(sorted(type(x).__name__ for x in items)))
            curvy = all(isinstance(segs[i], (Bezier, Spline)) for i in c.segment_ids)
            glyph = curvy or len(c.segment_ids) >= 6          # Schrift: Kurven oder viele Stücke
            cand.append(dict(c=c, b=b, w=w, h=h, curvy=curvy, glyph=glyph, label=label))
        if len(cand) < 2:
            return set()
        # Löcher in Buchstaben (o, e, 0, 8 …) gehören zum umgebenden Zeichen
        chars, holes = [], {}
        for k, a in enumerate(cand):
            owner = None
            for m, o in enumerate(cand):
                if m != k and o["c"].polygon is not None and o["w"] * o["h"] > a["w"] * a["h"] \
                        and o["c"].polygon.contains(Point(a["c"].points[0])):
                    owner = m
                    break
            if owner is None:
                chars.append(k)
            else:
                holes.setdefault(owner, []).append(k)
        parent = {k: k for k in chars}

        def find(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        for x, i in enumerate(chars):
            a = cand[i]
            for j in chars[x + 1:]:
                o = cand[j]
                hmin, hmax = min(a["h"], o["h"]), max(a["h"], o["h"])
                if hmin <= 0 or hmax / hmin > 2.5:
                    continue
                vover = min(a["b"][3], o["b"][3]) - max(a["b"][1], o["b"][1])
                if vover < 0.5 * hmin:
                    continue
                gap = max(a["b"][0], o["b"][0]) - min(a["b"][2], o["b"][2])   # <0 = Überlappung
                if gap > 0.9 * hmax or gap < -0.3 * min(a["w"], o["w"]):
                    continue
                parent[find(i)] = find(j)
        clusters: Dict[int, List[int]] = {}
        for k in chars:
            clusters.setdefault(find(k), []).append(k)
        out: Set[int] = set()
        for members in clusters.values():
            n = len(members)
            if n < 2 or (n == 2 and not all(cand[k]["curvy"] for k in members)):
                continue
            shapes = {(cand[k]["label"], round(cand[k]["w"] * f, 1), round(cand[k]["h"] * f, 1))
                      for k in members}
            if len(shapes) == 1:
                continue                                 # lauter gleiche Formen = Lochbild
            if sum(cand[k]["glyph"] for k in members) * 2 < n:
                continue                                 # überwiegend einfache Formen (Rechtecke …)
            for k in members:
                for m in [k] + holes.get(k, []):
                    out.update(cand[m]["c"].segment_ids)
        return out

    def ignore_reason(self, i: int) -> str:
        s = self.drawing.segments[i]
        if i in self.text_segs:
            return "Beschriftung (automatisch erkannt)"
        if s.construction:
            return "Hilfslinie / nur Fläche"
        return "ausgeblendet"

    # ------------------------------------------------------------ Rollen
    def _contour_group_manual(self, c: Contour) -> Optional[str]:
        """Manuelle Zuweisung, wenn alle Elemente der Kontur derselben Gruppe zugewiesen sind."""
        gids = {self.assignment.get(i) for i in c.segment_ids}
        if len(gids) == 1:
            g = gids.pop()
            if g and self.group(g):
                return g
        return None

    def _is_plate_rect(self, c: Contour) -> bool:
        if not (c.closed and c.polygon is not None and self.plate_sizes):
            return False
        poly = c.polygon
        minx, miny, maxx, maxy = poly.bounds
        if abs(poly.area - (maxx - minx) * (maxy - miny)) > 1e-4 * max(poly.area, 1e-9):
            return False                                   # kein achsparalleles Rechteck
        w, h = (maxx - minx) * self.scale_factor, (maxy - miny) * self.scale_factor
        return any((abs(w - pw) <= 0.5 and abs(h - ph) <= 0.5) or (abs(w - ph) <= 0.5 and abs(h - pw) <= 0.5)
                   for pw, ph in self.plate_sizes)

    def assign_roles(self) -> None:
        """Materialkontur, Außenkontur(en) und Innenkonturen bestimmen.

        - Materialkontur: von Hand festgelegt oder automatisch, wenn ein umschließendes Rechteck
          genau einem Plattenformat entspricht (und etwas enthält). Wird nicht geschnitten.
        - Außenkontur: die größte(n) Kontur(en) auf oberster Ebene (Anzahl = Teile in der
          Zeichnung). Ist eine Außenkontur von Hand festgelegt, gilt nur diese.
        - Alles andere: Innenkonturen.
        """
        cs = self.contours
        manual = {c.index: self._contour_group_manual(c) for c in cs}
        material = {c.index for c in cs if manual[c.index] == G_MATERIAL}
        if not material:
            for c in cs:
                if c.depth == 0 and manual[c.index] is None and self._is_plate_rect(c):
                    inside = [o for o in cs if o is not c and o.points
                              and c.polygon.contains(Point(o.points[0]))]
                    if inside:
                        material.add(c.index)
        mats = [cs[i] for i in material if cs[i].polygon is not None]
        self.material_size = None
        if mats:
            b = max(mats, key=lambda c: c.polygon.area).polygon.bounds
            self.material_size = ((b[2] - b[0]) * self.scale_factor, (b[3] - b[1]) * self.scale_factor)

        def eff_depth(c: Contour) -> int:
            if not mats or not c.points:
                return c.depth
            pt = Point(c.points[0])
            return c.depth - sum(1 for m in mats if m is not c and m.polygon.contains(pt))

        self.role = {}
        top = []
        for c in cs:
            if c.index in material:
                self.role[c.index] = G_MATERIAL
            elif c.closed and eff_depth(c) == 0:
                top.append(c)
            else:
                self.role[c.index] = G_INNER
        # Jede freistehende geschlossene Kontur ist ein eigenes Teil (= Außenkontur).
        # Ist von Hand eine Außenkontur festgelegt, gelten die übrigen als Innenkonturen.
        manual_outer = any(g == G_OUTER for g in manual.values())
        top.sort(key=lambda c: -(c.polygon.area if c.polygon is not None else 0.0))
        for c in top:
            self.role[c.index] = G_INNER if manual_outer else G_OUTER
        self._top = [c.index for c in top]
        self.parts_in_drawing = max(len(self.part_contours()), 1)

    def small_contours(self, limit_mm: float = 3.0) -> List[int]:
        """Sehr kleine geschlossene Konturen (oft Beschriftung als Kurven)."""
        out = []
        for c in self.contours:
            if c.closed and c.polygon is not None and self.role.get(c.index) != G_MATERIAL:
                b = c.polygon.bounds
                if max(b[2] - b[0], b[3] - b[1]) * self.scale_factor < limit_mm:
                    out.append(c.index)
        return out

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
        return self.role.get(ci, G_INNER)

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
        if self.text_segs:
            n = len({self.ign_seg_contour.get(i, i) for i in self.text_segs if i not in self.forced})
            if n:
                w.append(f"{n} Zeichen Beschriftung erkannt – werden nicht geschnitten "
                         "(Rechtsklick → „Doch schneiden“).")
        if self.dups.overlap_length > 0:
            w.append(f"Überlappende Linien: {self.dups.overlap_length * self.scale_factor:.2f} mm "
                     "werden doppelt gezählt – bitte Zeichnung prüfen.")
        open_c = [c for c in self.contours if not c.closed]
        if open_c:
            gaps = max(c.gap for c in open_c) * self.scale_factor
            w.append(f"{len(open_c)} offene Kontur(en) (größter Spalt {gaps:.3f} mm). "
                     "Offene Linien werden mitgezählt, aber nicht fürs Nesting genutzt.")
        small = self.small_contours()
        if len(small) >= 4:
            w.append(f"{len(small)} sehr kleine Konturen (unter 3 mm) – evtl. Beschriftung oder Text. "
                     "Falls nicht zu schneiden: markieren und löschen.")
        if not self.scale_confirmed:
            w.insert(0, "MASSSTAB NICHT BESTÄTIGT – bitte prüfen (Außenmaß!) und bestätigen.")
        return w

    def _seg_bounds(self):
        """Begrenzungsrahmen je Element (einmal berechnet, Zeichnungseinheiten)."""
        bb = self.__dict__.get("_bb")
        if bb is None or len(bb) != len(self.drawing.segments):
            bb = []
            for s in self.drawing.segments:
                pts = s.flatten(0.05)
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                bb.append((min(xs), min(ys), max(xs), max(ys)) if pts else None)
            self.__dict__["_bb"] = bb
        return bb

    def _raw_extents(self, ids):
        bb = self._seg_bounds()
        boxes = [bb[i] for i in ids if bb[i] is not None]
        if not boxes:
            return None
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))

    def extents(self, only_active: bool = True):
        """Außenmaß in mm. only_active: nur geschnittene Teile, ohne Materialkontur."""
        key = ("ext", only_active, len(self.active), len(self.deleted))
        cache = self.__dict__.setdefault("_ext_cache", {})
        if key not in cache:
            if only_active:
                ids = [i for i in self.active if self.role.get(self.seg_contour.get(i, -1)) != G_MATERIAL]
            else:
                ids = range(len(self.drawing.segments))
            cache[key] = self._raw_extents(ids)
        e = cache[key]
        if e is None:
            return None
        f = self.scale_factor
        return e[0] * f, e[1] * f, e[2] * f, e[3] * f

    def view_extents(self):
        """Rahmen aller sichtbaren (nicht gelöschten) Elemente in Zeichnungseinheiten –
        Grundlage für den Nullpunkt der Lineale (oben links = 0/0)."""
        e = self.__dict__.get("_view_ext")
        if e is None:
            segs = self.drawing.segments
            ids = [i for i in range(len(segs)) if i not in self.deleted
                   and self.layer_enabled.get(segs[i].layer, True)]
            e = self._raw_extents(ids) or self._raw_extents(range(len(segs))) or (0, 0, 100, 100)
            self.__dict__["_view_ext"] = e
        return e

    def part_contours(self) -> List[Contour]:
        """Außenkonturen der Einzelteile: jede freistehende, geschnittene Kontur (ohne
        Materialkontur). Sind Außenkonturen von Hand festgelegt, nur diese."""
        cs = [c for c in self.contours if c.closed and c.polygon is not None]
        manual = [c for c in cs if self._contour_group_manual(c) == G_OUTER]
        if manual:
            return manual
        top = set(getattr(self, "_top", []))
        out = []
        for c in cs:
            if c.index not in top or self._contour_group_manual(c) in (G_INNER, G_MATERIAL, G_SKIP):
                continue
            g = self.group(self._contour_group_manual(c) or self.role.get(c.index, G_INNER))
            if g is None or g.cut:
                out.append(c)
        return out

    def group_of_contour(self, c: Contour) -> str:
        return self._contour_group_manual(c) or self.role.get(c.index, G_INNER)

    def parts(self) -> list:
        """Einzelteile als Flächen in mm (für die Anordnung auf der Platte)."""
        from shapely import affinity
        out = []
        for c in self.part_contours():
            g = c.polygon
            if self.scale_factor != 1.0:
                g = affinity.scale(g, xfact=self.scale_factor, yfact=self.scale_factor, origin=(0, 0))
            out.append(g)
        return out

    def outline(self):
        """Alle Einzelteile zusammen (wie in der Zeichnung liegend)."""
        parts = self.parts()
        if not parts:
            return None
        from shapely.ops import unary_union
        return unary_union(parts)

    # ------------------------------------------------------------ Speichern
    def to_dict(self) -> dict:
        return dict(
            scale_factor=self.scale_factor, scale_confirmed=self.scale_confirmed,
            layer_enabled=self.layer_enabled, ignore_construction=self.ignore_construction,
            remove_duplicates=self.remove_duplicates, detect_text=self.detect_text,
            groups=[asdict(g) for g in self.groups],
            assignment={str(k): v for k, v in self.assignment.items()},
            parts_in_drawing=self.parts_in_drawing, deleted=sorted(self.deleted),
            forced=sorted(self.forced), deleted_labels=sorted(self.deleted_labels),
            segment_count=len(self.drawing.segments), label_count=len(self.drawing.labels),
        )

    def apply_dict(self, d: dict) -> None:
        self.scale_factor = d.get("scale_factor", 1.0)
        self.scale_confirmed = d.get("scale_confirmed", False)
        self.layer_enabled.update(d.get("layer_enabled", {}))
        self.ignore_construction = d.get("ignore_construction", True)
        self.remove_duplicates = d.get("remove_duplicates", True)
        self.detect_text = d.get("detect_text", True)
        if d.get("groups"):
            self.groups = [CutGroup(**g) for g in d["groups"]]
            if not self.group(G_MATERIAL):
                self.groups.append(default_groups()[3])
        if d.get("segment_count") == len(self.drawing.segments):
            self.assignment = {int(k): v for k, v in d.get("assignment", {}).items()}
            self.deleted = set(d.get("deleted", []))
            self.forced = set(d.get("forced", []))
        if d.get("label_count") == len(self.drawing.labels):
            self.deleted_labels = set(d.get("deleted_labels", []))
        self.parts_in_drawing = d.get("parts_in_drawing", 1)
        self.analyze()
