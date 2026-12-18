import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

import typer

from . import db, manager
from .client import TabwsError, request
from .models import Tab

app = typer.Typer(no_args_is_help=True, help="Terminal browser workspace manager.")
HOST_NAME = "tabws"
EXTENSION_ID = "tabws@example.org"  # must match extension/manifest.json


def fail(message: str):
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(1)


def clean(text: str) -> str:
    # titles and URLs come from websites: drop terminal control characters
    return "".join(c for c in text if c.isprintable())


def browser_tabs() -> list[Tab]:
    try:
        return [Tab.model_validate(t) for t in request("list_tabs")["tabs"]]
    except TabwsError as error:
        fail(str(error))


def print_tabs(found: list[Tab]) -> None:
    window = None
    for tab in sorted(found, key=lambda t: (t.window_id, t.index)):
        if tab.window_id != window:
            window = tab.window_id
            typer.echo(f"Window {window}")
        flags = ("*" if tab.active else " ") + ("P" if tab.pinned else " ")
        typer.echo(f"  {flags} {tab.index:>3}  {clean(tab.title)}\n           {clean(tab.url)}")


def local_time(stamp: str) -> str:
    return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")


@app.command()
def tabs() -> None:
    """List the tabs currently open in Firefox."""
    print_tabs(browser_tabs())


@app.command()
def save(name: str, force: bool = typer.Option(False, "--force", "-f",
         help="Replace an existing workspace.")) -> None:
    """Save the open tabs as a workspace."""
    found = browser_tabs()
    try:
        with closing(db.connect(db.default_path())) as conn:
            count = manager.save(conn, name, found, force)
    except (manager.WorkspaceError, sqlite3.Error) as error:
        fail(str(error))
    typer.echo(f"Saved {count} tabs to '{name}'.")
    ids = [t.id for t in found if t.id is not None and not t.incognito]
    try:
        request("tag", workspace=name, tabIds=ids)
    except TabwsError as error:
        typer.echo(f"Warning: saved, but could not tag tabs: {error}", err=True)


@app.command("ls")
def list_command() -> None:
    """List saved workspaces."""
    with closing(db.connect(db.default_path())) as conn:
        rows = db.list_workspaces(conn)
    if not rows:
        typer.echo("No saved workspaces.")
    for name, created, windows, count in rows:
        typer.echo(f"{name}: {count} tabs, {windows} window(s), saved {local_time(created)}")


@app.command()
def info(name: str) -> None:
    """Show the tabs in a saved workspace."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        print_tabs(db.read_tabs(conn, name))


@app.command()
def attach(name: str, existing: bool = typer.Option(False, "--existing", "-o",
           help="Open tabs in an existing window instead of new windows.")) -> None:
    """Restore a saved workspace (in new windows by default)."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        saved = db.read_tabs(conn, name)
    try:
        reply = request("restore", workspace=name, existing=existing,
                        tabs=[t.model_dump(by_alias=True, exclude={"id"}) for t in saved])
    except TabwsError as error:
        fail(str(error))
    typer.echo(f"Opened {reply['opened']} of {len(saved)} tabs from '{name}'.")
    for url in reply["skipped"]:
        typer.echo(f"  skipped: {clean(url)}")


@app.command()
def close(name: str, dry_run: bool = typer.Option(False, "--dry-run",
          help="Show what would be closed without closing it.")) -> None:
    """Close the open tabs that belong to a saved workspace."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        urls = [t.url for t in db.read_tabs(conn, name)]
    try:
        reply = request("close", workspace=name, urls=urls, dryRun=dry_run)
    except TabwsError as error:
        fail(str(error))
    verb = "Would close" if dry_run else "Closed"
    typer.echo(f"{verb} {len(reply['closing'])} tabs from '{name}'.")
    if dry_run:
        for tab in reply["closing"]:
            typer.echo(f"  {clean(tab['title'])}\n    {clean(tab['url'])}")
    for tab in reply["kept"]:
        typer.echo(f"  kept (page changed): {clean(tab['url'])}")


@app.command()
def rm(name: str, yes: bool = typer.Option(False, "--yes", "-y",
       help="Do not ask for confirmation.")) -> None:
    """Delete a saved workspace. Open tabs are not touched."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        if not yes:
            typer.confirm(f"Delete '{name}'?", abort=True)
        db.delete_workspace(conn, name)
    typer.echo(f"Deleted '{name}'.")


@app.command("install-host")
def install_host() -> None:
    """Tell Firefox where the native messaging host is (Linux)."""
    host = Path(sys.executable).parent / "tabws-host"
    if not host.exists():
        fail(f"{host} not found. Run pip install first.")
    target = Path.home() / ".mozilla" / "native-messaging-hosts" / f"{HOST_NAME}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({
        "name": HOST_NAME,
        "description": "tabws native messaging host",
        "path": str(host),
        "type": "stdio",
        "allowed_extensions": [EXTENSION_ID],
    }, indent=2))
    typer.echo(f"Wrote {target}")
