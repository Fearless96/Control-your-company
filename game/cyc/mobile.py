"""Bridge for the Android app. There the game runs in Pyodide (Python compiled to
WebAssembly) inside the app's web view, and the game window calls handle()
instead of the local web server. Updates are downloaded by the app.

Pyodide cannot open network connections or start threads, so for multiplayer
the app does the networking in Java (window.AndroidApp) and this module runs
the game side: as a client it talks to a host through the app's connection,
as a host the page calls pump() a few times a second to handle what the
players sent. The messages are the same as on a computer, so phones and
computers play together."""
import json
import traceback

from . import VERSION, storage, webui, net
from .engine import Game

APP = None
NET = None              # the app's networking (window.AndroidApp), None if the app has none
CLOSED = "\x00"         # what NET.netRecv returns once the host has closed the connection
NOT_WITHOUT_NET = ("host", "join", "discover")
_LOCAL_IP = net.local_ip


def init(bridge=None):
    """Start the game. bridge: the app's networking; True means window.AndroidApp."""
    global APP, NET
    if bridge is True:
        import js       # Pyodide: the page's JavaScript
        bridge = js.AndroidApp
    NET = bridge
    # Pyodide has no real network: ask the app for the phone's address
    net.local_ip = (lambda: str(NET.localIp()) or "127.0.0.1") if NET is not None else _LOCAL_IP
    APP = webui.App(storage.load_settings())
    return VERSION


def handle(method, route, body_json="", query_json="{}"):
    """Answer one request of the game window: returns JSON {"code": .., "data": ..}."""
    try:
        body = json.loads(body_json) if body_json else {}
        qs = {k: [v] for k, v in json.loads(query_json or "{}").items()}
        if route in NOT_WITHOUT_NET and NET is None:
            raise ValueError("Multiplayer needs the newest version of the app. Download it from the releases page.")
        if route in ("update/check", "update/install", "quit"):
            raise ValueError("The app handles this itself.")
        if route == "host" and method == "POST":
            data = host_game(body)
        elif route == "join" and method == "POST":
            data = join_game(body)
        elif route == "discover":
            APP.discovered = json.loads(str(NET.netDiscover(1500)))
            data = {"games": APP.discovered}
        else:
            data = webui.route_api(APP, method, route, body, qs)
        if route == "home":
            data = dict(data, platform="android", multiplayer=NET is not None,
                        lan_ip=net.local_ip() if NET is not None else None)
        return json.dumps({"code": 200, "data": data})
    except (ValueError, KeyError, OSError, ConnectionError) as e:
        return json.dumps({"code": 400, "data": {"error": str(e).strip("'")}})
    except Exception as e:  # keep the app alive
        traceback.print_exc()
        return json.dumps({"code": 500, "data": {"error": "Internal error: %r" % e}})


def save_now():
    """Save the running game (the app calls this when it goes to the background)."""
    s = APP.session if APP else None
    if not s:
        return False
    if s.kind == "single":
        s.save()
    elif getattr(s, "server", None):
        s.server.autosave()
    return True


def pump():
    """Handle what other players sent to the game this phone hosts. Returns True if anything happened."""
    s = APP.session if APP else None
    if isinstance(s, HostSession):
        return s.pump()
    return False


# ------------------------------------------------------------------ hosting
def host_game(b):
    name = (b.get("name") or "").strip()[:24]
    if not name:
        raise ValueError("Fill in your name.")
    port = int(b.get("port") or APP.settings.get("port", 47474))
    state = None
    if b.get("save"):
        save_name = b["save"]
        state = storage.load_game(save_name)
    else:
        save_name = "mp_" + ((b.get("game") or "").strip() or "%s_lobby" % name)
    APP.end_session()
    g = Game(state, mode="multi")
    server = net.Server(g, port, save_name, name, lobby_name="%s's game" % name, listen=False)
    err = str(NET.hostStart(port) or "")
    if err:
        raise ConnectionError("Could not open port %d: %s" % (port, err))
    try:
        APP.session = HostSession(server, name, save_name)
    except Exception:
        NET.hostStop()
        raise
    APP._remember(name)
    APP.settings["port"] = port
    storage.save_settings(APP.settings)
    return {"ok": True}


class _Peer:
    """A player connected to this phone; the app holds the actual connection."""
    def __init__(self, cid):
        self.cid, self.pid, self.hello = cid, None, False

    def send(self, **msg):
        NET.hostSend(self.cid, json.dumps(msg))

    def close(self):
        NET.hostClose(self.cid)


class _Self:
    """The host's own player: talks to the game directly."""
    pid = None

    def __init__(self):
        self.inbox = []

    def send(self, **msg):
        self.inbox.append(msg)

    def close(self):
        pass


