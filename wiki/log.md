# Log

Append-only. Format: `## [YYYY-MM-DD] operation | what`. Newest at the bottom.

## [2026-12-01] ingest | Wiki created
Started the wiki. Pages written from the code and the work done while adding dnf, zypper and pacman support. Raw source added:
the GitHub Actions run that passed the real-distribution checks (Fedora, Arch, openSUSE).
The AlmaLinux 9 (dnf4) check was done by hand earlier and has no raw file, so the dnf4 claims on the dnf page rest on that and on the unit tests.

## [2026-12-01] ingest | Packaging
Added the packaging page after building and testing the .deb (Debian 13, Ubuntu 24.04) and the Arch PKGBUILD in clean containers. No raw file: the test output was read in the session and not saved, so the "Verified" lines on that page rest on this entry and on the scripts in the repository.
