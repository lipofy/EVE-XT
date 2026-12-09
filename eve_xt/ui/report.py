"""Kalkulationsblatt als PDF (A4)."""
from __future__ import annotations

import datetime
import html
import os

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument

from ..core.calc import CalcResult
from .theme import LIGHT, theme
from .widgets import fmt, fmt_time


def _img_data_uri(view) -> str:
    if view is None or view.project is None:
        return ""
    sel, hov = set(view.selected), view.hover
    view.selected, view.hover = set(), -1      # Auswahl nicht mitdrucken
    saved = (theme.c, theme.dark)
    theme.c, theme.dark = dict(LIGHT), False   # im PDF immer hell drucken
    view.apply_theme()
    img = QImage(900, 600, QImage.Format_ARGB32)
    img.fill(Qt.white)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    view.render(p, QRectF(0, 0, 900, 600), view.viewport().rect())
    p.end()
    view.selected, view.hover = sel, hov
    theme.c, theme.dark = saved
    view.apply_theme()
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return "data:image/png;base64," + bytes(ba.toBase64()).decode()


def export_pdf(path: str, *, header: dict, info: dict, result: CalcResult, ppp: int,
               groups: list, warnings: list, view=None) -> None:
    e = html.escape
    rows = [
        ("EK Material (Platte)", f"{fmt(info['ek'])} €"),
        ("Faktor Material", fmt(info["factor"], 3)),
        ("Stück pro Platte", f"{ppp}"),
        ("Umfang pro Platte (Schnittlänge)", f"{fmt(result.perimeter_plate, 3)} mm"),
        ("Schneidgeschwindigkeit", info["speed_text"]),
        ("Schneidzeit", fmt_time(result.cut_time)),
        ("Einstechzeit", fmt_time(result.pierce_time)),
        ("Ein- und Auslegen (Taktzeit)", fmt_time(result.takt_time)),
        ("Nachbearbeitung" + (f" (gesamt {fmt(result.post_total, 3)} s, davon "
                              f"{fmt(result.post_parallel, 3)} s während des Schneidens)"
                              if result.post_parallel > 0 else ""), fmt_time(result.post_time)),
        ("Stundensatz Laser / Ein-/Auslegen / Nachbearbeitung",
         f"{fmt(info['r_cut'])} / {fmt(info['r_takt'])} / {fmt(info['r_post'])} €/h"),
        ("Preis Laser", f"{fmt(result.price_cut)} €"),
        ("Preis Ein- und Auslegen", f"{fmt(result.price_takt)} €"),
        ("Preis Nachbearbeitung", f"{fmt(result.price_post)} €"),
        ("VK Material", f"{fmt(result.vk_material)} €"),
        (f"Gas ({fmt(info['gas_rate'])} €/h)", f"{fmt(result.gas)} €"),
        ("<b>GESAMT pro Platte</b>", f"<b>{fmt(result.total_plate)} €</b>"),
        ("<b>Preis pro Stück</b>", f"<b>{fmt(result.price_piece, 4)} €</b>"),
    ]
    if result.plates:
        rows += [("Bestellmenge", str(info["qty"])),
                 ("Benötigte Platten", str(result.plates)),
                 ("<b>Auftrag gesamt</b>", f"<b>{fmt(result.job_total)} €</b>"),
                 ("Auftrag Preis pro Stück", f"{fmt(result.job_piece, 4)} €")]
    trs = "".join(f"<tr><td>{a}</td><td align='right'>{b}</td></tr>" for a, b in rows)
    grs = "".join(f"<tr><td>{e(g['name'])}</td><td>{e(g['param'])}</td>"
                  f"<td align='right'>{fmt(g['length'], 3)}</td><td align='right'>{g['pierces']:g}</td></tr>"
                  for g in groups)
    head = "".join(f"<tr><td width='35%'>{e(k)}</td><td>{e(str(v))}</td></tr>"
                   for k, v in header.items() if v not in ("", None))
    warn = "".join(f"<li>{e(w)}</li>" for w in warnings)
    img = _img_data_uri(view)
    logo = ""
    try:
        from .logo import logo_pixmap
        pm = logo_pixmap(120, "#ffffff", "#1f2328")       # Blatt ist weiß: helles Logo dunkel
        if pm is not None:
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.WriteOnly)
            pm.toImage().save(buf, "PNG")
            logo = "data:image/png;base64," + bytes(ba.toBase64()).decode()
    except Exception:
        logo = ""
    doc_html = f"""
    <html><body style='font-family:Arial; font-size:9pt'>
    {f"<p style='margin:0'><img src='{logo}' height='34'></p>" if logo else ""}
    <h2 style='margin:0'>Kalkulation Laserschneiden</h2>
    <p style='color:#666'>Erstellt {datetime.datetime.now():%d.%m.%Y %H:%M} · Rundung: {e(info['rounding'])}</p>
    <table width='100%' cellspacing='0' cellpadding='3' border='0'>{head}</table>
    {f"<p><img src='{img}' width='420'></p>" if img else ""}
    <h3>Schnittbereiche (je Teil)</h3>
    <table width='100%' cellspacing='0' cellpadding='3' border='1' style='border-collapse:collapse'>
    <tr style='background:#eee'><th align='left'>Bereich</th><th align='left'>Parameter</th>
    <th align='right'>Länge [mm]</th><th align='right'>Einstiche</th></tr>{grs}</table>
    <h3>Berechnung je Platte</h3>
    <table width='100%' cellspacing='0' cellpadding='3' border='1' style='border-collapse:collapse'>{trs}</table>
    {f"<h3>Hinweise</h3><ul>{warn}</ul>" if warn else ""}
    </body></html>"""
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)
    writer.setResolution(150)
    doc = QTextDocument()
    doc.setHtml(doc_html)
    doc.print_(writer)
