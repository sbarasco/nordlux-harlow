#!/bin/sh
# Installe le lanceur de bureau (menu des applications) pour dist/harlow/harlow.
set -e
cd "$(dirname "$0")"
BIN="$(pwd)/dist/harlow/harlow"
[ -x "$BIN" ] || { echo "binaire absent : lancez d'abord ./build.sh"; exit 1; }
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
mkdir -p "$APPS" "$ICONS"
cp assets/harlow.svg "$ICONS/harlow.svg"
cat > "$APPS/harlow.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Harlow
GenericName=Contrôle de la lampe Nordlux Harlow
Comment=Contrôle Bluetooth Mesh de la Nordlux Harlow
Exec=$BIN gui
Icon=harlow
Terminal=false
Categories=Utility;
StartupWMClass=harlow
DESK
update-desktop-database "$APPS" 2>/dev/null || true
gtk-update-icon-cache -q "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" 2>/dev/null || true
echo "Lanceur installé : $APPS/harlow.desktop"
