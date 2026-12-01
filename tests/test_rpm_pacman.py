"""Fedora/openSUSE (rpm) and Arch (pacman) support. The samples are real output from those systems."""

import os

import pytest

from friendly_app_manager import tracking, uninstall
from friendly_app_manager.backends import managers, native, pacman, rpm
from friendly_app_manager.cache import Inventory
from friendly_app_manager.desktop import DesktopEntry
from friendly_app_manager.models import Item

NOT_OWNED = lambda path: False  # noqa: E731

RPM_QUERY = (
    "bash\tx86_64\t5.3.15-2.fc45\t8865529\tThe GNU Bourne Again shell\t/usr/bin/sh;filesystem;libc.so.6()(64bit);rpmlib(CompressedFileNames);\tbash;bash(x86-64);\n"
    "glibc\tx86_64\t2.44-2.fc45\t9000000\tThe GNU libc libraries\tfilesystem;\tlibc.so.6()(64bit);glibc;\n"
    "filesystem\tnoarch\t3.18-1\t0\tThe basic directory layout\t\tfilesystem;\n"
    "htop\tx86_64\t3.5.3-1.fc45\t533252\tInteractive process viewer\tlibc.so.6()(64bit);libhwloc.so.15()(64bit);\thtop;\n"
    "hwloc-libs\tx86_64\t2.12-1\t3000000\tHardware locality libraries\tlibc.so.6()(64bit);\tlibhwloc.so.15()(64bit);hwloc-libs;\n"
    "kernel-core\tx86_64\t6.9-1\t80000000\tThe kernel\t\tkernel-core;\n"
    "kernel-core\tx86_64\t6.10-1\t81000000\tThe kernel\t\tkernel-core;\n"  # a second installed version
    "glibc\ti686\t2.44-2.fc45\t5000000\tThe GNU libc libraries\t\tlibc.so.6;\n"  # a second architecture
    "gpg-pubkey\t(none)\t1-2\t0\tgpg(Fedora)\t\t\n"
)
RPM_FILES = (
    "bash                      /usr/bin/bash\n"
    "bash                      /usr/bin/sh\n"
    "htop                      /usr/bin/htop\n"
    "htop                      /usr/share/applications/htop.desktop\n"
    "htop                      /usr/lib/.build-id/62/faf485a427\n"
    "hwloc-libs                /usr/lib64/libhwloc.so.15\n"
)
ZYPPER_TABLE = """Loading repository data...
Reading installed packages...

S  | Repository              | Name                              | Version                        | Arch
---+-------------------------+-----------------------------------+--------------------------------+-------
i+ | openSUSE-Tumbleweed-Oss | aaa_base                          | 84.87+git20260924.144354a1-2.1 | x86_64
i  | openSUSE-Tumbleweed-Oss | libcom_err2                       | 1.47.3-1.1                     | x86_64
"""
DNF_TABLE = """Package Arch   Version        Repository      Size
Removing:
 mc                     x86_64 1:4.8.33-4.fc45      fedora       7.2 MiB
Removing unused dependencies:
 e2fsprogs-libs         x86_64 0:1.47.4-2.fc45      fedora     555.1 KiB
 gpm-libs               x86_64 0:1.20.7-54.fc45     fedora      31.5 KiB

Transaction Summary:
 Removing:           1 package
 Removing unused dependencies: 2 packages

After this operation, 8 MiB will be freed.
"""
RPM_TEST = """error: Failed dependencies:
\tglibc = 2.44-2.fc45 is needed by (installed) glibc-common-2.44-2.fc45.x86_64
\tglibc = 2.44-2.fc45 is needed by (installed) glibc-minimal-langpack-2.44-2.fc45.x86_64
"""
PACMAN_QI = """Name            : htop
Version         : 3.5.3-1
Description     : Interactive process viewer
Architecture    : x86_64
Groups          : None
Provides        : None
Depends On      : libcap  libcap.so=2-64  libnl  ncurses  libncursesw.so=6-64
Optional Deps   : lm_sensors: show cpu temperatures
                  lsof: show files opened by a process
Required By     : None
Installed Size  : 421.16 KiB
Install Reason  : Explicitly installed

Name            : ncurses
Version         : 6.5-1
Description     : System V Release 4.0 curses emulation library
Provides        : libncurses.so=6-64  libncursesw.so=6-64
Depends On      : glibc  gcc-libs
Installed Size  : 1.80 MiB
Install Reason  : Installed as a dependency for another package

Name            : glibc
Version         : 2.41-1
Description     : GNU C Library
Provides        : libc.so=6-64
Depends On      : linux-api-headers>=4.10  tzdata  filesystem
Installed Size  : 45.00 MiB
Install Reason  : Installed as a dependency for another package
"""


