"""GTK4 + libadwaita front end.

Run it with the system Python (it ships the GTK bindings):
    PYTHONPATH=src /usr/bin/python3 -m friendly_app_manager.gui
"""

from __future__ import annotations

import os
import sys
import threading
from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from . import cache, uninstall  # noqa: E402
from .backends import managers  # noqa: E402
from .inventory import measure_user_data, scan_all  # noqa: E402
from .models import DEFAULT_SEARCH_TABS, NATIVE_SOURCES, SOURCE_LABELS, TAB_TITLES, TABS, Item, human_size  # noqa: E402
from .search import search  # noqa: E402

APP_ID = "org.akravah.FriendlyAppManager"

SORTS = [
    ("best", "Best match"),
    ("az", "Name (A to Z)"),
    ("za", "Name (Z to A)"),
    ("big", "Size (largest first)"),
    ("small", "Size (smallest first)"),
]

CSS = """
.source-badge { padding: 1px 9px; border-radius: 99px; font-size: smaller;
                background: alpha(currentColor, 0.10); }
.badge-unused { background: alpha(@warning_color, 0.25); }
"""

FALLBACK_ICONS = {
    "apps": "application-x-executable-symbolic",
    "cli": "utilities-terminal-symbolic",
    "libraries": "package-x-generic-symbolic",
    "system": "preferences-system-symbolic",
    "leftovers": "edit-delete-symbolic",
}

TAB_NOTES = {
    "libraries": "Building blocks that apps need to run. Most people can ignore this tab. "
    "Items marked \"unused\" are not needed by anything.",
    "system": "Your base system. It keeps the computer working, so it is read-only here.",
    "leftovers": "Shortcuts whose program is gone, usually left behind by an app that was deleted by hand. "
    "They are not apps, and removing one only deletes the shortcut.",
}


class ItemObj(GObject.Object):
    def __init__(self, item: Item):
        super().__init__()
        self.item = item


def set_icon(image: Gtk.Image, item: Item) -> None:
    icon = item.icon
    theme = Gtk.IconTheme.get_for_display(image.get_display())
    if icon.startswith("/") and os.path.exists(icon):
        image.set_from_file(icon)
    elif icon and theme.has_icon(icon):
        image.set_from_icon_name(icon)
    else:
        image.set_from_icon_name(FALLBACK_ICONS[item.tab])


