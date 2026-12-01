#!/bin/sh
# Installs Friendly App Manager for the current user: no password, nothing outside your home folder.
#   ./install.sh              install or update
#   ./install.sh --uninstall  remove it again
set -eu

here=$(cd "$(dirname "$0")" && pwd)
data="${XDG_DATA_HOME:-$HOME/.local/share}"
app="$data/friendly-app-manager"
bin="$HOME/.local/bin"
id=org.akravah.FriendlyAppManager

if [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$app"
    rm -f "$bin/friendly-app-manager" "$bin/friendly-app-manager-gui" \
        "$data/applications/$id.desktop" "$data/icons/hicolor/scalable/apps/$id.svg"
    command -v update-desktop-database >/dev/null && update-desktop-database "$data/applications" 2>/dev/null || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "$data/icons/hicolor" 2>/dev/null || true
    echo "Friendly App Manager was removed. Its cache (~/.cache/friendly-app-manager) was left; delete it if you like."
    exit 0
fi

# The window needs the system Python, which ships the GTK bindings; a Python in /usr/local does not have them.
if ! /usr/bin/python3 -c 'import gi; gi.require_version("Adw", "1")' 2>/dev/null; then
    echo "Missing GTK 4 / libadwaita bindings. Debian/Ubuntu: sudo apt install python3-gi gir1.2-adw-1 | Fedora: sudo dnf install python3-gobject libadwaita | Arch: sudo pacman -S python-gobject libadwaita" >&2
    exit 1
fi

rm -rf "$app"
mkdir -p "$app/bin" "$bin" "$data/applications" "$data/icons/hicolor/scalable/apps"
cp -r "$here/src/friendly_app_manager" "$app/"
find "$app" -name __pycache__ -type d -prune -exec rm -rf {} +
cp "$here/LICENSE" "$app/"

cat > "$app/bin/friendly-app-manager-gui" <<EOF
#!/bin/sh
PYTHONPATH="$app\${PYTHONPATH:+:\$PYTHONPATH}" exec /usr/bin/python3 -m friendly_app_manager.gui "\$@"
EOF
cat > "$app/bin/friendly-app-manager" <<EOF
#!/bin/sh
PYTHONPATH="$app\${PYTHONPATH:+:\$PYTHONPATH}" exec /usr/bin/python3 -m friendly_app_manager "\$@"
EOF
chmod 755 "$app/bin/"*
ln -sf "$app/bin/friendly-app-manager" "$bin/friendly-app-manager"
ln -sf "$app/bin/friendly-app-manager-gui" "$bin/friendly-app-manager-gui"

cp "$here/packaging/$id.svg" "$data/icons/hicolor/scalable/apps/$id.svg"
sed "s|@BIN@|$app/bin|" "$here/packaging/$id.desktop" > "$data/applications/$id.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$data/applications" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "$data/icons/hicolor" 2>/dev/null || true

echo "Installed. Find \"Friendly App Manager\" in your applications menu, or run: friendly-app-manager-gui"
case ":$PATH:" in *":$bin:"*) ;; *) echo "Note: $bin is not on your PATH, so the terminal command needs the full path." ;; esac
