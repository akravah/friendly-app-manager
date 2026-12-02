---
title: Tabs, the base system and "used by"
type: concept
sources: [src/friendly_app_manager/backends/native.py, src/friendly_app_manager/models.py, tests/test_rpm_pacman.py]
updated: 2026-12-01
---

# Tabs, the base system and "used by"

All system package managers share `backends/native.py`. A backend only reads its database into `Pkg` records plus the launchers and
programs each package owns; `build_items` does the rest.

**Which tab.** `classify` decides:
- a package with a menu launcher is an **app**, unless it is part of the base;
- the **base system** (essential packages, kernels, and everything they need) goes to **System**;
- library-like sections go to **Libraries**; a package with a program in a `bin` folder is a **command-line tool**; support files default to Libraries.

**The base is a closure.** `system_closure` starts from packages the distribution marks essential and adds everything they depend on.
This is why `libc6` stays out of the Libraries tab even though dpkg only calls it optional. Backends without package sections
(rpm, pacman) guess "library" from the name (`lib*`, `*-libs`, `*-devel`).

**"Used by".** For each app, `compute_used_by` walks its dependencies and records the app against every library it reaches.
The walk **stops at system packages**; without that, libc would be "used by" every app on the machine.
A library with a non-empty "used by" is locked in the uninstall dialog.

**"Unused"** is true only when the package manager itself says nothing needs the package (autoremove candidates, `pacman -Qdtq`,
dnf `--unneeded`, zypper `--unneeded`). The app never decides this on its own.

**Names.** Package apps are shown under their launcher's name ("Telegram", not `telegram-desktop`).
Two entries with the same name are not necessarily two installs: see the leftover launchers in [tracking levels](tracking-levels.md).
