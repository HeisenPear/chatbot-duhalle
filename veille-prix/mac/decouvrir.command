#!/bin/bash
cd "$(dirname "$0")/.."
.venv/bin/python -m veille decouvrir "$@"
open donnees/candidats_a_valider.xlsx
