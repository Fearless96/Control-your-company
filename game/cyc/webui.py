"""The game window: a small local web server that shows the game in your
browser (as an app window where possible), in the style of FieldPlan.

Only this computer can reach it (127.0.0.1) and every request must carry a
random key, so web pages you visit cannot send commands to your game."""
import json
import mimetypes
import os
import queue
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

STATIC_TYPES = {
    ".html": "text/html", ".htm": "text/html", ".js": "text/javascript",
    ".mjs": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".ico": "image/x-icon", ".json": "application/json",
    ".woff": "font/woff", ".woff2": "font/woff2", ".txt": "text/plain",
}

from . import VERSION, GAME_NAME, data, storage, net, uistate, updater
from .engine import Game

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
MAX_NOTES = 400


# ------------------------------------------------------------------ backends
# the game quits when nothing has been heard from the window for this long (a hidden or minimised browser
# tab may only send its heartbeat now and then, so this is generous; closing the window quits sooner)
IDLE_LIMIT = 45 * 60

class LocalSession:
    """A single player game running inside this process."""
    kind = "single"

    def __init__(self, g, pid, save_name):
        self.g, self.pid, self.save_name = g, pid, save_name
        self.lock = threading.Lock()
        g.connected = {pid}
        g.on_save = self.save
        self.notes = []
        self.seq = 0
        self._collect()

    def _collect(self):
        for target, text in self.g.drain():
            if target is None or target == self.pid:
                self.seq += 1
                self.notes.append({"n": self.seq, "day": self.g.s["day"], "text": text})
        del self.notes[:-MAX_NOTES]

    def command(self, line):
        with self.lock:
            try:
                out = self.g.execute(self.pid, line)
            except Exception as e:  # keep the game alive no matter what
                out = "\x01red\x02Internal error: %r (please report it)\x03" % e
            self._collect()
            return out

    def state(self):
        with self.lock:
            return uistate.snapshot(self.g, self.pid)

    def save(self):
        return storage.save_game(self.g.s, self.save_name)

    def close(self):
        with self.lock:
            self.save()


class RemoteSession:
    """A multiplayer game on a host (also used by the host itself, via 127.0.0.1)."""
    kind = "multi"

    def __init__(self, host, port, name, server=None, save_name=None):
        self.server, self.save_name = server, save_name
        self.conn = socket.create_connection((host, port), timeout=10)
        self.conn.settimeout(None)
        self.conn.sendall((json.dumps({"type": "hello", "name": name, "version": VERSION}) + "\n").encode())
        self.f = self.conn.makefile("r", encoding="utf-8", newline="\n")
        self.replies = queue.Queue()
        self.lock = threading.Lock()
        self.notes = []
        self.seq = 0
        self.alive = True
        self.error = None
        self.host = False
        first = json.loads(self.f.readline() or "{}")
        if first.get("type") == "error":
            self.conn.close()
            raise ConnectionError(first.get("text", "The host refused the connection."))
        self.host = bool(first.get("host"))
        self._note(first.get("text", ""))
        threading.Thread(target=self._receiver, daemon=True).start()

    def _note(self, text):
        if text:
            self.seq += 1
            self.notes.append({"n": self.seq, "day": None, "text": text})
            del self.notes[:-MAX_NOTES]

    def _receiver(self):
        try:
            for line in self.f:
                msg = json.loads(line)
                t = msg.get("type")
                if t in ("out", "state"):
                    self.replies.put(msg)
                elif t == "error":
                    self.error = msg.get("text")
                    self._note("\x01red\x02%s\x03" % self.error)
                    break
                else:
                    self._note(msg.get("text", ""))
        except (OSError, ValueError):
            pass
        self.alive = False
        self.replies.put({"type": "out", "text": "\x01red\x02Disconnected from the host.\x03"})

    def _ask(self, msg, want):
        with self.lock:
            if not self.alive:
                raise ConnectionError(self.error or "Disconnected from the host.")
            while not self.replies.empty():
                self.replies.get_nowait()
            self.conn.sendall((json.dumps(msg) + "\n").encode())
            while True:
                try:
                    r = self.replies.get(timeout=20)
                except queue.Empty:
                    raise ConnectionError("The host does not answer.")
                if r.get("type") == want or not self.alive:
                    return r

    def command(self, line):
        return self._ask({"type": "cmd", "line": line}, "out").get("text", "")

    def state(self):
        r = self._ask({"type": "state"}, "state")
        if r.get("type") != "state" or r.get("data") is None:
            raise ConnectionError(r.get("error") or r.get("text") or "No state from host")
        return r["data"]

    def close(self):
        try:
            self.conn.close()
        except OSError:
            pass
        if self.server:
            self.server.stop()


