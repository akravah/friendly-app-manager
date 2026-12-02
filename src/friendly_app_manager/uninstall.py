"""Uninstalling: look first (`analyze`), choose options (`Analysis.plan`), then act (`execute`).

Nothing here runs a shell. Commands are argument lists, and anything that needs root goes
through pkexec so the desktop asks the user for their password.
"""

from __future__ import annotations

import os
import shlex
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from . import tracking
from .backends import managers
from .cache import Inventory
from .models import NATIVE_SOURCES, Item
from .util import run, run_checked

SYSTEM_BLOCK = (
    "This is part of your base system. Removing it could stop your computer from working, "
    "so it is locked here."
)


@dataclass
class Related:
    """Another package or app that is affected together with the one being uninstalled."""

    package: str
    name: str
    size: int = 0


@dataclass
class Plan:
    item: Item
    method: str  # apt | flatpak | snap | files
    steps: list[list[str]] = field(default_factory=list)
    files: list[tracking.TrackedFile] = field(default_factory=list)
    selected: set[str] = field(default_factory=set)  # paths ticked in `files`
    also_removes: list[Related] = field(default_factory=list)  # goes with it, not optional
    cleanup: list[Related] = field(default_factory=list)  # only if "remove unused" is on
    warnings: list[str] = field(default_factory=list)
    base_freed: int = 0
    blocked: str = ""
    running: bool = False
    can_clean_unused: bool = False

    @property
    def freed(self) -> int:
        return self.base_freed + sum(f.size for f in self.files if f.path in self.selected)


@dataclass
class Result:
    ok: bool
    message: str
    details: str = ""


