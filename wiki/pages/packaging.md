---
title: Packaging (.deb, Arch, install.sh)
type: decision
sources: [scripts/build-deb.sh, packaging/arch/PKGBUILD, packaging/arch/README.md, install.sh, packaging/org.akravah.FriendlyAppManager.desktop]
updated: 2026-12-01
---

# Packaging

Three ways to install, all from the same files in `packaging/`:

- **`install.sh`**: for one user, no password, everything under the home folder. The wrapper scripts are generated with the install path baked in,
  and the `.desktop` file's `@BIN@` placeholder is replaced by that folder.
- **`.deb`** (`scripts/build-deb.sh`): installs the code to `/usr/lib/python3/dist-packages`, two wrappers to `/usr/bin`, the launcher and icon under `/usr/share`.
  For packages `@BIN@/` is removed, so the launcher runs plain `friendly-app-manager-gui`.
  `Depends` includes `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1` and `pkexec | policykit-1`. `postinst` byte-compiles; `postrm` deletes the folder
  so those `.pyc` files do not stay behind.
- **Arch** (`packaging/arch/PKGBUILD`): builds from the tagged GitHub tarball and installs to the interpreter's `purelib` folder.
  The checksum is `SKIP` in the repository so it always builds; the AUR upload needs `updpkgsums` first (see `packaging/arch/README.md`).
  Nothing has been uploaded to the AUR: that needs the maintainer's own AUR account.

Both wrappers run `/usr/bin/python3` on purpose: the window needs the system Python that ships the GTK bindings.

**Verified:** the `.deb` was installed in clean Debian 13 and Ubuntu 24.04 containers and the Arch package built with `makepkg` and installed in a clean Arch container.
Each ran a scan as a normal user, found itself in the list, refused to uninstall `bash`, and imported the window code. The `.deb` and the Arch package also removed cleanly.
**Not verified:** starting the window and the menu entry from a package, on any distribution; `desktop-file-validate`.

**Gotchas**
- `dpkg-deb` keeps the builder's umask: with `umask 002` the package had `775`/`664` modes. The script now forces `755`/`644`.
- Docker on the author's machine only shares paths under `/home`; mounting `/tmp` fails with "mounts denied".
- Flathub is a poor fit: a sandboxed app cannot see or remove the host's packages. An AppImage or distro packages work better.
- An Ubuntu container once failed with "Could not resolve archive.ubuntu.com" while installing the dependencies. It was the network, and the retry passed.
