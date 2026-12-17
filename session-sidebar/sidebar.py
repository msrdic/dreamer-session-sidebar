"""Session Sidebar: serves the sidebar page and answers its calls to Dreamer.

A Dreamer process app (docs/app-protocol.md in Dreamer). It follows every
pane twice a second: what runs there, and for an agent what its screen
shows (states.py). It serves web/ on the loopback address, with the state
of each window at /state; a click on the page goes to /go, which selects
that window and pane. A pinned app's page has no bridge to Dreamer, so
the page asks this program and nothing else. Python's standard library
only.
"""

import http.server
import json
import os
import subprocess
import sys
import threading
import time
import tomllib
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True  # no cache files in the installed package
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

APP_ID = "msrdic.session-sidebar"
PORT = 47631
ORIGIN = "http://127.0.0.1:%d" % PORT
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
def app_version():
    with open(os.path.join(HERE, "app.toml"), "rb") as f:
        return tomllib.load(f).get("version", "0")


VERSION = app_version()
POLL_S = 0.5
HOSTS_EVERY = 10  # polls between reads of the hosts
LOCAL = "This machine"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json"}

# ---- Talking to Dreamer --------------------------------------------------------------

out_lock = threading.Lock()
calls = {}
call_ids = [0]


def send(message):
    with out_lock:
        sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def call(method, params=None):
    """One API method's result; raises when it is refused or unanswered."""
    with out_lock:
        call_ids[0] += 1
        n = call_ids[0]
    waiting = calls[n] = [threading.Event(), None]
    send({"type": "call", "id": n, "method": method, "params": params or {}})
    answered = waiting[0].wait(5)
    calls.pop(n, None)
    answer = waiting[1] or {}
    if not answered:
        raise RuntimeError("Dreamer did not answer %s" % method)
    if answer.get("error"):
        raise RuntimeError(answer["error"].get("message") or "%s was refused" % method)
    return answer.get("result") or {}


# ---- What you chose: pins and colours ------------------------------------------------
# Kept here, not in the page: every window shows its own copy of the page,
# and each must show the same pins. In the app's settings folder, which
# Dreamer saves with the rest of your setup.

PREFS = os.path.join(os.environ.get("DREAMER_APP_SETTINGS") or HERE, "prefs.json")
prefs_lock = threading.Lock()


def load_prefs(path=None):
    try:
        with open(path or PREFS) as f:
            p = json.load(f)
        return {"pinned": [k for k in p.get("pinned") or [] if isinstance(k, str)],
                "colours": {k: v for k, v in (p.get("colours") or {}).items()
                            if isinstance(k, str) and isinstance(v, int)}}
    except (OSError, ValueError, AttributeError):
        return {"pinned": [], "colours": {}}


def change_prefs(p, asked):
    """Apply one change the page asks for to prefs p, in place:
    pin, unpin, up, down (a pin's place), colour (a number, or null for
    the default), import (pins and colours a page kept before)."""
    op, key = asked.get("op"), asked.get("key")
    if op == "import":
        for k in asked.get("pinned") or []:
            if isinstance(k, str) and k not in p["pinned"]:
                p["pinned"].append(k)
        for k, v in (asked.get("colours") or {}).items():
            if isinstance(k, str) and isinstance(v, int):
                p["colours"].setdefault(k, v)
        return p
    if not isinstance(key, str) or len(key) > 1000:
        raise ValueError("a key is a string")
    pins = p["pinned"]
    if op == "pin" and key not in pins:
        pins.append(key)
    elif op == "unpin" and key in pins:
        pins.remove(key)
    elif op in ("up", "down") and key in pins:
        i = pins.index(key)
        j = i + (-1 if op == "up" else 1)
        if 0 <= j < len(pins):
            pins[i], pins[j] = pins[j], pins[i]
    elif op == "colour":
        c = asked.get("colour")
        if c is None:
            p["colours"].pop(key, None)
        elif isinstance(c, int) and 0 <= c < 64:
            p["colours"][key] = c
        else:
            raise ValueError("a colour is a number")
    elif op not in ("pin", "unpin", "up", "down"):
        raise ValueError("unknown op")
    return p


prefs = load_prefs()


def save_prefs():
    os.makedirs(os.path.dirname(PREFS), exist_ok=True)
    tmp = PREFS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(prefs, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PREFS)


# ---- Following the panes ---------------------------------------------------------------

import layout  # noqa: E402
import dreamer_theme  # noqa: E402
import states  # noqa: E402

panes = {}  # pane id -> states.Pane
latest = {"body": json.dumps({"error": "Starting…"}).encode()}
hosts = {"list": [], "polls": 0}


def window_key(session, window):
    return json.dumps([LOCAL, session, window])


FOLDER_TTL_S = 10


