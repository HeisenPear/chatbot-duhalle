@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
echo === Installation de la veille prix Duhalle ===
where py >nul 2>nul
if errorlevel 1 (
  echo Python n'est pas installe. Installation via winget...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  echo Fermez cette fenetre et relancez installer.bat.
  pause
  exit /b 1
)
if not exist .venv py -3 -m venv .venv
call .venv\Scripts\python -m pip install --quiet --upgrade pip
call .venv\Scripts\python -m pip install --quiet -r requirements.txt
if errorlevel 1 ( echo Echec de l'installation des modules. & pause & exit /b 1 )
echo.
echo Creation de la tache planifiee : chaque lundi a 9 h (ou au demarrage suivant si le PC etait eteint)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tache-planifiee.ps1" -Dossier "%cd%"
echo.
echo Installation terminee.
pause
