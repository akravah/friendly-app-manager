"""The inventory cache: lets the app show the last scan instantly while a fresh one runs."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .models import Item

SCHEMA = 1


@dataclass
class Inventory:
    items: list[Item] = field(default_factory=list)
    scanned_at: str = ""

    def counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.items:
            counts[item.tab] = counts.get(item.tab, 0) + 1
        return counts


def cache_path() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "friendly-app-manager" / "inventory.json"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def save(inv: Inventory, path: Path | None = None) -> None:
    path = path or cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": SCHEMA,
        "scanned_at": inv.scanned_at,
        "items": [i.to_dict() for i in inv.items],
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    tmp.replace(path)  # atomic: a crash never leaves a half-written cache


def load(path: Path | None = None) -> Inventory | None:
    path = path or cache_path()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema") != SCHEMA:
            return None
        return Inventory(
            items=[Item.from_dict(d) for d in payload["items"]],
            scanned_at=payload.get("scanned_at", ""),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None
