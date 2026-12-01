"""RPM packages: Fedora, RHEL and its relatives, openSUSE. dnf and zypper both sit on the same rpm database."""

from __future__ import annotations

import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..models import Item
from ..util import run
from .native import Owned, Pkg, build_items, guess_section, sort_owned

QUERY_FORMAT = (
    "%{NAME}\t%{ARCH}\t%{VERSION}-%{RELEASE}\t%{SIZE}\t%{SUMMARY}\t[%{REQUIRENAME};]\t[%{PROVIDENAME};]\n"
)

# What the distribution itself needs. Everything these depend on joins them in the System tab.
_BASE_NAME = re.compile(
    r"^(kernel(-(core|default|modules|modules-core|modules-extra))?|linux-firmware.*|systemd|glibc|bash|coreutils"
    r"|filesystem|rpm|setup|dnf5?|zypper|libzypp|shadow(-utils)?|util-linux|fedora-release.*|openSUSE-release.*)$"
)
_KERNEL_NAME = re.compile(r"^kernel(-(core|default|modules|modules-core|modules-extra))?$")
_PROTECTED_DIRS = (Path("/etc/dnf/protected.d"), Path("/usr/share/dnf5/protected.d"))


def has_rpm() -> bool:
    return shutil.which("rpm") is not None


def parse_query(text: str) -> list[Pkg]:
    """One record per package name. Several versions (kernels) or architectures (glibc.i686) become one."""
    merged: dict[str, Pkg] = {}
    for line in text.splitlines():
        f = line.split("\t")
        if len(f) < 7 or f[0] == "gpg-pubkey":
            continue
        name = f[0]
        try:
            size = int(f[3] or 0)
        except ValueError:
            size = 0
        depends = [d for d in f[5].split(";") if d and not d.startswith("rpmlib(")]
        provides = [p for p in f[6].split(";") if p]
        known = merged.get(name)
        if known:
            known.size += size
            known.depends = sorted(set(known.depends) | set(depends))
            known.provides = sorted(set(known.provides) | set(provides))
            known.version = f[2]
            continue
        merged[name] = Pkg(
            name=name,
            base=name,
            version=f[2],
            size=size,
            section="kernel" if _KERNEL_NAME.match(name) else guess_section(name),
            priority="",
            essential=bool(_BASE_NAME.match(name)),
            summary=f[4],
            depends=sorted(set(depends)),
            provides=sorted(set(provides)),
        )
    return list(merged.values())


def parse_files_by_package(text: str) -> dict[str, list[str]]:
    """`rpm -qa --filesbypkg` prints "name   /path" per file."""
    files: dict[str, list[str]] = {}
    for line in text.splitlines():
        name, _, path = line.partition(" ")
        path = path.strip()
        if name and path.startswith("/"):
            files.setdefault(name, []).append(path)
    return files


def parse_names(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.strip() and " " not in line.strip()}


def parse_zypper_table(text: str) -> list[list[str]]:
    """Rows of `zypper packages` ("S | Repository | Name | Version | Arch"), without the header."""
    rows = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) >= 5 and cells[0] != "S" and not set(line) <= set("-+"):
            rows.append(cells)
    return rows


def protected_names() -> set[str]:
    names: set[str] = set()
    for folder in _PROTECTED_DIRS:
        for conf in folder.glob("*.conf") if folder.is_dir() else ():
            try:
                names.update(l.strip() for l in conf.read_text().splitlines() if l.strip() and not l.startswith("#"))
            except OSError:
                pass
    return names


def _dnf_names(*args: str) -> set[str]:
    return parse_names(run(["dnf", "-C", "repoquery", *args, "--queryformat", "%{name}\n"], timeout=90))


def _user_and_unneeded() -> tuple[set[str], set[str]]:
    """(installed on purpose, nothing needs them), from whichever tool this system uses."""
    if shutil.which("dnf"):
        with ThreadPoolExecutor(2) as pool:
            user = pool.submit(_dnf_names, "--userinstalled")
            unneeded = pool.submit(_dnf_names, "--unneeded")
            return user.result(), unneeded.result()
    if shutil.which("zypper"):
        with ThreadPoolExecutor(2) as pool:
            user = pool.submit(run, ["zypper", "--non-interactive", "packages", "--userinstalled"], 90)
            unneeded = pool.submit(run, ["zypper", "--non-interactive", "packages", "--unneeded"], 90)
            return (
                {r[2] for r in parse_zypper_table(user.result()) if r[0].startswith("i+")},
                {r[2] for r in parse_zypper_table(unneeded.result())},
            )
    return set(), set()


def scan() -> tuple[list[Item], Owned]:
    if not has_rpm():
        return [], Owned(set(), set())
    with ThreadPoolExecutor() as pool:
        query = pool.submit(run, ["rpm", "-qa", "--qf", QUERY_FORMAT], 120)
        files = pool.submit(run, ["rpm", "-qa", "--filesbypkg"], 120)
        reasons = pool.submit(_user_and_unneeded)
        pkgs = parse_query(query.result())
        files_by_pkg = parse_files_by_package(files.result())
        manual_set, removable = reasons.result()
    if not pkgs:
        return [], Owned(set(), set())

    # "requires /usr/bin/sh" is answered by whichever package owns that file
    wanted = {d for p in pkgs for d in p.depends if d.startswith("/")}
    for p in pkgs:
        p.provides += [path for path in files_by_pkg.get(p.name, ()) if path in wanted]
    for name in protected_names():
        for p in pkgs:
            if p.name == name:
                p.essential = True

    desktop_by_pkg, bins_by_pkg = sort_owned(files_by_pkg)
    return build_items(pkgs, desktop_by_pkg, bins_by_pkg, removable, manual_set, "rpm")
