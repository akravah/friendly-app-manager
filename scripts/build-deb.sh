#!/bin/sh
# Builds dist/friendly-app-manager_<version>_all.deb from this checkout. Needs dpkg-deb (any Debian-family system).
#   scripts/build-deb.sh
#   sudo apt install ./dist/friendly-app-manager_*_all.deb
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
version=$(sed -n 's/^version = "\(.*\)"/\1/p' "$here/pyproject.toml")
id=org.akravah.FriendlyAppManager
pkg=friendly-app-manager
stage="$here/build/deb/$pkg"
out="$here/dist"
maintainer=$(git -C "$here" config user.name 2>/dev/null || echo akravah)
email=$(git -C "$here" config user.email 2>/dev/null || echo "akravah@users.noreply.github.com")

rm -rf "$stage"
mkdir -p "$stage/DEBIAN" "$stage/usr/bin" "$stage/usr/lib/python3/dist-packages" \
    "$stage/usr/share/applications" "$stage/usr/share/icons/hicolor/scalable/apps" "$stage/usr/share/doc/$pkg" "$out"

cp -r "$here/src/friendly_app_manager" "$stage/usr/lib/python3/dist-packages/"
find "$stage" -name __pycache__ -type d -prune -exec rm -rf {} +
install -m 755 "$here/packaging/friendly-app-manager" "$here/packaging/friendly-app-manager-gui" "$stage/usr/bin/"
sed 's|@BIN@/||' "$here/packaging/$id.desktop" > "$stage/usr/share/applications/$id.desktop"
install -m 644 "$here/packaging/$id.svg" "$stage/usr/share/icons/hicolor/scalable/apps/$id.svg"
install -m 644 "$here/LICENSE" "$stage/usr/share/doc/$pkg/copyright"
install -m 644 "$here/README.md" "$stage/usr/share/doc/$pkg/README.md"

cat > "$stage/DEBIAN/control" <<EOF
Package: $pkg
Version: $version
Section: admin
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, pkexec | policykit-1
Recommends: libglib2.0-bin
Maintainer: $maintainer <$email>
Homepage: https://github.com/akravah/friendly-app-manager
Description: See, search and uninstall everything installed on your computer
 The Control Panel's "Apps & features" for Linux. One clear list of apps, command-line tools,
 libraries and system packages, whatever way they were installed (apt, Flatpak, Snap, AppImage,
 by hand), with their size including their data, where they live, and a safe full or partial
 uninstall. The system itself is locked. Only the uninstall step asks for your password.
EOF

cat > "$stage/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
python3 -m compileall -q /usr/lib/python3/dist-packages/friendly_app_manager >/dev/null 2>&1 || true
EOF
cat > "$stage/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
case "$1" in remove|purge) rm -rf /usr/lib/python3/dist-packages/friendly_app_manager ;; esac
EOF
chmod -R u=rwX,go=rX "$stage"  # 755 / 644 whatever the umask of the person building it
chmod 755 "$stage/DEBIAN/postinst" "$stage/DEBIAN/postrm"

deb="$out/${pkg}_${version}_all.deb"
dpkg-deb --root-owner-group --build "$stage" "$deb" >/dev/null
echo "Built $deb"
