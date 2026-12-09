"""DXF-Import über ezdxf. Liefert exakte Geometrie in mm (Zeichnungseinheit)."""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import List, Optional

import ezdxf
from ezdxf import recover

from ..drawing import Drawing, ScaleHint
from ..geometry import Arc, Ellipse, Line, Segment, Spline
from ..scale import detect_from_texts

# $INSUNITS -> (Name, Faktor nach mm)
INSUNITS = {
    1: ("Zoll", 25.4), 2: ("Fuß", 304.8), 3: ("Meile", 1609344.0),
    4: ("mm", 1.0), 5: ("cm", 10.0), 6: ("m", 1000.0), 7: ("km", 1e6),
    8: ("Mikrozoll", 25.4e-6), 9: ("mil", 0.0254), 10: ("Yard", 914.4),
    11: ("Ångström", 1e-7), 12: ("Nanometer", 1e-6), 13: ("Mikrometer", 1e-3),
    14: ("dm", 100.0),
}

_CONTINUOUS = {"", "CONTINUOUS", "BYBLOCK", "DURCHGEHEND", "AUSGEZOGEN", "SOLID"}
_SKIP_TYPES = {"HATCH", "SOLID", "TRACE", "POINT", "VIEWPORT", "IMAGE", "WIPEOUT",
               "ATTDEF", "ATTRIB", "LEADER", "MLEADER", "MULTILEADER", "TOLERANCE",
               "3DFACE", "MESH", "REGION", "3DSOLID", "BODY", "RAY", "XLINE",
               "OLE2FRAME", "SHAPE"}
_MAX_DEPTH = 16


class _Ctx:
    def __init__(self, doc, factor: float):
        self.doc = doc
        self.f = factor
        self.segments: List[Segment] = []
        self.texts: List[str] = []
        self.labels: list = []
        self.hints: List[ScaleHint] = []
        self.skipped: Counter = Counter()
        self.layer_cache = {}

    def layer_props(self, name: str):
        if name not in self.layer_cache:
            color, lt, visible = 7, "CONTINUOUS", True
            try:
                layer = self.doc.layers.get(name)
                color = abs(layer.dxf.color)
                lt = layer.dxf.linetype
                visible = layer.is_on() and not layer.is_frozen()
            except Exception:
                pass
            self.layer_cache[name] = (color, lt, visible)
        return self.layer_cache[name]


def _meta(ctx: _Ctx, e, layer_override: Optional[str]) -> dict:
    layer = e.dxf.get("layer", "0")
    if layer == "0" and layer_override:
        layer = layer_override
    lcolor, llt, _ = ctx.layer_props(layer)
    color = e.dxf.get("color", 256)
    if color in (0, 256):
        color = lcolor
    lt = e.dxf.get("linetype", "BYLAYER")
    if lt.upper() == "BYLAYER":
        lt = llt
    construction = lt.upper() not in _CONTINUOUS
    return dict(layer=layer, color=color, linetype=lt, source=e.dxftype(),
                construction=construction)


def _p(ctx: _Ctx, v) -> tuple:
    return (v[0] * ctx.f, v[1] * ctx.f)


def _handle(ctx: _Ctx, e, depth: int = 0, layer_override: Optional[str] = None):
    t = e.dxftype()
    try:
        if t == "LINE":
            ctx.segments.append(Line(_p(ctx, e.dxf.start), _p(ctx, e.dxf.end),
                                     **_meta(ctx, e, layer_override)))
        elif t == "CIRCLE":
            c = e.ocs().to_wcs(e.dxf.center)
            ctx.segments.append(Arc(_p(ctx, c), e.dxf.radius * ctx.f, 0.0, 2 * math.pi,
                                    **_meta(ctx, e, layer_override)))
        elif t == "ARC":
            c = e.ocs().to_wcs(e.dxf.center)
            sp = e.start_point
            sweep_deg = (e.dxf.end_angle - e.dxf.start_angle) % 360.0
            if sweep_deg < 1e-12:
                sweep_deg = 360.0
            sign = 1.0 if e.dxf.extrusion[2] >= 0 else -1.0
            a0 = math.atan2(sp[1] - c[1], sp[0] - c[0])
            ctx.segments.append(Arc(_p(ctx, c), e.dxf.radius * ctx.f, a0,
                                    sign * math.radians(sweep_deg),
                                    **_meta(ctx, e, layer_override)))
        elif t == "ELLIPSE":
            ce = e.construction_tool()
            u0, u1 = ce.start_param, ce.end_param
            if u1 <= u0 + 1e-12:
                u1 += 2 * math.pi
            ctx.segments.append(Ellipse(_p(ctx, ce.center), _p(ctx, ce.major_axis),
                                        _p(ctx, ce.minor_axis), u0, u1,
                                        **_meta(ctx, e, layer_override)))
        elif t == "SPLINE":
            bs = e.construction_tool()
            if ctx.f != 1.0:
                from ezdxf.math import Matrix44
                bs = bs.transform(Matrix44.scale(ctx.f, ctx.f, ctx.f))
            ctx.segments.append(Spline(bs, **_meta(ctx, e, layer_override)))
        elif t in ("LWPOLYLINE", "POLYLINE"):
            if t == "POLYLINE" and (e.is_poly_face_mesh or e.is_polygon_mesh):
                ctx.skipped[t + " (Netz)"] += 1
                return
            lay = e.dxf.get("layer", "0")
            if lay == "0" and layer_override:
                lay = layer_override
            for sub in e.virtual_entities():
                # Linientyp/Farbe der Polylinie übernehmen
                for key in ("color", "linetype"):
                    if e.dxf.hasattr(key):
                        sub.dxf.set(key, e.dxf.get(key))
                _handle(ctx, sub, depth + 1, lay)
        elif t in ("INSERT",):
            if depth > _MAX_DEPTH:
                return
            lay = e.dxf.get("layer", "0")
            if lay == "0" and layer_override:
                lay = layer_override
            for vi in e.multi_insert():
                for sub in vi.virtual_entities():
                    _handle(ctx, sub, depth + 1, lay)
        elif t in ("TEXT", "MTEXT"):
            try:
                txt = e.plain_text() if t == "MTEXT" else e.plain_text()
                ctx.texts.append(txt)
                if t == "MTEXT":
                    h = e.dxf.get("char_height", 2.5)
                    rot = e.get_rotation() if hasattr(e, "get_rotation") else e.dxf.get("rotation", 0.0)
                    ins = e.dxf.insert
                    # MTEXT-Bezugspunkt meist oben links: Grundlinie der 1. Zeile darunter
                    base = (ins[0], ins[1] - h)
                else:
                    h = e.dxf.get("height", 2.5)
                    rot = e.dxf.get("rotation", 0.0)
                    base = e.dxf.insert
                if txt.strip():
                    x, y = _p(ctx, base)
                    ctx.labels.append((txt.strip(), x, y, h * ctx.f, rot))
            except Exception:
                pass
        elif t == "DIMENSION":
            _dimension_hint(ctx, e)
        else:
            ctx.skipped[t] += 1
    except Exception as exc:  # defekte Einzelobjekte überspringen
        ctx.skipped[f"{t} (fehlerhaft: {exc.__class__.__name__})"] += 1


