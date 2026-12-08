#!/bin/bash
cd "$(dirname "$0")/.."
.venv/bin/python -m veille valider
read -r -p "Entrée pour fermer"
