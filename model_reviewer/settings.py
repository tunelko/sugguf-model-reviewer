"""The folders, and the single files, the person has added to the search. Next to them, hub.py keeps the official templates and
vocabularies that it has downloaded. The program writes nothing else without being asked for a name."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import NAME


def file() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / NAME / "folders.json"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / NAME.lower() / "folders.json"


def folders() -> list[str]:
    """What has been added, in order. Without a file, or with one that is not a list of texts, there are none."""
    try:
        rows = json.loads(file().read_text("utf-8"))
    except (OSError, ValueError):
        return []
    return [row for row in rows if isinstance(row, str)] if isinstance(rows, list) else []


def save(rows: list[str]) -> None:
    """The new list replaces the old one in one step, so that it is never left half written."""
    path = file()
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", "utf-8")
    os.replace(new, path)
