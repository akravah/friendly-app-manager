---
title: Tracking untracked apps (certain, likely, guess)
type: concept
sources: [src/friendly_app_manager/tracking.py, src/friendly_app_manager/backends/manual.py, tests/test_uninstall.py]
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

Whatever is found still has to pass [delete safety](delete-safety.md). A future app-knowledge wiki could move an entry from "guess" to
"likely" but must not skip that check.
