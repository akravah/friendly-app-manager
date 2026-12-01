import os

import pytest

from friendly_app_manager import tracking, uninstall
from friendly_app_manager.cache import Inventory
from friendly_app_manager.models import Item

NOT_OWNED = lambda path: False  # noqa: E731 - stands in for "no .deb owns this"


def inv(*items):
    return Inventory(items=list(items), scanned_at="now")


def apt_item(name, package, tab="apps", **kw):
    return Item(id=f"apt:{package}", name=name, tab=tab, source="apt", package=package, size=kw.pop("size", 1000), **kw)


def fake_apt(outputs):
    """Runner that answers `apt-get -s ...` from a table keyed by the joined command."""
    return lambda cmd: outputs.get(" ".join(cmd), "")


def apt_cmd(step):
    return step[step.index("apt-get") :]


# ---------- what may ever be deleted

@pytest.mark.parametrize(
    "path",
    ["/", "/usr", "/usr/bin", "/opt", "/etc/hosts", "/home", "/var/lib/dpkg", "relative/path", "/opt/../etc"],
)
def test_system_paths_are_never_deletable(path, tmp_path):
    assert tracking.unsafe_reason(path, str(tmp_path), NOT_OWNED)


def test_personal_and_shared_home_folders_are_protected(tmp_path):
    for name in ("", "Documents", "Downloads", ".config", ".local/share", ".ssh", ".local/bin"):
        assert tracking.unsafe_reason(str(tmp_path / name) if name else str(tmp_path), str(tmp_path), NOT_OWNED), name
    assert tracking.unsafe_reason(str(tmp_path / ".config/someapp"), str(tmp_path), NOT_OWNED) == ""


def test_package_owned_paths_are_refused(tmp_path):
    reason = tracking.unsafe_reason("/opt/google/chrome", str(tmp_path), lambda p: True)
    assert "package" in reason


def test_symlinked_folder_is_judged_by_where_it_really_is(tmp_path):
    elsewhere = tmp_path / "outside"
    elsewhere.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    (home / "shortcut").symlink_to("/usr/bin")
    # a file reached through a link into /usr/bin is really in /usr/bin, so it is refused
    assert tracking.unsafe_reason(str(home / "shortcut" / "ls"), str(home), NOT_OWNED)
    # the link itself (last component) lives in home and may go
    assert tracking.unsafe_reason(str(home / "shortcut"), str(home), NOT_OWNED) == ""


def test_launcher_files_in_usr_share_are_allowed_but_the_folder_is_not(tmp_path):
    assert tracking.unsafe_reason("/usr/share/applications/zzz-not-real.desktop", str(tmp_path), NOT_OWNED) == ""
    assert tracking.unsafe_reason("/usr/share/applications", str(tmp_path), NOT_OWNED)


def test_owned_paths_index_reads_dpkg_lists(tmp_path):
    (tmp_path / "foo.list").write_bytes(b"/usr/bin/foo\n/opt/foo\n/bin/bar\n")
    owned = tracking.OwnedPaths(tmp_path)
    assert owned("/opt/foo") and owned("/usr/bin/foo")
    assert owned("/usr/bin/bar")  # merged-/usr spelling of /bin/bar
    assert not owned("/opt/other")


# ---------- finding an app's files

def test_program_root_cases(tmp_path):
    h = str(tmp_path)
    app = tmp_path / "Applications/Foo/bin"
    app.mkdir(parents=True)
    (app / "foo").write_text("x")
    assert tracking.program_root(str(app / "foo"), h) == f"{h}/Applications/Foo"
    dl = tmp_path / "Downloads"
    dl.mkdir()
    (dl / "tool").write_text("x")
    assert tracking.program_root(str(dl / "tool"), h) == str(dl / "tool")  # lone file: only the file
    nested = tmp_path / "tools/bar/bin"
    nested.mkdir(parents=True)
    (nested / "bar").write_text("x")
    assert tracking.program_root(str(nested / "bar"), h) == f"{h}/tools/bar"
    assert tracking.program_root("/usr/local/bin/thing", h) == "/usr/local/bin/thing"


