"""AppImages: portable files with no package manager behind them."""

from __future__ import annotations

import os
import re
from pathlib import Path

from .. import desktop
from ..models import Item

HOME = Path.home()
# Only these folders, and only their top level. Scanning all of $HOME would be slow and noisy.
SEARCH_DIRS = [
    HOME / "Applications",
    HOME / "AppImages",
    HOME / ".local/bin",
    HOME / "Downloads",
    HOME / "Desktop",
    Path("/opt"),
]
LAUNCHER_DIR = HOME / ".local/share/applications"


def is_appimage(path: Path) -> bool:
    """Real AppImages carry an 'AI' magic marker at byte 8, so renamed files don't fool us."""
    try:
        with open(path, "rb") as f:
            header = f.read(11)
    except OSError:
        return False
    return header[:4] == b"\x7fELF" and header[8:10] == b"AI"


def guess_name(filename: str) -> str:
    stem = re.sub(r"\.appimage$", "", filename, flags=re.IGNORECASE)
    stem = re.sub(r"[-_.](x86_64|amd64|aarch64|arm64|linux)\b.*$", "", stem, flags=re.IGNORECASE)
    stem = re.split(r"[-_]v?\d", stem, maxsplit=1)[0]  # cut at the version number
    return re.sub(r"[-_]+", " ", stem).strip() or filename


def scan(search_dirs=None, launcher_dir: Path = LAUNCHER_DIR) -> list[Item]:
    langs = desktop.current_langs()
    found: dict[str, desktop.DesktopEntry | None] = {}

    # Menu launchers that point at an .AppImage are the strongest signal and carry real names.
    if launcher_dir.is_dir():
        for path in sorted(launcher_dir.glob("*.desktop")):
            entry = desktop.parse(str(path), langs)
            if entry and ".appimage" in entry.exec.lower():
                target = desktop.exec_target(entry.exec)
                if target and os.path.isfile(target):
                    found[target] = entry

    for directory in search_dirs if search_dirs is not None else SEARCH_DIRS:
        try:
            files = sorted(Path(directory).iterdir())
        except OSError:
            continue
        for path in files:
            if path.name.lower().endswith(".appimage") and path.is_file() and is_appimage(path):
                found.setdefault(str(path), None)

    items = []
    for path, entry in sorted(found.items()):
        try:
            size = os.stat(path).st_size
        except OSError:
            continue
        items.append(
            Item(
                id=f"appimage:{path}",
                name=entry.name if entry else guess_name(os.path.basename(path)),
                tab="apps",
                source="appimage",
                summary=entry.comment if entry else "",
                package=os.path.basename(path),
                size=size,
                icon=entry.icon if entry else "",
                desktop_file=entry.path if entry else "",
                location=path,
                extra={"in_menu": entry is not None},
            )
        )
    return items
