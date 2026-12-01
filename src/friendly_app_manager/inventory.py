"""Runs every backend and assembles the full inventory."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

from . import tracking
from .backends import apt, appimage, flatpak, manual, pacman, rpm, snap
from .backends.native import Owned
from .cache import Inventory, cache_path, now_iso
from .models import NATIVE_SOURCES, Item


def _safe(fn, *args):
    """One broken backend must never take the whole scan down."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - deliberately broad, reported not hidden
        print(f"warning: {fn.__module__} scan failed: {exc}")
        return []


def _sizes_file():
    return cache_path().with_name("data-sizes.json")


def _load_sizes() -> dict[str, int]:
    try:
        return {k: int(v) for k, v in json.loads(_sizes_file().read_text()).items()}
    except (OSError, ValueError, TypeError):
        return {}


def attach_user_data(items: list[Item], home: str | None = None) -> None:
    """Note which home-folder data belongs to each package-installed app.

    Finding the folders is quick; measuring them is not (13 GB of Steam files, caches of several GB),
    so sizes come from the last measurement and `measure_user_data` refreshes them afterwards.
    """
    sizes = _load_sizes()
    no_owner = lambda p: False  # noqa: E731 - these are home-folder paths, so skip reading dpkg's lists
    for item in items:
        if item.tab != "apps":
            continue
        if item.source in NATIVE_SOURCES:
            files = tracking.user_data(item, home, owns=no_owner, sizes=False)
        elif item.source in ("flatpak", "snap"):
            files = tracking.sandbox_data(item, home, sizes=False)
        else:  # manual and AppImage: the program has no package size, so its folder is measured too
            tracked = tracking.track(item, home, owns=no_owner, sizes=False)
            program = next((f.path for f in tracked if f.kind == "program"), "")
            if program:
                item.extra["program_path"] = program
                item.size = item.size or sizes.get(program, 0)
            files = [f for f in tracked if f.kind == "data"]
        files = [f for f in files if f.confidence != "guess"]
        if files:
            item.extra["data"] = [{"path": f.path, "size": sizes.get(f.path, 0)} for f in files]


def measure_user_data(items: list[Item]) -> bool:
    """Measure the data folders found by `attach_user_data`. Returns True if any size changed."""
    paths = sorted({d["path"] for i in items for d in i.extra.get("data", [])}
                   | {i.extra["program_path"] for i in items if i.extra.get("program_path")})
    if not paths:
        return False
    with ThreadPoolExecutor(8) as pool:  # directory walks mostly wait on the disk, so threads help
        sizes = dict(zip(paths, pool.map(tracking.path_size, paths)))
    changed = False
    for item in items:
        program = item.extra.get("program_path")
        if program and item.size != sizes[program]:
            item.size, changed = sizes[program], True
        for d in item.extra.get("data", []):
            if d["size"] != sizes[d["path"]]:
                d["size"] = sizes[d["path"]]
                changed = True
    try:
        file = _sizes_file()
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(sizes))
    except OSError:
        pass  # the saved sizes only make the next start nicer
    return changed


def apply_app_names(items: list[Item], launchers: dict[str, tuple[str, str, str]]) -> None:
    """Call an app by the name in its own menu entry ("Steam"), not the package's stub ("Install Steam")."""
    apps = [i for i in items if i.source in NATIVE_SOURCES and i.tab == "apps" and i.location]
    for target, (name, path, _icon) in launchers.items():
        owners = [i for i in apps if i.location == target]
        if len(owners) == 1 and owners[0].name != name:  # exactly one app, so the match is unambiguous
            old = owners[0].name
            owners[0].extra["also_called"] = old
            owners[0].extra["own_launcher"] = path
            owners[0].name = name
            for other in items:  # libraries say "needed by <app name>", so keep those in step
                other.used_by = sorted({name if u == old else u for u in other.used_by})


def scan_all(measure: bool = False) -> Inventory:
    items: list[Item] = []
    owned = Owned(set(), set())
    with ThreadPoolExecutor() as pool:
        # every system package manager that is present answers; the others return nothing
        native = [pool.submit(_safe, fn) for fn in (apt.scan, rpm.scan, pacman.scan)]
        others = [pool.submit(_safe, fn) for fn in (flatpak.scan, snap.scan, appimage.scan)]
        for future in native:
            result = future.result()
            if result:
                found, files = result
                items.extend(found)
                owned.desktop_files |= files.desktop_files
                owned.bin_files |= files.bin_files
        for future in others:
            items.extend(future.result())
    items.extend(_safe(manual.scan, owned))
    apply_app_names(items, _safe(manual.app_made_launchers, owned) or {})
    attach_user_data(items)
    if measure:
        measure_user_data(items)
    items.sort(key=lambda i: i.name.lower())
    return Inventory(items=items, scanned_at=now_iso())
