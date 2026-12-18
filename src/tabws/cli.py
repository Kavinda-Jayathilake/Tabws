import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from . import db, manager
from .client import FirefoxNotReachable, TabwsError, request
from .models import Tab

EPILOG = """
**Short forms**: `tabws -a NAME` is the same as `tabws attach NAME`.

| Short | Command | Flags |
|---|---|---|
| `-t` | `tabs` | |
| `-s NAME` | `save NAME` | `-u` update an existing one |
| `-l` | `ls` | |
| `-i NAME` | `info NAME` | |
| `-a NAME` | `attach NAME` | `-n` new window, `-R` close all other tabs, `--dry-run` |
| `-c NAME` | `close NAME` | `--dry-run` |
| `-r NAME` | `rm NAME` | `-y` do not ask |

Run `tabws COMMAND --help` for details.
"""

SHORT = {"-t": "tabs", "-s": "save", "-l": "ls", "-i": "info",
         "-a": "attach", "-c": "close", "-r": "rm"}

app = typer.Typer(
    no_args_is_help=True,
    help="Terminal browser workspace manager.",
    epilog=EPILOG,
    rich_markup_mode="markdown",
)
HOST_NAME = "tabws"
EXTENSION_ID = "tabws@kavinda-jayathilake.github.io"  # must match extension/manifest.json
FIREFOX_NAMES = ("firefox", "firefox-developer-edition", "firefox-esr")
out = Console()
err = Console(stderr=True)


def fail(message: str):
    err.print(f"[bold red]Error:[/] {escape(message)}")
    raise typer.Exit(1)


def ok(message: str) -> None:
    out.print(f"[green]✔[/] {message}")


def warn(message: str) -> None:
    err.print(f"[yellow]![/] {message}")


def bold(name: str) -> str:
    return f"[bold]{escape(name)}[/]"  # names and titles must never act as markup


def count(n: int) -> str:
    return f"{n} tab" + ("" if n == 1 else "s")


def clean(text: str) -> str:
    # titles and URLs come from websites: drop terminal control characters
    return "".join(c for c in text if c.isprintable())


def browser_tabs() -> list[Tab]:
    try:
        return [Tab.model_validate(t) for t in request("list_tabs")["tabs"]]
    except TabwsError as error:
        fail(str(error))


def find_firefox() -> str | None:
    return next(filter(None, map(shutil.which, FIREFOX_NAMES)), None)


def firefox_running() -> bool:
    pgrep = shutil.which("pgrep")
    if pgrep is None:
        return False
    pattern = "firefox|firefox-bin|firefox-esr"
    return subprocess.run([pgrep, "-u", str(os.getuid()), "-x", pattern],
                          capture_output=True).returncode == 0


