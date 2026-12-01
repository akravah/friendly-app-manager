from friendly_app_manager import cli
from friendly_app_manager.cache import Inventory
from friendly_app_manager.models import Item


def inv():
    items = [
        Item(id="manual:a", name="FAM Test App (safe to delete)", tab="apps", source="manual"),
        Item(id="apt:steam-libs", name="steam-libs", tab="libraries", source="apt", package="steam-libs"),
        Item(id="apt:steam-devices", name="steam-devices", tab="libraries", source="apt", package="steam-devices"),
    ]
    return Inventory(items=items, scanned_at="now")


def test_partial_name_finds_the_one_match():
    assert [i.id for i in cli._resolve(inv(), "FAM Test", allow_partial=True)] == ["manual:a"]


def test_partial_name_with_several_matches_returns_them_all():
    assert len(cli._resolve(inv(), "steam", allow_partial=True)) == 2


def test_exact_name_beats_partial():
    assert [i.id for i in cli._resolve(inv(), "steam-libs", allow_partial=True)] == ["apt:steam-libs"]


def test_yes_mode_never_guesses():
    assert cli._resolve(inv(), "FAM Test", allow_partial=False) == []
