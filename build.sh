#!/bin/sh
# Construit dist/harlow/harlow (PyInstaller, mode dossier : démarrage rapide, pas d'extraction à chaque lancement).
set -e
cd "$(dirname "$0")"
[ -x venv/bin/pyinstaller ] || ./venv/bin/pip install -q pyinstaller
./venv/bin/pyinstaller --noconfirm --clean --name harlow --onedir \
    --collect-submodules bleak --hidden-import dbus_fast \
    --exclude-module tkinter --exclude-module PySide6.QtWebEngineCore \
    --add-data assets/harlow.svg:assets \
    harlow.py
echo "OK : dist/harlow/harlow"