@dataclass
class Analysis:
    """Everything slow to find out (simulations, file hunting), computed once per item."""

    item: Item
    blocked: str = ""
    collateral: list[Related] = field(default_factory=list)
    cleanup: list[Related] = field(default_factory=list)
    data_size: int = 0
    files: list[tracking.TrackedFile] = field(default_factory=list)
    running: bool = False
    notes: list[str] = field(default_factory=list)  # plain-language heads-ups shown in the plan
    home: str = ""

    def plan(
        self, keep_data: bool = True, remove_unused: bool = False, include_guesses: bool = False, keep_app: bool = False
    ) -> Plan:
        """`keep_app` is the partial uninstall: the app stays installed and only its data is deleted."""
        item = self.item
        plan = Plan(item=item, method=_METHOD[item.source], blocked=self.blocked, running=self.running)
        if self.blocked:
            return plan
        warnings = plan.warnings
        if self.running:
            warnings.append("This app looks like it is open right now. Close it before uninstalling.")
        if keep_app and item.source in (*NATIVE_SOURCES, "flatpak", "snap") and self.files:
            plan.method = "files"
            plan.files = list(self.files)
            plan.selected = tracking.default_selected(self.files, keep_data=False, include_guesses=include_guesses)
            warnings.append("The app itself stays installed. Only the files ticked below are deleted, to the Trash first.")
            return plan

        if item.source in NATIVE_SOURCES:
            manager = managers.for_source(item.source)
            plan.can_clean_unused = bool(self.cleanup)
            plan.also_removes = list(self.collateral)
            plan.cleanup = list(self.cleanup) if remove_unused else []
            packages = [item.package] + [r.package for r in plan.cleanup]
            plan.steps = [_priv(manager.remove(packages, not keep_data), apt_env=manager.noninteractive_env)]
            plan.base_freed = item.size + sum(r.size for r in self.collateral) + sum(r.size for r in plan.cleanup)
            if self.collateral:
                names = ", ".join(r.name for r in self.collateral)
                warnings.append(f"Uninstalling this also removes other software that needs it: {names}.")
            if manager.name in ("apt", "pacman"):
                warnings.append(
                    "System-wide settings are kept, so a reinstall picks up where you left off."
                    if keep_data
                    else "System-wide settings (in /etc) are deleted too. Files in your home folder are never touched by the package manager."
                )
            else:
                warnings.append(
                    "Settings you changed in /etc are saved next to the originals with a .rpmsave ending. "
                    "Files in your home folder are never touched by the package manager."
                )
            if self.files:
                plan.files = list(self.files)
                plan.selected = tracking.default_selected(self.files, keep_data, include_guesses)
                warnings.append(
                    "This app also keeps files in your home folder, listed below. They stay unless you tick them "
                    "or untick \"Keep my settings and data\". Deleted ones go to the Trash first."
                )
        elif item.source == "flatpak":
            plan.can_clean_unused = bool(self.cleanup)
            plan.cleanup = list(self.cleanup) if remove_unused else []
            scope = f"--{item.extra.get('installation', 'system')}"
            steps = [["flatpak", "uninstall", "-y", "--noninteractive", scope]
                     + ([] if keep_data else ["--delete-data"]) + [_flatpak_ref(item)]]
            if remove_unused:
                steps.append(["flatpak", "uninstall", "--unused", "-y", "--noninteractive", scope])
            plan.steps = steps
            plan.base_freed = item.size + (0 if keep_data else self.data_size) + sum(r.size for r in plan.cleanup)
            if keep_data:
                warnings.append("Your data for this app is kept, so a reinstall picks up where you left off.")
            else:
                warnings.append("The app's saved data is deleted too. There is no way to get it back.")
            if remove_unused:
                warnings.append("Cleaning up removes every runtime that nothing uses, not only this app's.")
        elif item.source == "snap":
            plan.steps = [_priv(["snap", "remove"] + ([] if keep_data else ["--purge"]) + [item.package])]
            plan.base_freed = item.size + (0 if keep_data else self.data_size)
            if keep_data:
                warnings.append("Snap keeps a backup of the app's data for about a month. You can restore it later.")
            else:
                warnings.append("The app's saved data is deleted right away, with no backup.")
        elif item.tab == "leftovers":
            plan.method = "files"
            plan.files = list(self.files)
            plan.selected = tracking.default_selected(self.files, keep_data, include_guesses)
            warnings.append(
                "This only removes the shortcut. The program it pointed to is already gone, and nothing else is touched. "
                "A shortcut in your home folder is moved to the Trash first."
            )
        else:  # manual and AppImage: we remove the files we tracked
            plan.method = "files"
            plan.files = list(self.files)
            plan.selected = tracking.default_selected(self.files, keep_data, include_guesses)
            warnings.append(
                "This app was not installed by a package manager, so there is no official list of its files. "
                "We found these by following its menu entry. Read the list before you continue."
            )
            if any(f.confidence == "guess" for f in self.files):
                warnings.append("Items marked \"guess\" are unticked. Tick one only if you recognise it.")
            warnings.append("Files in your home folder are moved to the Trash first, so you can still get them back.")
            warnings.extend(self.notes)
        return plan


_METHOD = {"apt": "apt", "rpm": "rpm", "pacman": "pacman", "flatpak": "flatpak", "snap": "snap",
           "manual": "files", "appimage": "files"}


def _priv(cmd: list[str], apt_env: bool = False) -> list[str]:
    """Wrap a command so it runs as root (the desktop shows the password prompt)."""
    if os.geteuid() == 0:
        return list(cmd)
    return ["pkexec", *(["env", "DEBIAN_FRONTEND=noninteractive"] if apt_env else []), *cmd]


def _flatpak_ref(item: Item) -> str:
    rest = item.id[len("flatpak:") :]
    if item.tab == "libraries":
        return rest  # runtimes are stored as id/arch/branch already
    app_id, _, branch = rest.rpartition("/")
    return f"{app_id}//{branch}"  # arch left empty = the one that is installed


def _needed_by(names: list[str]) -> str:
    shown = ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
    return shown


def _by_base(inv: Inventory) -> dict[str, Item]:
    return {i.package.split(":")[0]: i for i in inv.items if i.source in NATIVE_SOURCES}


def _related(base: str, known: dict[str, Item]) -> Related:
    item = known.get(base)
    return Related(base, item.name if item else base, item.size if item else 0)


