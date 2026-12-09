import openpyxl

from eve_xt.core import params as P


def test_default_params_loaded(tmp_path, monkeypatch):
    monkeypatch.setenv("EVE_XT_DATA", str(tmp_path))
    ps = P.load_program_params()
    assert len(ps) == 44
    v2a = [p for p in ps if p.material == "Edelstahl V2A" and p.thickness == 1]
    assert v2a and v2a[0].speed == 1000 and v2a[0].gas == "N2"
    assert (tmp_path / "schneidparameter.json").exists()


def test_excel_list_header_detection(tmp_path, monkeypatch):
    monkeypatch.setenv("EVE_XT_DATA", str(tmp_path))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Parameter"
    ws.append(["Material", "Material-\nstärke [mm]", "[mm/min]", "Schneid-\ngas", "Druck\n[bar]", "Kommentare"])
    ws.append(["Titan", 1.5, 700, "Ar", 12, "Test"])
    f = tmp_path / "Schneidparameter.xlsx"
    wb.save(f)
    ps, err = P.load_excel_params(str(f))
    assert err is None
    assert ps[0].material == "Titan" and ps[0].thickness == 1.5 and ps[0].speed == 700
    assert ps[0].gas == "Ar" and ps[0].pressure == 12
    allp, errs = P.load_all_params(P.Settings())
    assert any(p.material == "Titan" for p in allp) and not errs


def test_settings_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("EVE_XT_DATA", str(tmp_path))
    s = P.Settings()
    s.gas_rates = {"N2": 55.0}
    s.plate_formats.append(P.PlateFormat("Test", 123, 45))
    P.save_settings(s)
    s2 = P.load_settings()
    assert s2.gas_rate("N") == 55.0 and s2.gas_rate("O2") == 40.0
    assert s2.plate("Test").width == 123
