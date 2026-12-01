"""Best-effort file tracking for apps that no package manager knows about.

Every file we think belongs to an app gets a confidence level:

  certain  the launcher or the program folder itself, found by following the menu entry
  likely   things that point at the program (icons, autostart) or data folders named like it
  guess    folders whose name only looks similar; never selected unless the user ticks them

This module also owns the rules for what may ever be deleted (`unsafe_reason`).
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from . import desktop
from .util import run
from .backends.apt import INFO_DIR
from .models import Item


@dataclass
class TrackedFile:
    path: str
    confidence: str  # certain | likely | guess
    kind: str  # program | shortcut | data
    reason: str  # plain-language "why we think this belongs to the app"
    size: int = 0
    is_dir: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


# Folders that hold many apps. They are never an app's own folder.
_SHARED_BELOW_HOME = (
    "Downloads", "Desktop", "Documents", "bin", ".local", ".local/bin", ".local/share", ".local/opt",
    "Applications", "opt",
)
# Never deletable, even though they sit inside an allowed area.
_PROTECTED_BELOW_HOME = (
    "Documents", "Downloads", "Desktop", "Pictures", "Music", "Videos", "Public", "Templates",
    ".config", ".cache", ".local", ".local/share", ".local/state", ".local/bin", ".var", ".ssh",
    ".gnupg", ".pki", ".mozilla", ".thunderbird", "snap", "bin",
    ".local/share/applications", ".local/share/icons", ".config/autostart",
)
_PROTECTED_ABS = {
    "/", "/usr", "/usr/bin", "/usr/sbin", "/usr/lib", "/usr/share", "/usr/local", "/usr/local/bin",
    "/usr/local/sbin", "/usr/local/lib", "/usr/local/share", "/usr/local/share/applications",
    "/usr/share/applications", "/usr/share/pixmaps", "/usr/share/icons", "/bin", "/sbin", "/lib",
    "/etc", "/var", "/opt", "/home", "/root", "/boot", "/tmp", "/srv", "/mnt", "/media",
}
# Only single files may be removed here (a launcher or icon an installer dropped).
_FILES_ONLY_ROOTS = ("/usr/share/applications", "/usr/share/pixmaps", "/usr/share/icons")
_USR_LOCAL_SHARED = {"bin", "sbin", "lib", "share", "etc", "include", "src", "games", "man", "lib64"}
_GENERIC_NAMES = {
    "app", "apps", "bin", "cache", "config", "data", "java", "lib", "local", "node", "opt", "python",
    "share", "src", "tmp", "tools", "user", "usr", "www", "default", "common", "main", "gnome", "kde",
}


PACMAN_DB = Path("/var/lib/pacman/local")


def _pacman_owned(db: Path) -> set[bytes]:
    """Paths from pacman's per-package `files` lists (stored without the leading slash)."""
    paths: set[bytes] = set()
    for files in db.glob("*/files"):
        try:
            lines = files.read_bytes().split(b"\n")
        except OSError:
            continue
        listing = False
        for line in lines:
            if line.startswith(b"%"):
                listing = line == b"%FILES%"
            elif listing and line:
                paths.add(b"/" + line.rstrip(b"/"))
    return paths


class OwnedPaths:
    """Every path some software package owns, read once from the package manager's own file lists.

    Asking the package manager per path (`dpkg-query -S`) costs about 0.25 s each, which adds up to
    seconds per app. With no folder given this reads whichever of dpkg, pacman and rpm the system has.
    If a package database is there but cannot be read, every path counts as owned, so nothing gets deleted.
    """

    def __init__(self, info_dir: Path | None = None):
        self._paths: set[bytes] = set()
        self._unreadable = False
        if info_dir is not None:  # a dpkg-style folder of *.list files (tests point this at a temp folder)
            self._read_dpkg(info_dir)
            return
        known = 0
        if INFO_DIR.is_dir():
            known += 1
            self._read_dpkg(INFO_DIR)
        if PACMAN_DB.is_dir():
            known += 1
            self._paths |= _pacman_owned(PACMAN_DB)
        if shutil.which("rpm"):
            out = run(["rpm", "-qal"], timeout=120)
            self._paths.update(os.fsencode(l) for l in out.splitlines() if l.startswith("/"))
            if out:
                known += 1
        self._unreadable = known > 0 and not self._paths

    def _read_dpkg(self, info_dir: Path) -> None:
        for lst in info_dir.glob("*.list"):
            try:
                self._paths.update(lst.read_bytes().split(b"\n"))
            except OSError:
                continue

    def __call__(self, path: str) -> bool:
        if self._unreadable:
            return True
        variants = {path}
        if path.startswith(("/bin/", "/sbin/", "/lib/")):
            variants.add("/usr" + path)  # merged-/usr: a package may list either spelling
        elif path.startswith(("/usr/bin/", "/usr/sbin/", "/usr/lib/")):
            variants.add(path[len("/usr") :])
        return any(os.fsencode(v) in self._paths for v in variants)


