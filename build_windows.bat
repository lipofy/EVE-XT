@echo off
REM Baut die Windows-Version (Ordner dist\Schneiden-Kalkulation mit Schneiden-Kalkulation.exe).
cd /d "%~dp0"
py -3 -m pip install -r requirements.txt pyinstaller
py -3 -m PyInstaller --noconfirm Schneiden-Kalkulation.spec
xcopy /E /I /Y beispiele dist\Schneiden-Kalkulation\beispiele
copy /Y README.md dist\Schneiden-Kalkulation\LIESMICH.md
echo Fertig: dist\Schneiden-Kalkulation\Schneiden-Kalkulation.exe