def make_app(tmp_path):
    home = tmp_path
    root = home / "Applications/Foobar"
    root.mkdir(parents=True)
    exe = root / "foobar"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    (home / ".local/bin").mkdir(parents=True)
    (home / ".local/bin/foobar").symlink_to(exe)
    apps = home / ".local/share/applications"
    apps.mkdir(parents=True)
    launcher = apps / "foobar.desktop"
    launcher.write_text(f"[Desktop Entry]\nType=Application\nName=Foobar\nExec={exe} %U\nIcon=foobar\n")
    icons = home / ".local/share/icons/hicolor/48x48/apps"
    icons.mkdir(parents=True)
    (icons / "foobar.png").write_bytes(b"png")
    (home / ".config/Foobar").mkdir(parents=True)
    (home / ".config/Foobar/settings.ini").write_text("a=1")
    (home / ".config/foobar-extras").mkdir()
    (home / ".config/unrelated").mkdir()
    item = Item(id=f"manual:{launcher}", name="Foobar", tab="apps", source="manual", desktop_file=str(launcher), icon="foobar")
    return item, root, exe, launcher


def test_track_finds_files_with_confidence(tmp_path):
    item, root, exe, launcher = make_app(tmp_path)
    files = {f.path: f for f in tracking.track(item, str(tmp_path), NOT_OWNED)}
    assert files[str(root)].confidence == "certain" and files[str(root)].kind == "program"
    assert files[str(launcher)].confidence == "certain"
    assert files[str(tmp_path / ".local/bin/foobar")].kind == "shortcut"  # symlink into the app
    assert files[str(tmp_path / ".local/share/icons/hicolor/48x48/apps/foobar.png")].confidence == "likely"
    assert files[str(tmp_path / ".config/Foobar")].confidence == "likely"
    assert files[str(tmp_path / ".config/Foobar")].kind == "data"
    assert files[str(tmp_path / ".config/foobar-extras")].confidence == "guess"
    assert str(tmp_path / ".config/unrelated") not in files
    assert files[str(root)].size > 0


def test_default_selection_keeps_data_and_skips_guesses(tmp_path):
    item, root, exe, launcher = make_app(tmp_path)
    files = tracking.track(item, str(tmp_path), NOT_OWNED)
    keep = tracking.default_selected(files, keep_data=True)
    assert str(root) in keep and str(launcher) in keep
    assert str(tmp_path / ".config/Foobar") not in keep
    wipe = tracking.default_selected(files, keep_data=False)
    assert str(tmp_path / ".config/Foobar") in wipe
    assert str(tmp_path / ".config/foobar-extras") not in wipe  # guesses never ticked on their own
    assert str(tmp_path / ".config/foobar-extras") in tracking.default_selected(files, False, include_guesses=True)


def test_tracking_skips_package_owned_paths(tmp_path):
    item, root, exe, launcher = make_app(tmp_path)
    files = tracking.track(item, str(tmp_path), lambda p: p == str(root))
    assert str(root) not in {f.path for f in files}


# ---------- removing manual apps

def manual_plan(tmp_path):
    item, root, exe, launcher = make_app(tmp_path)
    analysis = uninstall.Analysis(item=item, files=tracking.track(item, str(tmp_path), NOT_OWNED))
    return analysis.plan(keep_data=True), root, launcher


def test_manual_uninstall_removes_only_what_is_ticked(tmp_path):
    plan, root, launcher = manual_plan(tmp_path)
    result = uninstall.execute(plan, home=str(tmp_path), owns=NOT_OWNED, use_trash=False)
    assert result.ok, result.message
    assert not root.exists() and not launcher.exists()
    assert (tmp_path / ".config/Foobar/settings.ini").exists()  # data kept by default
    assert (tmp_path / ".config/foobar-extras").exists()  # guess untouched
    assert (tmp_path / ".config/unrelated").exists()


def test_execute_refuses_unsafe_paths_even_if_the_plan_asks(tmp_path):
    victim = tmp_path / "Documents"
    victim.mkdir()
    (victim / "thesis.txt").write_text("precious")
    item = Item(id="manual:x", name="X", tab="apps", source="manual")
    plan = uninstall.Plan(
        item=item, method="files",
        files=[tracking.TrackedFile(str(victim), "certain", "program", "bad plan")],
        selected={str(victim)},
    )
    result = uninstall.execute(plan, home=str(tmp_path), owns=NOT_OWNED, use_trash=False)
    assert not result.ok and "Refused" in result.message
    assert (victim / "thesis.txt").exists()


