---
title: Testing on real distributions
type: gotcha
sources: [scripts/test-distros.sh, .github/workflows/tests.yml, wiki/raw/2026-12-01-ci-distros-run-46697559157.txt]
updated: 2026-12-01
---

# Testing on real distributions

Unit tests use **real command output as fixtures** (`tests/test_rpm_pacman.py`) with the package managers faked, so nothing touches the real system.
On top of that, `scripts/test-distros.sh` runs the real tool inside Fedora, Arch and openSUSE containers and checks, on each:
scan, list, preview as a normal user, `bash` refused as base system, and a real uninstall of `htop` as root.
CI runs it as the `distros` job; the result of the run that passed is in `wiki/raw/2026-12-01-ci-distros-run-46697559157.txt`.

**Docker Hub returned 403 on the author's network.** Use mirrors through the environment variables the script reads
(`FAM_FEDORA_IMAGE`, `FAM_ARCH_IMAGE`, `FAM_SUSE_IMAGE`): `quay.io/fedora/fedora`, `public.ecr.aws/docker/library/fedora`,
`public.ecr.aws/docker/library/archlinux`, `registry.opensuse.org/opensuse/tumbleweed`. AlmaLinux 9 (dnf4) was checked by hand with
`public.ecr.aws/docker/library/almalinux:9`; it is not part of the script or CI.

**What this does not cover:** the GTK window and `pkexec` run only on the author's Debian machine. The real uninstall runs as root,
so the password prompt is never exercised in containers.

**On the author's machine** run the GUI with `/usr/bin/python3` (the system Python has the GTK bindings) and tests with `/usr/bin/pytest`.
