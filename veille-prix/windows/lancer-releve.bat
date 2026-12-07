@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist rapports mkdir rapports
echo ==== %date% %time% ==== >> rapports\journal.txt
.venv\Scripts\python -m veille releve >> rapports\journal.txt 2>&1
