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

Every command has a short form: `tabws -a NAME` is `tabws attach NAME`.

| Short | Command | What it does |
|---|---|---|
| `-t` | `tabs` | List the open tabs |
| `-s NAME` | `save NAME [-u]` | Save the open tabs; `-u` updates an existing workspace after a y/N prompt |
| `-l` | `ls` | List saved workspaces |
| `-i NAME` | `info NAME` | Show a workspace's tabs |
| `-a NAME` | `attach NAME [-n] [-R] [--dry-run]` | Restore a workspace. Default: in the current window. `-n`: in new windows. `-R`: afterwards close every other open tab. `--dry-run`: show what would happen |
| `-c NAME` | `close NAME [--dry-run]` | Close the open tabs that belong to the workspace |
| `-r NAME` | `rm NAME [-y]` | Delete the saved copy (open tabs are untouched) |
| | `install-host` / `uninstall-host` | Register or unregister the host with Firefox |

`tabws --help` lists the commands and a table of the short forms.

## Decisions

| Decision | Reason |
|---|---|
| Unix socket between CLI and host | The CLI cannot launch or attach to the host |
| Manifest V2 | A persistent background script keeps the connection simple |
| No async code | One user, one request at a time |
| `save` needs `-u` to replace, with a y/N prompt | Prevents accidental overwrites |
| `close` needs the workspace tag **and** a matching URL | Never closes tabs the user navigated elsewhere |
| Tabs are tagged on `save` and `attach` (`sessions.setTabValue`) | Tab ids do not survive a browser restart |
| Short forms are rewritten to commands in `main()` (`-a` becomes `attach`) | Linux-style short flags without changing the command structure |
| Replace is `-R` (capital), so `-r` can mean `rm` | `tabws -a NAME -r` fails instead of doing something drastic |
| `attach` opens in the current window; `-n` opens new windows | Restoring into the window you are working in is the common case |
| `attach -R` closes all other tabs in all normal windows, with no prompt | Chosen for speed; `--dry-run` is the safety net |
| `-R` closes only the tabs that were open before `attach` started, after the new ones are open | Firefox never ends up with zero tabs, and new tabs are never closed |
| `attach` starts Firefox if it is not running, and waits up to 30 s for the extension | Needs a permanently installed extension to work |
| `file:` tabs are opened through the `firefox` command | Firefox forbids extensions from opening `file:` URLs |
| Background tabs are restored unloaded (discarded) | Saves memory; they load when clicked |
| Private tabs are never saved or restored into | Keeps private browsing off disk |
| Window numbers are renumbered 0, 1, 2... when saved | Firefox window ids change between sessions |
| Page titles and URLs are printed as plain text | A website must not be able to style or garble the terminal |
| Saved data has a format version (`FORMAT_VERSION`) | Future versions can change the format without breaking old snapshots |

## Known limitations

- Restoring URLs does not restore form input, scroll position or history.
- Extensions cannot open `file:` URLs, so `attach` opens them through the `firefox` command:
  they land in the last active window, after the other tabs, unpinned and loaded.
  They may open in the wrong profile if several Firefox profiles are in use.
- `about:` pages other than `about:blank` and `about:newtab` cannot be reopened; `attach` lists them as skipped.
- Private windows are hidden from the extension unless allowed, so `attach -R` never closes them.
- Host-to-extension messages are limited to 1 MB (the host refuses larger workspaces).
- One Firefox profile at a time.
- Firefox installed as a Snap or Flatpak usually cannot start the host.
- Tabs opened before tagging existed are not tagged, so `close` ignores them until the next `save -u`.
- Automatic Firefox start does not work while the extension is loaded temporarily.
- Linux only for now.

## Progress

### Phase 1: basic communication
- [x] Extension, native messaging host, `tabs`, `install-host`
- [x] Framing tests; `pytest` passes; verified with real Firefox

### Phase 2: saving workspaces
- [x] SQLite storage with a versioned format
- [x] `save`, `ls`, `info`; verified with real Firefox

### Phase 3: closing and restoring
- [x] `rm`, `attach`, `close` (with `--dry-run`); verified with real Firefox

### Polish and workflow
- [x] `save -u` with a confirmation prompt (replaced `--force`)
- [x] `rich` tables and status messages for every command
- [x] `file:` tabs restored through the `firefox` command
- [x] `attach` defaults to the current window; `-n`, `-R`, `--dry-run` written
- [ ] `attach -n`, `-R`, `--dry-run` and automatic Firefox start verified with real Firefox
- [x] `uninstall-host` written
- [ ] `uninstall-host` verified with real Firefox

### Phase 4: advanced (shelved)
- Tab groups were implemented (Firefox 139+ API) and then dropped: not needed for personal use. It can be revisited later.
- Ideas, undecided: clearer error messages, automatic snapshots.

### Next: permanent extension
- [x] Real add-on id and `data_collection_permissions` added to `manifest.json` and `cli.py`
- [x] Submitted to addons.mozilla.org for self-distribution
- [ ] Download the signed `.xpi`
- [ ] Install the signed `.xpi` so it survives Firefox restarts
- [ ] Then test automatic Firefox start

### Phase 5: open-source release
- [ ] README, install guide (Arch and other distros), contribution guide, license
- [ ] Packaging (`pipx` install from Git; maybe an AUR package)