class HostSession:
    """The host player of a multiplayer game that runs on this phone."""
    kind = "multi"
    host = True
    alive = True
    error = None

    def __init__(self, server, name, save_name):
        self.server, self.save_name = server, save_name
        self.me = _Self()
        self.peers = {}
        self._notes, self._seq = [], 0
        if not server.on_hello(self.me, {"name": name, "version": VERSION}):
            raise ConnectionError(self.me.inbox[-1].get("text", "Could not start the game."))
        self._drain()
        NET.hostInfo(json.dumps(server.lobby_info()))

    def _drain(self, want=None):
        got = None
        for msg in self.me.inbox:
            if want and msg.get("type") == want:
                got = msg
            elif msg.get("text"):
                self._seq += 1
                self._notes.append({"n": self._seq, "day": None, "text": msg["text"]})
        self.me.inbox = []
        del self._notes[:-webui.MAX_NOTES]
        return got

    @property
    def notes(self):
        self._drain()
        return self._notes

    @property
    def seq(self):
        self._drain()
        return self._seq

    def command(self, line):
        self.server.on_message(self.me, {"type": "cmd", "line": line})
        r = self._drain("out")
        NET.hostInfo(json.dumps(self.server.lobby_info()))
        return r.get("text", "") if r else ""

    def state(self):
        self.server.on_message(self.me, {"type": "state"})
        r = self._drain("state")
        if not r or r.get("data") is None:
            raise ConnectionError((r or {}).get("error") or "No game state")
        return r["data"]

    def pump(self):
        events = json.loads(str(NET.hostPoll()))
        for ev in events:
            cid, t = ev.get("c"), ev.get("t")
            if t == "open":
                self.peers[cid] = _Peer(cid)
                continue
            p = self.peers.get(cid)
            if p is None:
                continue
            if t == "line":
                try:
                    msg = json.loads(ev.get("d") or "")
                except ValueError:
                    continue
                try:
                    if not p.hello:
                        p.hello = True
                        if not self.server.on_hello(p, msg):
                            p.close()
                    else:
                        self.server.on_message(p, msg)
                except Exception:      # one bad message must not stop the game
                    traceback.print_exc()
            elif t == "close":
                self.server.on_close(p)
                del self.peers[cid]
        if events:
            NET.hostInfo(json.dumps(self.server.lobby_info()))
        return bool(events)

    def close(self):
        for p in list(self.peers.values()):
            self.server.on_close(p)
        self.server.on_close(self.me)
        self.server.stop()
        NET.hostStop()


# ------------------------------------------------------------------ joining
def join_game(b):
    name = (b.get("name") or "").strip()[:24]
    host = (b.get("host") or "").strip()
    if not name or not host:
        raise ValueError("Fill in your name and the host's address.")
    port = int(b.get("port") or 47474)
    APP.end_session()
    APP.session = PhoneClientSession(host, port, name)
    APP._remember(name)
    APP.settings["last_host"] = host
    storage.save_settings(APP.settings)
    return {"ok": True}


class PhoneClientSession:
    """Playing in someone else's game, through the app's connection."""
    kind = "multi"
    server = None
    save_name = None

    def __init__(self, host, port, name):
        r = json.loads(str(NET.netConnect(host, port, json.dumps({"type": "hello", "name": name, "version": VERSION}))))
        if not r.get("ok"):
            raise ConnectionError(r.get("error") or "Could not reach the host.")
        first = json.loads(r.get("first") or "{}")
        if first.get("type") == "error":
            NET.netClose()
            raise ConnectionError(first.get("text", "The host refused the connection."))
        self.alive, self.error = True, None
        self.host = bool(first.get("host"))
        self._notes, self._seq = [], 0
        self._note(first.get("text", ""))

    def _note(self, text):
        if text:
            self._seq += 1
            self._notes.append({"n": self._seq, "day": None, "text": text})
            del self._notes[:-webui.MAX_NOTES]

    def _take(self, line):
        """Handle one line from the host; returns it if it is a reply."""
        if line == CLOSED:
            if self.alive:
                self.alive = False
                self._note("\x01red\x02Disconnected from the host.\x03")
            return None
        try:
            msg = json.loads(line)
        except ValueError:
            return None
        t = msg.get("type")
        if t in ("out", "state"):
            return msg
        if t == "error":
            self.error = msg.get("text")
            self._note("\x01red\x02%s\x03" % self.error)
        else:
            self._note(msg.get("text", ""))
        return None

    def _poll(self):
        while self.alive:
            line = str(NET.netRecv(0))
            if not line:
                return
            self._take(line)

    @property
    def notes(self):
        self._poll()
        return self._notes

    @property
    def seq(self):
        self._poll()
        return self._seq

    def _ask(self, msg, want):
        self._poll()
        if not self.alive:
            raise ConnectionError(self.error or "Disconnected from the host.")
        err = str(NET.netSend(json.dumps(msg)) or "")
        if err:
            self.alive = False
            raise ConnectionError("Disconnected from the host.")
        while True:
            line = str(NET.netRecv(20000))
            if not line:
                raise ConnectionError("The host does not answer.")
            r = self._take(line)
            if not self.alive:
                raise ConnectionError(self.error or "Disconnected from the host.")
            if r and r.get("type") == want:
                return r

    def command(self, line):
        return self._ask({"type": "cmd", "line": line}, "out").get("text", "")

    def state(self):
        r = self._ask({"type": "state"}, "state")
        if r.get("data") is None:
            raise ConnectionError(r.get("error") or "No state from host")
        return r["data"]

    def close(self):
        self.alive = False
        NET.netClose()
