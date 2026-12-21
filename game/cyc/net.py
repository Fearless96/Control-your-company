"""Multiplayer for up to 4 players: one player hosts, friends join over the
local network (or the internet with port forwarding / a virtual LAN such as
Tailscale, ZeroTier or Radmin VPN), just like hosting a co-op lobby.

The host runs the authoritative game. Every player only ever receives the
output of their own commands, their own company reports and the shared
global news. Company internals stay private."""
import json
import socket
import threading

from . import VERSION, storage
from .util import render, c, fmt_day

MAX_PLAYERS = 4
DISCOVERY_PORT = 47475


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class _Client:
    def __init__(self, conn, addr):
        self.conn = conn
        self.addr = addr
        self.pid = None
        self.lock = threading.Lock()

    def send(self, **msg):
        data = (json.dumps(msg) + "\n").encode("utf-8")
        with self.lock:
            try:
                self.conn.sendall(data)
            except OSError:
                pass

    def close(self):
        try:
            self.conn.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class Server:
    def __init__(self, game, port, save_name, host_name, lobby_name="Control your Company", listen=True):
        self.g = game
        self.g.s["mode"] = "multi"
        self.port = port
        self.save_name = save_name
        self.host_pid = host_name.strip().lower()
        self.lobby_name = lobby_name
        self.lock = threading.RLock()
        self.clients = {}
        self.running = True
        self.g.on_save = self.autosave
        self.sock = None
        if listen:      # the Android app does its networking in Java instead
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(("0.0.0.0", port))
            self.sock.listen(8)

    def autosave(self):
        try:
            storage.save_game(self.g.s, self.save_name)
        except OSError:
            pass

    def start(self):
        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._discovery_loop, daemon=True).start()

    def stop(self):
        self.running = False
        self.autosave()
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass

    # ---------------------------------------------------------------- network
    def lobby_info(self):
        """What 'find games on your network' shows about this game."""
        return {"name": self.lobby_name, "port": self.port, "version": VERSION,
                "players": len(self.g.connected), "host": self.g.s["players"].get(self.host_pid, {}).get("name", "")}

    def _discovery_loop(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", DISCOVERY_PORT))
        except OSError:
            return
        s.settimeout(1.0)
        while self.running:
            try:
                data, addr = s.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            if data.strip() == b"CYC_DISCOVER":
                try:
                    s.sendto(json.dumps(self.lobby_info()).encode(), addr)
                except OSError:
                    pass

    def _accept_loop(self):
        while self.running:
            try:
                conn, addr = self.sock.accept()
            except OSError:
                break
            threading.Thread(target=self._handle, args=(_Client(conn, addr),), daemon=True).start()

    def _flush(self):
        for target, text in self.g.drain():
            for cl in list(self.clients.values()):
                if target is None or cl.pid == target:
                    cl.send(type="note", text=text)

    def _handle(self, cl):
        f = cl.conn.makefile("r", encoding="utf-8", newline="\n")
        try:
            if not self.on_hello(cl, json.loads(f.readline() or "{}")):
                return
            for line in f:
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                self.on_message(cl, msg)
        except (OSError, ValueError):
            pass
        finally:
            self.on_close(cl)
            try:
                cl.conn.close()
            except OSError:
                pass

    # The game side of a connection. Used by the threads above and, in the
    # Android app, by mobile.py (which gets the network traffic from Java).
    def on_hello(self, cl, hello):
        """A player connects. Returns False when they are refused."""
        name = str(hello.get("name", "")).strip()[:24]
        if hello.get("version") != VERSION:
            cl.send(type="error", text="The host runs version %s, you have %s. Both players need the same version (updates install automatically at start-up)." % (VERSION, hello.get("version")),
                    version=VERSION)
            return False
        if not name:
            cl.send(type="error", text="Please choose a player name.")
            return False
        pid = name.lower()
        with self.lock:
            if pid in self.clients:
                cl.send(type="error", text="A player called %s is already connected." % name)
                return False
            if len(self.clients) >= MAX_PLAYERS:
                cl.send(type="error", text="The game is full (%d players)." % MAX_PLAYERS)
                return False
            if pid not in self.g.s["players"] and len(self.g.s["players"]) >= MAX_PLAYERS and pid != self.host_pid:
                cl.send(type="error", text="This saved game already has %d players." % MAX_PLAYERS)
                return False
            self.g.add_player(name)
            cl.pid = pid
            self.clients[pid] = cl
            self.g.connected.add(pid)
            self.g.out(None, c("%s joined the game." % name, "green"))
            comp = self.g.active(pid)
            welcome = "Welcome %s! It is %s." % (name, fmt_day(self.g.s["day"]))
            if comp is None:
                welcome += "\nCreate your company: newcompany <name> | <field> | <city>\n" \
                           "Fields: electrical, plumbing, networking. Type 'help' for all commands."
            else:
                welcome += " You run %s. Type 'status'." % comp["name"]
            cl.send(type="welcome", text=welcome, host=(pid == self.host_pid))
            self._flush()
        return True

    def on_message(self, cl, msg):
        """One message from a connected player: a command or a request for the game state."""
        pid = cl.pid
        if msg.get("type") == "state":
            from . import uistate
            with self.lock:
                try:
                    cl.send(type="state", data=uistate.snapshot(self.g, pid))
                except Exception as e:
                    cl.send(type="state", data=None, error=repr(e))
            return
        if msg.get("type") != "cmd":
            return
        text = str(msg.get("line", ""))[:2000]
        with self.lock:
            if text.startswith("/"):
                out = self._host_command(pid, text)
            else:
                try:
                    out = self.g.execute(pid, text)
                except Exception as e:  # never let one bad command kill the server
                    out = c("Internal error: %r" % e, "red")
            cl.send(type="out", text=out)
            self._flush()

    def on_close(self, cl):
        with self.lock:
            if cl.pid and self.clients.get(cl.pid) is cl:
                del self.clients[cl.pid]
                self.g.connected.discard(cl.pid)
                self.g.out(None, c("%s left the game." % self.g.s["players"][cl.pid]["name"], "yellow"))
                self._maybe_advance()
                self._flush()

    def _maybe_advance(self):
        self.g.try_advance()

    def _host_command(self, pid, text):
        parts = text[1:].split()
        cmd = parts[0].lower() if parts else ""
        if cmd in ("help", "?"):
            return "Host commands: /force (end the day for everybody), /jump (skip ahead for everybody), /kick <name>, /save, /info"
        if pid != self.host_pid:
            return "Only the host can use / commands."
        if cmd == "force":
            self.g.advance()
            return "Day forced to advance."
        if cmd == "jump":
            n = self.g.jump()
            return "Jumped ahead %d day(s)." % n
        if cmd == "save":
            self.autosave()
            return "Game saved as '%s'." % self.save_name
        if cmd == "kick" and len(parts) > 1:
            target = self.clients.get(parts[1].lower())
            if not target or target.pid == self.host_pid:
                return "No such player."
            target.send(type="error", text="You were removed from the game by the host.")
            target.close()
            return "Kicked %s." % parts[1]
        if cmd == "info":
            return "Hosting on %s:%d, save '%s', %d/%d players online." % (local_ip(), self.port, self.save_name, len(self.clients), MAX_PLAYERS)
        return "Unknown host command. Try /help"


def discover(timeout=1.5):
    """Find games on the local network."""
    found = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(timeout)
    try:
        s.sendto(b"CYC_DISCOVER", ("255.255.255.255", DISCOVERY_PORT))
        s.sendto(b"CYC_DISCOVER", ("127.0.0.1", DISCOVERY_PORT))
        while True:
            data, addr = s.recvfrom(2048)
            info = json.loads(data.decode())
            info["ip"] = addr[0]
            if not any(x["ip"] == info["ip"] and x["port"] == info["port"] for x in found):
                found.append(info)
    except (socket.timeout, OSError, ValueError):
        pass
    finally:
        s.close()
    if len(found) > 1:  # the same game on this PC answers on two addresses
        found = [x for x in found if x["ip"] != "127.0.0.1" or
                 not any(y["port"] == x["port"] and y["ip"] != "127.0.0.1" for y in found)]
    return found


def run_client(host, port, name, color=True, input_fn=input):
    """Interactive multiplayer client. Returns when the player quits."""
    try:
        conn = socket.create_connection((host, port), timeout=10)
    except OSError as e:
        print("Could not connect to %s:%d (%s)." % (host, port, e))
        return
    conn.settimeout(None)
    conn.sendall((json.dumps({"type": "hello", "name": name, "version": VERSION}) + "\n").encode())
    f = conn.makefile("r", encoding="utf-8", newline="\n")
    state = {"alive": True, "error": None}
    got_reply = threading.Event()

    def show(text):
        if text:
            print(render(text, color))

    def receiver():
        try:
            for line in f:
                msg = json.loads(line)
                t = msg.get("type")
                if t == "error":
                    state["error"] = msg.get("text")
                    show(c(msg.get("text", ""), "red"))
                    break
                show(msg.get("text", ""))
                if t in ("out", "welcome"):
                    got_reply.set()
        except (OSError, ValueError):
            pass
        state["alive"] = False
        got_reply.set()

    threading.Thread(target=receiver, daemon=True).start()
    got_reply.wait(10)
    got_reply.clear()
    while state["alive"]:
        try:
            line = input_fn("> ")
        except (EOFError, KeyboardInterrupt):
            break
        if not state["alive"]:
            break
        if line.strip().lower() in ("quit", "exit", "leave"):
            break
        if not line.strip():
            continue
        try:
            conn.sendall((json.dumps({"type": "cmd", "line": line}) + "\n").encode())
        except OSError:
            break
        got_reply.wait(15)
        got_reply.clear()
    try:
        conn.close()
    except OSError:
        pass
    if not state["alive"] and not state["error"]:
        print("Disconnected from the host.")
