"""Untracked apps: menu launchers that no package manager owns (best effort).

This only detects them. Mapping out their files, with a confidence level for each, is `tracking.py`.
"""

from __future__ import annotations

import os
from pathlib import Path

from .. import desktop
from ..models import Item
from .apt import Owned

LAUNCHER_DIRS = [
    Path("/usr/share/applications"),
    Path("/usr/local/share/applications"),
    Path.home() / ".local/share/applications",
]
# Shortcuts that browsers create for web apps are not installs.
_SKIP_PREFIXES = ("chrome-", "msedge-", "brave-", "wine-")


def install_root(target: str) -> str:
    """Best guess at the folder an app lives in."""
    parts = Path(target).parts
    if len(parts) >= 3 and parts[1] == "opt":
        return os.path.join("/", *parts[1:3])
    return os.path.dirname(target)


def _is_package_owned(target: str, owned: Owned) -> bool:
    candidates = {target, os.path.realpath(target)}
    if target.startswith(("/bin/", "/sbin/")):
        candidates.add("/usr" + target)
    return bool(candidates & owned.bin_files)


def app_made_launchers(owned: Owned, launcher_dir: Path | None = None) -> dict[str, tuple[str, str, str]]:
    """Menu entries an app created for itself in the user's menu, for a program a package installed.

    Steam is the example: the package ships a launcher called "Install Steam", and the real Steam
    then adds its own "Steam" entry (a link into ~/.steam). People know the app by that second name.
    Returns {program path: (name, launcher path, icon)}. Plain files are skipped: those are shortcuts
    the user made by hand, and renaming an app after one of those would be a surprise.
    """
    directory = launcher_dir or LAUNCHER_DIRS[-1]
    langs = desktop.current_langs()
    found: dict[str, tuple[str, str, str]] = {}
    try:
        files = sorted(Path(directory).glob("*.desktop"))
    except OSError:
        return found
    for path in files:
        if not path.is_symlink() or path.name.lower().startswith(_SKIP_PREFIXES):
            continue
        entry = desktop.parse(str(path), langs)
        target = desktop.exec_target(entry.exec) if entry and entry.visible else ""
        if target and _is_package_owned(target, owned):
            found.setdefault(target, (entry.name, str(path), entry.icon))
    return found


def _leftover_reason(entry: desktop.DesktopEntry, target: str) -> str:
    """"" for a working launcher; otherwise why it is a leftover: missing | folder."""
    if target and os.path.isdir(target):
        return "folder"  # a folder passes for "executable", but it is not a program
    if target and not os.path.isfile(target):
        return "missing"
    if entry.broken:
        return "missing"  # its TryExec program is not there, whatever Exec says
    return ""


def leftover_item(path: str, entry: desktop.DesktopEntry, target: str, why: str) -> Item:
    """A menu shortcut whose program is gone. Listed apart from the apps so it cannot be mistaken for one."""
    return Item(
        id=f"manual:{path}",
        name=entry.name,
        tab="leftovers",
        source="manual",
        summary="A shortcut to a program that is no longer there",
        icon=entry.icon,
        desktop_file=path,
        location=target,  # where the shortcut points, not something we would ever delete
        extra={"leftover": why},
    )


def scan(owned: Owned, launcher_dirs=None) -> list[Item]:
    langs = desktop.current_langs()
    items = []
    seen: set[str] = set()  # real paths: /usr/local/share/applications often symlinks to /usr/share
    for directory in launcher_dirs if launcher_dirs is not None else LAUNCHER_DIRS:
        try:
            files = sorted(Path(directory).glob("*.desktop"))
        except OSError:
            continue
        for path in files:
            spath = str(path)
            lowered = path.name.lower()
            real = os.path.realpath(spath)
            if (
                spath in owned.desktop_files
                or real in owned.desktop_files
                or real in seen
                or lowered.startswith(_SKIP_PREFIXES)
            ):
                continue
            seen.add(real)
            entry = desktop.parse(spath, langs)
            if not entry or not (entry.visible or entry.broken):
                continue
            exec_lower = entry.exec.lower()
            if "flatpak" in exec_lower.split() or ".appimage" in exec_lower or "/snap/" in exec_lower:
                continue  # other backends own these
            target = desktop.exec_target(entry.exec)
            why = _leftover_reason(entry, target)
            if why:
                items.append(leftover_item(spath, entry, target, why))
                continue
            if target and _is_package_owned(target, owned):
                continue  # just a custom shortcut to an installed package
            items.append(
                Item(
                    id=f"manual:{spath}",
                    name=entry.name,
                    tab="apps",
                    source="manual",
                    summary=entry.comment,
                    package=os.path.basename(target) if target else "",
                    icon=entry.icon,
                    desktop_file=spath,
                    location=install_root(target) if target else "",
                    extra={"tracking": "detected-from-launcher"},
                )
            )
    return items
