#!/bin/sh
# Crée le venv et installe les dépendances (utilisation depuis les sources ou avant ./build.sh).
set -e
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "python3 introuvable"; exit 1; }
[ -d venv ] || python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt
echo "OK. Lancer : ./venv/bin/python harlow.py   (ou ./build.sh pour le binaire)"
