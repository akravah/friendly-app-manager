---
title: How an uninstall runs
type: concept
sources: [src/friendly_app_manager/uninstall.py, src/friendly_app_manager/backends/managers.py, tests/test_uninstall.py]
updated: 2026-12-01
---

# How an uninstall runs

1. **Analyse and preview, as a normal user.** The app asks the package manager what a removal would take with it. No password is needed
   for this on apt, pacman, dnf5 and `rpm -e --test`. See the per-manager pages: [apt](apt.md), [dnf and zypper](dnf-and-zypper.md), [pacman](pacman.md).
2. **Show a plan.** The user sees what goes, what stays, and what it frees, and chooses whether to also remove libraries that become unused,
   or to keep the app and delete only its data (partial uninstall; how the data is found is in [finding an app's data](data-discovery.md)).
3. **Run the real removal through `pkexec`**, so the desktop asks for the password. It is skipped when already root.
   Commands are always argument lists, never shell strings. apt additionally runs under `env DEBIAN_FRONTEND=noninteractive` so it never stops to ask a question.
4. **Then remove the ticked files in the home folder.** Home files go to the Trash first (`gio trash`) and are deleted outright only if that fails.
   The result message says "Empty the Trash to get the space back."
5. **Nothing is removed that [delete safety](delete-safety.md) refuses.**

The package manager is only ever asked to remove the packages the plan lists. For dnf this means
`--setopt=clean_requirements_on_remove=False`, because clean-up is chosen in our dialog and not decided by dnf behind the user's back.

Exit codes 126 and 127 from `pkexec` become "Permission was not granted, so nothing was changed." Any other failure shows the exit code and the last lines of output.
