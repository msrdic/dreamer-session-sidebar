# Session Sidebar

A [Dreamer](https://github.com/probablyrobot/dreamer) app: every host and
every tmux window in a sidebar on the left. What needs you is listed first,
everything else below it; each window has its own colour and says what it
is doing. Click one to go there.

![The sidebar](docs/session-sidebar.png)

| Indicator | Means |
| --- | --- |
| Red, beating | **Asks you** / **asks permission**: an agent shows a question, a form or a permission prompt. Listed under *Needs you* |
| Orange, beating | **Done**: an agent finished its turn while you were elsewhere; **finished**: a program ended and left its shell. Listed under *Needs you* until you go there |
| Blue, turning | **Working**: an agent is working, or a program is printing |
| Hollow | Idle |

The words beside each dot say the same thing, so the colours are never the
only signal.

- **Needs you** comes first: agents asking, then finished work, the one
  that has waited longest first. Then your **pinned** windows, then the rest
  by host and session. A pinned window that needs you is under Needs you
  (still with its ★) until you have seen it, then back under Pinned.
- **Click** a window to go there, ready to type: the keys go to the pane
  that needs you, else to the window's active pane, or its agent when the
  active pane is an app (this sidebar, a viewer).
- **☆** pins a window; **★** unpins it. The keyboard works too: ↑/↓,
  Enter, and `p` to pin.
- **Right-click** a window to pick its colour, move a pin up or down, or
  go back to the default colour.

Pins and colours are kept by the app's program, in
`~/.config/dreamer/app-settings/msrdic.session-sidebar/prefs.json`, so every
window's sidebar shows the same ones, and they survive restarts. A window
is known by its session's and its own name: renaming a window unpins it.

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

**Its column.** The sidebar keeps itself 34 columns wide in every window,
also after the window is resized (Dreamer stops doing that for a pin you
moved). Another pin on the left, such as the
[Agent Relay](https://github.com/msrdic/dreamer-agent-relay), is moved below
it, 12 rows high, in new windows too. A zoomed window, a window too small,
and a sidebar you moved away from the left edge are left alone. To change
the sizes, change `SIDEBAR_COLUMNS` and `BELOW_ROWS` in `layout.py`: a
sidebar you resize by hand is put back.

**After an update that asks for more** (a new entry in `capabilities`),
start the pin anew: Dreamer starts a pinned app's instance again with the
grant it was first given, so a new method is refused ("not in this
connection's grant") until then.

```sh
dream app stop pin.msrdic-session-sidebar
for w in $(tmux list-windows -a -F '#{window_id}'); do
  dream pin show msrdic-session-sidebar --window $w
done
```

**Why a window says what it says**: every change of a window's state is
logged with the screen behind it, in
`~/.config/dreamer/app-settings/msrdic.session-sidebar/changes.jsonl` (at
most 1 MB).

## How it works

`session-sidebar/` is a Dreamer process app. A pinned app's page has no
bridge to Dreamer (`window.dreamer`), so `sidebar.py` (standard-library
Python) does the work and serves `web/` on `127.0.0.1:47631`, with the
state at `/state`. It answers only requests addressed to that address
that come from its own page, and of Dreamer's actions only ever selects a
window or a pane.

Twice a second it looks at every pane (`states.py`), the way
[herdr](https://github.com/herdrdev/herdr) does:

- **An agent's state comes from its screen** (`terminal.read`), not from
  how recently it printed. Claude Code shows "esc to interrupt" under its
  prompt box while it works, a menu with "enter to select · esc to cancel"
  or "Do you want to proceed?" when it needs you, and its empty `❯` prompt
  when it waits; its title starts with a spinner while it works. Codex shows
  a timer with "esc to interrupt", or "Allow command?". Only the parts of
  the screen where these appear are read, so words in your prompt or in the
  output do not count.
- **One read showing no work is not enough** to call a working agent
  idle, unless the screen shows it waiting: it may be between steps.
- **Seen.** When an agent's work ends, or a program exits, while its window
  is not the one shown, it is *done* until you go there. Work that ends in
  front of you is just idle.
- **Other programs** are working while they print (within the last 3 s),
  and *finished* when they exit back to the shell.
- The window shows its most pressing pane: asks you, then done, then
  working, then idle.
- **The folder** under a window's name is the one its active pane's program
  reports to Dreamer. Claude Code reports none, and Dreamer forgets folders
  when it restarts, so without one the sidebar asks the system for the
  folder of the pane's process (`lsof`, at most every 10 s a pane).

## Limits

- **Hosts show their connection state only.** A web page cannot read a
  remote host's sessions: `hosts.call` answers in Protobuf.
- **Seen means shown.** A window counts as seen while it is its session's
  active window, also when Dreamer is not in front. With several Dreamer
  windows on several sessions, each session's active window counts as seen.
- **Claude Code and Codex are read from their screens.** Other agents (pi,
  opencode, gemini) are judged by their output, like any program.
- **The colours follow Dreamer's theme.** A page cannot read the theme,
  so `dreamer_theme.py` reads the swatch `dream themes` shows for the theme
  in force, every 5 seconds: its background, foreground and eight colours.
  The page is painted from them; a theme change shows within seconds. The
  shades in between are worked out, not the theme's own chrome colours.
  The same file is in Grunt and the 3D Model Viewer: keep them the same.
- **The text follows the terminal's size.** Cmd-= and Cmd-- change the
  terminal font, and the sidebar's text with it: the pane is a number of
  characters wide, so the page's width says the font size (JetBrains Mono,
  the default font, is 0.6 of its size wide; another font is a little off).

## Development

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover tests   # states and helpers
dream app check session-sidebar && dream app test session-sidebar
dream app install session-sidebar                       # after bumping version in app.toml
```
