#!/bin/bash
cd "$(dirname "$0")/.."
.venv/bin/python -m veille releve "$@"
open "$(ls -t rapports/veille_*.xlsx | head -1)"