# ---------- rpm
def test_rpm_query_merges_versions_and_architectures_and_skips_keys():
    pkgs = {p.name: p for p in rpm.parse_query(RPM_QUERY)}
    assert "gpg-pubkey" not in pkgs
    assert pkgs["kernel-core"].size == 161_000_000 and pkgs["kernel-core"].section == "kernel"
    assert pkgs["glibc"].size == 14_000_000 and "libc.so.6" in pkgs["glibc"].provides
    assert "rpmlib(CompressedFileNames)" not in pkgs["bash"].depends
    assert pkgs["bash"].essential and pkgs["glibc"].essential and not pkgs["htop"].essential
    assert pkgs["hwloc-libs"].section == "libs"


def test_rpm_files_by_package_and_owned_split():
    files = rpm.parse_files_by_package(RPM_FILES)
    assert files["htop"][0] == "/usr/bin/htop"
    desktops, bins = native.sort_owned(files)
    assert desktops == {"htop": ["/usr/share/applications/htop.desktop"]}
    assert bins["bash"] == ["/usr/bin/bash", "/usr/bin/sh"] and bins["htop"] == ["/usr/bin/htop"]


def test_zypper_table_rows_skip_headers_and_report_user_installed():
    rows = rpm.parse_zypper_table(ZYPPER_TABLE)
    assert [r[2] for r in rows] == ["aaa_base", "libcom_err2"]
    assert [r[2] for r in rows if r[0].startswith("i+")] == ["aaa_base"]


def test_rpm_scan_builds_tabs_and_resolves_file_requirements(monkeypatch):
    def fake_run(cmd, timeout=60):
        return RPM_QUERY if "--qf" in cmd else RPM_FILES if "--filesbypkg" in cmd else ""

    monkeypatch.setattr(rpm, "run", fake_run)
    monkeypatch.setattr(rpm.shutil, "which", lambda name: "/usr/bin/rpm" if name == "rpm" else None)
    monkeypatch.setattr(
        native.desktop, "parse",
        lambda path, langs=None: DesktopEntry(path, "Htop", "Process viewer", "htop", "htop", True),
    )
    items, owned = rpm.scan()
    by_name = {i.package: i for i in items}
    assert by_name["htop"].tab == "apps" and by_name["htop"].name == "Htop" and by_name["htop"].source == "rpm"
    assert by_name["bash"].tab == "system"  # essential, and so is everything it needs
    assert by_name["glibc"].tab == "system"  # needed by bash
    assert by_name["hwloc-libs"].tab == "libraries" and by_name["hwloc-libs"].used_by == ["Htop"]
    assert "/usr/share/applications/htop.desktop" in owned.desktop_files


def test_rpm_scan_is_empty_where_rpm_is_missing(monkeypatch):
    monkeypatch.setattr(rpm.shutil, "which", lambda name: None)
    assert rpm.scan()[0] == []


# ---------- pacman
def test_pacman_qi_parses_sizes_dependencies_and_reasons():
    pkgs, explicit = pacman.parse_qi(PACMAN_QI)
    by_name = {p.name: p for p in pkgs}
    assert explicit == {"htop"}
    assert by_name["htop"].depends == ["libcap", "libcap.so", "libnl", "ncurses", "libncursesw.so"]
    assert by_name["htop"].provides == [] and by_name["ncurses"].provides == ["libncurses.so", "libncursesw.so"]
    assert by_name["ncurses"].size == int(1.8 * 1024**2)
    assert by_name["glibc"].depends == ["linux-api-headers", "tzdata", "filesystem"] and by_name["glibc"].essential


