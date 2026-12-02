"""The universal search: every tab by default, narrowed by optional filters."""

from __future__ import annotations

from typing import Iterable

from .models import DEFAULT_SEARCH_TABS, SOURCE_LABELS, Item


def _score(item: Item, tokens: list[str]) -> int:
    """0 = no match. Every token must match somewhere; better places score higher."""
    name = item.name.lower()
    package = item.package.lower()
    other = f"{item.summary} {SOURCE_LABELS.get(item.source, '')} {item.source}".lower()
    total = 0
    for token in tokens:
        if name.startswith(token):
            total += 4
        elif token in name:
            total += 3
        elif token in package:
            total += 2
        elif token in other:
            total += 1
        else:
            return 0
    return total


def search(
    items: Iterable[Item],
    query: str = "",
    tabs: Iterable[str] | None = None,
    sources: Iterable[str] | None = None,
) -> list[Item]:
    """Filter by tab/source, then rank by query. With no query, sort by name.

    With no tabs given, leftover shortcuts are left out: they are not software, and the real app is what people look for."""
    tab_set = set(tabs) if tabs else set(DEFAULT_SEARCH_TABS)
    source_set = set(sources) if sources else None
    pool = [
        i
        for i in items
        if i.tab in tab_set and (source_set is None or i.source in source_set)
    ]
    tokens = query.lower().split()
    if not tokens:
        return sorted(pool, key=lambda i: i.name.lower())
    scored = [(s, i) for i in pool if (s := _score(i, tokens))]
    scored.sort(key=lambda p: (-p[0], p[1].name.lower()))
    return [i for _, i in scored]
