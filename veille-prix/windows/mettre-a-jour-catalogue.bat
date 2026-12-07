@echo off
rem Glissez l'export Oxatis (.xlsx) sur ce fichier.
chcp 65001 >nul
cd /d "%~dp0.."
if "%~1"=="" ( echo Glissez l'export Oxatis .xlsx sur ce fichier. & pause & exit /b 1 )
.venv\Scripts\python -m veille catalogue "%~1"
pause
