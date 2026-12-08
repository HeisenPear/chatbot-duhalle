@echo off
chcp 65001 >nul
cd /d "%~dp0.."
.venv\Scripts\python -m veille releve %*
for /f "delims=" %%f in ('dir /b /o-d rapports\veille_*.xlsx 2^>nul') do ( start "" "rapports\%%f" & goto fin )
:fin
pause
