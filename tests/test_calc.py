import pytest

from eve_xt.core.calc import CalcInput, GroupInput, calculate, roundup


def excel_reference(rounding="excel", **kw):
    """Referenzfall aus der Excel (Ronde D25, VA 1.4301, Platte 300x200x1)."""
    # Umfang pro Platte 4644 mm bei 54 Stück -> 86 mm je Stück,
    # 2 Einstiche je Stück à 1 s -> 108 s; Takt/Nacharbeit 10 s je Stück -> 540 s
    kw.setdefault("post_parallel", False)       # Excel kennt keine Parallelität
    kw.setdefault("post_per_piece", 10)
    inp = CalcInput(
        ek_plate=10, factor=1.3, pieces_per_plate=54,
        groups=[GroupInput("Alle", 86.0, 2, 500, "N2", 40.0, 1.0)],
        takt_per_plate=540,
        rate_cut=130, rate_takt=60, rate_post=60, rounding=rounding, **kw)
    return calculate(inp)


def test_excel_parity_cent_exact():
    r = excel_reference()
    assert r.perimeter_plate == pytest.approx(4644)
    assert r.cut_time == 557.28        # C18
    assert r.pierce_time == 108        # C19
    assert r.takt_time == 540          # C20
    assert r.post_time == 540          # C21
    assert r.price_cut == 24.03        # C27
    assert r.price_takt == 9.0         # C28
    assert r.price_post == 9.0         # C29
    assert r.vk_material == 13.0       # C30
    assert r.gas == 7.40               # C31
    assert r.total_plate == 62.43      # C32
    assert r.price_piece == pytest.approx(1.156111111, abs=1e-9)  # C33


def test_exact_mode_close_to_excel():
    r = excel_reference("exakt")
    assert r.total_plate == pytest.approx(62.42, abs=0.02)


def test_two_groups_different_speeds():
    inp = CalcInput(pieces_per_plate=10, groups=[
        GroupInput("außen", 100, 1, 1000, "N2", 40, 1),
        GroupInput("innen", 50, 3, 250, "O2", 20, 2)], rounding="exakt")
    r = calculate(inp)
    # außen: 1000 mm / 1000 * 60 = 60 s; innen: 500 / 250 * 60 = 120 s
    assert r.cut_time == pytest.approx(180)
    assert r.pierce_time == pytest.approx(10 * 1 + 30 * 2)
    gas = 40 / 3600 * (60 + 10) + 20 / 3600 * (120 + 60)
    assert r.gas == pytest.approx(round(gas, 2))


def test_quantity_and_full_plates():
    r = excel_reference(quantity=3000, charge_full_plates=True)
    assert r.plates == 56
    time_costs = (24.03 + 9 + 9 + 7.40) * 3000 / 54
    assert r.job_total == pytest.approx(round(time_costs + 56 * 13, 2))


def test_missing_speed_is_reported():
    r = calculate(CalcInput(pieces_per_plate=1, groups=[GroupInput("x", 10, 1, 0)]))
    assert r.problems


def test_roundup():
    assert roundup(9.000000000001) == 9.0
    assert roundup(24.024) == 24.03
    assert roundup(557.28) == 557.28


def test_post_processing_parallel_to_cutting():
    # Laserzeit 557,28 + 108 s > 540 s Nachbearbeitung -> komplett parallel, kostet nichts extra
    r = excel_reference(post_parallel=True)
    assert r.post_total == 540
    assert r.post_parallel == 540
    assert r.post_time == 0
    assert r.price_post == 0
    assert r.total_plate == 53.43


def test_post_processing_partly_parallel():
    # 60 s Nachbearbeitung je Stück -> 3240 s, davon 665,28 s während des Laserns
    r = excel_reference(post_parallel=True, post_per_piece=60)
    assert r.post_parallel == pytest.approx(665.28)
    assert r.post_time == pytest.approx(3240 - 665.28)
