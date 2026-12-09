# PyInstaller-Spezifikation:  pyinstaller --noconfirm Schneiden-Kalkulation.spec
from PyInstaller.utils.hooks import collect_data_files

datas = [("eve_xt/resources", "eve_xt/resources")]
datas += collect_data_files("pdfminer")
datas += collect_data_files("ezdxf")
datas += collect_data_files("svgelements")

# Deutsche Qt-Texte (Datei-Dialoge usw.) sicher mitnehmen
import os
import PySide6
_tr = os.path.join(os.path.dirname(PySide6.__file__), "Qt", "translations")
for _f in ("qtbase_de.qm", "qt_de.qm"):
    if os.path.exists(os.path.join(_tr, _f)):
        datas.append((os.path.join(_tr, _f), "translations"))

a = Analysis(
    ["eve_xt/__main__.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=["xlrd", "openpyxl", "svgelements"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml",
              "matplotlib", "numpy.tests", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Schneiden-Kalkulation", console=False,
          upx=False, version="version_info.txt")
coll = COLLECT(exe, a.binaries, a.datas, name="Schneiden-Kalkulation", upx=False)
