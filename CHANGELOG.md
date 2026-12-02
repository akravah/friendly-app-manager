# Changelog

## Unreleased
- **Leftover shortcuts.** A menu shortcut whose program is gone (or is just a folder) is no longer listed as an app. It appears in a separate
  "Leftover shortcuts" tab, shown only when there is something to show, and is left out of search and of the command line's name matching
  (`friendly-app-manager list --tab leftovers`; remove one by its exact id). Removing one deletes only the shortcut file.
- Fixed: a stale shortcut (Telegram's, pointing at an empty download folder) showed up as a second "Telegram" next to the real app.
- Launchers whose `TryExec` program is missing are treated as hidden, as desktop menus do.

## 0.5.0
- Fedora, RHEL-family (AlmaLinux, Rocky, CentOS) and openSUSE support (`dnf`, `zypper`), and Arch family support (`pacman`): the full inventory,
  Libraries and System tabs, "unused", and uninstall, as on Debian.
- The delete-safety check now knows the rpm and pacman file databases, and refuses to delete anything if a database cannot be read.
- `scripts/test-distros.sh` tests all of this against real distributions in Docker.
- `.deb` package (`scripts/build-deb.sh`) and Arch `PKGBUILD` (`packaging/arch`), each tested in a clean container.
- A project wiki in `wiki/` (how each package manager behaves and why the rules are what they are), with a lint check run by the tests.
- `docs/demo.gif`, made by `scripts/make-demo.py` from sample data.

## 0.4.0
- `install.sh`: installs a menu entry, icon and terminal commands for the current user, no password needed.
- Every app shows what it keeps in your home folder and counts it in its size: package, Flatpak, Snap,
  AppImage and manual apps. Package apps use the name of their own menu entry ("Steam", not "Install Steam").
- Partial uninstall: keep the app, delete only its data (`--data-only`).
- Action buttons under the search bar; sort by name or size; sort and filter panel instead of a pop-up.
- System items show their path (read-only).
- CLI `uninstall` accepts a partial name when it matches one item.

## 0.3.0
- Uninstall for manually installed apps and AppImages: every file we think belongs to the app, with a confidence
  level (certain / likely / guess), a warning, and Trash-first removal.

## 0.2.0
- Uninstall for apt, Flatpak and Snap, with options to keep settings and to remove libraries that become unused.

## 0.1.0
- Read-only inventory: Apps, Command-line tools, Libraries, System; one search bar; cached scan.
