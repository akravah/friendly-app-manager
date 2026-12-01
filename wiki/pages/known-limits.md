---
title: Known limits
type: decision
sources: [README.md, src/friendly_app_manager/backends/managers.py, CONTRIBUTING.md]
updated: 2026-12-01
---

# Known limits

- **Package managers:** apt, dnf, zypper and pacman (old CentOS 7 `yum` is untested). Not supported: apk (Alpine), xbps (Void), portage (Gentoo), nix.
  Adding one is described in `CONTRIBUTING.md`: a backend module, a `Manager` in `managers.py`, and file lists in
  [owned paths](owned-paths.md).
- **Clean-up suggestions** ("also remove libraries that become unused") are missing where the manager can only simulate as root:
  zypper, and dnf4 as a normal user. See [dnf and zypper](dnf-and-zypper.md).
- **Untested off Debian:** the GTK window and the `pkexec` password prompt.
- **No background service.** The list is cached and rescanned once per launch; this is a deliberate choice.
- A snap such as `gzdoom` can have no launcher, so it has no friendly app name.
- Not covered yet: pip, npm and cargo tools, manual installs without a menu entry, Flatpak/AppImage/rpm packaging of this app, and an AUR upload
  (see [packaging](packaging.md)).
