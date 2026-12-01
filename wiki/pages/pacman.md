---
title: pacman (Arch, Manjaro, EndeavourOS)
type: package-manager
sources: [src/friendly_app_manager/backends/pacman.py, src/friendly_app_manager/backends/managers.py, tests/test_rpm_pacman.py, wiki/raw/2026-12-01-ci-distros-run-46697559157.txt]
updated: 2026-12-01
---

# pacman

- **Packages:** `pacman -Qi` (blocks separated by blank lines; long values continue on indented lines), files from `pacman -Ql`
  (`name /path`, folders end with a slash and are skipped).
- **Dependencies** carry versions and library names (`libcap.so=2-64`, `foo>=1.0`); versions are dropped before matching against `Provides`.
- **Installed on purpose:** `Install Reason : Explicitly installed`. **Orphans:** `pacman -Qdtq`.
- **Base system:** a name pattern (`base`, `linux*`, `pacman`, `glibc`, `bash`, ...) plus `HoldPkg` from `/etc/pacman.conf`.
- **Preview works as a normal user:** `pacman -Rc --print --print-format %n <pkg>` for the plain removal and `-Rcs` for the version that also takes unneeded dependencies.
  Prompt lines in the output (for example the HoldPkg warning) are not package names and are filtered out.
- **Remove:** `pacman -R --noconfirm` or `-Rn` to purge settings.
- Python 3.12 warns about positional `maxsplit` in `re.split`; the code uses `maxsplit=1`.

**Verified** on a real Arch container and in CI (scan, list, preview, base locked, real uninstall).
**Not verified:** the GTK window and `pkexec` on Arch. See [testing on real distributions](testing-on-real-distros.md).