def _analyze_native(a: Analysis, inv: Inventory, runner: Callable[[list[str]], str]) -> None:
    item = a.item
    manager = managers.for_source(item.source)
    if manager is None:
        a.blocked = "The package manager for this app was not found on this computer, so it is locked."
        return
    known = _by_base(inv)
    own = item.package.split(":")[0]
    removed, with_cleanup = manager.preview(item.package, runner)
    if own not in removed:
        a.blocked = "The package manager could not confirm what removing this would affect, so it is locked."
        return
    collateral = removed - {own}
    system_hits = sorted(b for b in collateral if b in known and known[b].tab == "system")
    if system_hits:
        names = ", ".join(known[b].name for b in system_hits[:4])
        a.blocked = f"Removing this would also remove {names}, which your system needs. It is locked."
        return
    a.collateral = [_related(b, known) for b in sorted(collateral)]

    # What would become unused once it is gone (the libraries it was the last user of).
    if with_cleanup is not None:
        already_unused = {b for b, i in known.items() if i.unused}
        newly = with_cleanup - removed - already_unused
        a.cleanup = [_related(b, known) for b in sorted(newly) if b in known and known[b].tab != "system"]


def analyze(
    item: Item,
    inv: Inventory,
    runner: Callable[[list[str]], str] = run,
    home: str | None = None,
    owns: Callable[[str], bool] | None = None,
) -> Analysis:
    h = tracking.real_home(home)
    a = Analysis(item=item, home=h)
    if item.tab == "system":
        a.blocked = SYSTEM_BLOCK
        return a
    if item.tab == "libraries" and item.source in (*NATIVE_SOURCES, "flatpak"):
        if item.source in NATIVE_SOURCES and not item.unused:
            who = _needed_by(item.used_by)
            a.blocked = (
                f"Needed by {who}. Removing it could break them, so it is locked. "
                "Uninstall those first and this becomes removable."
                if item.used_by
                else "Other software on your computer still depends on this, so it is locked."
            )
            return a
        if item.source == "flatpak" and item.used_by:
            a.blocked = f"Needed by {_needed_by(item.used_by)}. It is locked while they are installed."
            return a

    if item.source in NATIVE_SOURCES:
        _analyze_native(a, inv, runner)
        if item.tab == "apps" and not a.blocked:
            a.files = tracking.user_data(item, h, owns)
    elif item.source == "flatpak":
        a.data_size = tracking.path_size(os.path.join(h, ".var/app", item.package))
        if item.tab == "apps":
            a.files = tracking.sandbox_data(item, h, sizes=False)
            for f in a.files:
                f.size = a.data_size
        if item.tab == "apps":
            a.cleanup = [
                Related(rt.package, rt.name, rt.size)
                for rt in inv.items
                if rt.source == "flatpak" and rt.tab == "libraries" and rt.used_by == [item.name]
            ]
    elif item.source == "snap":
        a.data_size = tracking.path_size(os.path.join(h, "snap", item.package))
        if item.tab == "apps":
            a.files = tracking.sandbox_data(item, h, sizes=False)
            for f in a.files:
                f.size = a.data_size
    elif item.tab == "leftovers":
        # Only the shortcut file. Where it points is gone or is a folder we know nothing about, so it is never searched or touched.
        launcher = item.desktop_file
        size = os.lstat(launcher).st_size if os.path.lexists(launcher) else 0
        a.files = [tracking.TrackedFile(launcher, "certain", "shortcut", "The shortcut file itself", size)]
    else:
        a.files = tracking.track(item, h, owns)
        target = tracking.launcher_target(item)
        program = next((f.path for f in a.files if f.kind == "program"), "")
        if program:
            a.running = tracking.running_from(program)
            if tracking.is_python_script(target):
                a.notes.append(
                    "This looks like a Python (pip) program. Removing these files leaves the Python packages "
                    f"behind. To remove everything, run: pip uninstall {os.path.basename(target)}"
                )
        elif target and not os.path.lexists(target) and a.files:
            a.notes.append("The program itself is already gone. Only leftover shortcuts and settings remain.")
        elif target:
            a.blocked = (
                "This app is installed across system folders, and taking it apart by guesswork could damage "
                "your system. If it came with its own uninstaller, run that instead."
            )
            return a
        else:
            a.blocked = (
                "We could not work out where this app keeps its files, so we will not guess. "
                "Use \"Show in Files\" to find and delete its folder yourself."
            )
            return a
    return a


