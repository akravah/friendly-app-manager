"""What every system package manager (apt, rpm, pacman) has in common.

A backend reads its own database into `Pkg` records plus the launchers and programs each package
owns. Everything after that is shared: which tab a package belongs in, what is the base system,
which apps need which libraries, and how it is shown.
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass

from .. import desktop
from ..models import Item

_APP_DIR = "/usr/share/applications"
BIN_DIRS = {"/usr/bin", "/usr/sbin", "/bin", "/sbin", "/usr/games"}
_LIB_SECTIONS = {"libs", "libdevel", "oldlibs", "debug", "introspection"}
_SYSTEM_NAME = re.compile(r"^(linux-(image|headers|modules|kbuild|base)|firmware-|systemd)")


@dataclass
class Pkg:
    name: str  # as the package manager prints it, may carry an arch ("libc6:i386")
    base: str  # without the arch
    version: str
    size: int
    section: str  # "libs", "libdevel", "kernel", ... (backends without sections guess from the name)
    priority: str  # Debian's "required"/"important"; other backends leave it empty
    essential: bool  # the distribution itself says the system needs this
    summary: str
    depends: list[str]
    provides: list[str]


@dataclass
class Owned:
    """Files that some package owns, used to tell manual installs apart."""

    desktop_files: set[str]
    bin_files: set[str]


def sort_owned(files_by_package: dict[str, list[str]]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Split every package's files into its menu launchers and its command-line programs."""
    desktops: dict[str, list[str]] = {}
    bins: dict[str, list[str]] = {}
    for package, files in files_by_package.items():
        for path in files:
            directory, _, base = path.rpartition("/")
            if directory == _APP_DIR and base.endswith(".desktop"):
                desktops.setdefault(package, []).append(path)
            elif directory in BIN_DIRS and base:
                bins.setdefault(package, []).append(path)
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


def guess_section(name: str) -> str:
    """For managers that keep no package sections (rpm, pacman): libraries are recognisable by name."""
    if re.search(r"-(devel|headers)$", name):
        return "libdevel"
    if name.startswith("lib") or re.search(r"-libs?$", name):
        return "libs"
    return ""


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


def build_items(
    pkgs: list[Pkg],
    desktop_by_pkg: dict[str, list[str]],
    bins_by_pkg: dict[str, list[str]],
    removable: set[str],
    manual_set: set[str],
    source: str,
    native_arch: str = "",
) -> tuple[list[Item], Owned]:
    """Turn parsed packages into inventory items."""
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
    by_base: dict[str, list[Pkg]] = defaultdict(list)
    for p in pkgs:
        by_base[p.base].append(p)

    items = []
    for p in pkgs:
        twins = by_base[p.base]
        if len(twins) > 1 and p is not next((t for t in twins if t.name.endswith(f":{native_arch}")), twins[0]):
            continue
        tab = tabs[p.name]
        entry = chosen.get(p.name)
        location = ""
        if entry:
            location = desktop.exec_target(entry.exec)
        items.append(
            Item(
                id=f"{source}:{p.name}",
                name=names[p.name],
                tab=tab,
                source=source,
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
_LIB_DIRS = ("/usr/lib/", "/usr/lib64/", "/lib/", "/lib64/")
_NOISE = ("/usr/share/doc/", "/usr/share/man/", "/usr/share/locale/", "/usr/share/lintian/", "/usr/share/bug/",
          "/usr/share/info/", "/usr/share/common-licenses/", "/usr/share/menu/", "/usr/share/licenses/")


def main_path_from(listed: list[str], base: str) -> str:
    """The most useful single path to show for a package, from the list of files it installed:
    its program, else its library, else its folder ("" when nothing sensible is found)."""
    listed = [p for p in listed if p.strip()]
    files = [p for p in listed if not p.endswith("/") and not os.path.isdir(p)]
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
