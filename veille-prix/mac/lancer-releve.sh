#!/bin/bash
cd "$(dirname "$0")/.."
echo "==== $(date) ===="
.venv/bin/python -m veille releve
