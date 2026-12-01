#!/usr/bin/env python3
"""Health check for the wiki (see wiki/CLAUDE.md): frontmatter, sources, links, index, log.

    python3 scripts/wiki_lint.py        # prints problems, exits 1 if there are any
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIKI = ROOT / "wiki"
TYPES = {"concept", "package-manager", "gotcha", "decision"}
LINK = re.compile(r"\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)")
LOG_ENTRY = re.compile(r"^## \[\d{4}-\d{2}-\d{2}\] (ingest|query|lint) \| .+")


def frontmatter(text: str) -> dict[str, str] | None:
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not match:
        return None
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def check(root: Path = ROOT) -> list[str]:
    wiki = root / "wiki"
    problems: list[str] = []
    pages = sorted((wiki / "pages").glob("*.md"))
    index = (wiki / "index.md").read_text() if (wiki / "index.md").exists() else ""
    if not index:
        problems.append("wiki/index.md is missing")

    linked_from: dict[Path, set[Path]] = {p: set() for p in pages}
    for page in pages + [wiki / "index.md"]:
        if not page.exists():
            continue
        text = page.read_text()
        rel = page.relative_to(root)
        if page.parent.name == "pages":
            fields = frontmatter(text)
            if fields is None:
                problems.append(f"{rel}: no frontmatter")
            else:
                for key in ("title", "type", "sources", "updated"):
                    if not fields.get(key):
                        problems.append(f"{rel}: frontmatter is missing '{key}'")
                if fields.get("type") and fields["type"] not in TYPES:
                    problems.append(f"{rel}: type '{fields['type']}' is not one of {sorted(TYPES)}")
                if fields.get("updated") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["updated"]):
                    problems.append(f"{rel}: 'updated' is not YYYY-MM-DD")
                for source in re.findall(r"[^\[\],\s][^\[\],]*", fields.get("sources", "")):
                    if not (root / source.strip()).exists():
                        problems.append(f"{rel}: source '{source.strip()}' does not exist")
        for target in LINK.findall(text):
            if re.match(r"[a-z]+:", target):
                continue  # an external link
            resolved = (page.parent / target).resolve()
            if not resolved.exists():
                problems.append(f"{rel}: broken link '{target}'")
            elif resolved in linked_from and resolved != page.resolve():
                linked_from[resolved].add(page)

    for page in pages:
        if f"pages/{page.name}" not in index:
            problems.append(f"{page.relative_to(root)}: not listed in wiki/index.md")
        if not any(src != wiki / "index.md" for src in linked_from[page]):
            problems.append(f"{page.relative_to(root)}: orphan (no other page links to it)")

    log = wiki / "log.md"
    for number, line in enumerate(log.read_text().splitlines() if log.exists() else [], 1):
        if line.startswith("## [") and not LOG_ENTRY.match(line):
            problems.append(f"wiki/log.md:{number}: malformed entry '{line}'")
    return problems


if __name__ == "__main__":
    found = check()
    for problem in found:
        print(problem)
    print(f"{len(found)} problem(s)" if found else "wiki ok")
    sys.exit(1 if found else 0)
