---
title: dnf and zypper (Fedora, RHEL family, openSUSE)
type: package-manager
sources: [src/friendly_app_manager/backends/rpm.py, src/friendly_app_manager/backends/managers.py, tests/test_rpm_pacman.py, wiki/raw/2026-12-01-ci-distros-run-46697559157.txt]
updated: 2026-12-01
---

# dnf and zypper

Both sit on the same rpm database, so one backend (`rpm.py`, source name `rpm`) reads packages and `managers.py` picks dnf or zypper
for the actual removal (`for_source`: dnf if installed, else zypper).

**Reading packages**
- `rpm -qa --qf` gives name, arch, version, size, summary, requirements and provides.
- Files come from `rpm -qa --filesbypkg`. Putting a file list in the same `--qf` format fails with
  `array iterator used with different sized arrays`, and the output floods. Do not try that again.
- Several installed versions (kernels) or architectures (`glibc.i686`) are merged into one package. `gpg-pubkey` entries are skipped.
- A requirement can be a file ("requires `/usr/bin/sh`"); it is resolved to whichever package owns that file.
- "Installed on purpose" and "unneeded": `dnf -C repoquery --userinstalled` / `--unneeded`, or for zypper `packages --userinstalled`
  (rows starting `i+`) and `packages --unneeded`.
- `/etc/dnf/protected.d` names are treated as base system.

**Previewing a removal**
- dnf5 works as a normal user. dnf4 (for example AlmaLinux 9) needs root for previews.
- dnf: `remove --assumeno` parsed from its table (sections "Removing:", "Removing dependent packages:", "Removing unused dependencies:"),
  once with and once without `clean_requirements_on_remove`.
- If dnf cannot run, or does not list the package, the preview falls back to `rpm -e --test`, repeated until nothing else breaks.
  That fallback cannot know about newly unused libraries, so no clean-up choice is offered.
- zypper's own dry run needs root, so zypper always uses the rpm fallback.

**Verified** on real Fedora (dnf5), AlmaLinux 9 (dnf4) and openSUSE Tumbleweed (zypper) containers, and in CI:
scan, list, preview as a normal user, base system locked, real uninstall. See `wiki/raw/2026-12-01-ci-distros-run-46697559157.txt`
and [testing on real distributions](testing-on-real-distros.md).

**Not verified:** the GTK window and `pkexec` on these systems; old CentOS 7 `yum`. All limits are collected in [known limits](known-limits.md).
