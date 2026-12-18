"""SQLite storage. All SQL lives in this file."""
import os
import sqlite3
from pathlib import Path

from .models import Tab

FORMAT_VERSION = 1  # bump when the saved data changes shape

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
    name           TEXT PRIMARY KEY,
    created_at     TEXT NOT NULL,
    format_version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tabs (
    workspace  TEXT NOT NULL REFERENCES workspaces(name) ON DELETE CASCADE,
    window     INTEGER NOT NULL,
    position   INTEGER NOT NULL,
    url        TEXT NOT NULL,
    title      TEXT NOT NULL,
    active     INTEGER NOT NULL,
    pinned     INTEGER NOT NULL,
    group_name TEXT,  -- filled in Phase 4
    PRIMARY KEY (workspace, window, position)
);
"""


def default_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "tabws" / "tabws.db"


def connect(path: Path) -> sqlite3.Connection:
    # Saved URLs are private: create the folder for this user only.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")  # off by default in SQLite
    conn.executescript(SCHEMA)
    return conn


def exists(conn: sqlite3.Connection, name: str) -> bool:
    query = "SELECT 1 FROM workspaces WHERE name = ?"
    return conn.execute(query, (name,)).fetchone() is not None


def write_workspace(conn, name: str, created_at: str, tabs: list[Tab]) -> None:
    with conn:  # one transaction: all of it is saved, or none of it
        conn.execute("DELETE FROM workspaces WHERE name = ?", (name,))
        conn.execute("INSERT INTO workspaces VALUES (?, ?, ?)",
                     (name, created_at, FORMAT_VERSION))
        conn.executemany(
            "INSERT INTO tabs (workspace, window, position, url, title, active, pinned)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(name, t.window_id, t.index, t.url, t.title, t.active, t.pinned)
             for t in tabs],
        )


def list_workspaces(conn) -> list[tuple[str, str, int, int]]:
    """Rows of (name, created_at, window count, tab count)."""
    return conn.execute(
        "SELECT w.name, w.created_at, COUNT(DISTINCT t.window), COUNT(t.url)"
        " FROM workspaces w LEFT JOIN tabs t ON t.workspace = w.name"
        " GROUP BY w.name ORDER BY w.name"
    ).fetchall()


def delete_workspace(conn, name: str) -> None:
    with conn:  # its tabs go too (ON DELETE CASCADE)
        conn.execute("DELETE FROM workspaces WHERE name = ?", (name,))


def read_tabs(conn, name: str) -> list[Tab]:
    rows = conn.execute(
        "SELECT window, position, url, title, active, pinned FROM tabs"
        " WHERE workspace = ? ORDER BY window, position", (name,))
    return [Tab(window_id=w, index=i, url=u, title=t, active=a, pinned=p)
            for w, i, u, t, a, p in rows]
