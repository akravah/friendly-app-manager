---
title: Finding an app's data in the home folder
type: concept
sources: [src/friendly_app_manager/tracking.py, src/friendly_app_manager/inventory.py, src/friendly_app_manager/uninstall.py, tests/test_home_data_and_paths.py, tests/test_real_app_view.py]
updated: 2026-12-01
---

# Finding an app's data

The goal copied from Windows' Control Panel: for every app show its name, its **total size including data**, where its data is,
and offer full or partial uninstall. Steam was the test case: its installer package is small, its games and libraries live in the home folder.

- `tracking.user_data(item, home, owns, sizes)` finds the data folders for any item; Flatpak and Snap get their sandbox data
  through `sandbox_data` (analysis of those items includes their data files).
- Sizes are slow to compute, so `inventory.scan_all(measure=False)` skips them and the window measures in the background
  (`measure_user_data`, then `_sizes_ready` in the GUI). The command line's `scan` measures them.
- `Item.total_size` is the program plus the data; `Item.data_size` is just the data.
- **Partial uninstall** ("keep the app installed and only delete its data") works for native, Flatpak and Snap items.
- Data folders are matched by name, so they are only as certain as [the tracking levels](tracking-levels.md) say.
- Removing a data folder goes to the Trash first and is subject to [delete safety](delete-safety.md).

A test app once looked as if its settings had been wrongly removed. It was not a bug: the earlier run had unticked "keep my settings".
Check the dialog choices before suspecting the code.
