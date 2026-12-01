from friendly_app_manager import tracking, uninstall
from friendly_app_manager.backends import apt
from friendly_app_manager.cache import Inventory
from friendly_app_manager.models import Item

NOT_OWNED = lambda path: False  # noqa: E731


def steam_like(tmp_path):
    """A package whose program is tiny but which downloads its real files into ~/.steam."""
    launcher = tmp_path / "steam.desktop"
    launcher.write_text("[Desktop Entry]\nType=Application\nName=Install Steam\nExec=/usr/games/steam %U\n")
    (tmp_path / ".steam").mkdir()
    (tmp_path / ".steam/game.bin").write_bytes(b"x" * 5000)
    (tmp_path / ".steamish-cache").mkdir()
    (tmp_path / "Documents").mkdir()
    return Item(id="apt:steam-installer", name="Install Steam", tab="apps", source="apt", package="steam-installer",
                size=129, desktop_file=str(launcher), location="/usr/games/steam")


def run_apt(cmd):
    return "Remv steam-installer [1]\n" if cmd[-1] == "steam-installer" else ""


def test_user_data_finds_what_an_installed_app_keeps_in_home(tmp_path):
    files = {f.path: f for f in tracking.user_data(steam_like(tmp_path), str(tmp_path), NOT_OWNED)}
    assert files[str(tmp_path / ".steam")].confidence == "likely" and files[str(tmp_path / ".steam")].size == 5000
    assert files[str(tmp_path / ".steamish-cache")].confidence == "guess"
    assert str(tmp_path / "Documents") not in files


def test_apt_uninstall_keeps_home_data_by_default_and_offers_it(tmp_path):
    item = steam_like(tmp_path)
    analysis = uninstall.analyze(item, Inventory(items=[item], scanned_at="now"), runner=run_apt,
                                 home=str(tmp_path), owns=NOT_OWNED)
    keep = analysis.plan(keep_data=True)
    assert str(tmp_path / ".steam") in {f.path for f in keep.files}
    assert keep.selected == set()
    wipe = analysis.plan(keep_data=False)
    assert wipe.selected == {str(tmp_path / ".steam")}  # the guess stays unticked
    assert wipe.freed == 129 + 5000


def test_ticked_home_files_are_removed_after_the_package(tmp_path):
    item = steam_like(tmp_path)
    analysis = uninstall.analyze(item, Inventory(items=[item], scanned_at="now"), runner=run_apt,
                                 home=str(tmp_path), owns=NOT_OWNED)
    plan = analysis.plan(keep_data=False)
    calls = []

    def runner(cmd):
        calls.append(cmd[-1])
        return 0, ""

    result = uninstall.execute(plan, home=str(tmp_path), owns=NOT_OWNED, runner=runner, use_trash=False)
    assert result.ok and "steam-installer" in calls
    assert not (tmp_path / ".steam").exists() and (tmp_path / ".steamish-cache").exists()


def test_failed_package_removal_leaves_home_data_alone(tmp_path):
    item = steam_like(tmp_path)
    plan = uninstall.analyze(item, Inventory(items=[item], scanned_at="now"), runner=run_apt,
                             home=str(tmp_path), owns=NOT_OWNED).plan(keep_data=False)
    result = uninstall.execute(plan, home=str(tmp_path), owns=NOT_OWNED, runner=lambda cmd: (1, "nope"), use_trash=False)
    assert not result.ok and (tmp_path / ".steam/game.bin").exists()


def write_list(tmp_path, name, lines):
    (tmp_path / f"{name}.list").write_text("\n".join(lines) + "\n")


def test_main_path_prefers_the_program_then_the_library(tmp_path):
    write_list(tmp_path, "tool", ["/", "/usr", "/usr/share/doc/tool/copyright", "/etc/tool.conf"])
    assert apt.main_path("tool", str(tmp_path)) == "/usr/share/doc/tool"
    write_list(tmp_path, "libfoo1:amd64", ["/usr/lib/x86_64-linux-gnu/libfoo.so.1", "/usr/lib/x86_64-linux-gnu/libfoo-extra.so.1"])
    assert apt.main_path("libfoo1:amd64", str(tmp_path)).endswith("libfoo.so.1")
    assert apt.main_path("libfoo1", str(tmp_path)).endswith("libfoo.so.1")  # bare name finds name:arch.list
    assert apt.main_path("missing", str(tmp_path)) == ""
