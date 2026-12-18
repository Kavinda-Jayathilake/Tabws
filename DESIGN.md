# tabws design notes

Terminal-first browser workspace manager: a Python CLI plus a Firefox extension.
Save the open tabs under a name, close them, and bring them back later.

## Architecture

    tabws (CLI) <-Unix socket-> tabws-host <-stdin/stdout-> extension <-> Firefox

- The CLI cannot talk to the extension directly. Firefox starts the host when the
  extension calls `connectNative("tabws")`, and the CLI reaches the host over a socket.
- The host runs only while Firefox runs. There is no system service.
- Both links use a 4-byte length (native byte order) followed by UTF-8 JSON.
- The socket lives in `$XDG_RUNTIME_DIR/tabws.sock` and is only readable by this user.
- Host manifest: `~/.mozilla/native-messaging-hosts/tabws.json`
  (written by `tabws install-host`, removed by `tabws uninstall-host`).
- Data: SQLite at `~/.local/share/tabws/tabws.db` (or `$XDG_DATA_HOME`).

## Project layout

    src/tabws/
      cli.py        commands and terminal output (Typer + rich)
      client.py     CLI side of the socket
      host.py       native messaging host (relays requests to the extension)
      protocol.py   message framing shared by host and client
      manager.py    workspace rules (no Firefox, no terminal code)
      db.py         all SQL
      models.py     Tab (pydantic)
    extension/
      manifest.json, background.js
    tests/

## Commands

| Command | What it does |
|---|---|
| `tabs` | List the open tabs |
| `save NAME [-u]` | Save the open tabs; `-u` updates an existing workspace after a y/N prompt |
| `ls` | List saved workspaces |
| `info NAME` | Show a workspace's tabs |
| `attach NAME [-o]` | Restore in new windows, or `-o` in an existing window |
| `close NAME [--dry-run]` | Close the open tabs that belong to the workspace |
| `rm NAME [-y]` | Delete the saved copy (open tabs are untouched) |
| `install-host` / `uninstall-host` | Register or unregister the host with Firefox |

## Decisions

| Decision | Reason |
|---|---|
| Unix socket between CLI and host | The CLI cannot launch or attach to the host |
| Manifest V2 | A persistent background script keeps the connection simple |
| No async code | One user, one request at a time |
| `save` needs `-u` to replace, with a y/N prompt | Prevents accidental overwrites |
| `close` needs the workspace tag **and** a matching URL | Never closes tabs the user navigated elsewhere |
| Tabs are tagged on `save` and `attach` (`sessions.setTabValue`) | Tab ids do not survive a browser restart |
| `attach` opens new windows unless `-o` is given | Does not disturb the current window |
| Background tabs are restored unloaded (discarded) | Saves memory; they load when clicked |
| Private tabs are never saved or restored into | Keeps private browsing off disk |
| Window numbers are renumbered 0, 1, 2... when saved | Firefox window ids change between sessions |
| Page titles and URLs are printed as plain text | A website must not be able to style or garble the terminal |
| Saved data has a format version (`FORMAT_VERSION`) | Future versions can change the format without breaking old snapshots |

## Known limitations

- Restoring URLs does not restore form input, scroll position or history.
- Extensions cannot reopen most `about:` pages or `file:` URLs; `attach` lists them as skipped.
- Private windows are hidden from the extension unless allowed.
- Host-to-extension messages are limited to 1 MB (the host refuses larger workspaces).
- One Firefox profile at a time.
- Firefox installed as a Snap or Flatpak usually cannot start the host.
- Tabs opened before tagging existed are not tagged, so `close` ignores them until the next `save -u`.
- Linux only for now.

## Progress

### Phase 1: basic communication
- [x] Extension, native messaging host, `tabs`, `install-host`
- [x] Framing tests; `pytest` passes; verified with real Firefox

### Phase 2: saving workspaces
- [x] SQLite storage with a versioned format
- [x] `save`, `ls`, `info`; verified with real Firefox

### Phase 3: closing and restoring
- [x] `rm`, `attach`, `close` (with `--dry-run`), `attach -o`; verified with real Firefox

### Polish
- [x] `save -u` with a confirmation prompt (replaced `--force`)
- [x] `rich` tables and status messages for every command
- [x] `uninstall-host` written
- [ ] `uninstall-host` verified with real Firefox

### Phase 4: advanced (shelved)
- Tab groups were implemented (Firefox 139+ API) and then dropped: not needed for personal use. It can be revisited later.
- Ideas, undecided: clearer error messages, automatic snapshots.

### Next: permanent extension
- [ ] Choose a real add-on id and replace `tabws@example.org` in `manifest.json` and `cli.py`
- [ ] Sign the extension as unlisted on addons.mozilla.org (or use Developer Edition for personal use)
- [ ] Install the signed `.xpi` so it survives Firefox restarts

### Phase 5: open-source release
- [ ] README, install guide (Arch and other distros), contribution guide, license
- [ ] Packaging (`pipx` install from Git; maybe an AUR package)
