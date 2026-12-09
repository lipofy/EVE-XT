"""Eigener Leser für Illustrator- und CorelDRAW-Zeichenbefehle (ohne Ghostscript).

Unterstützt
- AI-Dateien, deren Zeichnung nur in den Illustrator-Privatdaten steckt (z.B. AI-Export aus
  CorelDRAW: die PDF-Seite ist leer),
- alte AI-Dateien (reines PostScript, Illustrator 3–8),
- EPS/PS aus Illustrator und CorelDRAW.

Gelesen werden nur die Pfadbefehle:
  m (Startpunkt), l/L (Linie), c/C (Kurve), v/V, y/Y (Kurve, verkürzt),
  h bzw. @c (schließen), Malbefehle S/s (Kontur), F/f (Fläche), B/b (beides), N/n (nichts).
Koordinaten sind Punkt (1/72 Zoll). Enthält die Datei Transformationen (concat, scale …)
außerhalb des Vorspanns, wird abgebrochen – dann übernimmt Ghostscript.
"""
from __future__ import annotations

import re
import zlib
from collections import Counter
from typing import List, Optional, Tuple

from ..drawing import Drawing
from ..geometry import Bezier, Line, Segment, dist
from ..scale import detect_from_texts

PT_TO_MM = 25.4 / 72.0

_TOKEN = re.compile(rb"\((?:\\.|[^\\)])*\)|\[[^\]]*\]|[^\s\[\]()]+")
_NUM = re.compile(rb"^[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?$")
_TRANSFORM = re.compile(rb"(?m)(?:^|\s)(concat|translate|scale|rotate|setmatrix)\s")

PAINT = {b"S": (True, False, False), b"s": (True, False, True),
         b"F": (False, True, False), b"f": (False, True, True),
         b"B": (True, True, False), b"b": (True, True, True),
         b"N": (False, False, False), b"n": (False, False, True)}


class NativeNotPossible(Exception):
    """Datei lässt sich nicht sicher selbst lesen – Ghostscript verwenden."""


def ai_private_data(path: str) -> Optional[bytes]:
    """Illustrator-Privatdaten aus einer PDF-basierten AI-Datei holen (ggf. entpacken)."""
    try:
        from pdfminer.pdfdocument import PDFDocument
        from pdfminer.pdfpage import PDFPage
        from pdfminer.pdfparser import PDFParser
        from pdfminer.pdftypes import resolve1
    except ImportError:
        return None
    with open(path, "rb") as fh:
        doc = PDFDocument(PDFParser(fh))
        page = next(PDFPage.create_pages(doc), None)
        if page is None or "PieceInfo" not in page.attrs:
            return None
        try:
            priv = resolve1(resolve1(resolve1(page.attrs["PieceInfo"])["Illustrator"])["Private"])
        except (KeyError, TypeError):
            return None
        keys = sorted((k for k in priv if k.startswith("AIPrivateData")), key=lambda k: int(k[13:]))
        if not keys:
            return None
        data = b"".join(resolve1(priv[k]).get_data() for k in keys)
    marker = b"%AI12_CompressedData"
    i = data.find(marker)
    if i >= 0:
        try:
            data = data[:i] + zlib.decompressobj().decompress(data[i + len(marker):])
        except zlib.error:
            raise NativeNotPossible("komprimierte Illustrator-Daten")
    if b"ZStandard" in data[:4000] or b"%AI24_ZStandard_Data" in data:
        raise NativeNotPossible("neues Illustrator-Format (ZStandard)")
    return data


def _body(data: bytes) -> bytes:
    """Nur den Zeichnungsteil (nach dem Vorspann) zurückgeben."""
    for mark in (b"%%EndSetup", b"%%EndProlog"):
        i = data.find(mark)
        if i >= 0:
            return data[i + len(mark):]
    return data


def _strip_data_blocks(body: bytes) -> bytes:
    """Eingebettete Bilder/Binärdaten und Vorschaubilder entfernen."""
    body = re.sub(rb"%%BeginData:.*?%%EndData", b"", body, flags=re.S)
    body = re.sub(rb"%%BeginBinary:.*?%%EndBinary", b"", body, flags=re.S)
    body = re.sub(rb"%AI5_BeginRaster.*?%AI5_EndRaster", b"", body, flags=re.S)
    body = re.sub(rb"%%BeginDocument:.*?%%EndDocument", b"", body, flags=re.S)
    return body


