import json
import sys
from pathlib import Path

import typer

from .client import TabwsError, request
from .models import Tab

app = typer.Typer(no_args_is_help=True, help="Terminal browser workspace manager.")
HOST_NAME = "tabws"
EXTENSION_ID = "tabws@example.org"  # must match extension/manifest.json


@app.command()
def tabs() -> None:
    """List the tabs currently open in Firefox."""
    try:
        found = [Tab.model_validate(t) for t in request("list_tabs")["tabs"]]
    except TabwsError as error:
        typer.echo(f"Error: {error}", err=True)
        raise typer.Exit(1)
    window = None
    for tab in sorted(found, key=lambda t: (t.window_id, t.index)):
        if tab.window_id != window:
            window = tab.window_id
            typer.echo(f"Window {window}")
        flags = ("*" if tab.active else " ") + ("P" if tab.pinned else " ")
        # strip control characters: titles come from untrusted websites
        title = "".join(c for c in tab.title if c.isprintable())
        typer.echo(f"  {flags} {tab.index:>3}  {title}\n           {tab.url}")


@app.command("install-host")
def install_host() -> None:
    """Tell Firefox where the native messaging host is (Linux)."""
    host = Path(sys.executable).parent / "tabws-host"
    if not host.exists():
        typer.echo(f"Error: {host} not found. Run pip install first.", err=True)
        raise typer.Exit(1)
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