def _friendly_failure(step: list[str], code: int, output: str) -> str:
    if step and step[0] == "pkexec" and code in (126, 127):
        return "Permission was not granted, so nothing was changed."
    tail = "\n".join(output.strip().splitlines()[-6:])
    return f"The uninstall did not finish (exit code {code}).\n{tail}".strip()


def _trash(path: str, runner) -> bool:
    if not shutil.which("gio"):
        return False
    code, _ = runner(["gio", "trash", "--", path])
    return code == 0


def _delete(path: str) -> None:
    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
    else:
        shutil.rmtree(path)


def _remove_files(plan: Plan, home: str | None, owns, runner, use_trash: bool) -> Result:
    h = tracking.real_home(home)
    owns = owns or tracking.OwnedPaths()
    paths = [f.path for f in plan.files if f.path in plan.selected]
    if not paths:
        return Result(False, "Nothing is ticked, so nothing was removed.")
    for p in paths:  # checked again here, whatever the caller built the plan from
        reason = tracking.unsafe_reason(p, h, owns)
        if reason:
            return Result(False, f"Refused to delete {p}: it is {reason}. Nothing was changed.")

    trashed = deleted = 0
    needs_root: list[str] = []
    errors: list[str] = []
    for p in sorted(paths, key=len, reverse=True):  # inner paths first
        if not os.path.lexists(p):
            continue
        if use_trash and p.startswith(h + "/") and _trash(p, runner):
            trashed += 1
            continue
        try:
            _delete(p)
            deleted += 1
        except PermissionError:
            needs_root.append(p)
        except OSError as exc:
            errors.append(f"{p}: {exc}")
    if needs_root:
        code, out = runner(_priv(["rm", "-rf", "--one-file-system", "--", *needs_root]))
        if code == 0:
            deleted += len(needs_root)
        else:
            errors.append(_friendly_failure(["pkexec"], code, out))

    parts = []
    if trashed:
        parts.append(f"{trashed} moved to the Trash")
    if deleted:
        parts.append(f"{deleted} deleted")
    summary = ", ".join(parts) or "nothing removed"
    if errors:
        return Result(False, f"Some files could not be removed ({summary}).", "\n".join(errors))
    note = " Empty the Trash to get the space back." if trashed else ""
    if plan.item.source in (*NATIVE_SOURCES, "flatpak", "snap"):  # data-only removal: the program is still there
        return Result(True, f"The selected files of {plan.item.name} were removed ({summary}). The app itself is still installed.{note}")
    return Result(True, f"{plan.item.name} was removed ({summary}).{note}")


def execute(
    plan: Plan,
    home: str | None = None,
    owns: Callable[[str], bool] | None = None,
    runner: Callable[[list[str]], tuple[int, str]] = run_checked,
    use_trash: bool = True,
) -> Result:
    if plan.blocked:
        return Result(False, plan.blocked)
    if plan.method == "files":
        return _remove_files(plan, home, owns, runner, use_trash)
    for step in plan.steps:
        code, out = runner(step)
        if code != 0:
            return Result(False, _friendly_failure(step, code, out), out)
    if plan.selected:  # files in the home folder that the user ticked; the program itself is already gone
        extra = _remove_files(plan, home, owns, runner, use_trash)
        if not extra.ok:
            return Result(False, f"{plan.item.name} was uninstalled, but some of its files could not be removed.", extra.details or extra.message)
        return Result(True, f"{plan.item.name} was uninstalled, and the files you ticked were removed (moved to the Trash where possible).")
    return Result(True, f"{plan.item.name} was uninstalled.")


def describe_command(step: list[str]) -> str:
    """For the CLI's dry run: the command as a person would type it."""
    return shlex.join(step)
