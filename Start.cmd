@echo off
rem SC Blueprint Dashboard starten (portable Version). Die Seite oeffnet sich im Browser.
rem Ab 6.0.17: Versionen\aktuell.txt nennt eine automatisch geladene Version; fehlt sie, startet die Grundversion.
set "V="
if exist "%~dp0Versionen\aktuell.txt" set /p V=<"%~dp0Versionen\aktuell.txt"
if defined V if exist "%~dp0Versionen\%V%\App\portable.py" if exist "%~dp0Versionen\%V%\Runtime\pythonw.exe" (
  start "" "%~dp0Versionen\%V%\Runtime\pythonw.exe" "%~dp0Versionen\%V%\App\portable.py"
  exit /b 0
)
start "" "%~dp0Runtime\pythonw.exe" "%~dp0App\portable.py"
