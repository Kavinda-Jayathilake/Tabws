# tabws

Save, close and restore your Firefox tabs from the terminal.

Think of it as tmux for your browser. If you have 20 tabs open for one project,
save them under a name, close them to free memory, and bring them all back later.

```console
$ tabws -s networking          # save the open tabs
$ tabws -c networking          # close them
$ tabws -a networking          # bring them back
```

## What it saves (and what it does not)

tabws saves each tab's **URL, title, position, window, pinned state and which tab was active**.
Restoring reopens the URLs. It does **not** restore a page's internal state:
form input, scroll position, history and logins inside a page are not saved.

Everything stays on your computer. There is no account, no server and no network access.

## Requirements

- Linux
- Python 3.10 or newer (check with `python3 --version`)
- Firefox installed from your distribution's package, Mozilla's own package or the tarball from mozilla.org.
  The **Snap** and **Flatpak** versions do not work, because they block the helper program.
  Ubuntu installs the Snap by default, so Ubuntu users should follow
  [Mozilla's instructions](https://support.mozilla.org/kb/install-firefox-linux) to install the regular version.

## Install

1. Install `pipx`, a tool that installs command-line programs in their own environment (skip this if you have it):

   | Distribution | Command |
   |---|---|
   | Arch Linux | `sudo pacman -S python-pipx` |
   | Debian, Ubuntu, Linux Mint | `sudo apt install pipx` |
   | Fedora | `sudo dnf install pipx` |
   | openSUSE | `sudo zypper install python3-pipx` |
   | Other | See the [pipx installation guide](https://pipx.pypa.io/stable/installation/) |

   Then run `pipx ensurepath` and open a new terminal, so that programs installed by pipx are found.

2. Install the command-line tool:

   ```bash
   pipx install git+https://github.com/Kavinda-Jayathilake/Tabws.git
   ```

3. Tell Firefox where the helper program is:

   ```bash
   tabws install-host
   ```

4. Install the Firefox extension. Download the `.xpi` file from the
   [Releases page](https://github.com/Kavinda-Jayathilake/Tabws/releases),
   then drag it into a Firefox window (or open `about:addons`, click the gear icon and choose
   **Install Add-on From File**).

5. Restart Firefox and check that it works:

   ```bash
   tabws -t
   ```

   You should see a table of your open tabs.

## Usage

Every command has a short form, so `tabws -a NAME` is the same as `tabws attach NAME`.

| Short | Command | What it does |
|---|---|---|
| `-t` | `tabs` | List the open tabs |
| `-s NAME` | `save NAME` | Save the open tabs as a workspace. Add `-u` to update an existing one |
| `-l` | `ls` | List saved workspaces |
| `-i NAME` | `info NAME` | Show the tabs in a workspace |
| `-a NAME` | `attach NAME` | Restore a workspace in your current window |
| `-c NAME` | `close NAME` | Close the open tabs that belong to a workspace |
| `-r NAME` | `rm NAME` | Delete a saved workspace (open tabs are not touched) |

Useful flags:

- `attach -n` opens the workspace in a new window.
- `attach -R` opens the workspace and then closes **every other open tab** in all normal windows.
- `attach --dry-run` and `close --dry-run` show what would happen without doing it. Use them before `-R`.
- `save -u` replaces an existing workspace after asking `y/N`.
- `rm -y` deletes without asking.

If Firefox is not running, `attach` starts it and waits for the extension.

### How `close` decides what to close

`save` and `attach` mark each tab with its workspace name. `close` only closes a tab if
it has that mark **and** its address is still one of the saved addresses.
A tab you have since navigated elsewhere stays open and is reported as `kept`.
Tabs that were open before you installed tabws are not marked, so run `tabws -s NAME -u` once to mark them.

### Example

```console
$ tabws -s networking
✔ Saved 12 tabs in networking.
$ tabws -l
 Name         Tabs  Windows  Saved
 networking     12        1  2026-12-18 10:42
$ tabws -c networking --dry-run
$ tabws -c networking
✔ Closed 12 tabs from networking.
$ tabws -a networking
✔ Opened 12 of 12 tabs from networking.
```

## Limitations

- Pages Firefox does not let extensions open (such as most `about:` pages) are skipped and listed.
- Local files (`file:///...`, for example a PDF from your disk) are opened through the `firefox` command instead.
  They appear in your most recently used window, after the other tabs, and are not pinned.
- Private windows are never saved and never closed.
- Background tabs are restored unloaded and load when you click them.
- One Firefox profile at a time.

## Privacy

Saved tabs are stored unencrypted in `~/.local/share/tabws/tabws.db` (or under `$XDG_DATA_HOME`).
They contain the addresses and titles of your pages, so treat that file like your browsing history.
The extension declares "browsing activity" because it passes your tab addresses to the local helper program.

## Troubleshooting

**`tabws: command not found`**
Run `pipx ensurepath` and open a new terminal.

**`Cannot reach Firefox`**
Firefox is closed, or the extension is not connected. Start Firefox and check
`about:addons` shows tabws as enabled. After `tabws install-host`, restart Firefox once.

**Nothing works with Firefox installed as a Snap or Flatpak**
Those versions run in a sandbox that blocks the helper program. Use a normal package.

**`attach` says Firefox started but the extension did not connect**
The extension is not installed permanently, or it is disabled.

## Uninstall

```bash
tabws uninstall-host
pipx uninstall tabws
rm -r ~/.local/share/tabws    # optional: deletes your saved workspaces
```

Then remove the extension in `about:addons`.

## How it works

```
tabws (CLI) <-- local socket --> tabws-host <-- Firefox Native Messaging --> extension
```

Firefox starts the helper (`tabws-host`) when the extension loads, and the command-line tool
talks to it over a socket only you can access. Nothing runs when Firefox is closed.
See [DESIGN.md](DESIGN.md) for the design decisions and the project's progress.

## Development

```bash
git clone https://github.com/Kavinda-Jayathilake/Tabws.git
cd Tabws
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
pytest
tabws install-host
```

To try extension changes, open `about:debugging#/runtime/this-firefox`, click
**Load Temporary Add-on** and choose `extension/manifest.json`. Temporary add-ons disappear
when Firefox restarts. Uninstall the signed extension first, or the two will conflict.

## License

[MIT](LICENSE)
