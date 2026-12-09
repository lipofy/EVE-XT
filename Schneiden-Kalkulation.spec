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
              "PySide6.QtNetwork", "PySide6.QtOpenGL", "PySide6.QtPdf", "PySide6.QtSvg",
              "matplotlib", "numpy.tests", "pytest", "PIL", "IPython"],
)

# Nicht benötigte Qt-Teile weglassen (spart rund 60 MB): Software-OpenGL, QML/Quick,
# Netzwerk/TLS (samt OpenSSL von Qt), PDF-Anzeige, SVG, fremdsprachige Qt-Texte.
_DROP = ("opengl32sw", "Qt6Quick", "Qt6Qml", "Qt6VirtualKeyboard", "Qt6Pdf", "QtPdf",
         "Qt6Network", "QtNetwork", "Qt6OpenGL", "QtOpenGL", "Qt6Svg", "QtSvg",
         "libcrypto-3-x64", "libssl-3-x64")
_DROP_DIRS = ("plugins/networkinformation", "plugins/tls", "plugins/platforminputcontexts",
              "plugins/generic", "plugins/iconengines", "plugins/qmltooling",
              "imageformats/qsvg", "imageformats/qpdf")


def _keep(dest):
    d = dest.replace("\\", "/")
    name = d.rsplit("/", 1)[-1]
    if name.startswith(_DROP) or any(x in d for x in _DROP_DIRS):
        return False
    if "PySide6/translations/" in d and not name.endswith("_de.qm"):
        return False
    return True


a.binaries = [b for b in a.binaries if _keep(b[0])]
a.datas = [b for b in a.datas if _keep(b[0])]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Schneiden-Kalkulation", console=False,
          upx=False, version="version_info.txt")
coll = COLLECT(exe, a.binaries, a.datas, name="Schneiden-Kalkulation", upx=False)