def tabs_or_start_firefox() -> list[Tab]:
    """The open tabs. If Firefox is not running, start it and wait for the extension."""
    def fetch() -> list[Tab]:
        return [Tab.model_validate(t) for t in request("list_tabs")["tabs"]]

    try:
        return fetch()
    except FirefoxNotReachable as error:
        if firefox_running():  # running, so the extension is the problem
            fail(str(error))
    except TabwsError as error:
        fail(str(error))
    firefox = find_firefox()
    if firefox is None:
        fail("Firefox is not running and the firefox command was not found.")
    subprocess.Popen([firefox], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    with out.status("Starting Firefox..."):
        for _ in range(60):  # up to 30 seconds
            time.sleep(0.5)
            try:
                return fetch()
            except FirefoxNotReachable:
                continue
            except TabwsError as error:
                fail(str(error))
    fail("Firefox started, but the tabws extension did not connect. "
         "Is the extension installed permanently?")


def open_files(name: str, urls: list[str]) -> list[str]:
    """Open file: URLs with the firefox command, because Firefox forbids extensions
    from opening them. Returns the URLs that could not be opened."""
    firefox = find_firefox()
    if firefox is None:
        return urls
    try:
        before = {tab["id"] for tab in request("list_tabs")["tabs"]}
    except TabwsError:
        before = set()
    failed = []
    for url in urls:  # callers only pass URLs starting with "file:"
        try:
            subprocess.run([firefox, "--new-tab", url], check=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            failed.append(url)
    expected = len(urls) - len(failed)
    new: list[int] = []
    try:  # Firefox opens the tabs a moment later; tag them so that close finds them
        for _ in range(10 if expected else 0):
            time.sleep(0.3)
            new = [tab["id"] for tab in request("list_tabs")["tabs"]
                   if tab["id"] not in before and tab["url"].startswith("file:")]
            if len(new) >= expected:
                break
        if new:
            request("tag", workspace=name, tabIds=new)
    except TabwsError:
        warn("Opened the files, but could not tag them, so close will skip them.")
    return failed


def page_table(rows: list[tuple[str, str]], title: str | None = None) -> Table:
    """A table of (title, url) rows; Text objects keep page text from being parsed."""
    table = Table(title=title, title_justify="left", header_style="bold cyan")
    table.add_column("Title", no_wrap=True, overflow="ellipsis", max_width=50)
    table.add_column("URL", style="dim", no_wrap=True, overflow="ellipsis", max_width=60)
    for page_title, url in rows:
        table.add_row(Text(clean(page_title) or "(untitled)"), Text(clean(url)))
    return table


def print_tabs(found: list[Tab]) -> None:
    windows = sorted({t.window_id for t in found})
    for number, window_id in enumerate(windows, 1):
        table = Table(title=f"Window {number}", title_justify="left",
                      header_style="bold cyan")
        table.add_column("", min_width=1, no_wrap=True, style="green")
        table.add_column("#", min_width=2, no_wrap=True, justify="right", style="dim")
        table.add_column("Title", no_wrap=True, overflow="ellipsis", max_width=40)
        table.add_column("URL", style="dim", no_wrap=True, overflow="ellipsis", max_width=50)
        in_window = sorted((t for t in found if t.window_id == window_id),
                           key=lambda t: t.index)
        for tab in in_window:
            title = Text(clean(tab.title) or "(untitled)")
            if tab.pinned:
                title = Text("pinned ", style="yellow") + title
            table.add_row("▶" if tab.active else "", str(tab.index + 1), title,
                          Text(clean(tab.url)), style="bold" if tab.active else None)
        out.print(table)


def local_time(stamp: str) -> str:
    return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")


@app.command()
def tabs() -> None:
    """List the tabs currently open in Firefox (-t)."""
    found = browser_tabs()
    print_tabs(found)
    windows = len({t.window_id for t in found})
    out.print(f"[dim]{count(len(found))} in {windows} window(s). ▶ = active tab[/]")


@app.command()
def save(name: str, update: bool = typer.Option(False, "--update", "-u",
         help="Update an existing workspace with the open tabs.")) -> None:
    """Save the open tabs as a workspace (-s)."""
    found = browser_tabs()
    open_count = sum(not t.incognito for t in found)
    try:
        with closing(db.connect(db.default_path())) as conn:
            existed = db.exists(conn, name)
            if existed and not update:
                fail(f"'{name}' already exists. Use -u to update it with the open tabs.")
            if existed:
                typer.confirm(f"Update '{name}' with {count(open_count)} currently open?", abort=True)
            # the checks are done above, so manager.save may replace the old copy
            saved_count = manager.save(conn, name, found, force=True)
    except (manager.WorkspaceError, sqlite3.Error) as error:
        fail(str(error))
    ok(f"{'Updated' if existed else 'Saved'} {count(saved_count)} in {bold(name)}.")
    ids = [t.id for t in found if t.id is not None and not t.incognito]
    try:
        request("tag", workspace=name, tabIds=ids)
    except TabwsError as error:
        warn(f"Saved, but could not tag tabs: {escape(str(error))}")


@app.command("ls")
def list_command() -> None:
    """List saved workspaces (-l)."""
    with closing(db.connect(db.default_path())) as conn:
        rows = db.list_workspaces(conn)
    if not rows:
        out.print("[dim]No saved workspaces. Create one with:[/] tabws save <name>")
        return
    table = Table(title="Saved workspaces", header_style="bold cyan")
    table.add_column("Name", style="bold")
    table.add_column("Tabs", justify="right")
    table.add_column("Windows", justify="right")
    table.add_column("Saved", style="dim")
    for name, created, windows, total in rows:
        table.add_row(Text(name), str(total), str(windows), local_time(created))
    out.print(table)


@app.command()
def info(name: str) -> None:
    """Show the tabs in a saved workspace (-i)."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        _, created, windows, total = next(r for r in db.list_workspaces(conn) if r[0] == name)
        saved = db.read_tabs(conn, name)
    out.print(f"{bold(name)}  [dim]saved {local_time(created)} · "
              f"{count(total)} · {windows} window(s)[/]")
    print_tabs(saved)


@app.command()
def attach(
    name: str,
    new_window: bool = typer.Option(False, "--new-window", "-n",
                                    help="Open in new windows instead of your current window."),
    replace: bool = typer.Option(False, "--replace", "-R",
                                 help="Close every other open tab once the workspace is open."),
    dry_run: bool = typer.Option(False, "--dry-run",
                                 help="Show what would happen without doing it."),
) -> None:
    """Restore a saved workspace, in your current window by default (-a)."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        saved = db.read_tabs(conn, name)
    if dry_run:
        where = "in new windows" if new_window else "in your current window"
        out.print(f"[yellow]Would open[/] {count(len(saved))} from {bold(name)} {where} "
                  "[dim](dry run, nothing was changed)[/]")
        if replace:
            others = [t for t in browser_tabs() if not t.incognito]
            out.print(f"[yellow]Would close[/] {count(len(others))} currently open:")
            out.print(page_table([(t.title, t.url) for t in others]))
        return
    before = [t.id for t in tabs_or_start_firefox() if not t.incognito and t.id is not None]
    try:
        reply = request("restore", workspace=name, existing=not new_window,
                        tabs=[t.model_dump(by_alias=True, exclude={"id"}) for t in saved])
    except TabwsError as error:
        fail(str(error))
    files = [u for u in reply["skipped"] if u.startswith("file:")]
    skipped = [u for u in reply["skipped"] if u not in files]
    if files:
        failed = open_files(name, files)
        skipped += failed
        reply["opened"] += len(files) - len(failed)
    ok(f"Opened {reply['opened']} of {count(len(saved))} from {bold(name)}.")
    if skipped:
        warn("Firefox would not open these pages:")
        for url in skipped:
            err.print(f"    [dim]{escape(clean(url))}[/]")
    if replace:
        if reply["opened"] == 0:
            warn("Nothing was opened, so your other tabs were kept.")
            return
        try:
            closed = request("close_tabs", tabIds=before)["closed"]
        except TabwsError as error:
            fail(str(error))
        ok(f"Closed {count(closed)} that {'was' if closed == 1 else 'were'} already open.")


@app.command()
def close(name: str, dry_run: bool = typer.Option(False, "--dry-run",
          help="Show what would be closed without closing it.")) -> None:
    """Close the open tabs that belong to a saved workspace (-c)."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        urls = [t.url for t in db.read_tabs(conn, name)]
    try:
        reply = request("close", workspace=name, urls=urls, dryRun=dry_run)
    except TabwsError as error:
        fail(str(error))
    closing_tabs, kept = reply["closing"], reply["kept"]
    if not closing_tabs:
        out.print(f"[dim]Nothing to close for[/] {bold(name)}.")
    elif dry_run:
        out.print(f"[yellow]Would close[/] {count(len(closing_tabs))} from {bold(name)} "
                  "[dim](dry run, nothing was closed)[/]")
        out.print(page_table([(t["title"], t["url"]) for t in closing_tabs]))
    else:
        ok(f"Closed {count(len(closing_tabs))} from {bold(name)}.")
    if kept:
        warn(f"Kept {count(len(kept))} whose page changed since saving:")
        for tab in kept:
            err.print(f"    [dim]{escape(clean(tab['url']))}[/]")


@app.command()
def rm(name: str, yes: bool = typer.Option(False, "--yes", "-y",
       help="Do not ask for confirmation.")) -> None:
    """Delete a saved workspace; open tabs are not touched (-r)."""
    with closing(db.connect(db.default_path())) as conn:
        if not db.exists(conn, name):
            fail(f"No workspace named '{name}'.")
        if not yes:
            typer.confirm(f"Delete '{name}'?", abort=True)
        db.delete_workspace(conn, name)
    ok(f"Deleted {bold(name)}.")


def manifest_path() -> Path:
    return Path.home() / ".mozilla" / "native-messaging-hosts" / f"{HOST_NAME}.json"


@app.command("install-host")
def install_host() -> None:
    """Tell Firefox where the native messaging host is (Linux)."""
    host = Path(sys.executable).parent / "tabws-host"
    if not host.exists():
        fail(f"{host} not found. Run pip install first.")
    target = manifest_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({
        "name": HOST_NAME,
        "description": "tabws native messaging host",
        "path": str(host),
        "type": "stdio",
        "allowed_extensions": [EXTENSION_ID],
    }, indent=2))
    ok(f"Wrote {escape(str(target))}")


@app.command("uninstall-host")
def uninstall_host() -> None:
    """Remove the file that lets Firefox find the host. Saved workspaces are kept."""
    target = manifest_path()
    if not target.exists():
        out.print("[dim]Nothing to remove: the host is not installed.[/]")
        return
    target.unlink()
    ok(f"Removed {escape(str(target))}")
    out.print("[dim]Saved workspaces were kept in "
              f"{escape(str(db.default_path().parent))}. Remove the extension in Firefox too.[/]")


def main() -> None:
    """Entry point: `tabws -a NAME` means `tabws attach NAME`."""
    args = sys.argv[1:]
    if args and args[0] in SHORT:
        args[0] = SHORT[args[0]]
    app(args=args, prog_name="tabws")
