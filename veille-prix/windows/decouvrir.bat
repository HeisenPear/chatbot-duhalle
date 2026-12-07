@echo off
chcp 65001 >nul
cd /d "%~dp0.."
.venv\Scripts\python -m veille decouvrir %*
start "" "donnees\candidats_a_valider.xlsx"
pause