# ------------------------------------------------------------------ app
class App:
    def __init__(self, settings):
        self.settings = settings
        self.session = None
        self.token = secrets.token_urlsafe(18)
        self.last_hit = time.monotonic()
        self.httpd = None
        self.stopping = threading.Event()
        self.update_info = None
        self.discovered = []

    # --- start screen actions
    def home(self):
        return {"version": VERSION, "name": GAME_NAME, "saves": [{"name": n, "time": t, "back": bool(storage.backups(n))} for n, t in storage.list_saves()],
                "settings": {k: self.settings.get(k) for k in ("player_name", "port", "auto_update", "last_host")},
                "fields": {f: data.FIELDS[f]["name"] for f in data.ROOT_FIELDS}, "cities": sorted(data.CITIES),
                "default_city": data.DEFAULT_CITY, "session": self.session_info(), "update": self.update_info,
                "lan_ip": net.local_ip()}

    def session_info(self):
        s = self.session
        if not s:
            return None
        return {"kind": s.kind, "host": getattr(s, "host", False) or s.kind == "single",
                "save": getattr(s, "save_name", None), "alive": getattr(s, "alive", True),
                "port": s.server.port if getattr(s, "server", None) else None}

    def _remember(self, name):
        self.settings["player_name"] = name
        storage.save_settings(self.settings)

    def end_session(self):
        if self.session:
            try:
                self.session.close()
            except Exception:
                pass
        self.session = None

    def new_game(self, b):
        name = (b.get("name") or "").strip()[:24]
        cname = (b.get("company") or "").strip()[:40]
        if not name or not cname:
            raise ValueError("Fill in your name and a company name.")
        self.end_session()
        g = Game(mode="single")
        g.s["mode"] = "single"
        pid = g.add_player(name)
        g.connected = {pid}
        comp = g.create_company_for(pid, cname, b.get("field", "electrical"), b.get("city") or data.DEFAULT_CITY)
        self._remember(name)
        self.session = LocalSession(g, pid, comp["name"])
        self.session.save()

    def load_game(self, b):
        st = storage.load_game(b["save"])
        if st.get("mode") == "multi":
            raise ValueError("That is a multiplayer save: host it to play it with friends.")
        self.end_session()
        g = Game(st, mode="single")
        g.s["mode"] = "single"
        pid = next(iter(g.s["players"]))
        self.session = LocalSession(g, pid, b["save"])

    def host_game(self, b):
        name = (b.get("name") or "").strip()[:24]
        if not name:
            raise ValueError("Fill in your name.")
        port = int(b.get("port") or self.settings.get("port", 47474))
        state, save_name = None, None
        if b.get("save"):
            save_name = b["save"]
            state = storage.load_game(save_name)
        else:
            save_name = "mp_" + ((b.get("game") or "").strip() or "%s_lobby" % name)
        self.end_session()
        g = Game(state, mode="multi")
        server = net.Server(g, port, save_name, name, lobby_name="%s's game" % name)
        server.port = port
        server.start()
        self._remember(name)
        self.settings["port"] = port
        storage.save_settings(self.settings)
        try:
            self.session = RemoteSession("127.0.0.1", port, name, server=server, save_name=save_name)
        except Exception:
            server.stop()
            raise

    def join_game(self, b):
        name = (b.get("name") or "").strip()[:24]
        host = (b.get("host") or "").strip()
        if not name or not host:
            raise ValueError("Fill in your name and the host's address.")
        port = int(b.get("port") or 47474)
        self.end_session()
        self.session = RemoteSession(host, port, name)
        self._remember(name)
        self.settings["last_host"] = host
        storage.save_settings(self.settings)

    # --- watchdog: quit when the window was closed. Every screen (also the menu) sends a heartbeat, and
    # closing the window says goodbye; a reload says goodbye too but is back within seconds, so wait a little.
    BYE_GRACE = 25

    def watchdog(self, idle=IDLE_LIMIT, tick=5):
        last = time.monotonic()
        while not self.stopping.wait(tick):
            now = time.monotonic()
            if now - last > max(20, 4 * tick):          # the computer was asleep: give the window time to come back
                self.last_hit = now
            last = now
            bye = getattr(self, "bye_at", None)
            if bye is not None and self.last_hit <= bye and now - bye > self.BYE_GRACE:
                self.shutdown()
            elif now - self.last_hit > idle:
                self.shutdown()

    def shutdown(self):
        self.stopping.set()
        self.end_session()
        if self.httpd:
            threading.Thread(target=self.httpd.shutdown, daemon=True).start()


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "CYC/" + VERSION

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode("utf-8")
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _static(self, path):
            rel = path.lstrip("/") or "index.html"
            full = os.path.normpath(os.path.join(WEB_DIR, rel))
            if not full.startswith(os.path.normpath(WEB_DIR) + os.sep) or not os.path.isfile(full):
                return self._send(404, {"error": "not found"})
            ext = os.path.splitext(full)[1].lower()
            # Fixed types first: on Windows mimetypes reads the registry, where
            # .js is often "text/plain", and the window then refuses to run it.
            ctype = (STATIC_TYPES.get(ext) or mimetypes.guess_type(full)[0]
                     or "application/octet-stream")
            if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
                ctype += "; charset=utf-8"
            with open(full, "rb") as fh:
                self._send(200, fh.read(), ctype)

        def _authorised(self):
            return secrets.compare_digest(self.headers.get("X-Token", ""), app.token)

        def do_GET(self):
            url = urlparse(self.path)
            if not url.path.startswith("/api/"):
                return self._static(url.path)
            self._api("GET", url, {})

        def do_POST(self):
            url = urlparse(self.path)
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
            except ValueError:
                return self._send(400, {"error": "bad request"})
            self._api("POST", url, body)

        def _api(self, method, url, body):
            if not self._authorised():
                return self._send(403, {"error": "forbidden"})
            app.last_hit = time.monotonic()
            route = url.path[5:]
            qs = parse_qs(url.query)
            try:
                res = route_api(app, method, route, body, qs)
            except (ValueError, KeyError, OSError, ConnectionError) as e:
                return self._send(400, {"error": str(e).strip("'") or e.__class__.__name__})
            except Exception as e:
                return self._send(500, {"error": "Internal error: %r" % e})
            self._send(200, res)

    return Handler


