"""Session Sidebar: serves the sidebar page and answers its calls to Dreamer.

A Dreamer process app (docs/app-protocol.md in Dreamer). A pinned app runs
as one instance whose pages have no bridge (window.dreamer), so this
program stands in for it: it serves web/ on the loopback address and
forwards the page's calls to Dreamer as this app, under its grant. Only the
methods the page needs are forwarded, and of the actions only selecting a
window or a pane. Python's standard library only.
"""

import http.server
import json
import os
import sys
import threading
import urllib.parse
import urllib.request

APP_ID = "msrdic.session-sidebar"
PORT = 47631
ORIGIN = "http://127.0.0.1:%d" % PORT
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
READS = {"tmux.topology", "terminal.list", "agents.notifications", "hosts.list"}
SELECTS = {"select_window", "select_pane"}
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


def allowed(method, params):
    """Reads, and actions that only select: nothing that types, closes or creates."""
    if method in READS:
        return True
    if method != "actions.submit":
        return False
    kind = ((params or {}).get("action") or {}).get("kind") or {}
    return len(kind) == 1 and next(iter(kind)) in SELECTS


# ---- The view: the page, or why there is none ----------------------------------------

problem = [None]
shown = [None]


def tree():
    if problem[0]:
        child = {"key": "problem", "type": "text", "text": problem[0]}
    else:
        child = {"key": "page", "type": "web", "src": ORIGIN + "/"}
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
        # Asked for by this address (no DNS rebinding), and, for calls,
        # by this page: another site's request cannot set the header
        # without a preflight, which is never answered.
        return self.headers.get("Host") == "127.0.0.1:%d" % PORT

    def do_GET(self):
        if not self.ours():
            return self.reply(403, b"wrong host")
        url = urllib.parse.urlparse(self.path)
        if url.path == "/health":
            return self.reply(200, json.dumps({"app": APP_ID}).encode(), "application/json")
        rel = "index.html" if url.path in ("", "/") else url.path.lstrip("/")
        full = os.path.realpath(os.path.join(WEB, rel))
        if not full.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(full):
            return self.reply(404, b"not found")
        with open(full, "rb") as f:
            self.reply(200, f.read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

    def do_POST(self):
        if not self.ours() or self.headers.get("X-Sidebar") != "1" \
                or self.headers.get("Origin", ORIGIN) != ORIGIN:
            return self.reply(403, b"not this page")
        if urllib.parse.urlparse(self.path).path != "/call":
            return self.reply(404, b"not found")
        try:
            size = min(int(self.headers.get("Content-Length") or 0), 65536)
            asked = json.loads(self.rfile.read(size) or b"{}")
            method, params = asked.get("method"), asked.get("params") or {}
        except ValueError:
            return self.reply(400, b"not json")
        if not allowed(method, params):
            body = {"error": {"code": -32005, "message": "the sidebar does not call %s" % method}}
            return self.reply(200, json.dumps(body).encode(), "application/json")
        try:
            body = {"result": call(method, params)}
        except RuntimeError as e:
            body = {"error": {"message": str(e)}}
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
    import time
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