def test_files_in_home_go_to_the_trash_when_possible(tmp_path, monkeypatch):
    plan, root, launcher = manual_plan(tmp_path)
    calls = []
    monkeypatch.setattr(uninstall.shutil, "which", lambda name: "/usr/bin/gio")

    def runner(cmd):
        calls.append(cmd)
        return 0, ""

    result = uninstall.execute(plan, home=str(tmp_path), owns=NOT_OWNED, runner=runner)
    assert result.ok and "Trash" in result.message
    assert ["gio", "trash", "--", str(root)] in calls
    assert root.exists()  # the fake runner did not really trash it; nothing was deleted behind its back


def test_nothing_ticked_changes_nothing(tmp_path):
    plan, root, launcher = manual_plan(tmp_path)
    plan.selected.clear()
    result = uninstall.execute(plan, home=str(tmp_path), owns=NOT_OWNED, use_trash=False)
    assert not result.ok and root.exists()


def test_leftover_launcher_of_a_deleted_app_can_still_be_cleaned(tmp_path):
    apps = tmp_path / ".local/share/applications"
    apps.mkdir(parents=True)
    launcher = apps / "gone.desktop"
    launcher.write_text(f"[Desktop Entry]\nType=Application\nName=Gone\nExec={tmp_path}/gone/gone\n")
    item = Item(id=f"manual:{launcher}", name="Gone", tab="apps", source="manual", desktop_file=str(launcher))
    analysis = uninstall.analyze(item, inv(item), home=str(tmp_path), owns=NOT_OWNED)
    assert not analysis.blocked
    assert [f.path for f in analysis.files] == [str(launcher)]
    assert any("already gone" in n for n in analysis.notes)


def test_app_installed_in_system_folders_is_blocked_with_an_explanation(tmp_path):
    apps = tmp_path / ".local/share/applications"
    apps.mkdir(parents=True)
    launcher = apps / "sys.desktop"
    launcher.write_text("[Desktop Entry]\nType=Application\nName=Sys\nExec=/usr/bin/env\n")
    item = Item(id="manual:s", name="Sys", tab="apps", source="manual", desktop_file=str(launcher))
    analysis = uninstall.analyze(item, inv(item), home=str(tmp_path), owns=lambda p: p.startswith("/usr/bin"))
    assert "uninstaller" in analysis.blocked


# ---------- package managers

def test_system_items_are_locked():
    item = apt_item("libc6", "libc6", tab="system")
    assert uninstall.analyze(item, inv(item)).blocked == uninstall.SYSTEM_BLOCK


def test_needed_library_is_locked_unused_one_is_not():
    needed = apt_item("libneeded", "libneeded", tab="libraries", used_by=["Writer", "Calc"])
    assert "Writer, Calc" in uninstall.analyze(needed, inv(needed)).blocked
    free = apt_item("libfree", "libfree", tab="libraries", unused=True)
    out = fake_apt({"apt-get -s remove libfree": "Remv libfree [1]\n", "apt-get -s --auto-remove remove libfree": "Remv libfree [1]\n"})
    assert uninstall.analyze(free, inv(free), runner=out).blocked == ""


def test_apt_plan_collateral_cleanup_and_purge():
    app = apt_item("Foo", "foo", size=5000)
    plugin = apt_item("Foo Plugin", "foo-plugin", tab="libraries", size=700)
    lib = apt_item("libfoo", "libfoo", tab="libraries", size=2000)
    old = apt_item("libold", "libold", tab="libraries", unused=True, size=9)
    runner = fake_apt(
        {
            "apt-get -s remove foo": "Remv foo [1]\nRemv foo-plugin [1]\n",
            "apt-get -s --auto-remove remove foo": "Remv foo [1]\nRemv foo-plugin [1]\nRemv libfoo [1]\nRemv libold [1]\n",
        }
    )
    analysis = uninstall.analyze(app, inv(app, plugin, lib, old), runner=runner)
    assert [r.package for r in analysis.collateral] == ["foo-plugin"]
    assert [r.package for r in analysis.cleanup] == ["libfoo"]  # libold was unused before, not "newly"

    keep = analysis.plan(keep_data=True)
    assert apt_cmd(keep.steps[0]) == ["apt-get", "remove", "-y", "foo"]
    assert keep.freed == 5700 and any("foo-plugin" in w or "Foo Plugin" in w for w in keep.warnings)

    wipe = analysis.plan(keep_data=False, remove_unused=True)
    assert apt_cmd(wipe.steps[0]) == ["apt-get", "purge", "-y", "foo", "libfoo"]
    assert wipe.freed == 7700