def folder_of_process(pid, cache={}):
    """The folder a process works in, from the system: for a pane whose
    program never said where it is (Claude Code), which Dreamer then does
    not know after it restarts. A path, or None."""
    if not pid:
        return None
    hit = cache.get(pid)
    if hit and time.time() - hit[1] < FOLDER_TTL_S:
        return hit[0]
    folder = None
    try:
        folder = os.readlink("/proc/%d/cwd" % pid)  # Linux
    except OSError:
        try:
            r = subprocess.run(["lsof", "-a", "-d", "cwd", "-p", str(pid), "-Fn"],
                               capture_output=True, timeout=3)
            folder = next((l[1:] for l in r.stdout.decode("utf-8", "replace").splitlines()
                           if l.startswith("n")), None)
        except (OSError, subprocess.TimeoutExpired):
            pass
    cache[pid] = (folder, time.time())
    return folder


def folder_of(terms, active_pane, pids=None):
    """The last name of the folder of the window's active pane, or of its
    first pane that is not an app. Dreamer's folder for the pane, else the
    folder of the pane's process (pids: pane -> process id)."""
    t = next((x for x in terms if x["pane"] == active_pane and not states.is_app_pane(x.get("command"))), None) \
        or next((x for x in terms if not states.is_app_pane(x.get("command"))), None)
    if not t:
        return ""
    if t.get("cwd"):
        path = urllib.parse.unquote(urllib.parse.urlparse(t["cwd"]).path)
    else:
        path = folder_of_process((pids or {}).get(t["pane"]))
        if not path:
            return ""
    return os.path.basename(path.rstrip("/")) or "/"


# Every change of a pane's level, with what its screen showed: to see why a
# window said what it said. Kept small: the newest half when it grows.
LOG = os.path.join(os.environ.get("DREAMER_APP_SETTINGS") or HERE, "changes.jsonl")
LOG_MAX = 1 << 20


