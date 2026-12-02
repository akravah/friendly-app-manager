"""Data model shared by every backend, the cache, the CLI and the GUI."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

# The four top-level tabs, in display order.
TABS = ("apps", "cli", "libraries", "system", "leftovers")

TAB_TITLES = {
    "apps": "Apps",
    "cli": "Command-line tools",
    "libraries": "Libraries",
    "system": "System",
    "leftovers": "Leftover shortcuts",
}

# Search looks here unless asked otherwise. A leftover shortcut is not an app, so it must not turn up next to the real one.
DEFAULT_SEARCH_TABS = tuple(t for t in TABS if t != "leftovers")

# Where an item came from. Shown to the user as a small badge.
SOURCE_LABELS = {
    "apt": "Software package",
    "rpm": "Software package",
    "pacman": "Software package",
    "flatpak": "Flatpak",
    "snap": "Snap",
    "appimage": "AppImage",
    "manual": "Manual install",
}


# Sources that are the system's own package manager (as opposed to Flatpak, Snap, AppImage, manual installs).
NATIVE_SOURCES = ("apt", "rpm", "pacman")


@dataclass
class Item:
    id: str  # unique and stable, e.g. "apt:firefox-esr", "flatpak:org.telegram.desktop/stable"
    name: str  # what the user expects to see ("Firefox"), not the package name
    tab: str  # one of TABS
    source: str  # one of SOURCE_LABELS
    summary: str = ""
    package: str = ""  # raw package / app id, for power users
    version: str = ""
    size: int = 0  # bytes, 0 = unknown
    icon: str = ""  # icon theme name or absolute file path
    desktop_file: str = ""
    location: str = ""  # best known install path, "" = unknown
    used_by: list[str] = field(default_factory=list)  # friendly names of apps that need this
    unused: bool = False  # True only when the package manager itself says nothing needs it
    extra: dict = field(default_factory=dict)

    @property
    def data_size(self) -> int:
        """Bytes the app keeps in the home folder (settings, downloaded libraries); 0 = none or not measured yet."""
        return sum(d.get("size", 0) for d in self.extra.get("data", []))

    @property
    def total_size(self) -> int:
        """What the user would think of as the app's size: the program plus its data."""
        return self.size + self.data_size

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Item":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


def human_size(num_bytes: int) -> str:
    if not num_bytes:
        return "unknown size"
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{size:.1f} GB"
