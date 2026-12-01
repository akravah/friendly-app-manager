#!/usr/bin/python3
"""Records docs/demo.gif: the window rendered off-screen (no screen needed) with made-up sample data.

It never scans the real machine, so nothing personal ends up in the picture. Run from the repository root:

    PYTHONPATH=src /usr/bin/python3 scripts/make-demo.py

Needs the GTK bindings (system Python) and Pillow (python3-pil).
"""

import os
import sys
import tempfile

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Graphene, Gtk  # noqa: E402

from friendly_app_manager import cache, gui, tracking, uninstall  # noqa: E402
from friendly_app_manager.models import Item  # noqa: E402

gui.APP_ID = "org.akravah.FriendlyAppManager.Demo"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "demo.gif")
FRAMES = tempfile.mkdtemp(prefix="fam-demo-")


def app(id, name, src, summary, icon, size, data=0, tab="apps", **kw):
    extra = kw.pop("extra", {})
    if data:
        extra["data"] = [{"path": f"/home/alex/.{id}", "size": data}]
    return Item(id=f"{src}:{id}", name=name, tab=tab, source=src, summary=summary, package=id, icon=icon, size=size,
                location=kw.pop("location", f"/usr/bin/{id}"), desktop_file=f"/usr/share/applications/{id}.desktop",
                extra=extra, **kw)


items = [
    app("firefox-esr", "Firefox", "apt", "Fast, private web browser", "firefox-esr", 270_000_000, 1_200_000_000),
    app("steam-installer", "Steam", "apt", "Digital game store and launcher", "steam", 129_000, 13_300_000_000,
        location="/usr/games/steam", extra={"also_called": "Install Steam"}),
    app("vlc", "VLC media player", "apt", "Plays almost any video or audio file", "vlc", 98_000_000, 90_000),
    app("libreoffice-writer", "LibreOffice Writer", "apt", "Word processor", "libreoffice-writer", 61_000_000, 9_500_000),
    app("gimp", "GNU Image Manipulation Program", "apt", "Image editor", "gimp", 76_000_000, 1_300_000),
    app("org.telegram.desktop", "Telegram", "flatpak", "Fast and secure messenger", "org.telegram.desktop", 740_000_000,
        2_000_000_000, location="/var/lib/flatpak/app/org.telegram.desktop"),
    app("spotify", "Spotify", "snap", "Music for everyone", "spotify", 310_000_000, 480_000_000, location="/snap/spotify/current"),
    app("blender", "Blender", "appimage", "3D creation suite", "blender", 280_000_000, 0,
        location="/home/alex/Applications/Blender.AppImage"),
    app("telegram-tar", "Old Telegram (tarball)", "manual", "Installed from a downloaded archive", "telegram", 190_000_000, 0,
        location="/home/alex/Downloads/Telegram"),
    Item(id="apt:libx11-6", name="libx11-6", tab="libraries", source="apt", summary="X11 client-side library", package="libx11-6",
         size=1_300_000, used_by=["Firefox", "GNU Image Manipulation Program", "VLC media player", "Steam"],
         location="/usr/lib/x86_64-linux-gnu/libX11.so.6"),
    Item(id="apt:libgtk-3-0", name="libgtk-3-0", tab="libraries", source="apt", summary="GTK graphical toolkit", package="libgtk-3-0",
         size=11_000_000, used_by=["Firefox", "GNU Image Manipulation Program"], location="/usr/lib/x86_64-linux-gnu/libgtk-3.so.0"),
    Item(id="apt:liborcus", name="liborcus-0.18-0", tab="libraries", source="apt", summary="Spreadsheet file reader",
         package="liborcus-0.18-0", size=2_400_000, unused=True, location="/usr/lib/x86_64-linux-gnu/liborcus-0.18.so.0"),
    Item(id="apt:libva-glx2", name="libva-glx2", tab="libraries", source="apt", summary="Video acceleration (old)",
         package="libva-glx2", size=64_000, unused=True),
    Item(id="apt:bash", name="bash", tab="system", source="apt", summary="GNU command shell", package="bash", size=1_400_000,
         location="/usr/bin/bash"),
    Item(id="apt:libc6", name="libc6", tab="system", source="apt", summary="GNU C Library", package="libc6", size=26_000_000,
         location="/usr/lib/x86_64-linux-gnu/libc.so.6"),
    Item(id="apt:htop", name="htop", tab="cli", source="apt", summary="Interactive process viewer", package="htop", size=430_000,
         location="/usr/bin/htop"),
    Item(id="apt:ripgrep", name="ripgrep", tab="cli", source="apt", summary="Fast text search", package="ripgrep", size=5_000_000,
         location="/usr/bin/rg"),
]
items[1].extra["data"][0]["path"] = "/home/alex/.steam"
steam, libx11, liborcus = items[1], items[9], items[11]
inv = cache.Inventory(items=items, scanned_at="2026-01-01T12:00:00+00:00")

