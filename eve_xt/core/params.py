"""Einstellungen und Schneidparameter.

Speicherort (portabel): Ordner „Schneiden-Kalkulation-Daten“ neben dem Programm. So kann der
ganze Programmordner auf einen anderen Windows-Rechner kopiert werden und die
Parameter sind dabei. Ist der Ordner nicht beschreibbar (z.B. unter
C:\\Programme), wird %APPDATA%\\Schneiden-Kalkulation verwendet.

Schneidparameter kommen aus zwei Quellen:
  1. Programmliste (im Programm anlegen/bearbeiten, gespeichert als JSON)
  2. Excel-Listen „Schneidparameter*.xlsx/.xls“ im Programm- oder Datenordner
     (nur lesend; Pflege direkt in Excel). Weitere Excel-Dateien können in den
     Einstellungen hinzugefügt werden.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import sys
import uuid
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

APP_NAME = "Schneiden-Kalkulation"


# ---------------------------------------------------------------- Pfade
def program_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def resource_path(name: str) -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "eve_xt", "resources", name)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "resources", name)


def data_dir() -> str:
    env = os.environ.get("EVE_XT_DATA")
    candidates = [env] if env else []
    target = os.path.join(program_dir(), "Schneiden-Kalkulation-Daten")
    old = os.path.join(program_dir(), "EVE-XT-Daten")   # früherer Name
    if os.path.isdir(old) and not os.path.exists(target):
        try:
            os.rename(old, target)
        except OSError:
            target = old
    candidates.append(target)
    appdata = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    candidates.append(os.path.join(appdata, APP_NAME))
    for c in candidates:
        try:
            os.makedirs(c, exist_ok=True)
            probe = os.path.join(c, ".schreibtest")
            with open(probe, "w") as fh:
                fh.write("ok")
            os.remove(probe)
            return c
        except OSError:
            continue
    raise RuntimeError("Kein beschreibbarer Datenordner gefunden.")


# ---------------------------------------------------------------- Einstellungen
@dataclass
class PlateFormat:
    name: str
    width: float
    height: float


@dataclass
class Settings:
    plate_formats: List[PlateFormat] = field(default_factory=lambda: [
        PlateFormat("300 × 200", 300, 200),
        PlateFormat("500 × 500", 500, 500),
        PlateFormat("1000 × 500", 1000, 500),
        PlateFormat("1250 × 2500", 2500, 1250),
        PlateFormat("1500 × 3000", 3000, 1500),
    ])
    default_plate: str = "300 × 200"
    margin: float = 5.0           # Rand zur Plattenkante [mm]
    gap: float = 5.0              # Abstand zwischen Teilen [mm]
    allow_rotation: bool = True
    allow_stagger: bool = True
    rate_cut: float = 130.0       # €/h Schneiden
    rate_takt: float = 60.0       # €/h Ein- und Auslegen
    rate_post: float = 60.0       # €/h Nachbearbeitung
    gas_rate_default: float = 40.0   # €/h
    gas_rates: Dict[str, float] = field(default_factory=dict)  # z.B. {"N2": 55}
    pierce_time: float = 1.0      # s je Einstich
    takt_per_plate: float = 540.0  # s Ein- und Auslegen je Platte
    post_per_piece: float = 10.0  # s
    post_parallel: bool = True    # Nachbearbeitung während des Schneidens
    theme: str = "system"         # "system" | "light" | "dark"
    font_pt: float = 10.0         # Schriftgröße der Oberfläche [pt]
    ui_mode: str = "einfach"      # Kalkulation: "einfach" | "erweitert"
    factor: float = 1.3
    rounding: str = "excel"
    snap_tol: float = 0.01        # Fangtoleranz Konturen [mm]
    extra_excel_files: List[str] = field(default_factory=list)

    def gas_rate(self, gas: str) -> float:
        g = normalize_gas(gas)
        v = self.gas_rates.get(g)
        return float(v) if v not in (None, "") else float(self.gas_rate_default)

    def plate(self, name: str) -> Optional[PlateFormat]:
        for p in self.plate_formats:
            if p.name == name:
                return p
        return None


def normalize_gas(g) -> str:
    s = str(g or "").strip()
    u = s.upper().replace(" ", "")
    return {"N": "N2", "N2": "N2", "STICKSTOFF": "N2", "O": "O2", "O2": "O2",
            "SAUERSTOFF": "O2", "LUFT": "Luft", "AIR": "Luft", "DRUCKLUFT": "Luft",
            "AR": "Ar", "ARGON": "Ar"}.get(u, s)


def _settings_path() -> str:
    return os.path.join(data_dir(), "einstellungen.json")


def load_settings() -> Settings:
    p = _settings_path()
    s = Settings()
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as fh:
                raw = json.load(fh)
            plates = raw.pop("plate_formats", None)
            # alte Versionen: Taktzeit je Stück + je Platte -> nur noch je Platte
            if "takt_per_piece" in raw:
                raw.pop("takt_per_piece")
                if not raw.get("takt_per_plate"):
                    raw.pop("takt_per_plate", None)
            for k, v in raw.items():
                if hasattr(s, k):
                    setattr(s, k, v)
            if plates:
                s.plate_formats = [PlateFormat(**pf) for pf in plates]
        except Exception:
            pass
    return s


def save_settings(s: Settings) -> None:
    with open(_settings_path(), "w", encoding="utf-8") as fh:
        json.dump(asdict(s), fh, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- Schneidparameter
@dataclass
class CutParam:
    material: str
    thickness: float
    speed: Optional[float]          # mm/min
    gas: str = ""
    pressure: Optional[float] = None
    comment: str = ""
    pierce_time: Optional[float] = None   # s je Einstich (leer = Standard)
    source: str = "Programm"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def label(self) -> str:
        sp = f"{self.speed:g} mm/min" if self.speed else "kein Vorschub!"
        pr = f", {self.pressure:g} bar" if self.pressure not in (None, "") else ""
        cm = f" – {self.comment}" if self.comment else ""
        return f"{sp}, {self.gas or '–'}{pr}{cm} [{self.source}]"


def _num(v) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def _program_params_path() -> str:
    return os.path.join(data_dir(), "schneidparameter.json")


def load_program_params() -> List[CutParam]:
    p = _program_params_path()
    src = p if os.path.exists(p) else resource_path("schneidparameter_standard.json")
    with open(src, encoding="utf-8") as fh:
        raw = json.load(fh)
    out = []
    for r in raw:
        if "material" in r and "dicke" in r:   # Format der Standardliste
            out.append(CutParam(str(r["material"]), _num(r["dicke"]) or 0.0, _num(r["vorschub"]),
                                normalize_gas(r.get("gas")), _num(r.get("druck")),
                                r.get("kommentar") or "", _num(r.get("einstechzeit"))))
        else:
            r = dict(r)
            r["source"] = "Programm"
            out.append(CutParam(**r))
    if src != p:
        save_program_params(out)
    return out


def save_program_params(params: List[CutParam]) -> None:
    rows = [asdict(p) for p in params if p.source == "Programm"]
    with open(_program_params_path(), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)


_HEADER_KEYS = {
    "material": ("material", "werkstoff"),
    "thickness": ("stärke", "staerke", "dicke", "thickness"),
    "speed": ("mm/min", "vorschub", "geschw", "speed"),
    "gas": ("gas",),
    "pressure": ("druck", "bar", "pressure"),
    "comment": ("komment", "bemerk", "notiz", "comment"),
    "pierce_time": ("einstech", "pierce"),
}


def _read_rows(path: str) -> List[List]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xls":
        import xlrd
        book = xlrd.open_workbook(path)
        names = book.sheet_names()
        sh = book.sheet_by_name("Parameter") if "Parameter" in names else book.sheet_by_index(0)
        return [sh.row_values(i) for i in range(sh.nrows)]
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb["Parameter"] if "Parameter" in wb.sheetnames else wb.worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


def load_excel_params(path: str) -> Tuple[List[CutParam], Optional[str]]:
    """Liest eine Excel-Schneidparameterliste. Rückgabe: (Parameter, Fehlertext)."""
    try:
        rows = _read_rows(path)
    except Exception as exc:
        return [], f"{os.path.basename(path)}: {exc}"
    header_idx, cols = None, {}
    for i, row in enumerate(rows[:20]):
        found = {}
        for j, cell in enumerate(row):
            text = str(cell or "").lower().replace("\n", " ").replace("-", "")
            for key, words in _HEADER_KEYS.items():
                if key not in found and any(w.replace("-", "") in text for w in words):
                    found[key] = j
                    break
        if "material" in found and "speed" in found:
            header_idx, cols = i, found
            break
    if header_idx is None:
        return [], (f"{os.path.basename(path)}: Kopfzeile nicht gefunden "
                    "(benötigt Spalten „Material“ und „mm/min“ bzw. „Vorschub“).")
    src = "Excel: " + os.path.basename(path)
    out = []
    for row in rows[header_idx + 1:]:
        get = lambda k: row[cols[k]] if k in cols and cols[k] < len(row) else None
        mat = get("material")
        if mat in (None, ""):
            continue
        out.append(CutParam(str(mat).strip(), _num(get("thickness")) or 0.0, _num(get("speed")),
                            normalize_gas(get("gas")), _num(get("pressure")),
                            str(get("comment") or ""), _num(get("pierce_time")), source=src,
                            id="x" + hashlib.md5(f"{os.path.basename(path)}|{len(out)}".encode()).hexdigest()[:10]))
    return out, None


def excel_param_files(settings: Settings) -> List[str]:
    files = []
    for d in {program_dir(), data_dir()}:
        for pat in ("Schneidparameter*.xlsx", "Schneidparameter*.xlsm", "Schneidparameter*.xls"):
            files.extend(glob.glob(os.path.join(d, pat)))
    files.extend(f for f in settings.extra_excel_files if os.path.exists(f))
    seen, out = set(), []
    for f in files:
        k = os.path.normcase(os.path.abspath(f))
        if k not in seen and not os.path.basename(f).startswith("~$"):
            seen.add(k)
            out.append(f)
    return out


def load_all_params(settings: Settings) -> Tuple[List[CutParam], List[str]]:
    params = load_program_params()
    errors = []
    for f in excel_param_files(settings):
        ps, err = load_excel_params(f)
        params.extend(ps)
        if err:
            errors.append(err)
    return params, errors


def write_excel_template(path: str, params: List[CutParam]) -> None:
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Parameter"
    ws.append(["Material", "Materialstärke [mm]", "Vorschub [mm/min]", "Schneidgas",
               "Druck [bar]", "Kommentare", "Einstechzeit [s]"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for p in params:
        ws.append([p.material, p.thickness, p.speed, p.gas, p.pressure, p.comment, p.pierce_time])
    for col, w in zip("ABCDEFG", (34, 18, 18, 12, 12, 30, 16)):
        ws.column_dimensions[col].width = w
    wb.save(path)