def route_api(app, method, route, body, qs):
    s = app.session
    if route == "home":
        return app.home()
    if route == "bye" and method == "POST":
        app.bye_at = time.monotonic()
        return {"ok": True}
    if route == "static":
        return uistate.static_data()
    if route == "new" and method == "POST":
        app.new_game(body)
        return {"ok": True}
    if route == "load" and method == "POST":
        app.load_game(body)
        return {"ok": True}
    if route == "rollback" and method == "POST":
        from .util import fmt_day
        if app.session and getattr(app.session, "save_name", None) == body["save"]:
            app.end_session()
        day = storage.rollback(body["save"])
        return {"ok": True, "day": fmt_day(day)}
    if route == "host" and method == "POST":
        app.host_game(body)
        return {"ok": True}
    if route == "join" and method == "POST":
        app.join_game(body)
        return {"ok": True}
    if route == "discover":
        app.discovered = net.discover()
        return {"games": app.discovered}
    if route == "settings" and method == "POST":
        for k in ("auto_update",):
            if k in body:
                app.settings[k] = bool(body[k])
        if body.get("port"):
            app.settings["port"] = int(body["port"])
        storage.save_settings(app.settings)
        return {"ok": True}
    if route == "update/check":
        remote = updater.check()
        app.update_info = {"remote": remote, "newer": bool(remote and updater.newer(remote))}
        return app.update_info
    if route == "update/install" and method == "POST":
        app.end_session()
        updater.apply_update(lambda *_: None)
        threading.Timer(0.5, updater.restart).start()
        return {"ok": True}
    if route == "quit" and method == "POST":
        threading.Timer(0.3, app.shutdown).start()
        return {"ok": True}
    if route == "leave" and method == "POST":
        app.end_session()
        return {"ok": True}
    if route == "ping":
        return {"ok": True, "session": app.session_info()}
    # --- in a game
    if not s:
        raise ValueError("No game is running.")
    if route == "state":
        return {"state": s.state(), "session": app.session_info()}
    if route == "cmd" and method == "POST":
        lines = body.get("lines") or [body.get("line", "")]
        outs = [s.command(str(l)[:2000]) for l in lines if str(l).strip()]
        resp = {"out": "\n".join(o for o in outs if o), "notes": s.notes[-60:], "session": app.session_info()}
        if body.get("state", True):
            resp["state"] = s.state()
        return resp
    if route == "notes":
        since = int((qs.get("since") or ["0"])[0])
        return {"notes": [n for n in s.notes if n["n"] > since], "seq": s.seq, "session": app.session_info()}
    if route == "save" and method == "POST":
        if s.kind == "single":
            return {"path": s.save()}
        return {"out": s.command("/save")}
    raise ValueError("Unknown request")


