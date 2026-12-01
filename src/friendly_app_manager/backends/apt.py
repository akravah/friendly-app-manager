"""Debian/Ubuntu packages: classification, ownership, "used by" and "unused"."""

from __future__ import annotations

import os
import re
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .. import desktop
from ..models import Item
from ..util import run

INFO_DIR = Path("/var/lib/dpkg/info")

QUERY_FORMAT = (
    "${binary:Package}\t${db:Status-Abbrev}\t${Version}\t${Installed-Size}\t${Section}\t"
    "${Priority}\t${Essential}\t${binary:Summary}\t${Depends}\t${Pre-Depends}\t${Provides}\n"
)

_BIN_DIRS = {b"/usr/bin", b"/usr/sbin", b"/bin", b"/sbin", b"/usr/games"}
_APP_DIR = b"/usr/share/applications"
_LIB_SECTIONS = {"libs", "libdevel", "oldlibs", "debug", "introspection"}
_SYSTEM_NAME = re.compile(r"^(linux-(image|headers|modules|kbuild|base)|firmware-|systemd)")
_NAME = re.compile(r"[a-z0-9][a-z0-9+.\-]*")


@dataclass
class Pkg:
    name: str  # as dpkg prints it, may carry an arch ("libc6:i386")
    base: str  # without the arch
    version: str
    size: int
    section: str
    priority: str
    essential: bool
    summary: str
    depends: list[str]
    provides: list[str]


@dataclass
class Owned:
    """Files that some deb owns, used to tell manual installs apart."""

    desktop_files: set[str]
    bin_files: set[str]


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


def _is_base(pkg: Pkg) -> bool:
    return (
        pkg.essential
        or pkg.priority in ("required", "important")
        or pkg.section == "kernel"
        or bool(_SYSTEM_NAME.match(pkg.base))
    )


def build_deps(pkgs: list[Pkg]) -> dict[str, set[str]]:
    """Package -> the installed packages it depends on (virtual packages resolved)."""
    providers: dict[str, list[str]] = defaultdict(list)
    for p in pkgs:
        providers[p.base].append(p.name)
        for virtual in p.provides:
            providers[virtual].append(p.name)
    return {p.name: {q for d in p.depends for q in providers.get(d, ())} - {p.name} for p in pkgs}


def system_closure(pkgs: list[Pkg], deps: dict[str, set[str]]) -> set[str]:
    """The base system: essential/required packages plus everything they need.

    This is what keeps libc6 and friends out of the Libraries tab even though dpkg
    only marks them 'optional'.
    """
    closure: set[str] = set()
    stack = [p.name for p in pkgs if _is_base(p)]
    while stack:
        node = stack.pop()
        if node not in closure:
            closure.add(node)
            stack.extend(deps[node])
    return closure


def classify(pkg: Pkg, has_desktop: bool, has_bin: bool, in_system: bool = False) -> str:
    if has_desktop and not _is_base(pkg):
        return "apps"  # a launcher beats "the base system happens to need it"
    if in_system or _is_base(pkg):
        return "system"
    if has_desktop:
        return "apps"
    if pkg.section in _LIB_SECTIONS:
        return "libraries"
    if has_bin:
        return "cli"
    return "libraries"  # data, docs, plugins and other support files


def _pick_entry(entries: list[desktop.DesktopEntry], pkg: Pkg) -> desktop.DesktopEntry:
    """A package can ship several launchers; prefer the one named like the package."""
    for entry in sorted(entries, key=lambda e: e.path):
        if pkg.base in os.path.basename(entry.path):
            return entry
    return sorted(entries, key=lambda e: e.path)[0]


