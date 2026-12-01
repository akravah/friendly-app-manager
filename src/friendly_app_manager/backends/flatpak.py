"""Flatpak apps (Apps tab) and runtimes (Libraries tab)."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from ..models import Item
from ..util import run

_UNITS = {"bytes": 1, "kb": 10**3, "mb": 10**6, "gb": 10**9, "tb": 10**12}

APP_COLUMNS = "application,name,version,branch,arch,installation,size,description,runtime,origin"
RUNTIME_COLUMNS = "application,name,version,branch,arch,installation,size,description"


def parse_size(text: str) -> int:
    """Flatpak prints '338.0<nbsp>MB', and under LC_ALL=C the nbsp turns into '?'."""
    match = re.match(r"\s*([\d.]+)[^\dA-Za-z]*([A-Za-z]+)", text)
    if not match:
        return 0
    return int(float(match.group(1)) * _UNITS.get(match.group(2).lower(), 0))


def _rows(text: str, ncols: int) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        cols = line.split("\t")
        if len(cols) >= ncols - 1 and cols[0]:
            rows.append(cols + [""] * (ncols - len(cols)))
    return rows


def _root(installation: str) -> Path | None:
    if installation == "system":
        return Path("/var/lib/flatpak")
    if installation == "user":
        return Path.home() / ".local/share/flatpak"
    return None


def parse_apps(text: str) -> list[Item]:
    items = []
    for app_id, name, version, branch, arch, inst, size, desc, runtime, origin in _rows(text, 10):
        root = _root(inst)
        items.append(
            Item(
                id=f"flatpak:{app_id}/{branch}",
                name=name or app_id,
                tab="apps",
                source="flatpak",
                summary=desc,
                package=app_id,
                version=version,
                size=parse_size(size),
                icon=app_id,
                location=str(root / "app" / app_id) if root else "",
                extra={"runtime": runtime, "origin": origin, "installation": inst},
            )
        )
    return items


def parse_runtimes(text: str) -> list[Item]:
    items = []
    for rid, name, version, branch, arch, inst, size, desc in _rows(text, 8):
        root = _root(inst)
        items.append(
            Item(
                id=f"flatpak:{rid}/{arch}/{branch}",
                name=name or rid,
                tab="libraries",
                source="flatpak",
                summary=desc,
                package=rid,
                version=version,
                size=parse_size(size),
                location=str(root / "runtime" / rid / arch / branch) if root else "",
                extra={"runtime_ref": f"{rid}/{arch}/{branch}", "installation": inst},
            )
        )
    return items


def scan() -> list[Item]:
    apps = parse_apps(run(["flatpak", "list", "--app", f"--columns={APP_COLUMNS}"]))
    runtimes = parse_runtimes(run(["flatpak", "list", "--runtime", f"--columns={RUNTIME_COLUMNS}"]))

    users: dict[str, set[str]] = defaultdict(set)
    for app in apps:
        users[app.extra.get("runtime", "")].add(app.name)
    for rt in runtimes:
        rt.used_by = sorted(users.get(rt.extra["runtime_ref"], ()))
        rt.unused = False  # `flatpak uninstall --unused` is the authority; wired up with uninstall
    return apps + runtimes