def note_change(t, was, now_is, active, lines, agent=None, problem=None):
    entry = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "pane": t["pane"], "window": t.get("window_name"),
             "from": was[0], "to": now_is[0], "why": now_is[1], "in_front": active,
             "title": t.get("title"), "quiet_ms": t.get("quiet_ms"),
             "command": t.get("command"), "agent": agent, "read_problem": problem,
             "screen": [l for l in lines if l.strip()][-10:]}
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_MAX:
            with open(LOG, "rb") as f:
                f.seek(-LOG_MAX // 2, os.SEEK_END)
                keep = f.read().split(b"\n", 1)[-1]
            with open(LOG, "wb") as f:
                f.write(keep)
        with open(LOG, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


# When each pane was last changed: a change waits LAYOUT_WAIT_S for tmux to
# settle, so the sidebar never fights a resize in progress.
LAYOUT_WAIT_S = 3.0
laid_out = {}


tmux_found = {}


def tmux(known_pane):
    """The tmux command for Dreamer's server: the one that knows pane
    known_pane. Dreamer runs tmux on a socket of its own (-L dreamer), and
    this program, started by the daemon, is in no tmux pane."""
    if "argv" in tmux_found:
        return tmux_found["argv"]
    base = os.path.join(os.environ.get("TMUX_TMPDIR") or "/tmp", "tmux-%d" % os.getuid())
    for argv in (["tmux", "-S", os.path.join(base, "dreamer")], ["tmux"]):
        try:
            r = subprocess.run(argv + ["display", "-p", "-t", "%%%d" % known_pane, "#{pane_id}"],
                               capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0 and r.stdout.strip() == "%%%d" % known_pane:
            tmux_found["argv"] = argv
            return argv
    return None


def keep_layout(topology):
    """Keep the sidebar's column (layout.py): stack another left pin below
    it, and put sizes back."""
    now = time.time()
    for fix in layout.fixes(topology):
        pane = fix[1]
        if now - laid_out.get(pane, 0) < LAYOUT_WAIT_S:
            continue
        laid_out[pane] = now
        try:
            if fix[0] == "stack":
                # No Dreamer action puts a pane below another: tmux does it.
                argv = tmux(fix[2])
                if not argv:
                    continue
                subprocess.run(argv + ["join-pane", "-d", "-v", "-l", str(layout.BELOW_ROWS),
                                "-s", "%%%d" % pane, "-t", "%%%d" % fix[2]],
                               capture_output=True, timeout=5)
            else:
                size = {"pane": pane}
                if fix[2] is not None:
                    size["width"] = fix[2]
                if fix[3] is not None:
                    size["height"] = fix[3]
                call("actions.submit", {"action": {"kind": {"resize_pane": size}}})
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            pass


def poll():
    """One look at every pane; returns what the page shows."""
    now = int(time.time() * 1000)
    topology = call("tmux.topology")
    keep_layout(topology)
    terminals = call("terminal.list").get("terminals") or []
    if hosts["polls"] % HOSTS_EVERY == 0:
        try:
            hosts["list"] = call("hosts.list").get("hosts") or []
        except RuntimeError:
            pass
    hosts["polls"] += 1
    sessions = [s for s in topology.get("sessions") or [] if not s.get("holding")]
    shown = {s["active_window"] for s in sessions}
    by_window = {}
    for t in terminals:
        by_window.setdefault(t["window"], []).append(t)
        agent = states.agent_of(t.get("command"), t.get("title"))
        screen, lines, problem = None, [], None
        if agent in ("claude", "codex"):
            try:
                lines = [l.rstrip() for l in call("terminal.read", {"pane": t["pane"]}).get("lines") or []]
                screen = states.screen_state(agent, lines, t.get("title") or "")
            except RuntimeError as e:
                problem = str(e)
        p = panes.setdefault(t["pane"], states.Pane())
        was = states.describe(p)
        states.follow(p, t, screen, t["window"] in shown, now)
        if states.describe(p) != was:
            note_change(t, was, states.describe(p), t["window"] in shown, lines, agent, problem)
    for gone in set(panes) - {t["pane"] for t in terminals}:
        del panes[gone]
    windows = {w["id"]: w for w in topology.get("windows") or []}
    pids = {p["id"]: p.get("pid") for p in topology.get("panes") or []}
    areas = {p["id"]: (p.get("width") or 0) * (p.get("height") or 0) for p in topology.get("panes") or []}
    local = {"name": LOCAL, "state": "live", "detail": "", "local": True, "sessions": []}
    for s in sessions:
        rows = []
        for wid in s.get("windows") or []:
            w = windows.get(wid)
            if not w:
                continue
            terms = by_window.get(wid, [])
            best, word, target, since = "idle", "", None, 0
            for t in terms:
                lv, why = states.describe(panes[t["pane"]])
                if states.LEVELS[lv] > states.LEVELS[best]:
                    best, word, target, since = lv, why, t["pane"], panes[t["pane"]].since
            rows.append({
                "key": window_key(s["name"], w["name"]), "window": wid, "index": w.get("index", 0),
                "name": w["name"], "session": s["name"], "active": wid == s["active_window"],
                "folder": folder_of(terms, w.get("active_pane"), pids), "level": best, "why": word,
                "pane": target, "since": since,
                # where a click puts the keys: the pane that needs you, else the window's own work
                "focus": target if target is not None else focus_pane(terms, w.get("active_pane"), areas),
            })
        rows.sort(key=lambda r: r["index"])
        local["sessions"].append({"name": s["name"], "rows": rows})
    others = [{"name": h["name"], "state": h.get("state", ""), "detail": h.get("detail") or "",
               "local": False, "sessions": []} for h in hosts["list"]]
    return {"version": VERSION, "now": now, "hosts": [local] + others, "theme": dreamer_theme.current(),
            "columns": bar_columns(topology)}


def follower():
    while True:
        try:
            body = poll()
        except RuntimeError as e:
            body = {"error": "Cannot read Dreamer: %s" % e}
        latest["body"] = json.dumps(body, ensure_ascii=False).encode()
        time.sleep(POLL_S)


def bar_columns(topology):
    """How many columns wide the sidebar's panes are (the most common width):
    the page divides its width by it for the terminal's character width, so
    its text follows the terminal's size (Cmd-= and Cmd--)."""
    widths = [p.get("width") for p in topology.get("panes") or []
              if p.get("pin") == layout.SIDEBAR_PIN and p.get("width")]
    return max(set(widths), key=widths.count) if widths else None


def focus_pane(terms, active_pane, areas):
    """The pane a click on a window's row gives the keys to, when no pane in it
    needs you: the window's active pane unless it is an app (this sidebar, a
    viewer), else its agent, else its largest terminal. None if it has none."""
    usable = [t for t in terms if not states.is_app_pane(t.get("command"))]
    if not usable:
        return None
    active = next((t for t in usable if t["pane"] == active_pane), None)
    if active:
        return active["pane"]
    agents = [t for t in usable if states.agent_of(t.get("command"), t.get("title"))]
    return max(agents or usable, key=lambda t: areas.get(t["pane"], 0))["pane"]


def go(window, pane):
    """Show a window, and in it the pane that needs you."""
    call("actions.submit", {"action": {"kind": {"select_window": {"window": window}}}})
    if pane is not None:
        call("actions.submit", {"action": {"kind": {"select_pane": {"pane": pane}}}})
    for t, p in panes.items():
        if t == pane:
            p.seen = True


# ---- The view: the page, or why there is none ----------------------------------------

problem = [None]
shown = [None]


def tree():
    if problem[0]:
        child = {"key": "problem", "type": "text", "text": problem[0]}
    else:
        # The version in the address: a new install loads the new page.
        child = {"key": "page", "type": "web", "src": "%s/?v=%s" % (ORIGIN, VERSION)}
    return {"title": "Sessions", "status": "",
            "root": {"key": "main", "type": "column", "children": [child]}}


def publish(whole=False):
    new = tree()
    with out_lock:
        old, shown[0] = shown[0], new
    if whole or old is None:
        send({"type": "view", "tree": new})
    elif old["root"] != new["root"]:
        send({"type": "patch", "ops": [{"op": "root", "node": new["root"]}]})


# ---- The page, on the loopback address ------------------------------------------------

class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # stdout is the protocol; stay quiet

    def reply(self, code, body, ctype="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def ours(self):
        # Asked for by this address: no DNS rebinding.
        return self.headers.get("Host") == "127.0.0.1:%d" % PORT

    def do_GET(self):
        if not self.ours():
            return self.reply(403, b"wrong host")
        url = urllib.parse.urlparse(self.path)
        if url.path == "/health":
            return self.reply(200, json.dumps({"app": APP_ID}).encode(), "application/json")
        if url.path == "/state":
            if not self.asked_by_page():
                return self.reply(403, b"not this page")
            with prefs_lock:
                mine = json.dumps(prefs, ensure_ascii=False).encode()
            # The state and what you chose, in one answer: {"...", "prefs": {...}}
            body = latest["body"]
            body = body[:-1] + b', "prefs": ' + mine + b"}" if body.endswith(b"}") else body
            return self.reply(200, body, "application/json")
        rel = "index.html" if url.path in ("", "/") else url.path.lstrip("/")
        full = os.path.realpath(os.path.join(WEB, rel))
        if not full.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(full):
            return self.reply(404, b"not found")
        with open(full, "rb") as f:
            self.reply(200, f.read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

    def asked_by_page(self):
        # Another site's request cannot set the header without a preflight,
        # which is never answered.
        return self.ours() and self.headers.get("X-Sidebar") == "1" \
            and self.headers.get("Origin", ORIGIN) == ORIGIN

    def do_POST(self):
        if not self.asked_by_page():
            return self.reply(403, b"not this page")
        path = urllib.parse.urlparse(self.path).path
        if path == "/prefs":
            try:
                size = min(int(self.headers.get("Content-Length") or 0), 256 * 1024)
                asked = json.loads(self.rfile.read(size) or b"{}")
                with prefs_lock:
                    change_prefs(prefs, asked)
                    save_prefs()
                    mine = json.dumps(prefs, ensure_ascii=False).encode()
            except (ValueError, AttributeError, OSError) as e:
                return self.reply(400, str(e).encode())
            return self.reply(200, mine, "application/json")
        if path != "/go":
            return self.reply(404, b"not found")
        try:
            size = min(int(self.headers.get("Content-Length") or 0), 4096)
            asked = json.loads(self.rfile.read(size) or b"{}")
            window, pane = asked.get("window"), asked.get("pane")
            if not isinstance(window, int) or not (pane is None or isinstance(pane, int)):
                raise ValueError
        except ValueError:
            return self.reply(400, b"window and pane are numbers")
        try:
            go(window, pane)
            body = {"ok": True}
        except RuntimeError as e:
            body = {"error": str(e)}
        self.reply(200, json.dumps(body).encode(), "application/json")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def ours_on_port():
    try:
        with urllib.request.urlopen(ORIGIN + "/health", timeout=1) as r:
            return json.loads(r.read()).get("app") == APP_ID
    except (OSError, ValueError):
        return False


def serve():
    """Serve the page, or say why it cannot be."""
    while True:
        try:
            srv = Server(("127.0.0.1", PORT), Page)
        except OSError:
            # Another copy of this app serves the same page: as good.
            why = None if ours_on_port() else \
                "Port %d is used by another program. Close it to see your sessions." % PORT
            if why != problem[0]:
                problem[0] = why
                publish()
            time.sleep(3)
            continue
        if problem[0] is not None:
            problem[0] = None
            publish()
        srv.serve_forever()


# ---- Main ---------------------------------------------------------------------------

def main():
    hello = json.loads(sys.stdin.readline() or "{}")
    if hello.get("type") != "hello":
        sys.exit("expected hello first")
    send({"type": "hello", "protocol": 1, "name": "session-sidebar"})
    publish(whole=True)
    threading.Thread(target=serve, daemon=True).start()
    threading.Thread(target=follower, daemon=True).start()
    # Answers to calls go to whoever waits for them; the host asks for the
    # whole view again with resync.
    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        t = m.get("type")
        if t == "result":
            w = calls.get(m.get("id"))
            if w:
                w[1] = m
                w[0].set()
        elif t == "resync":
            publish(whole=True)


if __name__ == "__main__":
    main()
