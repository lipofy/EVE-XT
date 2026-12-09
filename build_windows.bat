@echo off
REM Baut die Windows-Version (Ordner dist\EVE-XT mit EVE-XT.exe).
cd /d "%~dp0"
py -3 -m pip install -r requirements.txt pyinstaller
py -3 -m PyInstaller --noconfirm EVE-XT.spec
xcopy /E /I /Y beispiele dist\EVE-XT\beispiele
copy /Y README.md dist\EVE-XT\LIESMICH.md
echo Fertig: dist\EVE-XT\EVE-XT.exe
