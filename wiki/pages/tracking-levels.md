---
title: Tracking untracked apps (certain, likely, guess)
type: concept
sources: [src/friendly_app_manager/tracking.py, src/friendly_app_manager/backends/manual.py, src/friendly_app_manager/desktop.py, tests/test_uninstall.py, tests/test_other_backends.py]
updated: 2026-12-01
---

# Tracking untracked apps

Apps no package manager knows about (a folder in `~/Downloads`, a vendor installer in `/opt`) are tracked on a best-effort basis.
Each file the app thinks belongs to the app gets a confidence level, defined in `tracking.py`:

| Level | Meaning | Selected by default |
|---|---|---|
| certain | the launcher or the program folder itself, found by following the menu entry | yes |
| likely | things that point at the program (icons, autostart) or data folders named like it | yes |
| guess | folders whose name only looks similar | **never**; the user must tick them |

The user is warned before uninstalling such an app, because nothing guarantees the list is complete.

Why folders like `~/Downloads`, `/opt` and `~/.local/share` are never an app's own folder: they hold many apps
(`_SHARED_BELOW_HOME`). Generic names (`data`, `lib`, `config`, ...) are never used to match a data folder.

**Leftover launchers are not apps.** A launcher whose program no longer exists is skipped, in two places. `desktop.parse` marks an entry
hidden when its `TryExec` program is not a runnable file (the freedesktop rule; menus do the same). `backends/manual.py` skips a launcher whose
`Exec` target is missing or is a folder. Found on the author's machine: Telegram had left `org.telegram.desktop._<hash>.desktop` pointing at
`~/Downloads/Telegram/Telegram`, which was an empty folder. It showed up as a second "Telegram" next to the real Flatpak one and was first
wrongly explained as "two real installs". A folder passes `os.access(path, X_OK)`, so check `isfile` too.
Showing such leftovers as a separate "leftover shortcuts" list could be a useful feature later; as "apps" they mislead.

Whatever is found still has to pass [delete safety](delete-safety.md). A future app-knowledge wiki could move an entry from "guess" to
"likely" but must not skip that check.
