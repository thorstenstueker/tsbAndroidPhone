#!/bin/sh
# Builds tsbPhone and packs it as .rpm and .deb for x86-64 Linux.
# Needs: the tsbNeoBasic compiler (TSBNB, default ~/Schreibtisch/tsbNeoBasic-linux-x64/tsbneobasic)
# and podman (rpmbuild and dpkg-deb run in Fedora and Debian containers).
# Result in dist/: tsbphone-<version>-1.x86_64.rpm, tsbphone_<version>-1_amd64.deb,
# tsbphone-<version>.cdx.json (SBOM, CycloneDX 1.6) and SHA512SUMS
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TSBNB="${TSBNB:-$HOME/Schreibtisch/tsbNeoBasic-linux-x64/tsbneobasic}"
VERSION="${VERSION:-1.1.0}"
STAGE="$ROOT/build/stage"
OUT="$ROOT/dist"

"$TSBNB" build "$ROOT/apps/tsbPhone/tsbPhone.tsbnbproj" --release -o "$ROOT/build/release"
mkdir -p "$OUT"
# SBOM (CycloneDX 1.6, for the Cyber Resilience Act) of exactly this executable
python3 "$ROOT/packaging/make-sbom.py" "$ROOT/build/release/tsbPhone.cdx.json" "$ROOT/build/release/tsbPhone" \
  "$VERSION" "$OUT/tsbphone-$VERSION.cdx.json"

rm -rf "$STAGE" && mkdir -p "$STAGE/usr/bin" "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/doc/tsbphone" "$STAGE/usr/share/licenses/tsbphone" "$OUT"
install -m 755 "$ROOT/build/release/tsbPhone" "$STAGE/usr/bin/tsbPhone"
for s in 16 24 32 48 64 128 256 512; do
  install -D -m 644 "$ROOT/apps/tsbPhone/Resources/hicolor/tsbPhone-$s.png" \
    "$STAGE/usr/share/icons/hicolor/${s}x${s}/apps/tsbPhone.png"
done
install -D -m 644 "$ROOT/apps/tsbPhone/Resources/tsbPhone.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/tsbPhone.svg"
install -m 644 "$ROOT/README.md" "$ROOT/docs/VERBINDEN.md" "$STAGE/usr/share/doc/tsbphone/"
install -m 644 "$OUT/tsbphone-$VERSION.cdx.json" "$STAGE/usr/share/doc/tsbphone/sbom.cdx.json"
install -m 644 "$ROOT/LICENSE" "$STAGE/usr/share/licenses/tsbphone/LICENSE"
# the desktop file's name and StartupWMClass must match the executable (Wayland app id)
cat > "$STAGE/usr/share/applications/tsbPhone.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=tsbPhone
GenericName=Telefon
GenericName[en]=Phone
Comment=Am Linux-Desktop telefonieren: über das Android-Telefon (Bluetooth) und über sipgate
Comment[en]=Phone calls on the Linux desktop: through your Android phone (Bluetooth) and sipgate
Exec=tsbPhone
Icon=tsbPhone
Terminal=false
Categories=Network;Telephony;
Keywords=Telefon;Anruf;Bluetooth;Android;phone;call;sipgate;VoIP;SIP;
StartupWMClass=tsbPhone
DESK

SUMMARY="Phone calls on the Linux desktop: Android phone (Bluetooth) and sipgate (SIP)"
DESCRIPTION="tsbPhone makes the PC a Bluetooth hands-free unit for an Android phone: dial, answer, reject, hold and hang up calls, with call audio on the PC's speaker and microphone, desktop notifications, the phone's contacts and a call history. A sipgate account can be used as a second line (SIP over TLS, encrypted sound). Needs PipeWire with its telephony service (org.pipewire.Telephony, PipeWire 1.4 or newer)."

# --- rpm (Fedora container) ---
cat > "$ROOT/build/tsbphone.spec" <<SPEC
%global debug_package %{nil}
%global __os_install_post %{nil}
Name:           tsbphone
Version:        $VERSION
Release:        1
%global source_date_epoch_from_changelog 0
Summary:        $SUMMARY
License:        MIT
URL:            https://github.com/thorstenstueker/tsbAndroidPhone
BuildArch:      x86_64
AutoReqProv:    no
Requires:       glibc, gtk3, pulseaudio-libs, dbus-libs, pipewire >= 1.4, pipewire-pulseaudio, wireplumber, bluez, bluez-obexd, pulseaudio-utils, libsecret

%description
$DESCRIPTION

%install
cp -a /stage/. %{buildroot}/

%files
/usr/bin/tsbPhone
/usr/share/applications/tsbPhone.desktop
/usr/share/icons/hicolor/*/apps/tsbPhone.*
%doc /usr/share/doc/tsbphone
%license /usr/share/licenses/tsbphone/LICENSE
SPEC
podman run --rm -v "$STAGE:/stage:ro,Z" -v "$ROOT/build/tsbphone.spec:/tsbphone.spec:ro,Z" -v "$OUT:/out:Z" \
  registry.fedoraproject.org/fedora:44 sh -c \
  'dnf -q -y install rpm-build >/dev/null && rpmbuild -bb --define "_rpmdir /out" --define "_build_name_fmt %{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm" /tsbphone.spec >/dev/null'

# --- deb (Debian container) ---
DEB="$ROOT/build/deb"
rm -rf "$DEB" && cp -a "$STAGE" "$DEB" && mkdir -p "$DEB/DEBIAN"
mkdir -p "$DEB/usr/share/doc/tsbphone" && mv "$DEB/usr/share/licenses/tsbphone/LICENSE" "$DEB/usr/share/doc/tsbphone/copyright" && rm -rf "$DEB/usr/share/licenses"
SIZE=$(du -sk "$DEB/usr" | cut -f1)
cat > "$DEB/DEBIAN/control" <<CTRL
Package: tsbphone
Version: $VERSION-1
Section: comm
Priority: optional
Architecture: amd64
Maintainer: thorstenstueker <78673100+thorstenstueker@users.noreply.github.com>
Installed-Size: $SIZE
Depends: libc6, libgtk-3-0t64 | libgtk-3-0, libpulse0, libdbus-1-3, pipewire (>= 1.4), pipewire-pulse, wireplumber, bluez, bluez-obexd, pulseaudio-utils, libsecret-1-0
Homepage: https://github.com/thorstenstueker/tsbAndroidPhone
Description: $SUMMARY
 $DESCRIPTION
CTRL
podman run --rm -v "$DEB:/pkg:Z" -v "$OUT:/out:Z" docker.io/library/debian:trixie \
  sh -c "dpkg-deb --root-owner-group -Zxz --build /pkg /out/tsbphone_${VERSION}-1_amd64.deb >/dev/null"
(cd "$OUT" && sha512sum tsbphone-$VERSION.cdx.json tsbphone-$VERSION-1.x86_64.rpm tsbphone_$VERSION-1_amd64.deb > SHA512SUMS)
ls -l "$OUT"
