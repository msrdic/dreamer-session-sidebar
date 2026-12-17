"""The colours of Dreamer's theme in force, for an app's web page.

Dreamer does not tell a web page its theme, and its built-in themes are
compiled into the program. `dream themes` does show each theme's swatch in
true colour when it writes to a terminal: the background, the eight normal
colours, and the foreground. This reads the swatch of the theme marked `*`
(run under `script`, which gives `dream` a terminal), so a theme of your
own works as well as a built-in, and derives what a page needs from it.

The same file is in msrdic/dreamer-session-sidebar, msrdic/grunt and
msrdic/dreamer-3d-model-viewer: keep the copies the same.
"""

import os
import re
import shutil
import subprocess
import threading
import time

NAMES = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
SGR = re.compile(r"\x1b\[(\d+);2;(\d+);(\d+);(\d+)m")
EVERY_S = 5.0  # how often the theme is looked at again: a change shows within this


def hexed(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


def rgb_of(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, t):
    """Colour a moved a fraction t of the way to colour b."""
    a, b = rgb_of(a), rgb_of(b)
    return hexed(round(x + (y - x) * t) for x, y in zip(a, b))


def parse(text):
    """{"name", "scheme", "colours"} from `dream themes` written to a terminal,
    for the theme marked `*`; None when there is none or no swatch."""
    for line in text.splitlines():
        plain = re.sub(r"\x1b\[[0-9;]*m", "", line).split()
        if len(plain) < 3 or plain[0] != "*" or plain[2] not in ("dark", "light"):
            continue
        backs = [m for m in SGR.finditer(line) if m.group(1) == "48"]
        fores = [m for m in SGR.finditer(line) if m.group(1) == "38"]
        if not backs or len(fores) < 9:
            return None
        rgb = lambda m: [int(m.group(i)) for i in (2, 3, 4)]  # noqa: E731
        colours = {"background": hexed(rgb(backs[0])), "foreground": hexed(rgb(fores[8]))}
        colours.update({n: hexed(rgb(m)) for n, m in zip(NAMES, fores[:8])})
        return {"name": plain[1], "scheme": plain[2], "colours": colours}
    return None


def palette(theme):
    """What a page paints with, by name: the theme's own colours, and the
    shades between its background and foreground that a theme does not name."""
    c = theme["colours"]
    bg, fg = c["background"], c["foreground"]
    p = {
        "scheme": theme["scheme"], "name": theme["name"],
        "bg": bg, "fg": fg,
        "surface": mix(bg, fg, 0.04),  # a row, a card
        "hover": mix(bg, fg, 0.09),
        "active": mix(bg, fg, 0.13),
        "line": mix(bg, fg, 0.12),
        "dim": mix(fg, bg, 0.18),  # still easy to read: details, idle things
        "faint": mix(fg, bg, 0.38),  # what can be missed
        "orange": mix(c["red"], c["yellow"], 0.5),
        "teal": mix(c["cyan"], c["green"], 0.5),
        "accent": c["blue"],
    }
    p.update({n: c[n] for n in NAMES})
    return p


def dream_path():
    return shutil.which("dream") or os.path.expanduser("~/.local/bin/dream")


def read():
    """The palette of the theme in force now, or None when it cannot be read."""
    script = shutil.which("script")
    if not script:
        return None
    # stdin from /dev/null: never the app's own, which is Dreamer's protocol.
    try:
        out = subprocess.run([script, "-q", "/dev/null", dream_path(), "themes"],
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    theme = parse(out.decode("utf-8", "replace"))
    return palette(theme) if theme else None


_held = {"value": None, "at": 0.0, "busy": False}
_lock = threading.Lock()


def current():
    """The palette, read again at most every EVERY_S seconds, in the background
    so that no request waits for it. None until the first read."""
    with _lock:
        due = time.time() - _held["at"] >= EVERY_S and not _held["busy"]
        if due:
            _held["busy"] = True
        value = _held["value"]
    if due:
        def again():
            got = read()
            with _lock:
                if got:
                    _held["value"] = got
                _held["at"], _held["busy"] = time.time(), False
        threading.Thread(target=again, daemon=True).start()
    return value
