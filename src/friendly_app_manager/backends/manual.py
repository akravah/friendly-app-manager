"""Untracked apps: menu launchers that no package manager owns (best effort).

This is detection only. Mapping out every file of such an app, with a confidence level
for each, comes with the uninstall release.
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
            if not entry or not entry.visible:
                continue
            exec_lower = entry.exec.lower()
            if "flatpak" in exec_lower.split() or ".appimage" in exec_lower or "/snap/" in exec_lower:
                continue  # other backends own these
            target = desktop.exec_target(entry.exec)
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
