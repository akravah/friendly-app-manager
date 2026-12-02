# Friendly App Manager

**The Control Panel's "Apps & features" for Linux.** One clear list of everything installed on your computer,
no matter how it got there, with its size, its data, where it lives, and a safe way to uninstall it fully or partly.

Built for people switching from Windows. Licensed GPL-3.0-or-later. Forks and contributions are welcome.

![Searching for Steam, seeing its 13 GB of data, the uninstall plan, then libraries that apps need or nothing needs](docs/demo.gif)

*Sample data, not a real machine. `scripts/make-demo.py` regenerates this.*

> **Status: v0.5 (early).** Everything below works and is tested, but the password-protected uninstall steps
> have had little real-world use so far. Try it on something you don't mind losing first, and read the plan it
> shows before you confirm. See [Limits](#limits).

## The problems this solves

| The problem on Linux | What Friendly App Manager does |
|---|---|
| There is no single place that lists everything installed. Software centres show one source; the rest is invisible. | One list for system packages (apt, dnf, zypper, pacman), Flatpak, Snap, AppImage **and apps installed by hand** (tarballs, vendor installers). |
| Package managers show thousands of entries: apps mixed with libraries and system files. | Four tabs: **Apps**, **Command-line tools**, **Libraries**, **System**. Most people only ever need the first. A fifth, **Leftover shortcuts**, appears only if menu shortcuts were left behind by apps deleted by hand; they are kept out of search and the Apps list, and removing one deletes only the shortcut. |
| Apps appear under package names ("steam-installer") or as tiny stubs. Steam shows as 129 KB while 13 GB sits in your home folder. | Apps use the name in their own menu entry ("Steam"), and their size **includes their data**: "13.3 GB (program 129 KB + your data 13.3 GB)". |
| You can't tell where an app lives or what files it keeps. | Every item shows its path, with *Copy path* and *Show in Files*, and apps list their data folders (*Show my data*). |
| Removing an app leaves its libraries behind, and removing a library can break other apps. | Libraries show which apps **need** them, and which are **unused**. Needed libraries are locked. Uninstalling an app can offer to remove the libraries that become unused. |
| Uninstalling means choosing between keeping everything and wiping everything. | Full uninstall, uninstall that keeps your settings (the default), or **partial**: keep the app and delete only its data. |
| Apps installed by hand have no uninstaller and no file list. | We follow the app's menu entry and list every file we think belongs to it, each with a confidence level, and warn you before deleting. |
| Terminal commands are scary and one typo can remove your system. | The system itself is locked. Every uninstall shows a plan first. Deleted home files go to the Trash. |
| Package manager tools run in the background, scan constantly, or run as root all the time. | It scans once per launch, shows the last scan instantly, and does nothing after you close it. No daemon. Only the uninstall step asks for your password. |

## Install

Works on any Linux with Python 3.10+, GTK 4 and libadwaita. Supported package managers:

| Family | Distributions | Package manager |
|---|---|---|
| Debian | Debian, Ubuntu, Mint, Pop!_OS, … | `apt` |
| Red Hat / SUSE (rpm) | Fedora, RHEL, AlmaLinux, Rocky, CentOS, openSUSE | `dnf` (also `yum` on RHEL 8+) and `zypper` |
| Arch | Arch, Manjaro, EndeavourOS, … | `pacman` |

Flatpak, Snap, AppImage and manually installed apps work on every distribution. Other package managers
(`apk`, `xbps`, `portage`, `nix`, …) are not supported yet; contributions are welcome.

**Debian, Ubuntu, Mint and friends:** download the `.deb` from the [latest release](https://github.com/akravah/friendly-app-manager/releases/latest) and run

```sh
sudo apt install ./friendly-app-manager_*_all.deb      # pulls in the GTK bindings it needs
```

**Arch, Manjaro, EndeavourOS:** build the package from the [PKGBUILD](packaging/arch/PKGBUILD) (see [packaging/arch](packaging/arch/README.md)):

```sh
mkdir fam && cd fam
curl -LO https://raw.githubusercontent.com/akravah/friendly-app-manager/main/packaging/arch/PKGBUILD
makepkg -si
```

**Any other distribution, or just for you (no password, nothing outside your home folder):**

```sh
# install the GTK bindings first if they are missing:
sudo apt install python3-gi gir1.2-adw-1       # Debian, Ubuntu, Mint, ...
sudo dnf install python3-gobject libadwaita    # Fedora
sudo pacman -S python-gobject libadwaita       # Arch
git clone https://github.com/akravah/friendly-app-manager
cd friendly-app-manager
./install.sh                                    # adds it to your applications menu
```

Then open **Friendly App Manager** from your applications menu, or run `friendly-app-manager-gui`.
Remove the `./install.sh` copy again with `./install.sh --uninstall`; the `.deb` and Arch package with your normal package manager.
The `.deb` (Debian 13, Ubuntu 24.04) and the Arch package were each installed and run in a clean container (scan, list, base system locked, window code loads).

To run straight from the source folder:

```sh
PYTHONPATH=src /usr/bin/python3 -m friendly_app_manager.gui
```

The window always runs on the **system** Python, which ships the GTK bindings. The command line works with any Python 3.10+.

## Using it

- **Search** is one bar over everything. Just start typing. The **⋮** button opens sort and filter options
  (sort by name or size, which tabs, which install source, "only things nothing needs").
- **Click an item** to see its details. The buttons (*Copy path*, *Show in Files*, *Show my data*, *Uninstall…*)
  appear under the search bar so they never scroll out of sight.
- **System** items are locked (but you can still see where they live). **Libraries** that an installed app needs are locked too.

![The uninstall plan for Steam: keep data, remove unused libraries, files listed with confidence](docs/screenshots/uninstall.png)

### Command line

```sh
friendly-app-manager list firefox                       # search everything
friendly-app-manager list --tab libraries --json        # machine-readable
friendly-app-manager show firefox-esr --files
friendly-app-manager uninstall steam --dry-run          # shows the plan, changes nothing
friendly-app-manager uninstall steam --data-only        # keep the app, delete only its data
friendly-app-manager uninstall vlc --delete-data --remove-unused
```

`uninstall` accepts a partial name when it matches exactly one item. With `--yes` it needs the exact name.

## Uninstalling

You always see a plan first: what goes, what else goes with it, and how much space you get back. Nothing happens until you confirm.

- **Keep my settings and data** is on by default. Untick it to include the app's data in the removal.
- **Keep the app installed and only delete its data** is the partial uninstall (package, Flatpak and Snap apps).
- **Also remove libraries that become unused** shows exactly which ones. It is off by default.
- If removing something would also remove other software, you are told which. If that would take part of the base system, it is locked.
- Software packages and Snaps ask for your password through the desktop's own prompt (`pkexec`). Flatpak uses its own.

**Apps installed by hand** have no official file list, so each file we find gets a confidence level:

| Level | Meaning | Ticked by default |
|---|---|---|
| Certain | The program folder and menu entry, command links into the folder | yes |
| Likely | Icons, autostart entries, settings folders named exactly like the app | program files yes; settings only if you untick "keep my settings" |
| Guess | Folders with a similar name | never |

Files in your home folder go to the **Trash** first. Deletion is only ever allowed inside `/opt`, `/usr/local`, your home folder
and single launcher/icon files. System folders, personal folders (Documents, Downloads, …) and anything a software package
owns are refused no matter what. Apps spread across system folders (VMware, NVIDIA's installer) are locked with a pointer to
their own uninstaller. A menu entry whose program is already gone can be cleaned up.

## How it decides what is what

| Tab | Rule |
|---|---|
| Apps | Has a menu launcher (`.desktop`), or is a Flatpak / Snap / AppImage app |
| Command-line tools | Installs a program in `/usr/bin` but has no launcher |
| Libraries | Libraries, plugins, data and development files; Flatpak runtimes |
| System | Essential/required packages **and everything they depend on** (so `libc6` lands here) |

"Unused" comes straight from your package manager (`apt-get -s autoremove`, `pacman -Qdt`, `dnf repoquery --unneeded`,
`zypper packages --unneeded`), so it matches what it would clean up itself. Sizes of home-folder data
are measured in the background after the window opens and remembered for the next start.

## Limits

- Package managers: apt, dnf/yum, zypper and pacman. Others (apk, xbps, portage, nix) aren't supported yet.
- **Where it was tested.** Debian 13 on a real desktop, including the window. Fedora (dnf5), AlmaLinux 9 (dnf4), openSUSE Tumbleweed and Arch were tested
  in containers (`scripts/test-distros.sh`): scan, list, previewing an uninstall as a normal user, and a real uninstall as root. The window itself and
  the password prompt (`pkexec`) have **not** been run on those distributions yet; reports are very welcome.
- On openSUSE, and on dnf4 systems when it can't preview as a normal user, "libraries that become unused" isn't offered for an app,
  because those tools only simulate a removal as root. Packages that are *already* unused still show as unused and can be removed.
- Manual installs are detected from their menu launcher. Installs with no launcher aren't found yet.
- pip / npm / cargo tools aren't listed yet.
- For Python (pip) programs we remove their launcher and script and tell you the `pip uninstall` command for the rest.
- Data folders are matched by name, so "likely" is a good bet, not a guarantee. Read the list.
- Snap keeps its own month-long backup of data when you keep settings; we don't manage those snapshots.
- The password-protected uninstall steps have had limited real-world testing. Bug reports are very welcome.

## Roadmap

1. ✅ v0.1 read-only inventory, Libraries tab, search
2. ✅ v0.2 uninstall for apt, Flatpak, Snap
3. ✅ v0.3 uninstall for manually installed apps with confidence levels
4. ✅ v0.4 install script, real app names, data and total size, partial uninstall
5. ✅ v0.5 Fedora/RHEL/openSUSE (dnf, zypper) and Arch (pacman)
6. ✅ `.deb` and Arch (`PKGBUILD`) packages, project wiki
7. Next: AUR upload, rpm / AppImage packaging, more package managers, manual installs without a menu entry, pip/npm/cargo

## Contributing

Fork it, branch, and open a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to set up and the ground rules
(especially for anything that deletes files). Run the tests with `pytest`.

Each package source is a small backend in `src/friendly_app_manager/backends/`. The core and command line use only the standard library;
GTK is only needed for `gui.py`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
