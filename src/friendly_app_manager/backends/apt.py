"""Debian/Ubuntu packages: classification, ownership, "used by" and "unused"."""

from __future__ import annotations

import os
import re
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import desktop
from ..models import Item
from ..util import run
from .native import (  # noqa: F401 - re-exported: the rest of the app and the tests use them from here
    Owned, Pkg, build_deps, build_items, classify, compute_used_by, main_path_from, system_closure,
)

INFO_DIR = Path("/var/lib/dpkg/info")

QUERY_FORMAT = (
    "${binary:Package}\t${db:Status-Abbrev}\t${Version}\t${Installed-Size}\t${Section}\t"
    "${Priority}\t${Essential}\t${binary:Summary}\t${Depends}\t${Pre-Depends}\t${Provides}\n"
)

_BIN_DIRS = {b"/usr/bin", b"/usr/sbin", b"/bin", b"/sbin", b"/usr/games"}
_APP_DIR = b"/usr/share/applications"
_NAME = re.compile(r"[a-z0-9][a-z0-9+.\-]*")


def _names(field: str) -> list[str]:
    out = []
    for token in re.split(r"[,|]", field):
        match = _NAME.match(token.strip())
        if match:
            out.append(match.group())
    return out


def parse_dpkg_query(text: str) -> list[Pkg]:
    pkgs = []
    for line in text.splitlines():
        f = line.split("\t")
        if len(f) < 11 or not f[1].startswith("ii"):
            continue  # only fully installed packages
        try:
            size = int(f[3] or 0) * 1024  # dpkg reports KiB
        except ValueError:
            size = 0
        pkgs.append(
            Pkg(
                name=f[0],
                base=f[0].split(":")[0],
                version=f[2],
                size=size,
                section=f[4].split("/")[-1],  # "contrib/libs" -> "libs"
                priority=f[5],
                essential=f[6] == "yes",
                summary=f[7],
                depends=_names(f[8]) + _names(f[9]),
                provides=_names(f[10]),
            )
        )
    return pkgs


def parse_autoremove(text: str) -> set[str]:
    """Package names that `apt-get -s autoremove` says nothing needs any more."""
    removable = set()
    for line in text.splitlines():
        if line.startswith("Remv "):
            removable.add(line.split()[1])
    return removable


def owned_files(info_dir: Path = INFO_DIR) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Per package: the .desktop launchers and command-line programs it installed."""
    desktops: dict[str, list[str]] = {}
    bins: dict[str, list[str]] = {}
    for lst in info_dir.glob("*.list"):
        pkg = lst.name[: -len(".list")]
        try:
            data = lst.read_bytes()
        except OSError:
            continue
        for raw in data.split(b"\n"):
            directory, _, base = raw.rpartition(b"/")
            if not base:
                continue
            if directory == _APP_DIR and base.endswith(b".desktop"):
                desktops.setdefault(pkg, []).append(raw.decode(errors="replace"))
            elif directory in _BIN_DIRS:
                bins.setdefault(pkg, []).append(raw.decode(errors="replace"))
    return desktops, bins


def scan() -> tuple[list[Item], Owned]:
    with ThreadPoolExecutor() as pool:
        query = pool.submit(run, ["dpkg-query", "-W", "-f", QUERY_FORMAT])
        files = pool.submit(owned_files)
        autoremove = pool.submit(run, ["apt-get", "-s", "autoremove"])
        manual = pool.submit(run, ["apt-mark", "showmanual"])
        pkgs = parse_dpkg_query(query.result())
        desktop_by_pkg, bins_by_pkg = files.result()
        removable = parse_autoremove(autoremove.result())
        manual_set = set(manual.result().split())
    native = run(["dpkg", "--print-architecture"]).strip()
    return build_items(pkgs, desktop_by_pkg, bins_by_pkg, removable, manual_set, "apt", native)


def main_path(package: str, info_dir: str = "/var/lib/dpkg/info") -> str:
    """The most useful single path to show for a package, read from dpkg's own file list
    (one small file; "" when nothing sensible is found)."""
    base = package.split(":")[0]
    lists = [Path(info_dir) / f"{name}.list" for name in (package, base)]
    lists += sorted(Path(info_dir).glob(f"{base}:*.list"))  # multiarch packages are listed as name:arch
    try:
        source = next(path for path in lists if path.exists())
        listed = source.read_text(errors="replace").splitlines()
    except (StopIteration, OSError):
        return ""
    return main_path_from(listed, base)


def package_files(package: str) -> list[str]:
    """Every file an installed package put on the disk (files only, no directories)."""
    out = run(["dpkg-query", "-L", package])
    return [p for p in out.splitlines() if p and not os.path.isdir(p)]
