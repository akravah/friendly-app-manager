---
title: What the app may delete
type: concept
sources: [src/friendly_app_manager/tracking.py, tests/test_uninstall.py, tests/test_rpm_pacman.py]
updated: 2026-12-01
---

# What the app may delete

Deleting is decided in one place: `tracking.unsafe_reason(path, home, owns)`. It returns the reason a path is refused,
or an empty string when it may go. It is an **allow-list**, not a block-list.

A path may be deleted only if all of these hold:
- it is a clean absolute path with no `..`;
- it is inside `/opt`, `/usr/local`, the user's home, or is a single launcher or icon file in `/usr/share/applications`, `/usr/share/pixmaps`, `/usr/share/icons`;
- it is not one of the shared or personal folders (`/usr`, `/etc`, `~/Documents`, `~/.config`, `~/.ssh`, `~/.gnupg`, ...);
- no software package owns it (see [owned paths](owned-paths.md)).

Symlinks are followed for every component except the last, so the check judges where a delete would actually act.

Anything owned by a package is removed only through the package manager, never by deleting files
(see [the uninstall flow](uninstall-flow.md)).

Consequences worth remembering:
- Every feature that deletes files, including data-only uninstall and the "guess" level of
  [tracking](tracking-levels.md), goes through this function. A new feature must not add a second path to deletion.
- The wiki and any future knowledge base about apps can only *explain* or raise a confidence level. They never loosen this list.
