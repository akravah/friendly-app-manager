from friendly_app_manager import desktop
from friendly_app_manager.backends import appimage, flatpak, manual, snap
from friendly_app_manager.backends.apt import Owned


def test_flatpak_size_survives_the_question_mark_nbsp_bug():
    assert flatpak.parse_size("338.0 MB") == 338_000_000
    assert flatpak.parse_size("338.0?MB") == 338_000_000  # LC_ALL=C output
    assert flatpak.parse_size("1.1 GB") == 1_100_000_000
    assert flatpak.parse_size("") == 0


def test_flatpak_apps_and_runtimes_link_up():
    apps_text = (
        "org.telegram.desktop\tTelegram\t7.4.4\tstable\tx86_64\tsystem\t259.3?MB\tMessaging\t"
        "org.gnome.Platform/x86_64/51\tflathub\n"
    )
    rt_text = "org.gnome.Platform\tGNOME Platform\t\t51\tx86_64\tsystem\t1.1?GB\tRuntime\n"
    apps = flatpak.parse_apps(apps_text)
    runtimes = flatpak.parse_runtimes(rt_text)
    assert apps[0].name == "Telegram" and apps[0].tab == "apps"
    assert apps[0].location == "/var/lib/flatpak/app/org.telegram.desktop"
    assert runtimes[0].tab == "libraries"
    assert runtimes[0].extra["runtime_ref"] == apps[0].extra["runtime"]


def test_snap_list_parsing_skips_header():
    text = (
        "Name  Version  Rev  Tracking  Publisher  Notes\n"
        "core22  20261022  3129  latest/stable  canonical**  base\n"
        "emote  5.2.1  38  latest/stable  tom-james-watson  -\n"
    )
    rows = snap.parse_list(text)
    assert [r["name"] for r in rows] == ["core22", "emote"]
    assert rows[0]["notes"] == "base"


def test_snap_classification(tmp_path):
    (tmp_path / "emote/current/meta/gui").mkdir(parents=True)
    (tmp_path / "emote/current/meta/gui/emote.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Emote\nExec=emote\n"
    )
    (tmp_path / "emote/current/meta/snap.yaml").write_text("name: emote\nsummary: Emoji picker\n")
    row = {"name": "emote", "version": "5", "rev": "38", "notes": ""}
    item = snap._scan_one(row, tmp_path, tmp_path, [])
    assert (item.tab, item.name, item.summary) == ("apps", "Emote", "Emoji picker")
    core = snap._scan_one({"name": "core22", "version": "1", "rev": "1", "notes": "base"}, tmp_path, tmp_path, [])
    assert core.tab == "system"
    lib = snap._scan_one({"name": "gnome-46-2404", "version": "1", "rev": "1", "notes": "-"}, tmp_path, tmp_path, [])
    assert lib.tab == "libraries"


def test_appimage_name_guessing():
    assert appimage.guess_name("Obsidian-1.5.3.AppImage") == "Obsidian"
    assert appimage.guess_name("Cool_App-x86_64.AppImage") == "Cool App"
    assert appimage.guess_name("kdenlive-24.02.0-x86_64.appimage") == "kdenlive"


def test_appimage_magic_check_rejects_renamed_files(tmp_path):
    real = tmp_path / "Real.AppImage"
    real.write_bytes(b"\x7fELF\x02\x01\x01\x00AI\x02" + b"\0" * 20)
    fake = tmp_path / "Fake.AppImage"
    fake.write_bytes(b"just text")
    assert appimage.is_appimage(real)
    assert not appimage.is_appimage(fake)
    items = appimage.scan([tmp_path], launcher_dir=tmp_path / "nope")
    assert [i.package for i in items] == ["Real.AppImage"]


def test_manual_detection(tmp_path):
    apps = tmp_path / "apps"
    apps.mkdir()
    program = tmp_path / "opt" / "eclipse" / "eclipse"
    program.parent.mkdir(parents=True)
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    (apps / "eclipse.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=Eclipse\nExec={program} %U\n")
    (apps / "chrome-abc-Default.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Web App\nExec=/opt/google/chrome --app=x\n"
    )
    (apps / "owned.desktop").write_text("[Desktop Entry]\nType=Application\nName=Owned\nExec=/usr/bin/owned\n")
    (apps / "shortcut.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=My shortcut\nExec=/usr/bin/vlc\n"
    )
    owned = Owned(desktop_files={str(apps / "owned.desktop")}, bin_files={"/usr/bin/vlc"})
    items = manual.scan(owned, launcher_dirs=[apps])
    assert [i.name for i in items] == ["Eclipse"]
    assert items[0].location == str(program.parent)
    assert items[0].source == "manual"


def test_leftover_launchers_are_not_listed_as_apps(tmp_path):
    """Telegram left a launcher whose "program" is now an empty folder (its download folder). That is not an install."""
    apps = tmp_path / "apps"
    apps.mkdir()
    folder = tmp_path / "Downloads" / "Telegram" / "Telegram"
    folder.mkdir(parents=True)  # a folder has the execute bit too
    (apps / "folder.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Telegram\nTryExec={folder}\nExec={folder} -- %U\n"
    )
    (apps / "gone.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Gone\nExec={tmp_path}/deleted/app\n"
    )
    (apps / "gone-tryexec.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Gone too\nTryExec={tmp_path}/deleted/app\nExec=/bin/true\n"
    )
    assert manual.scan(Owned(set(), set()), launcher_dirs=[apps]) == []
    assert desktop.parse(str(apps / "folder.desktop")).visible is False
    assert desktop.parse(str(apps / "gone-tryexec.desktop")).visible is False
