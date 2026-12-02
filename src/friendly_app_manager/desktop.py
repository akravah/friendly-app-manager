"""Reading .desktop launcher files: the source of friendly names and icons."""

from __future__ import annotations

import configparser
import os
import re
import shlex
import shutil
from dataclasses import dataclass


@dataclass
class DesktopEntry:
    path: str
    name: str
    comment: str
    icon: str
    exec: str
    visible: bool  # would a desktop menu show it?
    broken: bool = False  # it would be shown, but the program it starts is gone


def current_langs() -> list[str]:
    lang = os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    lang = lang.split(".")[0].split("@")[0]
    if not lang or lang in ("C", "POSIX"):
        return []
    return [lang, lang.split("_")[0]] if "_" in lang else [lang]


def _localized(section, key: str, langs) -> str:
    for lang in langs:
        value = section.get(f"{key}[{lang}]")
        if value:
            return value
    return section.get(key, "")


def _truthy(value: str) -> bool:
    return value.strip().lower() == "true"


def _runnable(program: str) -> bool:
    """A program file you could start. A folder is not one, even though it has the "execute" bit."""
    path = program if os.path.isabs(program) else shutil.which(program)
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def parse(path: str, langs=()) -> DesktopEntry | None:
    cp = configparser.RawConfigParser(delimiters=("=",), strict=False)
    cp.optionxform = str  # keys are case-sensitive
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError):
        return None
    if not cp.has_section("Desktop Entry"):
        return None
    section = cp["Desktop Entry"]
    if section.get("Type", "Application") != "Application":
        return None

    visible = not (_truthy(section.get("NoDisplay", "")) or _truthy(section.get("Hidden", "")))
    only_show_in = {x for x in section.get("OnlyShowIn", "").split(";") if x}
    desktops = {x for x in os.environ.get("XDG_CURRENT_DESKTOP", "").split(":") if x}
    if visible and only_show_in and desktops and not only_show_in & desktops:
        visible = False

    try_exec = section.get("TryExec", "").strip()
    broken = bool(visible and try_exec and not _runnable(try_exec))
    if broken:
        visible = False  # the spec says a launcher whose program is gone is not shown; menus hide it too

    name = _localized(section, "Name", langs)
    if not name:
        return None
    return DesktopEntry(
        path=path,
        name=name,
        comment=_localized(section, "Comment", langs),
        icon=section.get("Icon", ""),
        exec=section.get("Exec", ""),
        visible=visible,
        broken=broken,
    )


def exec_target(exec_line: str) -> str:
    """Absolute path of the program an Exec= line starts, or "" if it can't be resolved."""
    line = re.sub(r"%[a-zA-Z]", "", exec_line)
    try:
        parts = shlex.split(line)
    except ValueError:
        return ""
    while parts and (parts[0] == "env" or ("=" in parts[0] and not parts[0].startswith("/"))):
        parts.pop(0)
    if not parts:
        return ""
    exe = parts[0]
    return exe if os.path.isabs(exe) else (shutil.which(exe) or "")