def _dimension_hint(ctx: _Ctx, e):
    text = (e.dxf.get("text", "") or "").strip()
    try:
        meas = e.get_measurement()
    except Exception:
        return
    if not isinstance(meas, (int, float)) or meas <= 0:
        return
    if text in ("", "<>"):
        # Ohne Textüberschreibung: Maßstab über DIMLFAC (Längenfaktor) erkennbar
        try:
            dimlfac = float(e.override().get("dimlfac", 1.0))
        except Exception:
            dimlfac = 1.0
        if abs(dimlfac - 1.0) > 1e-9 and dimlfac > 0:
            ctx.hints.append(ScaleHint(dimlfac / ctx.f,
                                       f"Bemaßungs-Längenfaktor DIMLFAC = {dimlfac:g}"))
        return
    # Angezeigten Zahlwert aus Text holen (z.B. "Ø25", "25,0")
    m = re.search(r"(\d+(?:[.,]\d+)?)", text.replace("<>", ""))
    if not m:
        return
    shown = float(m.group(1).replace(",", "."))
    if shown <= 0:
        return
    meas_mm = meas * ctx.f
    factor = shown / meas_mm
    if abs(factor - 1.0) > 1e-3:
        ctx.hints.append(ScaleHint(factor, f"Bemaßung zeigt {shown:g}, gemessen {meas_mm:.3f} mm"))


def load_dxf(path: str) -> Drawing:
    try:
        doc = ezdxf.readfile(path)
    except ezdxf.DXFStructureError:
        doc, _auditor = recover.readfile(path)
    insunits = doc.header.get("$INSUNITS", 0)
    d = Drawing(path=path, fmt="DXF")
    if insunits in INSUNITS:
        name, factor = INSUNITS[insunits]
        d.unit_name, d.unit_known = name, True
    else:
        factor = 1.0
        measurement = doc.header.get("$MEASUREMENT", 1)
        if measurement == 0:
            d.unit_name, d.unit_known = "unbekannt (Datei: imperial) – mm angenommen", False
        else:
            d.unit_name, d.unit_known = "unbekannt – mm angenommen", False
        d.warnings.append("Einheit in der DXF nicht angegeben ($INSUNITS = 0). "
                          "Es wird mm angenommen – bitte Außenmaß prüfen.")
    ctx = _Ctx(doc, factor)
    for e in doc.modelspace():
        _handle(ctx, e)
    d.segments = ctx.segments
    d.texts = ctx.texts
    d.labels = ctx.labels
    d.scale_hints = ctx.hints + detect_from_texts(ctx.texts)
    hidden = {name for name, (_, _, vis) in ctx.layer_cache.items() if not vis}
    for s in d.segments:
        if s.layer in hidden:
            s.construction = True
    if hidden:
        d.warnings.append("Ausgeblendete/gefrorene Layer werden standardmäßig nicht geschnitten: "
                          + ", ".join(sorted(hidden)))
    if ctx.skipped:
        d.warnings.append("Nicht geschnittene Objekte ignoriert: "
                          + ", ".join(f"{k} × {v}" for k, v in ctx.skipped.most_common()))
    d.scale_reliable = True
    return d
