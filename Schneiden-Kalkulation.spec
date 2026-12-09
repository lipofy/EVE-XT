# PyInstaller-Spezifikation:  pyinstaller --noconfirm Schneiden-Kalkulation.spec
from PyInstaller.utils.hooks import collect_data_files

datas = [("eve_xt/resources", "eve_xt/resources")]
datas += collect_data_files("pdfminer")
datas += collect_data_files("ezdxf")

a = Analysis(
    ["eve_xt/__main__.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=["xlrd", "openpyxl"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml",
              "matplotlib", "numpy.tests", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Schneiden-Kalkulation", console=False,
          upx=False, version="version_info.txt")
coll = COLLECT(exe, a.binaries, a.datas, name="Schneiden-Kalkulation", upx=False)
