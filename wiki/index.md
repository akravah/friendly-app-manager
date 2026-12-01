# Wiki index

Knowledge about how Friendly App Manager works and why. Rules for keeping it are in [CLAUDE.md](CLAUDE.md). History is in [log.md](log.md).

## Concepts
- [What the app may delete](pages/delete-safety.md): the one allow-list that decides every deletion.
- [Owned paths and the fail-safe](pages/owned-paths.md): how package-owned files are recognised, and why an unreadable database blocks all deletes.
- [How an uninstall runs](pages/uninstall-flow.md): preview as a normal user, plan, `pkexec`, Trash first.
- [Tabs, the base system and "used by"](pages/tabs-and-base-system.md): how a package lands in Apps, Command-line tools, Libraries or System.
- [Tracking untracked apps](pages/tracking-levels.md): certain, likely and guess.
- [Finding an app's data in the home folder](pages/data-discovery.md): total size, data paths, partial uninstall.

## Package managers
- [apt](pages/apt.md): Debian, Ubuntu, Mint.
- [dnf and zypper](pages/dnf-and-zypper.md): Fedora, RHEL family, openSUSE.
- [pacman](pages/pacman.md): Arch, Manjaro, EndeavourOS.

## Gotchas
- [Testing on real distributions](pages/testing-on-real-distros.md): containers, CI, mirrors for a blocked Docker Hub.

## Decisions and limits
- [Known limits](pages/known-limits.md): what is not supported or not verified.
- [Packaging](pages/packaging.md): install.sh, the .deb and the Arch PKGBUILD, what was tested, gotchas.

## Raw sources
- [2026-12-01 CI run of the distro checks](raw/2026-12-01-ci-distros-run-46697559157.txt)
