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
