---
title: Owned paths and the fail-safe
type: concept
sources: [src/friendly_app_manager/tracking.py, tests/test_rpm_pacman.py]
updated: 2026-12-01
---

# Owned paths and the fail-safe

`tracking.OwnedPaths` is the index of every path some package owns. It is read once, because asking the package manager per
path (`dpkg-query -S`) costs about 0.25 s each and adds up to seconds per app.

It reads whichever of these exist:
- dpkg: the `*.list` files in the dpkg info folder;
- pacman: `/var/lib/pacman/local/*/files`, only the `%FILES%` section (the `%BACKUP%` section is not a file list), stored without the leading slash;
- rpm: `rpm -qal`.

**Fail-safe.** If a package database is present but yields no paths at all, *every* path counts as owned, so nothing can be deleted.
Without this, an unreadable database would silently turn into "nothing is owned, delete anything".
`tests/test_rpm_pacman.py::test_unreadable_package_database_means_nothing_may_be_deleted` covers it.

**Merged `/usr`.** A package may list `/bin/x` or `/usr/bin/x` for the same file, so both spellings are checked.

When adding a package manager, teach this class its file lists. The delete-safety check ([what the app may delete](delete-safety.md))
is only as good as this index.