def compute_used_by(
    pkgs: list[Pkg], deps: dict[str, set[str]], tabs: dict[str, str], names: dict[str, str]
):
    """Which apps (transitively) need each package, plus a direct reverse-dependency count.

    The walk stops at system packages, otherwise libc "is used by" every app.
    """
    required_by: dict[str, int] = defaultdict(int)
    for targets in deps.values():
        for target in targets:
            required_by[target] += 1

    used_by: dict[str, set[str]] = defaultdict(set)
    for p in pkgs:
        if tabs[p.name] != "apps":
            continue
        seen: set[str] = set()
        stack = list(deps[p.name])
        while stack:
            node = stack.pop()
            if node in seen or tabs[node] == "system":
                continue
            seen.add(node)
            stack.extend(deps[node])
        for node in seen:
            used_by[node].add(names[p.name])
    return used_by, required_by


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

    langs = desktop.current_langs()
    entries_by_pkg: dict[str, list[desktop.DesktopEntry]] = {}
    for name, paths in desktop_by_pkg.items():
        entries = [e for e in (desktop.parse(p, langs) for p in paths) if e and e.visible]
        if entries:
            entries_by_pkg[name] = entries

    deps = build_deps(pkgs)
    in_system = system_closure(pkgs, deps)
    tabs = {
        p.name: classify(p, p.name in entries_by_pkg, p.name in bins_by_pkg, p.name in in_system)
        for p in pkgs
    }
    chosen = {p.name: _pick_entry(entries_by_pkg[p.name], p) for p in pkgs if tabs[p.name] == "apps"}
    names = {p.name: chosen[p.name].name if p.name in chosen else p.base for p in pkgs}
    used_by, required_by = compute_used_by(pkgs, deps, tabs, names)

    # A package installed for several architectures (libc6:amd64 + libc6:i386) is one row.
    native = run(["dpkg", "--print-architecture"]).strip()
    by_base: dict[str, list[Pkg]] = defaultdict(list)
    for p in pkgs:
        by_base[p.base].append(p)

    items = []
    for p in pkgs:
        twins = by_base[p.base]
        if len(twins) > 1 and p is not next((t for t in twins if t.name.endswith(f":{native}")), twins[0]):
            continue
        tab = tabs[p.name]
        entry = chosen.get(p.name)
        location = ""
        if entry:
            location = desktop.exec_target(entry.exec)
        items.append(
            Item(
                id=f"apt:{p.name}",
                name=names[p.name],
                tab=tab,
                source="apt",
                summary=(entry.comment if entry and entry.comment else p.summary),
                package=p.name,
                version=p.version,
                size=sum(t.size for t in twins),
                icon=entry.icon if entry else "",
                desktop_file=entry.path if entry else "",
                location=location,
                used_by=sorted(set().union(*(used_by.get(t.name, set()) for t in twins))),
                unused=tab != "system" and all(t.name in removable or t.base in removable for t in twins),
                extra={
                    "installed_by_user": p.base in manual_set,
                    "required_by": sum(required_by.get(t.name, 0) for t in twins),
                    "section": p.section,
                    "architectures": [t.name.partition(":")[2] for t in twins if ":" in t.name],
                },
            )
        )

    owned = Owned(
        desktop_files={f for files_ in desktop_by_pkg.values() for f in files_},
        bin_files={f for files_ in bins_by_pkg.values() for f in files_},
    )
    return items, owned


_PROGRAM_DIRS = ("/usr/bin/", "/usr/sbin/", "/bin/", "/sbin/", "/usr/games/")
_LIB_DIRS = ("/usr/lib/", "/lib/")
_NOISE = ("/usr/share/doc/", "/usr/share/man/", "/usr/share/locale/", "/usr/share/lintian/", "/usr/share/bug/",
          "/usr/share/info/", "/usr/share/common-licenses/", "/usr/share/menu/")


def main_path(package: str, info_dir: str = "/var/lib/dpkg/info") -> str:
    """The most useful single path to show for a package: its program, else its library, else its folder.

    Read from dpkg's own file list, so it costs one small file read ("" when nothing sensible is found).
    """
    base = package.split(":")[0]
    lists = [Path(info_dir) / f"{name}.list" for name in (package, base)]
    lists += sorted(Path(info_dir).glob(f"{base}:*.list"))  # multiarch packages are listed as name:arch
    try:
        source = next(path for path in lists if path.exists())
        listed = [line for line in source.read_text(errors="replace").splitlines() if line.strip()]
    except (StopIteration, OSError):
        return ""
    files = [p for p in listed if not os.path.isdir(p)]
    wanted = [p for p in files if not p.startswith(_NOISE) and not p.startswith("/etc/")]
    name_of = lambda p: os.path.basename(p)  # noqa: E731

    programs = [p for p in wanted if p.startswith(_PROGRAM_DIRS) and name_of(p)[:1].isalnum()]
    exact = [p for p in programs if name_of(p) == base]
    if exact or len(programs) == 1:
        return (exact or programs)[0]
    if programs and len({os.path.dirname(p) for p in programs}) == 1:
        return os.path.dirname(programs[0])  # many programs in one folder, e.g. coreutils in /usr/bin

    stem = re.sub(r"[-.]?\d+$", "", base)  # libc6 -> libc, libx11-6 -> libx11
    libs = [p for p in wanted if p.startswith(_LIB_DIRS) and ".so" in name_of(p)]
    libs.sort(key=lambda p: (not name_of(p).startswith(stem + ".so"), p.count("/"), len(p), p))
    if libs:
        return libs[0]
    for folder in (f"/usr/share/{base}", f"/usr/lib/{base}", f"/etc/{base}"):
        if any(p.startswith(folder + "/") for p in listed):
            return folder
    if wanted:
        common = os.path.commonpath(wanted)
        if common.count("/") >= 3:  # e.g. /usr/share/fonts/truetype/lato, not just /usr/share
            return common
    doc = f"/usr/share/doc/{base}"
    if any(p.startswith(doc + "/") for p in listed):
        return doc
    return sorted(files)[0] if files else ""


def package_files(package: str) -> list[str]:
    """Every file an installed package put on the disk (files only, no directories)."""
    out = run(["dpkg-query", "-L", package])
    return [p for p in out.splitlines() if p and not os.path.isdir(p)]
