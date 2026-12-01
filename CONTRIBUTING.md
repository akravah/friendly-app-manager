# Contributing

Thanks for helping make Linux easier to switch to. Fork the repository, make your change on a branch, and open a pull request.

## Set up

```sh
git clone https://github.com/<you>/friendly-app-manager
cd friendly-app-manager
pip install pytest        # or: sudo apt install python3-pytest
pytest                    # the core uses only the standard library
PYTHONPATH=src /usr/bin/python3 -m friendly_app_manager.gui   # needs python3-gi and gir1.2-adw-1
```

The window must run on the **system** Python, which ships the GTK bindings. The core and command line work on any Python 3.10+.

## Ground rules

- **Anything that deletes files must be conservative.** Deletion is allowed only through `tracking.unsafe_reason`,
  which is an allow-list. Never loosen it without a test showing why the new path is safe.
- **No shell strings.** Commands are argument lists. Anything needing root goes through `pkexec`.
- **Tell people before you change things.** Uninstall always shows a plan first. Keep it that way.
- **Plain language.** Texts are for people leaving Windows, not for sysadmins.
- Add a test for what you change. Package managers are faked in tests; nothing should touch the real system.

## Good first areas

- Other distributions (Fedora/dnf, Arch/pacman, openSUSE/zypper). Each source is a small module in `src/friendly_app_manager/backends/`.
- pip / npm / cargo tools.
- Manual installs that have no menu entry.
- Packaging: `.deb`, Flatpak, AppImage.
- Translations.

## Reporting bugs

Please include your distribution and how the app was installed. For uninstall issues, paste the output of
`friendly-app-manager uninstall "<name>" --dry-run`.
