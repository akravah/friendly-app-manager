---
title: apt (Debian, Ubuntu, Mint)
type: package-manager
sources: [src/friendly_app_manager/backends/apt.py, src/friendly_app_manager/backends/managers.py, tests/test_uninstall.py]
updated: 2026-12-01
---

# apt

The reference backend and the one the app was developed on. Verified on the author's Debian machine, including the real window and `pkexec`.

- **Packages:** read with `dpkg-query`. `apt.py` now holds only the dpkg parsing; everything shared lives in `native.py`
  (see [tabs and the base system](tabs-and-base-system.md)).
- **Preview:** `apt-get -s remove <pkg>` and `apt-get -s --auto-remove remove <pkg>`, run at the same time. The `Remv` lines are the packages that go.
  The second command is what gives the "also remove libraries that become unused" choice.
- **Remove:** `apt-get remove -y` or `purge -y` (purge also deletes the package's settings), under `DEBIAN_FRONTEND=noninteractive`.
- **Several architectures:** `libc6:amd64` and `libc6:i386` become one row; the native architecture is the one shown.
- Debian marks packages `required`/`important`; this counts as base system.

When the shared code was moved out of `apt.py`, the item output on the real machine was compared byte for byte with the old code and was identical.
