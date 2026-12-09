"""Kalkulationsengine – bildet das Blatt „Berechnung“ der Excel nach.

Begriffe (wie in der Excel):
- EK Material (Platte): Einkaufspreis einer Rohplatte.
- Faktor / Marge: Aufschlag auf das Material (1,30 = +30 %).
- VK Material: Verkaufspreis Material = EK × Faktor.
- Umfang pro Platte: Gesamtlänge aller Schneidlinien aller Teile auf einer Platte.
- Schneidzeit: Umfang / Vorschub.
- Einstechzeit: Anzahl Einstiche × Zeit je Einstich.
- Ein- und Auslegen (Taktzeit): Zeit je Platte, um die Rohplatte einzulegen und nach dem
  Schneiden samt aller geschnittenen Teile wieder herauszunehmen. Eigener Stundensatz.
- Nachbearbeitung: z.B. Entgraten, mit eigenem Stundensatz. Weil die Teile einer Platte
  nachbearbeitet werden können, während die nächste Platte geschnitten wird, wird (wenn
  eingeschaltet) nur der Teil berechnet, der länger dauert als die Laserzeit.
- Gas: Gaskosten je Stunde Laserzeit (Schneiden + Einstechen).

Rundung „excel“: ROUNDUP auf 2 Nachkommastellen nach jedem Schritt (wie Excel).
Rundung „exakt“: keine Zwischenrundung, nur das Endergebnis wird gerundet.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import List


def roundup(x: float, digits: int = 2) -> float:
    """Excel-ROUNDUP (von null weg). Gleitkommarauschen wird vorher entfernt."""
    d = Decimal(repr(x)).quantize(Decimal("1e-9"), rounding=ROUND_HALF_UP)
    q = Decimal(1).scaleb(-digits)
    if d >= 0:
        return float(d.quantize(q, rounding=ROUND_CEILING))
    return -float((-d).quantize(q, rounding=ROUND_CEILING))


def round_half(x: float, digits: int = 2) -> float:
    return float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


@dataclass
class GroupInput:
    name: str
    length_per_piece: float          # mm (real, nach Maßstab)
    pierces_per_piece: float
    speed: float                     # mm/min
    gas: str = ""
    gas_rate: float = 40.0           # €/h
    pierce_time: float = 1.0         # s je Einstich


@dataclass
class CalcInput:
    ek_plate: float = 10.0
    factor: float = 1.3
    pieces_per_plate: int = 1
    groups: List[GroupInput] = field(default_factory=list)
    takt_per_plate: float = 540.0    # s Ein- und Auslegen je Platte
    post_per_piece: float = 10.0     # s
    post_parallel: bool = True       # Nachbearbeitung läuft während des Schneidens
    rate_cut: float = 130.0          # €/h
    rate_takt: float = 60.0
    rate_post: float = 60.0
    quantity: int = 0                # 0 = nur Plattenkalkulation
    charge_full_plates: bool = False
    fixed_costs: float = 0.0         # € je Auftrag (Rüsten, Programmieren)
    rounding: str = "excel"          # "excel" | "exakt"


@dataclass
class GroupResult:
    name: str
    length_plate: float
    cut_time: float
    pierces_plate: int
    pierce_time: float
    gas_cost: float


@dataclass
class CalcResult:
    perimeter_plate: float = 0.0
    cut_time: float = 0.0
    pierce_time: float = 0.0
    takt_time: float = 0.0
    post_time: float = 0.0           # berechnete Nachbearbeitungszeit
    post_total: float = 0.0          # Nachbearbeitung gesamt (vor Abzug)
    post_parallel: float = 0.0       # davon während des Schneidens erledigt
    price_cut: float = 0.0
    price_takt: float = 0.0
    price_post: float = 0.0
    vk_material: float = 0.0
    gas: float = 0.0
    total_plate: float = 0.0
    price_piece: float = 0.0
    plates: int = 0
    job_total: float = 0.0
    job_piece: float = 0.0
    last_plate_use: float = 0.0
    groups: List[GroupResult] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)

    @property
    def laser_time(self) -> float:
        return self.cut_time + self.pierce_time


def calculate(inp: CalcInput) -> CalcResult:
    r = CalcResult()
    R = roundup if inp.rounding == "excel" else (lambda v, d=2: v)
    n = max(int(inp.pieces_per_plate), 0)
    if n <= 0:
        r.problems.append("Stück pro Platte ist 0 – Teil passt nicht oder Wert fehlt.")
        return r

    cut_raw = 0.0
    gas_raw = 0.0
    pierce_total = 0.0
    for g in inp.groups:
        L = g.length_per_piece * n
        if g.speed and g.speed > 0:
            t_cut = L / g.speed * 60.0
        else:
            t_cut = 0.0
            if L > 0:
                r.problems.append(f"Gruppe „{g.name}“: kein Vorschub hinterlegt – Schneidzeit fehlt!")
        p = g.pierces_per_piece * n
        t_p = p * g.pierce_time
        gc = g.gas_rate / 3600.0 * (t_cut + t_p)
        r.groups.append(GroupResult(g.name, L, t_cut, p, t_p, gc))
        r.perimeter_plate += L
        cut_raw += t_cut
        pierce_total += t_p
        gas_raw += gc

    r.cut_time = R(cut_raw, 2)                   # Excel C18
    r.pierce_time = pierce_total                 # Excel C19 (Eingabe, ungerundet)
    r.takt_time = inp.takt_per_plate             # Excel C20 (Ein- und Auslegen)
    laser = r.cut_time + r.pierce_time
    r.post_total = inp.post_per_piece * n        # Excel C21
    r.post_parallel = min(r.post_total, laser) if inp.post_parallel else 0.0
    r.post_time = r.post_total - r.post_parallel

    r.price_cut = R(inp.rate_cut / 3600.0 * laser, 2)           # C27
    r.price_takt = R(inp.rate_takt / 3600.0 * r.takt_time, 2)   # C28
    r.price_post = R(inp.rate_post / 3600.0 * r.post_time, 2)   # C29
    r.vk_material = R(inp.ek_plate * inp.factor, 2)             # C30
    if inp.rounding == "excel":
        # Excel rechnet das Gas aus der bereits gerundeten Schneidzeit
        gas_exact = sum(g.gas_rate / 3600.0 * (
            (gr.cut_time / cut_raw * r.cut_time if cut_raw else 0.0) + gr.pierce_time)
            for g, gr in zip(inp.groups, r.groups))
        r.gas = roundup(gas_exact, 2)                           # C31
    else:
        r.gas = gas_raw
    r.total_plate = R(r.price_cut + r.price_takt + r.price_post + r.vk_material + r.gas, 2)  # C32
    r.price_piece = r.total_plate / n                            # C33

    if inp.quantity and inp.quantity > 0:
        q = int(inp.quantity)
        r.plates = math.ceil(q / n)
        rest = q - (r.plates - 1) * n
        r.last_plate_use = rest / n
        time_costs_plate = r.price_cut + r.price_takt + r.price_post + r.gas
        time_costs = time_costs_plate * q / n
        material = r.vk_material * (r.plates if inp.charge_full_plates else q / n)
        r.job_total = time_costs + material + inp.fixed_costs
        r.job_piece = r.job_total / q
        r.job_total = round_half(r.job_total, 2)
    if inp.rounding != "excel":
        for name in ("price_cut", "price_takt", "price_post", "vk_material", "gas", "total_plate"):
            setattr(r, name, round_half(getattr(r, name), 2))
    return r
