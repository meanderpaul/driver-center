#!/bin/sh
# Build dist/driver-center_<version>_all.deb from this source tree.
set -eu
cd "$(dirname "$0")"
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/driver_center/__init__.py)
APP_ID=io.github.meanderpaul.DriverCenter
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT

install -d "$ROOT/DEBIAN" "$ROOT/usr/bin" "$ROOT/usr/lib/driver-center" \
    "$ROOT/usr/libexec/driver-center" "$ROOT/usr/share/applications" \
    "$ROOT/usr/share/metainfo" "$ROOT/usr/share/icons/hicolor/scalable/apps" \
    "$ROOT/usr/share/polkit-1/actions" "$ROOT/usr/share/doc/driver-center"

cp -r src/driver_center "$ROOT/usr/lib/driver-center/"
find "$ROOT/usr/lib/driver-center" -name __pycache__ -prune -exec rm -rf {} +
install -m 755 helper/driver-center-helper "$ROOT/usr/libexec/driver-center/"
cat > "$ROOT/usr/bin/driver-center" <<'PY'
#!/usr/bin/python3
import sys

sys.path.insert(0, "/usr/lib/driver-center")

from driver_center.main import main  # noqa: E402

sys.exit(main())
PY
chmod 755 "$ROOT/usr/bin/driver-center"
install -m 644 data/$APP_ID.desktop "$ROOT/usr/share/applications/"
install -m 644 data/$APP_ID.metainfo.xml "$ROOT/usr/share/metainfo/"
install -m 644 data/$APP_ID.svg "$ROOT/usr/share/icons/hicolor/scalable/apps/"
install -m 644 data/$APP_ID.policy "$ROOT/usr/share/polkit-1/actions/"
install -m 644 README.md packaging/copyright "$ROOT/usr/share/doc/driver-center/"
install -m 755 packaging/postinst packaging/postrm "$ROOT/DEBIAN/"

SIZE=$(du -sk "$ROOT/usr" | cut -f1)
cat > "$ROOT/DEBIAN/control" <<CTRL
Package: driver-center
Version: $VERSION
Section: admin
Priority: optional
Architecture: all
Installed-Size: $SIZE
Maintainer: Meanderpaul <meanderpaul@users.noreply.github.com>
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.4), pciutils, usbutils, kmod, pkexec | policykit-1
Recommends: ubuntu-drivers-common, fwupd, mokutil
Homepage: https://github.com/meanderpaul/driver-center
Description: Friendly driver and firmware manager for Ubuntu
 Driver Center shows the drivers your computer is using, grouped by type
 (graphics, network, sound and more), and warns when a device has no
 driver. When something isn't working it can find other drivers, such as
 NVIDIA graphics or Broadcom Wi-Fi, and install them in one click. It also
 updates BIOS, SSD and dock firmware through fwupd, keeps a history of
 changes you can undo, and guides you through Secure Boot key enrollment.
 Designed to feel familiar to people coming from Windows.
CTRL
(cd "$ROOT" && find usr -type f -exec md5sum {} + > DEBIAN/md5sums)

mkdir -p dist
dpkg-deb --root-owner-group --build "$ROOT" "dist/driver-center_${VERSION}_all.deb"
echo "Built dist/driver-center_${VERSION}_all.deb"
