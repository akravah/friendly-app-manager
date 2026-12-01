"""Command-line front end. Also the stable JSON interface other tools (and the GUI) can use."""

from __future__ import annotations

import argparse
import json
import sys

from . import cache
from .backends import apt
from .inventory import scan_all
from .models import SOURCE_LABELS, TAB_TITLES, TABS, human_size
from .search import search


def _load(rescan: bool) -> cache.Inventory:
    inv = None if rescan else cache.load()
    if inv is None:
        inv = scan_all()
        cache.save(inv)
    return inv


def _cmd_scan(args) -> int:
    inv = scan_all()
    cache.save(inv)
    if args.json:
        json.dump({"scanned_at": inv.scanned_at, "counts": inv.counts()}, sys.stdout)
        print()
    else:
        print(f"Scanned {len(inv.items)} items at {inv.scanned_at}")
        for tab in TABS:
            print(f"  {TAB_TITLES[tab]:<20} {inv.counts().get(tab, 0)}")
    return 0


def _cmd_list(args) -> int:
    inv = _load(args.rescan)
    results = search(inv.items, " ".join(args.query), args.tab, args.source)
    if args.json:
        json.dump([i.to_dict() for i in results], sys.stdout, indent=2)
        print()
        return 0
    for item in results:
        flag = "  [unused]" if item.unused else ""
        print(
            f"{item.name[:36]:<36} {SOURCE_LABELS[item.source]:<16} "
            f"{item.version[:18]:<18} {human_size(item.size):>10}{flag}"
        )
    print(f"\n{len(results)} shown")
    return 0


def _cmd_show(args) -> int:
    inv = _load(False)
    matches = [i for i in inv.items if i.id == args.id or i.package == args.id]
    if not matches:
        print(f"No item matches {args.id!r}", file=sys.stderr)
        return 1
    for item in matches:
        print(json.dumps(item.to_dict(), indent=2))
        if item.source == "apt" and args.files:
            print("\n".join(apt.package_files(item.package)))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="friendly-app-manager", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="rescan everything and refresh the cache")
    p_scan.add_argument("--json", action="store_true")
    p_scan.set_defaults(fn=_cmd_scan)

    p_list = sub.add_parser("list", help="list or search installed software")
    p_list.add_argument("query", nargs="*", help="words to search for")
    p_list.add_argument("--tab", action="append", choices=TABS, help="limit to a tab (repeatable)")
    p_list.add_argument("--source", action="append", choices=list(SOURCE_LABELS))
    p_list.add_argument("--rescan", action="store_true", help="ignore the cache")
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(fn=_cmd_list)

    p_show = sub.add_parser("show", help="show everything known about one item")
    p_show.add_argument("id", help="item id or raw package name")
    p_show.add_argument("--files", action="store_true", help="also list installed files (apt)")
    p_show.set_defaults(fn=_cmd_show)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
