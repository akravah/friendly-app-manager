from friendly_app_manager import cache
from friendly_app_manager.models import Item
from friendly_app_manager.search import search


def make():
    return [
        Item(id="1", name="Firefox ESR", tab="apps", source="apt", package="firefox-esr", summary="web browser"),
        Item(id="2", name="Telegram", tab="apps", source="flatpak", package="org.telegram.desktop"),
        Item(id="3", name="libfirefox-glue", tab="libraries", source="apt", package="libfirefox-glue"),
        Item(id="4", name="htop", tab="cli", source="apt", package="htop", summary="process viewer"),
    ]


def test_default_search_covers_every_tab():
    assert {i.id for i in search(make(), "firefox")} == {"1", "3"}


def test_tab_filter_narrows_search():
    assert [i.id for i in search(make(), "firefox", tabs=["apps"])] == ["1"]


def test_source_filter():
    assert [i.id for i in search(make(), "", sources=["flatpak"])] == ["2"]


def test_name_match_outranks_summary_match():
    items = make()
    items.append(Item(id="5", name="Webby", tab="apps", source="apt", summary="notes"))
    items.append(Item(id="6", name="Notes", tab="apps", source="apt", summary="a web thing"))
    # "web": name-prefix match (Webby) beats summary-only matches (Firefox, Notes)
    assert [i.id for i in search(items, "web")][0] == "5"


def test_every_word_must_match():
    assert [i.id for i in search(make(), "process viewer")] == ["4"]
    assert search(make(), "process banana") == []


def test_empty_query_sorts_by_name():
    assert [i.name for i in search(make(), "")] == ["Firefox ESR", "htop", "libfirefox-glue", "Telegram"]


def test_cache_round_trip(tmp_path):
    path = tmp_path / "inv.json"
    inv = cache.Inventory(items=make(), scanned_at="now")
    cache.save(inv, path)
    loaded = cache.load(path)
    assert loaded and [i.id for i in loaded.items] == ["1", "2", "3", "4"]
    assert loaded.counts() == {"apps": 2, "libraries": 1, "cli": 1}


def test_cache_load_survives_garbage_and_missing(tmp_path):
    assert cache.load(tmp_path / "missing.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert cache.load(bad) is None
