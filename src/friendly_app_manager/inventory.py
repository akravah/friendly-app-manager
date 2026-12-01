"""Runs every backend and assembles the full inventory."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .backends import apt, appimage, flatpak, manual, snap
from .cache import Inventory, now_iso


def _safe(fn, *args):
    """One broken backend must never take the whole scan down."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - deliberately broad, reported not hidden
        print(f"warning: {fn.__module__} scan failed: {exc}")
        return []


def scan_all() -> Inventory:
    with ThreadPoolExecutor() as pool:
        apt_future = pool.submit(_safe, apt.scan)
        others = [pool.submit(_safe, fn) for fn in (flatpak.scan, snap.scan, appimage.scan)]
        apt_result = apt_future.result()
        apt_items, owned = apt_result if apt_result else ([], apt.Owned(set(), set()))
        items = list(apt_items)
        for future in others:
            items.extend(future.result())
    items.extend(_safe(manual.scan, owned))
    items.sort(key=lambda i: i.name.lower())
    return Inventory(items=items, scanned_at=now_iso())