def real_home(home: str | None) -> str:
    return os.path.realpath(home or str(Path.home()))


def _resolved(path: str) -> str:
    """Follow every symlink except the last component, so we judge where a delete would act."""
    return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))


def unsafe_reason(path: str, home: str | None = None, owns: Callable[[str], bool] | None = None) -> str:
    """Why this path must not be deleted, or "" if it may be.

    Deleting is only ever allowed inside /opt, /usr/local, the user's home, and single launcher
    or icon files in /usr/share. Whole system folders, personal folders and anything a .deb owns
    are refused no matter what the caller asks for.
    """
    h = real_home(home)
    if not path or not os.path.isabs(path) or ".." in Path(path).parts:
        return "not a clean absolute path"
    real = _resolved(os.path.normpath(path))
    protected = _PROTECTED_ABS | {h} | {os.path.join(h, p) for p in _PROTECTED_BELOW_HOME}
    if real in protected:
        return "a shared system or personal folder"
    inside = (
        real.startswith("/opt/")
        or real.startswith("/usr/local/")
        or real.startswith(h + "/")
        or any(real.startswith(root + "/") for root in _FILES_ONLY_ROOTS)
    )
    if not inside:
        return "outside the places this tool is allowed to delete from"
    if any(real.startswith(root + "/") for root in _FILES_ONLY_ROOTS) and os.path.isdir(real) and not os.path.islink(real):
        return "a shared system folder"
    if (owns or OwnedPaths())(real):
        return "owned by a software package (remove it with the package manager)"
    return ""


def path_size(path: str) -> int:
    try:
        if os.path.islink(path) or os.path.isfile(path):
            return os.lstat(path).st_size
        total = 0
        for root, _dirs, files in os.walk(path, followlinks=False):
            for name in files:
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    pass
        return total
    except OSError:
        return 0


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def program_root(target: str, home: str | None = None) -> str:
    """The folder that holds an app, or the program file itself when it sits in a shared folder."""
    h = real_home(home)
    real = os.path.realpath(target)
    for base in ("/opt", "/usr/local/lib", "/usr/local/share", f"{h}/.local/share", f"{h}/.local/opt",
                 f"{h}/opt", f"{h}/Applications", f"{h}/.local/lib"):
        if real.startswith(base + "/"):
            return os.path.join(base, real[len(base) + 1 :].split("/")[0])
    if real.startswith("/usr/local/"):
        first = real[len("/usr/local/") :].split("/")[0]
        if first not in _USR_LOCAL_SHARED:
            return "/usr/local/" + first
        return real
    if real.startswith(h + "/"):
        shared = {h} | {os.path.join(h, p) for p in _SHARED_BELOW_HOME}
        folder = os.path.dirname(real)
        if folder in shared:
            return real  # a lone file in Downloads or ~/.local/bin
        if os.path.basename(folder) in ("bin", "sbin") and os.path.dirname(folder) not in shared:
            folder = os.path.dirname(folder)
        return folder
    return real


def running_from(root: str) -> bool:
    """True if some process was started from inside `root` (so the app is probably open)."""
    prefix = root.rstrip("/") + "/"
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return False
    for pid in pids:
        try:
            exe = os.readlink(f"/proc/{pid}/exe")
        except OSError:
            continue
        if exe == root or exe.startswith(prefix):
            return True
    return False


