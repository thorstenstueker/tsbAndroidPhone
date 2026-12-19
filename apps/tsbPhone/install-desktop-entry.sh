#!/bin/sh
# Adds tsbPhone to this user's start menu, with its icon in all sizes.
# Run it again after moving the folder. Remove: sh install-desktop-entry.sh --remove
D="$(cd "$(dirname "$0")" && pwd)"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor"
if [ "$1" = "--remove" ]; then
  rm -f "$APPS/tsbPhone.desktop"
  for s in 16 24 32 48 64 128 256 512; do rm -f "$ICONS/${s}x${s}/apps/tsbPhone.png"; done
  rm -f "$ICONS/scalable/apps/tsbPhone.svg"
  echo "tsbPhone removed from the start menu"; exit 0
fi
EXE="$D/build/linux-x64/tsbPhone"
[ -x "$EXE" ] || { echo "build tsbPhone first: tsbneobasic build $D/tsbPhone.tsbnbproj --release"; exit 1; }
mkdir -p "$APPS" "$ICONS/scalable/apps"
for s in 16 24 32 48 64 128 256 512; do
  mkdir -p "$ICONS/${s}x${s}/apps"
  cp "$D/Resources/hicolor/tsbPhone-$s.png" "$ICONS/${s}x${s}/apps/tsbPhone.png"
done
cp "$D/Resources/tsbPhone.svg" "$ICONS/scalable/apps/tsbPhone.svg"
# the file name must be the app id of the window (the executable's name) for Wayland
cat > "$APPS/tsbPhone.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=tsbPhone
GenericName=Telefon
Comment=Anrufe des Android-Telefons am Desktop führen (Bluetooth-Freisprechen)
Exec="$EXE"
Icon=tsbPhone
Terminal=false
Categories=Network;Telephony;
Keywords=Telefon;Anruf;Bluetooth;Android;phone;call;
StartupWMClass=tsbPhone
DESK
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q "$ICONS" 2>/dev/null
echo "tsbPhone added to the start menu"
