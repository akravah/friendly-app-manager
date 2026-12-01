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

## Testing on other distributions

`scripts/test-distros.sh` runs the real tool inside Fedora, Arch and openSUSE containers (needs Docker): it scans, previews an uninstall as a normal
user, checks the base system is locked, and really uninstalls a small package. Run it after touching a package-manager backend.
Unit tests use real command output as fixtures (see `tests/test_rpm_pacman.py`); add yours the same way.

## Packages and the demo

- `scripts/build-deb.sh` builds `dist/friendly-app-manager_<version>_all.deb`. `packaging/arch/PKGBUILD` builds the Arch package.
  Change the version in `pyproject.toml`, the `PKGBUILD` and the changelog together.
- `PYTHONPATH=src /usr/bin/python3 scripts/make-demo.py` redraws `docs/demo.gif` from made-up sample data (it never scans your machine).

## The wiki

`wiki/` holds what the code does not say: how each package manager really behaves, why a rule exists, what was tried and failed.
Start at `wiki/index.md`. It is kept up to date by an LLM following the rules in `wiki/CLAUDE.md`, and reviewed in pull requests like code.
If you learn something non-obvious (a package manager quirk, a failure on your distribution), add the real output to `wiki/raw/`
and update the pages it touches. `python3 scripts/wiki_lint.py` (also run by `pytest`) checks that links, sources and the index are consistent.

## Ground rules

- **Anything that deletes files must be conservative.** Deletion is allowed only through `tracking.unsafe_reason`,
  which is an allow-list. Never loosen it without a test showing why the new path is safe.
- **No shell strings.** Commands are argument lists. Anything needing root goes through `pkexec`.
- **Tell people before you change things.** Uninstall always shows a plan first. Keep it that way.
- **Plain language.** Texts are for people leaving Windows, not for sysadmins.
- Add a test for what you change. Package managers are faked in tests; nothing should touch the real system.

## Good first areas

- More package managers (apk, xbps, portage, nix). Each is a small module in `src/friendly_app_manager/backends/`: read the database into
  `native.Pkg` records and the files each package owns, then call `native.build_items`. Add how to preview and run a removal in `managers.py`,
  and teach `tracking.OwnedPaths` about its file lists (the delete-safety check must know them).
- pip / npm / cargo tools.
- Manual installs that have no menu entry.
- Packaging: `.deb`, Flatpak, AppImage.
- Translations.

## Reporting bugs

Please include your distribution and how the app was installed. For uninstall issues, paste the output of
`friendly-app-manager uninstall "<name>" --dry-run`.
