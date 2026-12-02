"""Command-line front end. Also the stable JSON interface other tools (and the GUI) can use."""

from __future__ import annotations

import argparse
import json
import sys

from . import cache, uninstall
from .backends import managers
from .inventory import scan_all
from .models import NATIVE_SOURCES, SOURCE_LABELS, TAB_TITLES, TABS, human_size
from .search import search


def _load(rescan: bool) -> cache.Inventory:
    inv = None if rescan else cache.load()
    if inv is None:
        inv = scan_all()
        cache.save(inv)
    return inv


def _cmd_scan(args) -> int:
    inv = scan_all(measure=True)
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
            f"{item.version[:18]:<18} {human_size(item.total_size):>10}{flag}"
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
        if item.source in NATIVE_SOURCES and args.files:
            print("\n".join(managers.package_files(item)))
    return 0


def _resolve(inv: cache.Inventory, query: str, allow_partial: bool) -> list:
    """An exact id, package or name wins; otherwise a search, which only counts if it finds exactly one."""
    # Leftover shortcuts are only reachable by their exact id, so "telegram" is never ambiguous with a dead launcher.
    exact = [
        i for i in inv.items
        if i.id == query or (i.tab != "leftovers" and (i.package == query or i.name.lower() == query.lower()))
    ]
    if exact or not allow_partial:
        return exact
    return search(inv.items, query)


def _cmd_uninstall(args) -> int:
    inv = _load(False)
    matches = _resolve(inv, args.id, allow_partial=not args.yes)  # with --yes nothing is guessed
    if len(matches) != 1:
        if not matches:
            print(f"No item matches {args.id!r}.", file=sys.stderr)
        else:
            print(f"Several items match {args.id!r}; say which one (the exact name or id):", file=sys.stderr)
            for m in matches[:15]:
                print(f"  {m.name}  [{m.id}]", file=sys.stderr)
        return 1
    item = matches[0]
    print(f"Checking what uninstalling {item.name} would affect...")
    analysis = uninstall.analyze(item, inv)
    plan = analysis.plan(keep_data=not args.delete_data, remove_unused=args.remove_unused,
                         include_guesses=args.include_guesses, keep_app=args.data_only)
    if plan.blocked:
        print(f"Cannot uninstall: {plan.blocked}", file=sys.stderr)
        return 2

    if args.data_only and plan.method == "files":
        print(f"\nOnly the data of {item.name} will be deleted. The app stays installed.")
    elif item.tab == "leftovers":
        print(f"\nThe leftover {item.name} shortcut will be removed. The program it pointed to is not touched.")
    else:
        print(f"\n{item.name} ({SOURCE_LABELS[item.source]}) will be uninstalled.")
    for related in plan.also_removes:
        print(f"  also removed (needs it): {related.name}")
    for related in plan.cleanup:
        print(f"  also removed (now unused): {related.name}")
    for f in plan.files:
        mark = "x" if f.path in plan.selected else " "
        print(f"  [{mark}] {f.confidence:<7} {f.path}  ({human_size(f.size)}) - {f.reason}")
    for step in plan.steps:
        print(f"  will run: {uninstall.describe_command(step)}")
    print(f"Disk space freed: {human_size(plan.freed)}")
    for warning in plan.warnings:
        print(f"Note: {warning}")

    if args.dry_run:
        return 0
    if not args.yes and input("\nContinue? [y/N] ").strip().lower() != "y":
        print("Cancelled. Nothing was changed.")
        return 1
    result = uninstall.execute(plan)
    print(result.message)
    if result.details:
        print(result.details, file=sys.stderr)
    if result.ok:
        cache.save(scan_all())  # keep the saved list in step with reality
    return 0 if result.ok else 1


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

    p_un = sub.add_parser("uninstall", help="uninstall one item (shows the plan and asks first)")
    p_un.add_argument("id", help="item id, package name or app name")
    p_un.add_argument("--delete-data", action="store_true", help="also delete settings and saved data (default: keep)")
    p_un.add_argument("--remove-unused", action="store_true", help="also remove libraries that become unused")
    p_un.add_argument("--include-guesses", action="store_true", help="tick guessed files too (manual apps)")
    p_un.add_argument("--data-only", action="store_true", help="keep the app installed and only delete its data (package apps)")
    p_un.add_argument("--dry-run", action="store_true", help="only show the plan")
    p_un.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    p_un.set_defaults(fn=_cmd_uninstall)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
