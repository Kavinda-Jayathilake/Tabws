# tabws design notes

Terminal-first browser workspace manager: Python CLI + Firefox extension.

## Architecture

    tabws (CLI) <-Unix socket-> tabws-host <-stdin/stdout-> extension <-> Firefox

- Firefox starts the host when the extension calls `connectNative("tabws")`.
- Both links use a 4-byte length (native byte order) followed by UTF-8 JSON.
- Host manifest: `~/.mozilla/native-messaging-hosts/tabws.json`.

## Decisions

| Decision | Reason |
|---|---|
| Unix socket between CLI and host | The CLI cannot launch or attach to the host |
| Manifest V2 | Persistent background script keeps the connection simple |
| No async code | One user, one request at a time |
| `save` needs `--force` to replace | Prevents accidental overwrites |
| `attach` opens new windows unless `-o` is given | Avoids disturbing the current window |
| `close` needs a tag and a matching URL | Never closes tabs the user navigated elsewhere |
| Private tabs are never saved | Keeps private browsing off disk |

## Known limitations

- Tab IDs do not survive a browser restart.
- Extensions cannot reopen most `about:` pages or `file:` URLs.
- Restoring URLs does not restore form input, scroll position or history.
- Private windows are hidden unless the extension is allowed in them.
- Host-to-extension messages are limited to 1 MB.
- One Firefox profile at a time.

## Open questions

- None. `close` will close a tab only if it has the workspace's tag
  (`browser.sessions.setTabValue`) and its URL is in the snapshot.

## Progress

### Phase 1: basic communication
- [x] Extension, native messaging host, `tabws tabs`, `install-host`
- [x] Framing tests written
- [x] `pytest` passes
- [x] `tabws tabs` verified with real Firefox

### Phase 2: saving workspaces
- [x] SQLite storage with a versioned format
- [x] `save`, `ls`, `info` written
- [x] Phase 2 verified with real Firefox

### Phase 3: closing and restoring
- [x] `rm`, `attach` written
- [X] `rm`, `attach` verified with real Firefox
- [x] `close` (with `--dry-run`) written
- [X] `close` verified with real Firefox
- [x] `attach -o` (existing window) written

### Phase 4: advanced
- [ ] Multiple windows, pinned tabs, tab groups, better errors

### Phase 5: open-source release
- [ ] README, install guide, contribution guide, license
