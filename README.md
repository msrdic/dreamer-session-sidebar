# Session Sidebar

A [Dreamer](https://github.com/probablyrobot/dreamer) app: every host and
every tmux window in a sidebar on the left. Each window has its own colour
and says what it is doing. Click one to go there.

![The sidebar](docs/session-sidebar.png)

| Indicator | Means |
| --- | --- |
| Blue, turning | **Working**: an agent or a program in the window is drawing |
| Orange, beating | **Waiting for you**: an agent finished its turn or said something, or a program ended and left its shell (**finished**) |
| Red, beating | **Asks permission**: an agent waits for your approval |
| Hollow | Idle |

The words beside each dot say the same thing, so the colours are never the
only signal. A window stops asking for you once you have been in it.

- **Click** a window to go there; it also selects the pane that needs you.
- **☆** pins a window to the top; **★** unpins it. The keyboard works
  too: ↑/↓, Enter, and `p` to pin.
- **Right-click** a window to pick its colour, move a pin up or down, or
  go back to the default colour.

Pins and colours are kept in the app's own browser storage, so they
survive restarts. A window is known by its session's and its own name.

## Install

```sh
git clone git@github.com:msrdic/dreamer-session-sidebar.git
dream app install dreamer-session-sidebar/session-sidebar
```

Then pin it on the left of every window, the open ones included, in
`~/.config/dreamer/dreamer.yaml`:

```yaml
pinned:
  - app: msrdic.session-sidebar
    side: left
    size: 34          # columns
    existing: true
```

To remove it, delete those lines: the pin's panes close.

## How it works

`session-sidebar/` is a Dreamer process app. A pinned app's page has no
bridge to Dreamer (`window.dreamer`), so `sidebar.py` (standard-library
Python) serves `web/` on `127.0.0.1:47631` and makes the page's calls as
this app, under its grant: `tmux.topology`, `terminal.list`,
`agents.notifications` and `hosts.list` to read, and `actions.submit` to
select a window or pane, nothing else. It answers only requests addressed
to `127.0.0.1:47631` that come from its own page.

- **Working** means a program other than the shell drew within the last
  3 s (`quiet_ms` from `terminal.list`).
- **Waiting for you** and **asks permission** come from Dreamer's agent
  notifications. For Claude Code, write its hooks once:
  `dream agents hooks --write ~/.claude/settings.json`.
- **Finished** means a pane's program went back to its shell while you
  were elsewhere.

## Limits

- **Hosts show their connection state only.** A web page cannot read a
  remote host's sessions: `hosts.call` answers in Protobuf.
- **Seen means shown.** A window counts as seen while it is its session's
  active window. With several Dreamer windows on several sessions, each
  session's active window counts as seen.
- **The colours are Tokyo Night's.** A page cannot read Dreamer's theme.

## Development

```sh
node --test tests/model.test.mjs                        # what each window shows
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover tests   # what sidebar.py forwards
dream app check session-sidebar && dream app test session-sidebar
dream app install session-sidebar                       # after bumping version in app.toml
```