# ------------------------------------------------------------------ launching
def _app_browser():
    """A Chromium based browser can show the game as its own app window."""
    cands = []
    if sys.platform.startswith("win"):
        for base in (os.environ.get("PROGRAMFILES(X86)", ""), os.environ.get("PROGRAMFILES", ""), os.environ.get("LOCALAPPDATA", "")):
            if base:
                cands += [os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                          os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")]
    elif sys.platform == "darwin":
        cands += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    else:
        for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            p = shutil.which(n)
            if p:
                cands.append(p)
    return next((p for p in cands if p and os.path.exists(p)), None)


def open_window(url):
    exe = _app_browser()
    if exe:
        profile = os.path.join(storage.saves_dir(), "window-profile")
        try:
            subprocess.Popen([exe, "--app=" + url, "--user-data-dir=" + profile, "--window-size=1440,900",
                              "--no-first-run", "--no-default-browser-check"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            pass
    return webbrowser.open(url)


def make_app(settings, port=0):
    """Create the window server (not started yet). Returns the App; app.url is the address."""
    app = App(settings)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    httpd.daemon_threads = True
    app.httpd = httpd
    app.url = "http://127.0.0.1:%d/?k=%s" % (httpd.server_address[1], app.token)
    return app


def serve(settings, port=0, open_browser=True, log=print, idle=None):
    idle = IDLE_LIMIT if idle is None else idle
    app = make_app(settings, port)
    httpd, url = app.httpd, app.url
    if settings.get("auto_update") and not os.path.exists(os.path.join(os.path.dirname(WEB_DIR), "..", ".git")):
        def chk():
            try:
                remote = updater.check()
                app.update_info = {"remote": remote, "newer": bool(remote and updater.newer(remote))}
            except Exception:
                pass
        threading.Thread(target=chk, daemon=True).start()
    if idle:
        threading.Thread(target=app.watchdog, args=(idle,), daemon=True).start()
    log("The game window is open. If it did not appear, open this address in your browser:\n  %s\n"
        "Keep this window open while you play; closing the game window saves and quits." % url)
    if open_browser:
        open_window(url)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    app.end_session()
    return app