def test_pacman_ql_skips_folders():
    files = pacman.parse_ql("htop /usr/\nhtop /usr/bin/\nhtop /usr/bin/htop\nhtop /usr/share/applications/htop.desktop\n")
    assert files == {"htop": ["/usr/bin/htop", "/usr/share/applications/htop.desktop"]}


def test_pacman_hold_packages(tmp_path):
    conf = tmp_path / "pacman.conf"
    conf.write_text("[options]\nHoldPkg     = pacman glibc\n")
    assert pacman.hold_packages(conf) == {"pacman", "glibc"}
    assert pacman.hold_packages(tmp_path / "missing") == set()


def test_pacman_scan(monkeypatch):
    def fake_run(cmd, timeout=60):
        if cmd == ["pacman", "-Qi"]:
            return PACMAN_QI
        if cmd == ["pacman", "-Ql"]:
            return "htop /usr/bin/htop\nhtop /usr/share/applications/htop.desktop\n"
        return ""

    monkeypatch.setattr(pacman, "run", fake_run)
    monkeypatch.setattr(pacman.shutil, "which", lambda name: "/usr/bin/pacman")
    monkeypatch.setattr(pacman, "hold_packages", lambda: set())
    monkeypatch.setattr(
        native.desktop, "parse",
        lambda path, langs=None: DesktopEntry(path, "Htop", "", "htop", "htop", True),
    )
    by_name = {i.package: i for i in pacman.scan()[0]}
    assert by_name["htop"].tab == "apps" and by_name["htop"].extra["installed_by_user"]
    assert by_name["ncurses"].used_by == ["Htop"] and by_name["ncurses"].tab == "libraries"
    assert by_name["glibc"].tab == "system"


# ---------- previews and commands
def test_dnf_table_and_rpm_test_parsers():
    assert managers.parse_dnf_removal(DNF_TABLE) == {"mc", "e2fsprogs-libs", "gpm-libs"}
    assert managers.parse_dnf_removal("Failed to resolve the transaction:\nProblem 1: ...") == set()
    assert managers.parse_rpm_test(RPM_TEST) == {"glibc-common", "glibc-minimal-langpack"}
    assert managers.parse_pacman_print("mc\nwhich\n:: HoldPkg was found in target list. Continue? [y/N]") == {"mc", "which"}


def test_rpm_closure_follows_chains_until_nothing_breaks():
    answers = {
        ("a",): "error: Failed dependencies:\n\ta is needed by (installed) b-1.0-1.x86_64\n",
        ("a", "b"): "error: Failed dependencies:\n\tb is needed by (installed) c-2.0-3.noarch\n",
        ("a", "b", "c"): "",
    }
    seen = []

    def runner(cmd):
        seen.append(cmd)
        return answers[tuple(cmd[3:])]

    assert managers._rpm_closure("a", runner) == {"a", "b", "c"}
    assert seen[0] == ["rpm", "-e", "--test", "a"]


def test_dnf_preview_falls_back_to_rpm_when_dnf_cannot_run():
    def runner(cmd):
        return "Error: This command has to be run with superuser privileges" if cmd[0] == "dnf" else ""

    assert managers._dnf_preview("htop", runner) == ({"htop"}, None)  # no clean-up suggestion, but still safe


def test_manager_commands(monkeypatch):
    assert managers.PACMAN.remove(["mc", "gpm"], False) == ["pacman", "-R", "--noconfirm", "mc", "gpm"]
    assert managers.PACMAN.remove(["mc"], True)[:2] == ["pacman", "-Rn"]
    assert managers.DNF.remove(["mc"], False)[:3] == ["dnf", "remove", "-y"]
    assert managers.ZYPPER.remove(["mc"], False) == ["zypper", "--non-interactive", "remove", "mc"]
    monkeypatch.setattr(managers.shutil, "which", lambda name: "/usr/bin/zypper" if name == "zypper" else None)
    assert managers.for_source("rpm") is managers.ZYPPER and managers.for_source("apt") is managers.APT
    monkeypatch.setattr(managers.shutil, "which", lambda name: None)
    assert managers.for_source("rpm") is None


