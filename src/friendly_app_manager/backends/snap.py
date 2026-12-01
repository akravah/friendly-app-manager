"""Snap packages."""

from __future__ import annotations

import re
from pathlib import Path

from .. import desktop
from ..models import Item
from ..util import run

SNAP_ROOT = Path("/snap")
BLOBS = Path("/var/lib/snapd/snaps")

_SYSTEM = re.compile(r"^(core\d*|bare|snapd)$")
_LIBRARY = re.compile(r"^(gnome-|gtk-|mesa-|kf\d|kde-frameworks|qt\d)")


def parse_list(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0] == "Name":
            continue
        rows.append(
            {
                "name": parts[0],
                "version": parts[1],
                "rev": parts[2],
                "notes": parts[-1] if len(parts) >= 6 else "",
            }
        )
    return rows


def _yaml_value(text: str, key: str) -> str:
    match = re.search(rf"^{key}:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip().strip("'\"") if match else ""


def _scan_one(row: dict, root: Path, blobs: Path, langs) -> Item:
    name, rev = row["name"], row["rev"]
    current = root / name / "current"
    yaml_path = current / "meta" / "snap.yaml"
    yaml_text = yaml_path.read_text(errors="replace") if yaml_path.exists() else ""
    summary = _yaml_value(yaml_text, "summary")

    entry = None
    for path in sorted((current / "meta" / "gui").glob("*.desktop")):
        entry = desktop.parse(str(path), langs)
        if entry:
            break

    if "base" in row["notes"] or "snapd" in row["notes"] or _SYSTEM.match(name):
        tab = "system"
    elif _LIBRARY.match(name):
        tab = "libraries"
    elif entry:
        tab = "apps"
    elif re.search(r"^apps:", yaml_text, re.MULTILINE):
        tab = "cli"
    else:
        tab = "libraries"

    icon = ""
    for ext in ("svg", "png"):
        candidate = current / "meta" / "gui" / f"icon.{ext}"
        if candidate.exists():
            icon = str(candidate)
            break

    blob = blobs / f"{name}_{rev}.snap"
    try:
        size = blob.stat().st_size
    except OSError:
        size = 0

    return Item(
        id=f"snap:{name}",
        name=entry.name if entry else name,
        tab=tab,
        source="snap",
        summary=summary,
        package=name,
        version=row["version"],
        size=size,
        icon=icon,
        desktop_file=entry.path if entry else "",
        location=str(root / name / rev),
        extra={"revision": rev},
    )


def scan(root: Path = SNAP_ROOT, blobs: Path = BLOBS) -> list[Item]:
    langs = desktop.current_langs()
    return [_scan_one(row, root, blobs, langs) for row in parse_list(run(["snap", "list"]))]
