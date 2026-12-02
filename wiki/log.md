# Log

Append-only. Format: `## [YYYY-MM-DD] operation | what`. Newest at the bottom.

## [2026-12-01] ingest | Wiki created
Started the wiki. Pages written from the code and the work done while adding dnf, zypper and pacman support. Raw source added:
the GitHub Actions run that passed the real-distribution checks (Fedora, Arch, openSUSE).
The AlmaLinux 9 (dnf4) check was done by hand earlier and has no raw file, so the dnf4 claims on the dnf page rest on that and on the unit tests.

## [2026-12-01] ingest | Packaging
Added the packaging page after building and testing the .deb (Debian 13, Ubuntu 24.04) and the Arch PKGBUILD in clean containers. No raw file: the test output was read in the session and not saved, so the "Verified" lines on that page rest on this entry and on the scripts in the repository.

## [2026-12-02] ingest | Leftover launchers (bug report)
The user saw two "Telegram" entries; the second was a stale launcher pointing at an empty folder. Fixed in desktop.py and backends/manual.py, added a test, and corrected the earlier wrong claim on the tabs page that two same-named entries are two installs. No raw file: found on the author machine from a screenshot.

## [2026-12-02] ingest | Leftover shortcuts feature
Built the "Leftover shortcuts" tab after the Telegram report. Updated the tracking-levels page. Checked on the author machine: 2 leftovers found (the Telegram launcher and an Eclipse launcher whose program is gone); a "telegram" search and CLI name match now find only the Flatpak. Not tested: removing a leftover for real from the window (only the plan and the file-removal code path were run, in tests).