def pacman_item(name, tab="apps", **kw):
    return Item(id=f"pacman:{name}", name=name, tab=tab, source="pacman", package=name, size=kw.pop("size", 1000), **kw)


def test_pacman_uninstall_plan_offers_cleanup_and_locks_the_system():
    app, lib, base = pacman_item("mc", size=7000), pacman_item("gpm", "libraries", size=400), pacman_item("bash", "system")
    inv = Inventory(items=[app, lib, base], scanned_at="now")
    answers = {
        "pacman -Rc --print --print-format %n mc": "mc\n",
        "pacman -Rcs --print --print-format %n mc": "mc\ngpm\n",
        "pacman -Rc --print --print-format %n bash": "mc\nbash\n",
        "pacman -Rcs --print --print-format %n bash": "mc\nbash\n",
    }
    runner = lambda cmd: answers.get(" ".join(cmd), "")  # noqa: E731
    analysis = uninstall.analyze(app, inv, runner=runner, home="/nonexistent")
    assert [r.package for r in analysis.cleanup] == ["gpm"]
    plan = analysis.plan(remove_unused=True)
    assert plan.steps[0][plan.steps[0].index("pacman"):] == ["pacman", "-R", "--noconfirm", "mc", "gpm"]
    assert plan.freed == 7400
    assert "your system needs" in uninstall.analyze(pacman_item("bash2"), Inventory(items=[pacman_item("bash2"), base]),
                                                    runner=lambda c: "bash2\nbash\n").blocked


def test_native_library_is_locked_while_something_needs_it():
    lib = pacman_item("ncurses", "libraries", used_by=["Htop"])
    assert "Htop" in uninstall.analyze(lib, Inventory(items=[lib], scanned_at="now")).blocked


# ---------- the delete-safety index must know every package database
def test_owned_paths_reads_pacman_database(tmp_path, monkeypatch):
    db = tmp_path / "local"
    (db / "htop-3.5.3-1").mkdir(parents=True)
    (db / "htop-3.5.3-1/files").write_text("%FILES%\nusr/\nusr/bin/\nusr/bin/htop\nopt/vendor/\n\n%BACKUP%\netc/x\tabc\n")
    monkeypatch.setattr(tracking, "PACMAN_DB", db)
    monkeypatch.setattr(tracking, "INFO_DIR", tmp_path / "no-dpkg")
    monkeypatch.setattr(tracking.shutil, "which", lambda name: None)
    owned = tracking.OwnedPaths()
    assert owned("/usr/bin/htop") and owned("/opt/vendor") and not owned("/opt/other")
    assert not owned("/etc/x")  # the backup section is not the file list


def test_owned_paths_reads_rpm_database(monkeypatch):
    monkeypatch.setattr(tracking, "PACMAN_DB", tracking.Path("/nonexistent"))
    monkeypatch.setattr(tracking, "INFO_DIR", tracking.Path("/nonexistent"))
    monkeypatch.setattr(tracking.shutil, "which", lambda name: "/usr/bin/rpm")
    monkeypatch.setattr(tracking, "run", lambda cmd, timeout=60: "/usr/bin/htop\n/opt/vendor\n")
    owned = tracking.OwnedPaths()
    assert owned("/usr/bin/htop") and owned("/opt/vendor") and not owned("/opt/mine")


def test_unreadable_package_database_means_nothing_may_be_deleted(tmp_path, monkeypatch):
    empty_db = tmp_path / "local"
    empty_db.mkdir()
    monkeypatch.setattr(tracking, "PACMAN_DB", empty_db)
    monkeypatch.setattr(tracking, "INFO_DIR", tmp_path / "no-dpkg")
    monkeypatch.setattr(tracking.shutil, "which", lambda name: None)
    owned = tracking.OwnedPaths()
    assert owned("/opt/anything") and tracking.unsafe_reason("/opt/anything", str(tmp_path), owned)
