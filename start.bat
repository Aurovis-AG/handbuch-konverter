@echo off
setlocal
cd /d "%~dp0"
title Handbuch-Konverter

if exist ".venv\installiert.ok" goto gpu

echo Erste Einrichtung: das dauert einige Minuten (Download ca. 3-6 GB) ...
echo.
if exist ".venv\Scripts\python.exe" goto install

rem --- Python suchen: py-Launcher (python.org) oder python (z. B. Microsoft Store) ---
set "PY="
for %%V in (3.12 3.13 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  py -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PY=py"
)
if not defined PY (
  where python >nul 2>&1 && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY goto nopython

echo Verwende Python: %PY%
%PY% -m venv .venv
if errorlevel 1 goto fail

:install
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 goto fail
echo ok> ".venv\installiert.ok"
echo.
echo Einrichtung abgeschlossen.

:gpu
rem --- Einmalig: PyTorch mit GPU-Unterstuetzung, wenn eine NVIDIA-Karte vorhanden ist ---
if exist ".venv\cuda.ok" goto run
where nvidia-smi >nul 2>&1 || goto run
echo.
echo NVIDIA-Grafikkarte gefunden: lade PyTorch mit GPU-Unterstuetzung (ca. 3 GB) ...
".venv\Scripts\python.exe" -m handbuch_konverter.gpu
if errorlevel 1 (
  echo HINWEIS: GPU-Unterstuetzung konnte nicht eingerichtet werden, das Tool rechnet auf der CPU.
  echo Neuer Versuch: die Datei .venv\cuda.ok loeschen und start.bat erneut starten.
  echo cpu> ".venv\cuda.ok"
  pause
) else (
  echo gpu> ".venv\cuda.ok"
)

:run
echo Starte Handbuch-Konverter (Fenster offen lassen, Beenden mit Strg+C) ...
".venv\Scripts\python.exe" -m streamlit run src\handbuch_konverter\app.py --server.showEmailPrompt false --browser.gatherUsageStats false
if errorlevel 1 goto fail
exit /b 0

:nopython
echo.
echo FEHLER: Kein Python 3.11 oder neuer gefunden.
echo Bitte Python 3.12 von https://www.python.org/downloads/ installieren
echo (beim Installieren "Add python.exe to PATH" ankreuzen) und start.bat erneut starten.
echo.
pause
exit /b 1

:fail
echo.
echo FEHLER: Der letzte Schritt ist fehlgeschlagen (siehe Meldungen oben).
echo Beim naechsten Start von start.bat wird die Installation fortgesetzt.
echo Falls es wieder scheitert: den Ordner .venv loeschen und start.bat erneut starten.
echo.
pause
exit /b 1
