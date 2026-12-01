# Friendly App Manager

One clear list of **everything installed on your Linux system**, no matter how it got there.
Built for people switching from Windows who miss the Control Panel's "Apps & features".

> **Status: v0.4.** You can see, search, uninstall, and install it as a normal menu application. Uninstall is tested with simulated package managers and
> a real end-to-end run for manual apps; the password-protected apt/Snap/Flatpak steps have not yet been
> exercised on a real removal. Try it on something you don't mind losing first.

## Why

Linux software managers show a few thousand packages in one pile: apps, libraries and system
files mixed together. Apps installed by hand don't show up at all. This tool:

- Splits your system into four tabs: **Apps**, **Command-line tools**, **Libraries**, **System**.
- Shows apps by their real name and icon ("LibreOffice Writer"), not the package name.
- Finds apps installed with apt, Flatpak, Snap, AppImage, **and by hand** (tarballs, vendor installers).
- Tells you which apps need each library, and which libraries nothing needs any more.
- Has one search bar that covers every tab, with filters to narrow it down.
- Uninstalls apps from every source, and shows exactly what will go before it does anything.

## Install it

```sh
git clone https://github.com/akravah/friendly-app-manager
cd friendly-app-manager
./install.sh            # for you only, no password; adds "Friendly App Manager" to your applications menu
./install.sh --uninstall
```

Needs Debian/Ubuntu (or derivative), Python 3.10+, GTK 4 and libadwaita (`python3-gi`, `gir1.2-adw-1`).
The window always runs on the **system** Python, which ships the GTK bindings.

To run straight from the source folder instead:

```sh
PYTHONPATH=src /usr/bin/python3 -m friendly_app_manager.gui
```

Command line (plain Python, no GTK needed):

```sh
PYTHONPATH=src python3 -m friendly_app_manager list firefox
PYTHONPATH=src python3 -m friendly_app_manager list --tab libraries --json
PYTHONPATH=src python3 -m friendly_app_manager show firefox-esr --files
PYTHONPATH=src python3 -m friendly_app_manager uninstall vlc --dry-run   # shows the plan, changes nothing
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

## Uninstalling

Click an item, then **Uninstall…** (or use `uninstall` on the command line). You always see a plan first:
what goes, what else goes with it, and how much disk space you get back. Nothing happens until you confirm.

- **Keep my settings and data** is on by default.
- **Also remove libraries that become unused** shows exactly which ones, and is off by default.
- Every app (software package, Flatpak, Snap, AppImage or manual) shows what it keeps in your home folder (Steam's 13 GB in `~/.steam`, for example), count it in their size, and call themselves by the name in their own menu entry ("Steam", not the package's "Install Steam"). That data stays unless you untick "Keep my settings and data" or tick it yourself, and it goes to the Trash first. **Keep the app installed and only delete its data** is the partial uninstall (`--data-only` on the command line), available for package, Flatpak and Snap apps; manual apps list their files individually.
- **System** items are locked. A **library** that an installed app needs is locked too; unused ones can go.
- If removing something would also remove other software, you are told which, and if that would take part of the
  base system with it, the uninstall is locked.
- Software packages and Snaps ask for your password through the desktop's own prompt (`pkexec`). Flatpak uses its own.

**Apps installed by hand** (tarballs, vendor installers, AppImages) have no official file list, so we follow the menu
entry and list every file we think belongs to the app, each with a confidence level:

| Level | Meaning | Ticked by default |
|---|---|---|
| Certain | The program folder and launcher the menu entry points at, command links into the folder | yes |
| Likely | Icons, autostart entries, settings folders named exactly like the app | program files yes; settings only if you untick "keep my settings" |
| Guess | Folders with a similar name | never |

Files in your home folder go to the Trash first. Deleting is only ever allowed inside `/opt`, `/usr/local`, your home
folder and single launcher/icon files; system folders, personal folders (Documents, Downloads, ...) and anything a
software package owns are refused no matter what. Apps spread across system folders (VMware, NVIDIA's installer)
are locked with a pointer to their own uninstaller. A menu entry whose program is already gone can be cleaned up.

## Limits

- Debian-family only so far. Other distros are welcome as contributions.
- **Manual installs are detected from their menu launcher.** Installs with no launcher aren't found yet,
  and their size shows as unknown.
- pip / npm / cargo tools aren't listed yet.
- Python (pip) programs: we remove their launcher and script and tell you the `pip uninstall` command for the rest.
- Snap data is kept by Snap's own month-long backup when you keep settings; we don't manage those snapshots.

## Roadmap

1. **v0.1** read-only inventory with Libraries tab and search
2. **v0.2** uninstall for apt, Flatpak and Snap, with options to keep settings/data and to remove libraries that become unused
3. **v0.3** uninstall for manually installed apps, listing every file we think belongs to it with a confidence level,
   and warning before deleting
4. **v0.4** `install.sh`: menu entry, icon and terminal command for the current user (this release)
5. Next: packaging (.deb / Flatpak / AppImage), detect manual installs that have no menu entry, list pip/npm/cargo tools

## Develop

```sh
/usr/bin/pytest
```

Each package source is a small backend in `src/friendly_app_manager/backends/`. The core and CLI use only the
standard library; GTK is only needed for `gui.py`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
