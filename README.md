# Friendly App Manager

One clear list of **everything installed on your Linux system**, no matter how it got there.
Built for people switching from Windows who miss the Control Panel's "Apps & features".

> **Status: v0.1, read-only.** You can see and search everything. Uninstalling is not built yet.

## Why

Linux software managers show a few thousand packages in one pile: apps, libraries and system
files mixed together. Apps installed by hand don't show up at all. This tool:

- Splits your system into four tabs: **Apps**, **Command-line tools**, **Libraries**, **System**.
- Shows apps by their real name and icon ("LibreOffice Writer"), not the package name.
- Finds apps installed with apt, Flatpak, Snap, AppImage, **and by hand** (tarballs, vendor installers).
- Tells you which apps need each library, and which libraries nothing needs any more.
- Has one search bar that covers every tab, with filters to narrow it down.

## Run it

Needs Debian/Ubuntu (or derivative), Python 3.10+, GTK 4 and libadwaita. Use the **system** Python,
which ships the GTK bindings (`python3-gi`, `gir1.2-adw-1`):

```sh
git clone https://github.com/akravah/friendly-app-manager
cd friendly-app-manager
PYTHONPATH=src /usr/bin/python3 -m friendly_app_manager.gui
```

Command line (plain Python, no GTK needed):

```sh
PYTHONPATH=src python3 -m friendly_app_manager list firefox
PYTHONPATH=src python3 -m friendly_app_manager list --tab libraries --json
PYTHONPATH=src python3 -m friendly_app_manager show firefox-esr --files
```

It scans once when you open it (about 2-3 seconds), shows the previous scan instantly meanwhile,
and does nothing after you close it. No background service.

## How it decides what is what

| Tab | Rule |
|---|---|
| Apps | Has a menu launcher (`.desktop`), or is a Flatpak / Snap / AppImage app |
| Command-line tools | Installs a program in `/usr/bin` but has no launcher |
| Libraries | Libraries, plugins, data and development files; Flatpak runtimes |
| System | Essential/required packages **and everything they depend on** (so `libc6` lands here) |

"Unused" comes straight from `apt-get -s autoremove`, so it matches what apt itself would clean up.

## Limits (v0.1)

- Debian-family only so far. Other distros are welcome as contributions.
- **Manual installs are detected from their menu launcher.** Installs with no launcher aren't found yet,
  and their size shows as unknown.
- pip / npm / cargo tools aren't listed yet.
- Nothing can be uninstalled yet.

## Roadmap

1. **v0.1** read-only inventory with Libraries tab and search (this release)
2. Uninstall for apt, Flatpak and Snap, with options to keep settings/data and to remove libraries that become unused
3. Uninstall for manually installed apps, listing every file we think belongs to it with a confidence level,
   and warning before deleting

## Develop

```sh
/usr/bin/pytest
```

Each package source is a small backend in `src/friendly_app_manager/backends/`. The core and CLI use only the
standard library; GTK is only needed for `gui.py`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