def test_apt_blocks_when_removal_would_take_the_system_with_it():
    app = apt_item("Foo", "foo")
    base = apt_item("systemd", "systemd", tab="system")
    runner = fake_apt({"apt-get -s remove foo": "Remv foo [1]\nRemv systemd [1]\n"})
    assert "systemd" in uninstall.analyze(app, inv(app, base), runner=runner).blocked


def test_apt_blocks_when_the_simulation_gives_no_answer():
    app = apt_item("Foo", "foo")
    assert uninstall.analyze(app, inv(app), runner=lambda cmd: "").blocked


def test_flatpak_plan():
    app = Item(id="flatpak:org.x.App/stable", name="X", tab="apps", source="flatpak", package="org.x.App",
               size=100, extra={"installation": "user"})
    rt = Item(id="flatpak:org.gnome.Platform/x86_64/51", name="GNOME", tab="libraries", source="flatpak",
              package="org.gnome.Platform", size=900, used_by=["X"])
    shared = Item(id="flatpak:org.kde.Platform/x86_64/6", name="KDE", tab="libraries", source="flatpak",
                  package="org.kde.Platform", size=500, used_by=["X", "Other"])
    analysis = uninstall.analyze(app, inv(app, rt, shared), home="/nonexistent")
    assert [r.name for r in analysis.cleanup] == ["GNOME"]
    plan = analysis.plan(keep_data=False, remove_unused=True)
    assert plan.steps[0] == ["flatpak", "uninstall", "-y", "--noninteractive", "--user", "--delete-data", "org.x.App//stable"]
    assert plan.steps[1][:3] == ["flatpak", "uninstall", "--unused"]
    assert plan.freed == 1000
    assert uninstall.analyze(rt, inv(app, rt)).blocked  # runtime still used


def test_flatpak_runtime_ref_is_passed_through():
    rt = Item(id="flatpak:org.gnome.Platform/x86_64/51", name="GNOME", tab="libraries", source="flatpak",
              package="org.gnome.Platform", extra={"installation": "system"})
    plan = uninstall.analyze(rt, inv(rt)).plan()
    assert plan.steps[0][-1] == "org.gnome.Platform/x86_64/51"


def test_snap_plan_purge_only_when_deleting_data():
    snap = Item(id="snap:emote", name="Emote", tab="apps", source="snap", package="emote", size=10)
    analysis = uninstall.analyze(snap, inv(snap), home="/nonexistent")
    assert "--purge" not in analysis.plan(keep_data=True).steps[0]
    assert analysis.plan(keep_data=False).steps[0][-2:] == ["--purge", "emote"]


def test_execute_runs_steps_in_order_and_stops_on_failure():
    snap = Item(id="snap:e", name="E", tab="apps", source="snap", package="e")
    plan = uninstall.Plan(item=snap, method="snap", steps=[["one"], ["two"], ["three"]])
    seen = []

    def runner(cmd):
        seen.append(cmd[0])
        return (1, "boom\nbad thing") if cmd[0] == "two" else (0, "")

    result = uninstall.execute(plan, runner=runner)
    assert seen == ["one", "two"] and not result.ok and "bad thing" in result.message


def test_dismissed_password_prompt_is_explained():
    snap = Item(id="snap:e", name="E", tab="apps", source="snap", package="e")
    plan = uninstall.Plan(item=snap, method="snap", steps=[["pkexec", "snap", "remove", "e"]])
    result = uninstall.execute(plan, runner=lambda cmd: (126, ""))
    assert not result.ok and "nothing was changed" in result.message


def test_blocked_plan_never_runs_anything():
    item = apt_item("libc6", "libc6", tab="system")
    plan = uninstall.analyze(item, inv(item)).plan()

    def runner(cmd):
        raise AssertionError("must not run")

    assert not uninstall.execute(plan, runner=runner).ok