def _icon_candidates(icon: str, home: str) -> list[str]:
    if not icon:
        return []
    if os.path.isabs(icon):
        return [icon] if os.path.exists(icon) else []
    out = []
    for base in (Path(home) / ".local/share/icons", Path("/usr/local/share/icons"), Path("/usr/share/icons")):
        try:
            out.extend(str(p) for p in base.glob(f"*/*/apps/{icon}.*"))
        except OSError:
            pass
    for pix in (Path("/usr/share/pixmaps"), Path(home) / ".local/share/pixmaps"):
        out.extend(str(p) for p in pix.glob(f"{icon}.*"))
    return out


def _data_dirs(home: str) -> list[str]:
    dirs = [home]
    dirs += [os.path.join(home, d) for d in (".config", ".cache", ".local/share", ".local/state")]
    return dirs


def track(
    item: Item, home: str | None = None, owns: Callable[[str], bool] | None = None, sizes: bool = True
) -> list[TrackedFile]:
    """Every file we believe belongs to a manual or AppImage app, most certain first."""
    h = real_home(home)
    owns = owns or OwnedPaths()
    found: dict[str, TrackedFile] = {}

    def add(path: str, confidence: str, kind: str, reason: str) -> None:
        if path in found or not os.path.lexists(path):
            return
        if unsafe_reason(path, h, owns):
            return
        found[path] = TrackedFile(
            path, confidence, kind, reason, path_size(path) if sizes else 0, os.path.isdir(path) and not os.path.islink(path)
        )

    entry = desktop.parse(item.desktop_file, desktop.current_langs()) if item.desktop_file else None
    target = ""
    if item.source == "appimage":
        target = item.location
        add(target, "certain", "program", "The AppImage file itself")
    elif entry:
        target = desktop.exec_target(entry.exec)
    root = ""
    if target and item.source == "manual":
        root = program_root(target, h)
        if root == os.path.realpath(target):
            add(target, "certain", "program", "The program the menu entry starts")
        else:
            add(root, "certain", "program", "Program folder the menu entry starts the app from")
            if target != root and os.path.islink(target):
                add(target, "certain", "shortcut", "Command shortcut that points into the program folder")

    if item.desktop_file:
        add(item.desktop_file, "certain", "shortcut", "The menu entry (launcher) for this app")

    # Other shortcuts that start the same program: command links, extra menu entries, autostart.
    anchor = root if root and root != os.path.realpath(target or "") else os.path.realpath(target or "")
    if anchor:
        for bin_dir in ("/usr/local/bin", "/usr/local/sbin", "/usr/bin", "/usr/sbin", f"{h}/.local/bin", f"{h}/bin"):
            try:
                with os.scandir(bin_dir) as it:
                    links = [e.path for e in it if e.is_symlink()]
            except OSError:
                continue
            for link in links:
                real = os.path.realpath(link)
                if real == anchor or real.startswith(anchor.rstrip("/") + "/"):
                    add(link, "certain", "shortcut", "Command shortcut that points at the program")
        for folder, label, confidence in (
            ("/usr/share/applications", "Another menu entry for the same program", "certain"),
            (f"{h}/.local/share/applications", "Another menu entry for the same program", "certain"),
            (f"{h}/.config/autostart", "Starts the app when you log in", "likely"),
        ):
            try:
                names = sorted(os.listdir(folder))
            except OSError:
                continue
            for name in names:
                if not name.endswith(".desktop"):
                    continue
                path = os.path.join(folder, name)
                try:
                    text = Path(path).read_text(errors="replace")
                except OSError:
                    continue
                if anchor in text and path != item.desktop_file:
                    add(path, confidence, "shortcut", label)

    icon = entry.icon if entry else item.icon
    for path in _icon_candidates(icon, h):
        if not root or not path.startswith(root + "/"):  # inside the folder it is already covered
            add(path, "likely", "shortcut", "Icon named in the menu entry")

    # Settings and saved data: matched by name only, so never "certain".
    strong = {_norm(os.path.basename(target)) if target else "", _norm(Path(item.desktop_file).stem) if item.desktop_file else "",
              _norm(os.path.basename(root)) if root else ""}
    if item.source == "appimage":
        strong.add(_norm(item.package.rsplit(".", 1)[0]))
    _find_data(strong, {_norm(item.name)}, h, add)
    return _ranked(found)


