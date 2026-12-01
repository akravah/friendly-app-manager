"""pacman packages: Arch Linux, Manjaro, EndeavourOS and the rest of that family."""

from __future__ import annotations

import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..models import Item
from ..util import run
from .native import Owned, Pkg, build_items, guess_section, sort_owned

_BASE_NAME = re.compile(
    r"^(base|linux(-(lts|zen|hardened|rt))?|linux-firmware.*|pacman|systemd|glibc|bash|coreutils|filesystem|util-linux)$"
)
_KERNEL_NAME = re.compile(r"^linux(-(lts|zen|hardened|rt))?$")
_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3, "TiB": 1024**4}
_EXPLICIT = "Explicitly installed"


def has_pacman() -> bool:
    return shutil.which("pacman") is not None


def _names(value: str) -> list[str]:
    """"libcap  libcap.so=2-64  foo>=1.0" -> ["libcap", "libcap.so", "foo"] (versions dropped)."""
    if value.strip() in ("", "None"):
        return []
    return [re.split(r"[<>=]", token, maxsplit=1)[0] for token in value.split()]


def _size(text: str) -> int:
    match = re.match(r"([\d.,]+)\s*(\w+)", text.strip())
    if not match:
        return 0
    try:
        return int(float(match.group(1).replace(",", ".")) * _UNITS.get(match.group(2), 1))
    except ValueError:
        return 0


def parse_qi(text: str) -> tuple[list[Pkg], set[str]]:
    """Packages from `pacman -Qi`, and the names that were installed on purpose (not as a dependency)."""
    pkgs: list[Pkg] = []
    explicit: set[str] = set()
    for block in re.split(r"\n\s*\n", text.strip()):
        fields: dict[str, str] = {}
        key = ""
        for line in block.splitlines():
            if line[:1] in (" ", "\t") and key:  # a long value continues on the next line
                fields[key] += " " + line.strip()
                continue
            key, _, value = line.partition(" : ") if " : " in line else line.partition(":")
            key = key.strip()
            fields[key] = value.strip()
        name = fields.get("Name", "")
        if not name:
            continue
        if fields.get("Install Reason", "").startswith(_EXPLICIT):
            explicit.add(name)
        pkgs.append(
            Pkg(
                name=name,
                base=name,
                version=fields.get("Version", ""),
                size=_size(fields.get("Installed Size", "")),
                section="kernel" if _KERNEL_NAME.match(name) else guess_section(name),
                priority="",
                essential=bool(_BASE_NAME.match(name)),
                summary=fields.get("Description", ""),
                depends=_names(fields.get("Depends On", "")),
                provides=_names(fields.get("Provides", "")),
            )
        )
    return pkgs, explicit


def parse_ql(text: str) -> dict[str, list[str]]:
    """`pacman -Ql` prints "name /path" per file; folders end with a slash."""
    files: dict[str, list[str]] = {}
    for line in text.splitlines():
        name, _, path = line.partition(" ")
        if name and path.startswith("/") and not path.endswith("/"):
            files.setdefault(name, []).append(path)
    return files


def hold_packages(conf: Path = Path("/etc/pacman.conf")) -> set[str]:
    """Packages pacman itself refuses to remove without a warning (HoldPkg)."""
    try:
        for line in conf.read_text().splitlines():
            if line.strip().startswith("HoldPkg"):
                return set(line.partition("=")[2].split())
    except OSError:
        pass
    return set()


def scan() -> tuple[list[Item], Owned]:
    if not has_pacman():
        return [], Owned(set(), set())
    with ThreadPoolExecutor() as pool:
        query = pool.submit(run, ["pacman", "-Qi"], 120)
        files = pool.submit(run, ["pacman", "-Ql"], 120)
        orphans = pool.submit(run, ["pacman", "-Qdtq"], 60)  # needed by nothing, and not installed on purpose
        pkgs, explicit = parse_qi(query.result())
        files_by_pkg = parse_ql(files.result())
        removable = {n for n in orphans.result().split() if n}
    if not pkgs:
        return [], Owned(set(), set())
    held = hold_packages()
    for p in pkgs:
        p.essential = p.essential or p.name in held
    desktop_by_pkg, bins_by_pkg = sort_owned(files_by_pkg)
    return build_items(pkgs, desktop_by_pkg, bins_by_pkg, removable, explicit, "pacman")