def make_factory(show_tab: bool) -> Gtk.SignalListItemFactory:
    factory = Gtk.SignalListItemFactory()

    def setup(_f, list_item):
        box = Gtk.Box(spacing=12, margin_top=8, margin_bottom=8, margin_start=12, margin_end=12)
        box.img = Gtk.Image(pixel_size=32)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        box.title = Gtk.Label(xalign=0, ellipsize=3)  # 3 = end
        box.title.add_css_class("heading")
        box.sub = Gtk.Label(xalign=0, ellipsize=3)
        box.sub.add_css_class("dim-label")
        box.sub.add_css_class("caption")
        text.append(box.title)
        text.append(box.sub)
        box.unused = Gtk.Label(label="unused", valign=Gtk.Align.CENTER)
        box.unused.add_css_class("source-badge")
        box.unused.add_css_class("badge-unused")
        box.badge = Gtk.Label(valign=Gtk.Align.CENTER)
        box.badge.add_css_class("source-badge")
        box.size = Gtk.Label(xalign=1, width_chars=9, valign=Gtk.Align.CENTER)
        box.size.add_css_class("dim-label")
        for w in (box.img, text, box.unused, box.badge, box.size):
            box.append(w)
        list_item.set_child(box)

    def bind(_f, list_item):
        item = list_item.get_item().item
        box = list_item.get_child()
        set_icon(box.img, item)
        box.title.set_label(item.name)
        sub = item.summary or item.package
        box.sub.set_label(f"{TAB_TITLES[item.tab]} · {sub}" if show_tab else sub)
        box.badge.set_label(SOURCE_LABELS[item.source])
        box.size.set_label(human_size(item.total_size) if item.total_size else "")
        box.unused.set_visible(item.unused)

    factory.connect("setup", setup)
    factory.connect("bind", bind)
    return factory


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Friendly App Manager", default_width=1180, default_height=760)
        self.inv = cache.Inventory()
        self.scanning = False
        self.busy = False  # checking or running an uninstall
        self.filter_tabs = set(DEFAULT_SEARCH_TABS)  # leftover shortcuts only when asked for, so they never pose as the app
        self.filter_sources = set(SOURCE_LABELS)
        self.only_unused = False
        self.sort_mode = "best"

        self.stores = {t: Gio.ListStore.new(ItemObj) for t in TABS}
        self.results_store = Gio.ListStore.new(ItemObj)

        # ---- tabs
        self.stack = Adw.ViewStack()
        self.selections: dict[str, Gtk.SingleSelection] = {}
        for tab in TABS:
            self.stack.add_titled(self._tab_page(tab), tab, TAB_TITLES[tab])
        self.pages = {t: self.stack.get_page(self.stack.get_child_by_name(t)) for t in TABS}
        for tab, page in self.pages.items():
            page.set_icon_name(FALLBACK_ICONS[tab])

        # ---- search results (replaces the tabs while a query is active)
        results_list = self._list_view(self.results_store, "results", show_tab=True)
        self.results_empty = Adw.StatusPage(
            icon_name="system-search-symbolic", title="Nothing found", description="Try fewer words, or widen the filters."
        )
        self.results_stack = Gtk.Stack()
        self.results_stack.add_named(results_list, "list")
        self.results_stack.add_named(self.results_empty, "empty")

        self.main_stack = Gtk.Stack()
        self.main_stack.add_named(self.stack, "browse")
        self.main_stack.add_named(self.results_stack, "results")

        # ---- details pane
        self.details_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=18, margin_bottom=18, margin_start=18, margin_end=18)
        details_scroll = Gtk.ScrolledWindow(child=self.details_box, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.split = Adw.OverlaySplitView(content=self.main_stack, sidebar=details_scroll)
        self.split.set_sidebar_position(Gtk.PackType.END)
        self.split.set_min_sidebar_width(320)
        self.split.set_max_sidebar_width(420)
        self.split.set_show_sidebar(False)

        # ---- header, search, status
        self.switcher = Adw.ViewSwitcher(policy=Adw.ViewSwitcherPolicy.WIDE, stack=self.stack)
        header = Adw.HeaderBar(title_widget=self.switcher)
        self.refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Scan again")
        self.refresh_btn.connect("clicked", lambda *_: self.start_scan())
        self.spinner = Gtk.Spinner()
        header.pack_start(self.refresh_btn)
        header.pack_start(self.spinner)

        self.entry = Gtk.SearchEntry(hexpand=True, placeholder_text="Search everything installed…")
        self.entry.connect("search-changed", lambda *_: self.run_search())
        # Sort and filter live in a panel under the search bar (not a pop-up), so it stays put for screenshots.
        self.filter_btn = Gtk.ToggleButton(icon_name="view-more-symbolic", tooltip_text="Sort and filter")
        bar = Gtk.Box(spacing=6, margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)
        bar.append(self.entry)
        bar.append(self.filter_btn)
        self.filter_panel = Gtk.Revealer(child=self._filter_panel(), transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.filter_btn.bind_property("active", self.filter_panel, "reveal-child", GObject.BindingFlags.SYNC_CREATE)

        # Actions for the selected item live under the search bar, so they never scroll out of sight.
        self.current: Item | None = None
        self.current_path = ""  # what Copy path / Show in Files use for the selected item
        self.selected_name = Gtk.Label(xalign=0, ellipsize=3, max_width_chars=24)  # 3 = end
        self.selected_name.add_css_class("heading")
        self.copy_btn = Gtk.Button(label="Copy path")
        self.copy_btn.connect("clicked", lambda *_: self._copy(self.current_path))
        self.show_btn = Gtk.Button(label="Show in Files")
        self.show_btn.connect("clicked", lambda *_: self._reveal(self.current_path))
        self.data_btn = Gtk.Button(label="Show my data")
        self.data_btn.connect("clicked", lambda *_: self._reveal(self.current.extra["data"][0]["path"]))
        self.remove_btn = Gtk.Button(label="Uninstall…")
        self.remove_btn.add_css_class("destructive-action")
        self.remove_btn.connect("clicked", lambda *_: self.start_uninstall(self.current))
        self.close_btn = Gtk.Button(label="Close")
        self.close_btn.connect("clicked", lambda *_: self.split.set_show_sidebar(False))
        buttons = Gtk.Box(spacing=6)
        for w in (self.copy_btn, self.show_btn, self.data_btn, self.remove_btn, self.close_btn):
            buttons.append(w)
        actions = Gtk.CenterBox(margin_bottom=6, margin_start=12, margin_end=12)
        actions.set_start_widget(self.selected_name)
        actions.set_center_widget(buttons)  # buttons in the middle, the item's name on the left
        self.actions = Gtk.Revealer(child=actions, transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.split.connect("notify::show-sidebar", lambda *_: self.actions.set_reveal_child(self.split.get_show_sidebar()))

        self.status = Gtk.Label(xalign=0, margin_start=12, margin_top=4, margin_bottom=4)
        self.status.add_css_class("dim-label")
        self.status.add_css_class("caption")

        view = Adw.ToolbarView(content=self.split)
        view.add_top_bar(header)
        view.add_top_bar(bar)
        view.add_top_bar(self.filter_panel)
        view.add_top_bar(self.actions)
        view.add_bottom_bar(self.status)
        self.set_content(view)

        # Ctrl+F or just typing jumps to search
        self.entry.set_key_capture_widget(self)

    # ---------- building blocks
    def _list_view(self, store, name: str, show_tab: bool = False) -> Gtk.ScrolledWindow:
        selection = Gtk.SingleSelection(model=store, autoselect=False, can_unselect=True)
        selection.set_selected(Gtk.INVALID_LIST_POSITION)
        selection.connect("notify::selected", self._on_selected, selection)
        self.selections[name] = selection
        view = Gtk.ListView(model=selection, factory=make_factory(show_tab))
        view.add_css_class("rich-list")
        return Gtk.ScrolledWindow(child=view, vexpand=True, hexpand=True)

    def _tab_page(self, tab: str) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if tab in TAB_NOTES:
            page.append(Adw.Banner(title=TAB_NOTES[tab], revealed=True))
        page.append(self._list_view(self.stores[tab], tab))
        return page

    def _filter_panel(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_bottom=10, margin_start=12, margin_end=12)

        def line(title: str, widget: Gtk.Widget) -> None:
            label = Gtk.Label(label=title, xalign=0, valign=Gtk.Align.START, width_chars=14, margin_top=4)
            label.add_css_class("heading")
            row = Gtk.Box(spacing=12)
            row.append(label)
            row.append(widget)
            box.append(row)

        def checks(options, collection) -> Gtk.FlowBox:
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8, column_spacing=14, hexpand=True)
            for keys, label in options:
                btn = Gtk.CheckButton(label=label, active=True)
                keys = (keys,) if isinstance(keys, str) else keys

                def toggled(b, keys=keys):
                    (collection.update if b.get_active() else collection.difference_update)(keys)
                    self.run_search()

                btn.connect("toggled", toggled)
                flow.append(btn)
            return flow

        self.sort_menu = Gtk.DropDown.new_from_strings([label for _key, label in SORTS])
        self.sort_menu.connect("notify::selected", self._sort_changed)
        line("Sort by", self.sort_menu)
        line("Search in", checks([(t, TAB_TITLES[t]) for t in TABS], self.filter_tabs))
        labelled: dict[str, list[str]] = {}
        for source, label in SOURCE_LABELS.items():  # apt, rpm and pacman all read "Software package"
            labelled.setdefault(label, []).append(source)
        line("Installed with", checks([(tuple(s), label) for label, s in labelled.items()], self.filter_sources))
        unused = Gtk.ToggleButton(label="Only things nothing needs", halign=Gtk.Align.START,
                                  tooltip_text="Show only software that nothing else depends on, so it is safe to remove")
        unused.connect("toggled", lambda b: (setattr(self, "only_unused", b.get_active()), self.run_search()))
        line("Show", unused)
        return box

    def _sort_changed(self, *_) -> None:
        self.sort_mode = SORTS[self.sort_menu.get_selected()][0]
        self.populate(self.inv)

    def _sorted(self, items: list[Item], searching: bool) -> list[Item]:
        mode = self.sort_mode
        if mode == "best" and searching:
            return list(items)  # the search already put the best match first
        if mode in ("big", "small"):
            known = sorted((i for i in items if i.total_size > 0), key=lambda i: i.total_size, reverse=mode == "big")
            return known + sorted((i for i in items if i.total_size <= 0), key=lambda i: i.name.lower())  # unknown sizes last
        return sorted(items, key=lambda i: i.name.lower(), reverse=mode == "za")

    # ---------- data
    def start_scan(self) -> None:
        if self.scanning:
            return
        self.scanning = True
        self.refresh_btn.set_sensitive(False)
        self.spinner.start()
        self.status.set_label("Scanning…")

        def work():
            try:
                inv = scan_all()
                cache.save(inv)
            except Exception as exc:  # noqa: BLE001 - shown to the user, not swallowed
                GLib.idle_add(self._scan_failed, str(exc))
                return
            GLib.idle_add(self._scan_done, inv)

        threading.Thread(target=work, daemon=True).start()

    def _scan_done(self, inv: cache.Inventory) -> None:
        self.scanning = False
        self.spinner.stop()
        self.refresh_btn.set_sensitive(True)
        self.populate(inv)
        threading.Thread(target=self._measure, args=(inv,), daemon=True).start()  # sizes fill in as they are measured

    def _measure(self, inv: cache.Inventory) -> None:
        try:
            changed = measure_user_data(inv.items)
        except Exception:  # noqa: BLE001 - sizes are a nicety; the list works without them
            return
        if changed:
            cache.save(inv)
            GLib.idle_add(self._sizes_ready, inv)

    def _sizes_ready(self, inv: cache.Inventory) -> None:
        if inv is not self.inv:  # a newer scan replaced it
            return
        if self.sort_mode in ("big", "small"):
            self.populate(inv)  # the order depends on the sizes
        else:  # refresh only the rows that changed, so the list does not jump
            for store in (self.stores["apps"], self.results_store):
                for pos in range(store.get_n_items()):
                    if store.get_item(pos).item.data_size:
                        store.items_changed(pos, 1, 1)
        if self.current is not None and self.current.extra.get("data"):
            self.show_details(self.current)

    def _scan_failed(self, message: str) -> None:
        self.scanning = False
        self.spinner.stop()
        self.refresh_btn.set_sensitive(True)
        self.status.set_label(f"Scan failed: {message}")

    def populate(self, inv: cache.Inventory) -> None:
        self.inv = inv
        by_tab: dict[str, list[Item]] = {t: [] for t in TABS}
        for item in self._sorted(inv.items, False):
            by_tab[item.tab].append(item)
        for tab in TABS:
            store = self.stores[tab]
            store.splice(0, store.get_n_items(), [ItemObj(i) for i in by_tab[tab]])
            self.pages[tab].set_title(f"{TAB_TITLES[tab]} ({len(by_tab[tab])})")
        self.pages["leftovers"].set_visible(bool(by_tab["leftovers"]))  # the usual four tabs unless something was left behind
        try:
            when = datetime.fromisoformat(inv.scanned_at).strftime("%H:%M")
        except ValueError:
            when = "unknown time"
        self.status.set_label(f"{len(inv.items):,} items · last scanned {when}")
        self.run_search()

    def run_search(self) -> None:
        query = self.entry.get_text().strip()
        narrowed = self.filter_tabs != set(DEFAULT_SEARCH_TABS) or len(self.filter_sources) < len(SOURCE_LABELS) or self.only_unused
        if not query and not narrowed:
            self.main_stack.set_visible_child_name("browse")
            self.switcher.set_sensitive(True)
            return
        pool = [i for i in self.inv.items if i.unused] if self.only_unused else self.inv.items
        results = self._sorted(search(pool, query, self.filter_tabs, self.filter_sources), True)
        self.results_store.splice(0, self.results_store.get_n_items(), [ItemObj(i) for i in results[:2000]])
        self.results_stack.set_visible_child_name("list" if results else "empty")
        self.main_stack.set_visible_child_name("results")
        self.switcher.set_sensitive(False)
        shown = f"showing first 2,000 of {len(results):,}" if len(results) > 2000 else f"{len(results):,} found"
        self.status.set_label(f"{shown} · searching {', '.join(TAB_TITLES[t] for t in TABS if t in self.filter_tabs) or 'nothing'}")

    # ---------- details
    def _on_selected(self, selection, _pspec, _same) -> None:
        obj = selection.get_selected_item()
        if obj is None:
            return
        self.show_details(obj.item)

    def show_details(self, item: Item) -> None:
        box = self.details_box
        while (child := box.get_first_child()) is not None:
            box.remove(child)

        icon = Gtk.Image(pixel_size=64, margin_top=6)
        set_icon(icon, item)
        title = Gtk.Label(label=item.name, wrap=True, justify=Gtk.Justification.CENTER)
        title.add_css_class("title-2")
        summary = Gtk.Label(label=item.summary, wrap=True, justify=Gtk.Justification.CENTER, visible=bool(item.summary))
        summary.add_css_class("dim-label")
        for w in (icon, title, summary):
            box.append(w)

        group = Adw.PreferencesGroup()

        def row(name, value, copy=False):
            r = Adw.ActionRow(title=name, subtitle=value, subtitle_lines=0, subtitle_selectable=True)
            r.set_use_markup(False)
            r.add_css_class("property")
            group.add(r)

        row("Installed with", SOURCE_LABELS[item.source])
        if item.version:
            row("Version", item.version)
        leftover = item.tab == "leftovers"
        if leftover:
            pass  # a shortcut has no size worth showing
        elif item.data_size:
            row("Size", f"{human_size(item.total_size)}  (program {human_size(item.size)} + your data {human_size(item.data_size)})")
        else:
            row("Size", human_size(item.size))
        path = item.location or (managers.main_path(item) if item.source in NATIVE_SOURCES else "")
        if leftover:
            why = "an empty or unrelated folder, not a program" if item.extra.get("leftover") == "folder" else "no longer there"
            row("Points to", f"{path or 'a program'}  ({why})")
            path = item.desktop_file  # "Copy path" and "Show in Files" are about the shortcut, the only thing here that exists
        elif path:
            row("Location", path)
        elif item.source in NATIVE_SOURCES:
            row("Location", "Managed by the system package manager")
        if item.extra.get("also_called"):
            row("Package menu entry", f"The package itself calls this \"{item.extra['also_called']}\".")
        if item.package and item.package != item.name:
            row("Technical name", item.package)
        if item.desktop_file:
            row("Shortcut file" if leftover else "Menu entry", item.desktop_file)
        data = item.extra.get("data", [])
        if data:
            lines = [f"{d['path']}  ({human_size(d['size']) if d['size'] else 'measuring…'})" for d in data]
            row("Your data", "\n".join(lines))
        if item.used_by:
            names = item.used_by
            text = ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")
            row("Needed by", text)
        elif item.tab in ("libraries", "cli") and item.source in NATIVE_SOURCES:
            row("Needed by", "No installed app needs this directly")
        if item.unused:
            row("Status", "Nothing needs this, so it is safe to remove.")
        if leftover:
            row("Heads-up", "This is not an installed app, only a shortcut that was left behind. "
                "Removing it deletes just the shortcut; the folder it points to is not touched.")
        elif item.source in ("manual", "appimage"):
            row("Heads-up", "Installed by hand, so there is no official list of its files. "
                "Uninstalling shows our best guess of what belongs to it and asks before deleting.")
        if item.tab == "system":
            row("Locked", "Part of your base system, so it cannot be uninstalled here.")
        box.append(group)

        self.current = item
        self.current_path = path
        self.selected_name.set_label(item.name)
        self.copy_btn.set_visible(bool(path))
        self.show_btn.set_visible(bool(path))
        self.data_btn.set_visible(bool(item.extra.get("data")))  # where the app keeps its files in your home folder
        self.remove_btn.set_visible(item.tab != "system")  # system items are read-only, but still show where they live
        self.remove_btn.set_label("Remove shortcut…" if leftover else "Uninstall…")
        self.split.set_show_sidebar(True)

    # ---------- uninstall
    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.busy = busy
        self.refresh_btn.set_sensitive(not busy and not self.scanning)
        self.split.set_sensitive(not busy)
        self.actions.set_sensitive(not busy)
        if busy:
            self.spinner.start()
            self.status.set_label(message)
        elif not self.scanning:
            self.spinner.stop()
            self.status.set_label(f"{len(self.inv.items):,} items")

    def start_uninstall(self, item: Item) -> None:
        if self.busy or self.scanning:
            return
        self._set_busy(True, f"Checking what uninstalling {item.name} would affect…")

        def work():
            try:
                analysis = uninstall.analyze(item, self.inv)
            except Exception as exc:  # noqa: BLE001 - shown to the user
                GLib.idle_add(self._uninstall_message, "Could not check this app", str(exc))
                return
            GLib.idle_add(self._show_plan, analysis)

        threading.Thread(target=work, daemon=True).start()

    def _uninstall_message(self, heading: str, body: str, details: str = "") -> None:
        self._set_busy(False)
        dialog = Adw.AlertDialog(heading=heading, body=body)
        if details:
            label = Gtk.Label(label=details, wrap=True, selectable=True, xalign=0)
            label.add_css_class("monospace")
            label.add_css_class("caption")
            dialog.set_extra_child(label)
        dialog.add_response("ok", "OK")
        dialog.present(self)

    def _file_row(self, f, plan, on_change) -> Gtk.Widget:
        row = Gtk.Box(spacing=10, margin_top=4, margin_bottom=4)
        check = Gtk.CheckButton(active=f.path in plan.selected, valign=Gtk.Align.CENTER)

        def toggled(btn):
            (plan.selected.add if btn.get_active() else plan.selected.discard)(f.path)
            on_change()

        check.connect("toggled", toggled)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        path = Gtk.Label(label=f.path, xalign=0, ellipsize=2, tooltip_text=f.path)  # 2 = middle
        why = Gtk.Label(label=f.reason, xalign=0, wrap=True)
        why.add_css_class("dim-label")
        why.add_css_class("caption")
        text.append(path)
        text.append(why)
        badge = Gtk.Label(label=f.confidence.capitalize(), valign=Gtk.Align.CENTER)
        badge.add_css_class("source-badge")
        if f.confidence == "guess":
            badge.add_css_class("badge-unused")
        size = Gtk.Label(label=human_size(f.size) if f.size else "", valign=Gtk.Align.CENTER, width_chars=8)
        size.add_css_class("dim-label")
        for w in (check, text, badge, size):
            row.append(w)
        return row

    def _show_plan(self, analysis: uninstall.Analysis) -> None:
        self._set_busy(False)
        item = analysis.item
        if analysis.blocked:
            self._uninstall_message(f"{item.name} cannot be uninstalled from here", analysis.blocked)
            return

        leftover = item.tab == "leftovers"
        verb = "Remove" if leftover else "Uninstall"
        dialog = Adw.Dialog(title=f"Remove the {item.name} shortcut?" if leftover else f"Uninstall {item.name}?", content_width=680)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=14, margin_bottom=14, margin_start=18, margin_end=18)
        partial = Gtk.CheckButton(
            label="Keep the app installed and only delete its data", visible=item.source in (*NATIVE_SOURCES, "flatpak", "snap") and bool(analysis.files)
        )
        keep = Gtk.CheckButton(label="Keep my settings and data", active=True, visible=not leftover)
        cleanup_total = sum(r.size for r in analysis.cleanup)
        noun = "runtimes" if item.source == "flatpak" else "libraries"
        unused = Gtk.CheckButton(
            label=f"Also remove {len(analysis.cleanup)} {noun} that become unused ({human_size(cleanup_total)})",
            visible=bool(analysis.cleanup),
        )
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for w in (partial, keep, unused, details):
            content.append(w)

        freed = Gtk.Label(xalign=0, hexpand=True)
        freed.add_css_class("heading")
        cancel = Gtk.Button(label="Cancel")
        go = Gtk.Button(label=f"{verb} shortcut" if leftover else verb)
        go.add_css_class("destructive-action")
        bar = Gtk.Box(spacing=8, margin_top=10, margin_bottom=10, margin_start=18, margin_end=18)
        for w in (freed, cancel, go):
            bar.append(w)

        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(
            child=content, propagate_natural_height=True, max_content_height=520, hscrollbar_policy=Gtk.PolicyType.NEVER
        ))
        view.add_top_bar(Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False))
        view.add_bottom_bar(bar)
        dialog.set_child(view)
        dialog.set_default_widget(cancel)
        current = {}

        def sync() -> None:
            plan = current["plan"]
            freed.set_label(f"Disk space freed: about {human_size(plan.freed)}")
            go.set_sensitive(plan.method != "files" or bool(plan.selected))

        def rebuild(*_) -> None:
            only_data = partial.get_active()
            keep.set_sensitive(not only_data)
            unused.set_sensitive(not only_data)
            go.set_label("Delete data" if only_data else f"{verb} shortcut" if leftover else verb)
            plan = analysis.plan(keep_data=keep.get_active(), remove_unused=unused.get_active(), keep_app=only_data)
            current["plan"] = plan
            while (child := details.get_first_child()) is not None:
                details.remove(child)
            for related in plan.also_removes:
                details.append(Gtk.Label(label=f"Also removed, because it needs this: {related.name}", xalign=0, wrap=True))
            if plan.cleanup:
                names = ", ".join(r.name for r in plan.cleanup)
                details.append(Gtk.Label(label=f"Also removed, because nothing else uses it: {names}", xalign=0, wrap=True))
            for text in plan.warnings:
                label = Gtk.Label(label=text, xalign=0, wrap=True)
                label.add_css_class("dim-label")
                details.append(label)
            if plan.files:
                frame = Gtk.Frame()
                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=10, margin_end=10)
                for f in plan.files:
                    inner.append(self._file_row(f, plan, sync))
                frame.set_child(inner)
                details.append(frame)
            sync()

        def confirm(*_) -> None:
            plan = current["plan"]
            dialog.close()
            self._run_uninstall(plan)

        partial.connect("toggled", rebuild)
        keep.connect("toggled", rebuild)
        unused.connect("toggled", rebuild)
        cancel.connect("clicked", lambda *_: dialog.close())
        go.connect("clicked", confirm)
        rebuild()
        dialog.present(self)

    def _run_uninstall(self, plan: uninstall.Plan) -> None:
        self._set_busy(True, f"Uninstalling {plan.item.name}…")

        def work():
            try:
                result = uninstall.execute(plan)
            except Exception as exc:  # noqa: BLE001 - shown to the user
                result = uninstall.Result(False, f"Something unexpected went wrong: {exc}")
            GLib.idle_add(self._uninstall_done, plan, result)

        threading.Thread(target=work, daemon=True).start()

    def _uninstall_done(self, plan: uninstall.Plan, result: uninstall.Result) -> None:
        self._uninstall_message("Done" if result.ok else "Something went wrong", result.message, result.details)
        self.split.set_show_sidebar(False)
        self.start_scan()  # the list must match reality, whether or not it fully worked

    def _copy(self, text: str) -> None:
        try:
            self.get_clipboard().set(text)
        except Exception as exc:  # noqa: BLE001
            self.status.set_label(f"Could not copy: {exc}")

    def _reveal(self, path: str) -> None:
        file = Gio.File.new_for_path(path)
        launcher = Gtk.FileLauncher.new(file)
        if os.path.isdir(path):
            launcher.launch(self, None, lambda *_: None)
        else:
            launcher.open_containing_folder(self, None, lambda *_: None)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.props.active_window
        if win is None:
            provider = Gtk.CssProvider()
            try:
                provider.load_from_string(CSS)
            except AttributeError:  # GTK < 4.12
                provider.load_from_data(CSS.encode())
            from gi.repository import Gdk

            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = Window(self)
            cached = cache.load()
            if cached:
                win.populate(cached)  # instant: show the last scan while a fresh one runs
            win.start_scan()  # once per launch; nothing runs after the window closes
        win.present()


def main() -> int:
    return App().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