def _ranked(found: dict[str, TrackedFile]) -> list[TrackedFile]:
    order = {"certain": 0, "likely": 1, "guess": 2}
    return sorted(found.values(), key=lambda f: (order[f.confidence], f.kind != "program", f.path))


def _find_data(strong: set[str], weak: set[str], h: str, add) -> None:
    """Settings and saved data in the home folder, matched by name only (so never "certain")."""
    strong = {s for s in strong if len(s) >= 3 and s not in _GENERIC_NAMES}
    weak = {w for w in weak if len(w) >= 3 and w not in _GENERIC_NAMES} - strong
    for folder in _data_dirs(h):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if folder == h and not name.startswith("."):
                continue  # in $HOME itself only hidden folders count; visible ones are the user's files
            key = _norm(name)
            if len(key) < 3:
                continue
            path = os.path.join(folder, name)
            if key in strong:
                add(path, "likely", "data", "Settings or saved data, named like the app")
            elif key in weak or any(key.startswith(s) and len(s) >= 5 for s in strong | weak):
                add(path, "guess", "data", "Folder with a similar name. It may or may not belong to this app")


def sandbox_data(item: Item, home: str | None = None, sizes: bool = True) -> list[TrackedFile]:
    """Flatpak and Snap keep an app's data in one known folder, so this is certain, not a guess."""
    h = real_home(home)
    if item.source == "flatpak":
        path, where = os.path.join(h, ".var/app", item.package), "Flatpak"
    elif item.source == "snap":
        path, where = os.path.join(h, "snap", item.package), "Snap"
    else:
        return []
    if not os.path.isdir(path) or unsafe_reason(path, h, lambda p: False):
        return []
    return [TrackedFile(path, "certain", "data", f"Where {where} keeps this app's settings and saved data",
                        path_size(path) if sizes else 0, True)]


def user_data(
    item: Item, home: str | None = None, owns: Callable[[str], bool] | None = None, sizes: bool = True
) -> list[TrackedFile]:
    """What a package-installed app keeps in the home folder (settings, downloaded game libraries, ...).

    The package manager never touches these, so without this an app like Steam looks like a 129 KB
    installer while 13 GB sits in ~/.steam. `sizes=False` skips measuring (the slow part).
    """
    h = real_home(home)
    owns = owns or OwnedPaths()
    found: dict[str, TrackedFile] = {}

    def add(path: str, confidence: str, kind: str, reason: str) -> None:
        if path in found or unsafe_reason(path, h, owns):
            return
        size = path_size(path) if sizes else 0
        found[path] = TrackedFile(path, confidence, kind, reason, size, os.path.isdir(path) and not os.path.islink(path))

    target = os.path.basename(launcher_target(item))
    names = {_norm(target), _norm(item.package.split(":")[0]), _norm(os.path.basename(item.desktop_file).removesuffix(".desktop"))}
    _find_data(names, {_norm(item.name)}, h, add)
    return _ranked(found)


def launcher_target(item: Item) -> str:
    """The program an item's menu entry starts ("" if unknown). AppImages are their own target."""
    if item.source == "appimage":
        return item.location
    entry = desktop.parse(item.desktop_file, desktop.current_langs()) if item.desktop_file else None
    return desktop.exec_target(entry.exec) if entry else ""


def is_python_script(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            first = f.readline(200)
    except OSError:
        return False
    return first.startswith(b"#!") and b"python" in first


def default_selected(files: list[TrackedFile], keep_data: bool = True, include_guesses: bool = False) -> set[str]:
    """What is ticked when the list first appears. Guesses are never ticked; data only if the
    user chose to delete it."""
    chosen = set()
    for f in files:
        if f.confidence == "guess" and not include_guesses:
            continue
        if f.kind == "data" and keep_data:
            continue
        chosen.add(f.path)
    return chosen