def parse_paths(data: bytes, fmt: str, path: str = "") -> Drawing:
    body = _strip_data_blocks(_body(data))
    # Transformationen im Zeichnungsteil -> Koordinaten wären nicht mehr absolut
    if _TRANSFORM.search(re.sub(rb"%[^\n\r]*", b"", body)):
        raise NativeNotPossible("Transformationen in der Datei")
    k = PT_TO_MM
    d = Drawing(path=path, fmt=fmt, unit_name="pt (1/72 Zoll)", unit_known=True)
    d.scale_reliable = False
    stack: List[float] = []
    cur: Optional[Tuple[float, float]] = None
    start: Optional[Tuple[float, float]] = None
    pending: List[Segment] = []
    layer = "Ebene"
    last_str = ""
    dashed = False
    in_text = False
    texts: List[str] = []
    fill_only = 0
    counts: Counter = Counter()

    def P(x, y):
        return (x * k, y * k)

    def close():
        nonlocal cur
        if cur is not None and start is not None and dist(cur, start) > 1e-9:
            pending.append(Line(cur, start))
        cur = start

    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(b"%"):
            if line.startswith(b"%AI5_BeginLayer"):
                layer = "Ebene"
            continue
        if b"%" in line and b"(" not in line:
            line = line.split(b"%", 1)[0]
        for tok in _TOKEN.findall(line):
            if _NUM.match(tok):
                stack.append(float(tok))
                continue
            if tok.startswith(b"("):
                last_str = tok[1:-1].decode("latin-1", "replace")
                if in_text:
                    texts.append(last_str)
                continue
            if tok.startswith(b"["):
                dashed = bool(tok.strip(b"[] \t"))
                stack.clear()
                continue
            op = tok
            if op in (b"To", b"TO"):
                in_text = op == b"To"
            elif in_text:
                pass
            elif op == b"Ln":
                layer = last_str or layer
            elif op == b"d":
                pass  # Strichmuster wurde mit dem [..]-Token ausgewertet
            elif op == b"m" and len(stack) >= 2:
                cur = start = P(stack[-2], stack[-1])
            elif op in (b"l", b"L") and len(stack) >= 2 and cur is not None:
                p = P(stack[-2], stack[-1])
                if dist(cur, p) > 1e-9:
                    pending.append(Line(cur, p))
                cur = p
            elif op in (b"c", b"C") and len(stack) >= 6 and cur is not None:
                a, b_, c_ = P(*stack[-6:-4]), P(*stack[-4:-2]), P(*stack[-2:])
                pending.append(Bezier([cur, a, b_, c_]))
                cur = c_
            elif op in (b"v", b"V") and len(stack) >= 4 and cur is not None:
                b_, c_ = P(*stack[-4:-2]), P(*stack[-2:])
                pending.append(Bezier([cur, cur, b_, c_]))
                cur = c_
            elif op in (b"y", b"Y") and len(stack) >= 4 and cur is not None:
                a, c_ = P(*stack[-4:-2]), P(*stack[-2:])
                pending.append(Bezier([cur, a, c_, c_]))
                cur = c_
            elif op in (b"h", b"@c", b"closepath"):
                close()
            elif op in PAINT:
                stroke, fill, closes = PAINT[op]
                if closes:
                    close()
                if pending and (stroke or fill):
                    if fill and not stroke:
                        fill_only += 1
                    name = layer + (" · Kontur" if stroke else " · Fläche")
                    for s in pending:
                        s.layer = name
                        s.source = f"{fmt}-Pfad"
                        s.linetype = "GESTRICHELT" if dashed and stroke else "CONTINUOUS"
                        s.construction = (dashed and stroke) or not stroke
                        d.segments.append(s)
                    counts[name] += 1
                pending = []
                cur = start = None
            stack.clear()

    if d.segments and all(s.layer.endswith("Fläche") for s in d.segments):
        for s in d.segments:
            s.construction = False
        fill_only = 0
    d.texts = texts
    d.scale_hints = detect_from_texts(texts)
    d.warnings.append(f"{fmt}: Der Maßstab ist im Dateiformat nicht hinterlegt. "
                      "Bitte Maßstab prüfen/bestätigen oder kalibrieren.")
    if fill_only:
        d.warnings.append(f"{fill_only} nur gefüllte Flächen (keine Kontur) – meist Text oder "
                          "Schraffur, standardmäßig nicht geschnitten.")
    return d


def is_known_creator(data: bytes) -> bool:
    head = data[:6000]
    return (b"%AI5_" in data[:400000] or b"Adobe Illustrator" in head or b"CorelDRAW" in head
            or b"%AI3_" in head)
