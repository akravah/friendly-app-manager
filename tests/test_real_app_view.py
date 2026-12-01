import os

from friendly_app_manager import inventory, tracking, uninstall
from friendly_app_manager.backends import manual
from friendly_app_manager.backends.apt import Owned
from friendly_app_manager.cache import Inventory
from friendly_app_manager.models import Item

NOT_OWNED = lambda path: False  # noqa: E731


def package_app(**kw):
    return Item(id="apt:steam-installer", name="Install Steam", tab="apps", source="apt", package="steam-installer",
                size=129, location="/usr/games/steam", **kw)


def test_app_is_called_by_the_name_in_its_own_menu_entry(tmp_path):
    apps = tmp_path / "applications"
    apps.mkdir()
    real = tmp_path / ".steam/deb-installer/steam.desktop"
    real.parent.mkdir(parents=True)
    real.write_text("[Desktop Entry]\nType=Application\nName=Steam\nExec=/usr/games/steam %U\nIcon=steam\n")
    (apps / "steam.desktop").symlink_to(real)  # what Steam itself creates
    (apps / "mine.desktop").write_text("[Desktop Entry]\nType=Application\nName=My Steam\nExec=/usr/games/steam\n")  # by hand
    owned = Owned(set(), {"/usr/games/steam"})
    found = manual.app_made_launchers(owned, apps)
    assert [v[0] for v in found.values()] == ["Steam"]  # the hand-made shortcut is not an app's own entry

    lib = Item(id="apt:steam-libs", name="steam-libs", tab="libraries", source="apt", used_by=["Install Steam"])
    items = [package_app(), lib]
    inventory.apply_app_names(items, found)
    assert items[0].name == "Steam" and items[0].extra["also_called"] == "Install Steam"
    assert lib.used_by == ["Steam"]


def test_ambiguous_names_are_left_alone():
    one, two = package_app(), package_app()
    two.id = "apt:other"
    inventory.apply_app_names([one, two], {"/usr/games/steam": ("Steam", "/x", "")})
    assert one.name == "Install Steam"  # two apps share the program, so no guess


def test_total_size_adds_the_apps_data():
    item = package_app()
    item.extra["data"] = [{"path": "/h/.steam", "size": 1000}, {"path": "/h/.steam2", "size": 500}]
    assert item.data_size == 1500 and item.total_size == 1629


def test_attach_and_measure_user_data(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    launcher = tmp_path / "steam.desktop"
    launcher.write_text("[Desktop Entry]\nType=Application\nName=Steam\nExec=/usr/games/steam\n")
    (tmp_path / ".steam").mkdir()
    (tmp_path / ".steam/game.bin").write_bytes(b"x" * 4000)
    item = package_app(desktop_file=str(launcher))
    inventory.attach_user_data([item], home=str(tmp_path))
    assert item.extra["data"] == [{"path": str(tmp_path / ".steam"), "size": 0}]  # found, not measured yet
    assert inventory.measure_user_data([item]) is True
    assert item.data_size == 4000
    again = package_app(desktop_file=str(launcher))
    inventory.attach_user_data([again], home=str(tmp_path))
    assert again.data_size == 4000  # the next start reuses the last measurement
    assert inventory.measure_user_data([again]) is False


def test_keep_app_only_deletes_the_data(tmp_path):
    launcher = tmp_path / "steam.desktop"
    launcher.write_text("[Desktop Entry]\nType=Application\nName=Steam\nExec=/usr/games/steam\n")
    (tmp_path / ".steam").mkdir()
    (tmp_path / ".steam/game.bin").write_bytes(b"x" * 4000)
    item = package_app(desktop_file=str(launcher))
    analysis = uninstall.analyze(item, Inventory(items=[item], scanned_at="now"),
                                 runner=lambda cmd: "Remv steam-installer [1]\n", home=str(tmp_path), owns=NOT_OWNED)
    plan = analysis.plan(keep_app=True)
    assert plan.steps == [] and plan.method == "files"
    assert plan.selected == {str(tmp_path / ".steam")}
    ran = []
    result = uninstall.execute(plan, home=str(tmp_path), owns=NOT_OWNED, runner=lambda c: ran.append(c) or (0, ""), use_trash=False)
    assert result.ok and "still installed" in result.message
    assert not os.path.exists(tmp_path / ".steam") and ran == []  # no package manager command ran at all


def sandbox_item(source, package):
    return Item(id=f"{source}:{package}", name="Thing", tab="apps", source=source, package=package, size=100,
                extra={"installation": "user"})


def test_flatpak_and_snap_data_folders_are_found_for_certain(tmp_path):
    (tmp_path / ".var/app/org.x.App/config").mkdir(parents=True)
    (tmp_path / ".var/app/org.x.App/config/a").write_bytes(b"x" * 700)
    (tmp_path / "snap/thing").mkdir(parents=True)
    flat = tracking.sandbox_data(sandbox_item("flatpak", "org.x.App"), str(tmp_path))
    assert [(f.path, f.confidence, f.size) for f in flat] == [(str(tmp_path / ".var/app/org.x.App"), "certain", 700)]
    assert tracking.sandbox_data(sandbox_item("snap", "thing"), str(tmp_path))[0].path == str(tmp_path / "snap/thing")
    assert tracking.sandbox_data(sandbox_item("snap", "nothing"), str(tmp_path)) == []  # no folder, no row
    assert tracking.sandbox_data(sandbox_item("apt", "x"), str(tmp_path)) == []


def test_sandbox_apps_get_data_in_the_list_and_a_data_only_option(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    (tmp_path / ".var/app/org.x.App").mkdir(parents=True)
    (tmp_path / ".var/app/org.x.App/f").write_bytes(b"x" * 900)
    item = sandbox_item("flatpak", "org.x.App")
    inventory.attach_user_data([item], home=str(tmp_path))
    inventory.measure_user_data([item])
    assert item.total_size == 1000

    analysis = uninstall.analyze(item, Inventory(items=[item], scanned_at="now"), home=str(tmp_path))
    full = analysis.plan(keep_data=False)
    assert full.method == "flatpak" and "--delete-data" in full.steps[0] and full.files == []  # flatpak deletes it itself
    partial = analysis.plan(keep_app=True)
    assert partial.steps == [] and partial.selected == {str(tmp_path / ".var/app/org.x.App")}
    ran = []
    result = uninstall.execute(partial, home=str(tmp_path), owns=NOT_OWNED, runner=lambda c: ran.append(c) or (0, ""), use_trash=False)
    assert result.ok and "still installed" in result.message and ran == []
    assert not (tmp_path / ".var/app/org.x.App").exists()


def test_manual_app_shows_program_size_and_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    root = tmp_path / "Applications/Foo"
    root.mkdir(parents=True)
    (root / "foo").write_bytes(b"x" * 3000)
    (tmp_path / ".config/Foo").mkdir(parents=True)
    (tmp_path / ".config/Foo/c").write_bytes(b"y" * 200)
    launcher = tmp_path / "foo.desktop"
    launcher.write_text(f"[Desktop Entry]\nType=Application\nName=Foo\nExec={root}/foo\n")
    item = Item(id="manual:foo", name="Foo", tab="apps", source="manual", desktop_file=str(launcher))
    inventory.attach_user_data([item], home=str(tmp_path))
    inventory.measure_user_data([item])
    assert item.size == 3000 and item.data_size == 200 and item.total_size == 3200
