"""Workspace rules. Knows nothing about Firefox or the command line."""
import re
from datetime import datetime, timezone

from . import db
from .models import Tab


class WorkspaceError(Exception):
    pass


def save(conn, name: str, tabs: list[Tab], force: bool = False) -> int:
    """Save the tabs under this name and return how many were saved."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name):
        raise WorkspaceError("Use letters, digits, '.', '_' or '-' (max 64).")
    if db.exists(conn, name) and not force:
        raise WorkspaceError(f"'{name}' already exists. Use --force to replace it.")

    public = [t for t in tabs if not t.incognito]  # never store private tabs
    if not public:
        raise WorkspaceError("There are no tabs to save.")

    # Firefox window ids change between sessions, so store 0, 1, 2...
    numbers = {w: n for n, w in enumerate(sorted({t.window_id for t in public}))}
    renumbered = [t.model_copy(update={"window_id": numbers[t.window_id]})
                  for t in public]

    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.write_workspace(conn, name, created, renumbered)
    return len(renumbered)
