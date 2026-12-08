#!/bin/bash
# Usage : glisser l'export Oxatis dans la fenêtre Terminal après avoir lancé ce fichier.
cd "$(dirname "$0")/.."
read -r -p "Glissez ici l'export Oxatis (.xlsx) puis Entrée : " f
f="${f%"${f##*[![:space:]]}"}"   # espaces de fin
f="${f//\\ / }"; f="${f#\'}"; f="${f%\'}"   # chemin glissé par le Finder
.venv/bin/python -m veille catalogue "$f"
read -r -p "Entrée pour fermer"