gui.Window.start_scan = lambda self: None  # never scan the real machine
gui.cache.load = lambda: None

shots: list[tuple[str, int]] = []  # (png path, how long the frame stays, in ms)


def render(win, hold):
    path = os.path.join(FRAMES, f"{len(shots):02d}.png")
    paintable = Gtk.WidgetPaintable(widget=win)
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    paintable.snapshot(snap, w, h)
    node = snap.to_node()
    if node is None:  # the window was not laid out yet; a missing frame is better than a crash
        print(f"frame {len(shots)} skipped: nothing to draw yet", file=sys.stderr)
        return
    win.get_native().get_renderer().render_texture(node, Graphene.Rect().init(0, 0, w, h)).save_to_png(path)
    shots.append((path, hold))


def plan(win):
    files = [
        tracking.TrackedFile("/home/alex/.steam", "likely", "data", "Settings or saved data, named like the app", 13_300_000_000, True),
        tracking.TrackedFile("/home/alex/.steampath", "guess", "data", "Folder with a similar name. It may or may not belong to this app", 29),
    ]
    related = [uninstall.Related("steam-libs", "steam-libs", 80_000), uninstall.Related("libva-glx2", "libva-glx2", 64_000)]
    win._show_plan(uninstall.Analysis(item=steam, cleanup=related, files=files))


def finish():
    from PIL import Image

    frames = []
    for path, _ in shots:
        img = Image.open(path).convert("RGB")
        frames.append(img.resize((960, round(img.height * 960 / img.width)), Image.LANCZOS).quantize(128, dither=Image.NONE))
    frames[0].save(OUT, save_all=True, append_images=frames[1:], duration=[hold for _, hold in shots], loop=0, optimize=True)
    print(f"{OUT}: {len(frames)} frames, {os.path.getsize(OUT) // 1024} KB")


class Demo(gui.App):
    def do_activate(self):
        super().do_activate()
        win = self.props.active_window
        win.set_default_size(1180, 760)
        win.populate(inv)

        def close():
            if win.get_visible_dialog():
                win.get_visible_dialog().close()

        def show_library():
            close()
            win.entry.set_text("")
            win.stack.set_visible_child_name("libraries")
            win.show_details(libx11)

        # (change to make, how long the finished picture stays in the GIF in ms). A change needs a moment to
        # lay out before it can be drawn, so every frame is its own step.
        steps = [
            (lambda: None, 2200),  # the Apps tab
            *[((lambda n=n: win.entry.set_text("steam"[:n])), 350 if n < 5 else 800) for n in range(1, 6)],  # searching
            (lambda: win.show_details(steam), 3200),  # real name, total size, data, path
            (lambda: plan(win), 4200),  # full or partial uninstall, shown before anything changes
            (show_library, 3200),  # a library that apps need: locked
            (lambda: win.show_details(liborcus), 3200),  # a library nothing needs
        ]
        when = 1500
        for change, hold in steps:
            GLib.timeout_add(when, lambda c=change: (c(), False)[1])
            GLib.timeout_add(when + 900, lambda h=hold: (render(win, h), False)[1])
            when += 1800
        GLib.timeout_add(when + 500, lambda: (finish(), self.quit(), False)[2])


sys.exit(Demo().run([]))
