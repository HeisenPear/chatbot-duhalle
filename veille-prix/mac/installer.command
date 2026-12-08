#!/bin/bash
# Double-cliquer pour installer la veille prix Duhallé sur le Mac.
set -e
cd "$(dirname "$0")/.."
DOSSIER="$(pwd)"
echo "=== Installation de la veille prix Duhallé dans $DOSSIER ==="
if ! command -v python3 >/dev/null; then
  echo "Python 3 est absent : macOS va proposer d'installer les outils de développement."
  xcode-select --install || true
  echo "Relancez ce fichier une fois l'installation terminée."; read -r; exit 1
fi
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
chmod +x mac/*.command mac/lancer-releve.sh

PLIST="$HOME/Library/LaunchAgents/fr.duhalle.veille-prix.plist"
mkdir -p "$HOME/Library/LaunchAgents" rapports
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>fr.duhalle.veille-prix</string>
  <key>ProgramArguments</key><array><string>$DOSSIER/mac/lancer-releve.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>9</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>$DOSSIER/rapports/journal.txt</string>
  <key>StandardErrorPath</key><string>$DOSSIER/rapports/journal.txt</string>
</dict></plist>
PL
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Relevé automatique programmé chaque lundi à 9 h (lancé au réveil si le Mac dormait)."
echo "Installation terminée. Appuyez sur Entrée."; read -r
