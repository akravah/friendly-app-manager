"""How to ask each package manager "what would removing this affect?", and the command that does it.

Previews never need a password: apt-get -s, pacman --print, dnf's --assumeno and rpm --test all work
as a normal user. Only the real removal goes through pkexec.
"""

from __future__ import annotations

import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable

from ..models import Item
from ..util import run
from . import apt
from .native import main_path_from

Runner = Callable[[list[str]], str]

# (what a plain removal takes, what it takes when unused dependencies are cleaned up too). None for the
# second means this manager could not work that out, so no clean-up is offered.
Preview = tuple[set[str], "set[str] | None"]


@dataclass(frozen=True)
class Manager:
    name: str
    preview: Callable[[str, Runner], Preview]
    remove: Callable[[list[str], bool], list[str]]  # (packages, delete settings too) -> command
    noninteractive_env: bool = False  # apt needs DEBIAN_FRONTEND=noninteractive to never stop and ask


def _both(runner: Runner, first: list[str], second: list[str]) -> tuple[str, str]:
    """Run two previews at the same time; each takes a second or two."""
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.submit(runner, first), pool.submit(runner, second)
        return a.result(), b.result()


# ---------- apt
def _apt_preview(package: str, runner: Runner) -> Preview:
    plain, cleanup = _both(runner, ["apt-get", "-s", "remove", package], ["apt-get", "-s", "--auto-remove", "remove", package])
    return {n.split(":")[0] for n in apt.parse_autoremove(plain)}, {n.split(":")[0] for n in apt.parse_autoremove(cleanup)}


def _apt_remove(packages: list[str], purge: bool) -> list[str]:
    return ["apt-get", "purge" if purge else "remove", "-y", *packages]


# ---------- pacman
def parse_pacman_print(text: str) -> set[str]:
    """`pacman -R --print --print-format %n` lists the package names, one per line (prompts are not names)."""
    return {l.strip() for l in text.splitlines() if re.fullmatch(r"[A-Za-z0-9@._+\-]+", l.strip())}


def _pacman_preview(package: str, runner: Runner) -> Preview:
    def command(flags: str) -> list[str]:  # -Rc also takes whatever depends on it; -Rcs adds its unneeded dependencies
        return ["pacman", flags, "--print", "--print-format", "%n", package]

    plain, cleanup = _both(runner, command("-Rc"), command("-Rcs"))
    return parse_pacman_print(plain), parse_pacman_print(cleanup)


def _pacman_remove(packages: list[str], purge: bool) -> list[str]:
    return ["pacman", "-Rn" if purge else "-R", "--noconfirm", *packages]


# ---------- rpm (dnf and zypper)
_DNF_SECTIONS = ("Removing:", "Removing dependent packages:", "Removing unused dependencies:")


def parse_dnf_removal(text: str) -> set[str]:
    """Package names from dnf's transaction table. Rows look like ` htop   x86_64  0:3.5-1  fedora  520 KiB`."""
    names: set[str] = set()
    inside = False
    for line in text.splitlines():
        if line.strip() in _DNF_SECTIONS:
            inside = True
        elif not line.strip() or not line.startswith(" "):
            inside = False  # a blank line or the next heading ends the section
        elif inside:
            match = re.match(r" (\S+)\s", line)  # one space: a row. Wrapped continuations are indented further.
            if match:
                names.add(match.group(1))
    return names


def parse_rpm_test(text: str) -> set[str]:
    """Names of the installed packages that `rpm -e --test` says would break: "x is needed by (installed) y-1.2-3.x86_64"."""
    broken = set()
    for match in re.finditer(r"needed by \(installed\) (\S+)", text):
        broken.add(re.sub(r"-[^-]+-[^-]+\.[^.\-]+$", "", match.group(1)))  # drop -version-release.arch
    return broken


def _rpm_closure(package: str, runner: Runner) -> set[str]:
    """Everything that has to go if this goes, found by asking rpm until nothing else breaks."""
    doomed = {package}
    for _ in range(8):  # chains are short; the cap only stops a runaway
        broken = parse_rpm_test(runner(["rpm", "-e", "--test", *sorted(doomed)])) - doomed
        if not broken:
            return doomed
        doomed |= broken
    return doomed


def _dnf_preview(package: str, runner: Runner) -> Preview:
    plain_text, cleanup_text = _both(
        runner,
        ["dnf", "remove", "--assumeno", "--setopt=clean_requirements_on_remove=False", package],
        ["dnf", "remove", "--assumeno", package],
    )
    plain = parse_dnf_removal(plain_text)
    if package not in plain:  # dnf could not run without root, or refused: fall back to rpm's own test
        return _rpm_closure(package, runner), None
    return plain, parse_dnf_removal(cleanup_text)


def _dnf_remove(packages: list[str], purge: bool) -> list[str]:
    # only the packages we listed: clean-up is chosen in our dialog, not decided by dnf behind its back
    return ["dnf", "remove", "-y", "--setopt=clean_requirements_on_remove=False", *packages]


def _zypper_preview(package: str, runner: Runner) -> Preview:
    return _rpm_closure(package, runner), None  # zypper's own dry run insists on root


def _zypper_remove(packages: list[str], purge: bool) -> list[str]:
    return ["zypper", "--non-interactive", "remove", *packages]


APT = Manager("apt", _apt_preview, _apt_remove, noninteractive_env=True)
PACMAN = Manager("pacman", _pacman_preview, _pacman_remove)
DNF = Manager("dnf", _dnf_preview, _dnf_remove)
ZYPPER = Manager("zypper", _zypper_preview, _zypper_remove)


def for_source(source: str) -> Manager | None:
    if source == "apt":
        return APT
    if source == "pacman":
        return PACMAN
    if source == "rpm":
        if shutil.which("dnf"):
            return DNF
        if shutil.which("zypper"):
            return ZYPPER
    return None


def package_files(item: Item) -> list[str]:
    """Every file an installed package put on the disk (files only, no directories)."""
    if item.source == "apt":
        return apt.package_files(item.package)
    command = {"rpm": ["rpm", "-ql"], "pacman": ["pacman", "-Ql"]}.get(item.source)
    if not command:
        return []
    out = run([*command, item.package])
    paths = [l.split(" ", 1)[-1] if item.source == "pacman" else l for l in out.splitlines()]
    return [p for p in paths if p.startswith("/") and not p.endswith("/")]


def main_path(item: Item) -> str:
    """The single most useful path to show for a package-installed item."""
    if item.source == "apt":
        return apt.main_path(item.package)
    return main_path_from(package_files(item), item.package.split(":")[0])
