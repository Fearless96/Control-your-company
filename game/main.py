#!/usr/bin/env python3
"""Control your Company - start menu."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if sys.version_info < (3, 7):
    print("Control your Company needs Python 3.7 or newer.")
    sys.exit(1)

from cyc import VERSION, GAME_NAME, data, storage, updater, net  # noqa: E402
from cyc.engine import Game  # noqa: E402
from cyc.util import render, c  # noqa: E402

SETTINGS = storage.load_settings()


def say(text=""):
    print(render(text, SETTINGS.get("color", True)))


def ask(prompt, default=None, choices=None):
    while True:
        suffix = " [%s]" % default if default else ""
        try:
            val = input("%s%s: " % (prompt, suffix)).strip()
        except EOFError:
            sys.exit(0)
        if not val and default is not None:
            val = str(default)
        if not val:
            continue
        if choices and val.lower() not in choices:
            say(c("Choose one of: %s" % ", ".join(choices), "red"))
            continue
        return val


def banner():
    say(c(r"""
   ____            _             _
  / ___|___  _ __ | |_ _ __ ___ | |  _   _  ___  _   _ _ __
 | |   / _ \| '_ \| __| '__/ _ \| | | | | |/ _ \| | | | '__|
 | |__| (_) | | | | |_| | | (_) | | | |_| | (_) | |_| | |
  \____\___/|_| |_|\__|_|  \___/|_|  \__, |\___/ \__,_|_|
              ____                   |___/
             / ___|___  _ __ ___  _ __   __ _ _ __  _   _
            | |   / _ \| '_ ` _ \| '_ \ / _` | '_ \| | | |
            | |__| (_) | | | | | | |_) | (_| | | | | |_| |
             \____\___/|_| |_| |_| .__/ \__,_|_| |_|\__, |
                                 |_|                |___/  """, "cyan", "b"))
    say(c("  Run a technical installation company - version %s" % VERSION, "dim"))


def player_name():
    name = ask("Your player name", SETTINGS.get("player_name") or None)
    SETTINGS["player_name"] = name
    storage.save_settings(SETTINGS)
    return name


def setup_company(g, pid):
    say(c("\nFound your company", "b"))
    cname = ask("Company name")
    say("Start in one technical field (you can branch out later):")
    for f in data.ROOT_FIELDS:
        say("  %-11s %s" % (f, data.FIELDS[f]["name"]))
    field = ask("Field", "electrical", data.ROOT_FIELDS)
    say("Cities: " + ", ".join(sorted(data.CITIES)))
    while True:
        city = ask("Home city", data.DEFAULT_CITY)
        try:
            return g.create_company_for(pid, cname, field.lower(), city)
        except Exception as e:
            say(c(str(e), "red"))


# ------------------------------------------------------------------ single player
def single_player(state=None, save_name=None):
    g = Game(state, mode="single")
    g.s["mode"] = "single"
    name = player_name() if state is None else None
    if state is None:
        pid = g.add_player(name)
        comp = setup_company(g, pid)
        save_name = comp["name"]
    else:
        pid = next(iter(g.s["players"]))
    g.connected = {pid}
    g.on_save = lambda: storage.save_game(g.s, save_name)
    g.drain()
    say(g.execute(pid, "status"))
    say(c("Type 'help' for all commands, 'guide' for a walkthrough, 'save' and 'quit'.", "dim"))
    while True:
        try:
            line = input("> ")
        except (EOFError, KeyboardInterrupt):
            line = "quit"
        low = line.strip().lower()
        if low in ("quit", "exit"):
            storage.save_game(g.s, save_name)
            say("Game saved as '%s'. See you next time!" % save_name)
            return
        if low == "save":
            say("Saved to %s" % storage.save_game(g.s, save_name))
            continue
        try:
            out = g.execute(pid, line)
        except Exception as e:  # keep the game alive no matter what
            out = c("Internal error: %r (please report it)" % e, "red")
        if out:
            say(out)
        for _, text in g.drain():
            say(text)


def choose_save():
    saves = storage.list_saves()
    if not saves:
        say("No saved games found.")
        return None
    for i, (n, t) in enumerate(saves, 1):
        say("  %d. %s  (%s)" % (i, n, t))
    v = ask("Number (0 = back)", "0")
    if not v.isdigit() or not 0 < int(v) <= len(saves):
        return None
    return saves[int(v) - 1][0]


# ------------------------------------------------------------------ multiplayer
def host_game():
    name = player_name()
    v = ask("1. New multiplayer game  2. Load a saved game", "1", ["1", "2"])
    state, save_name = None, None
    if v == "2":
        save_name = choose_save()
        if not save_name:
            return
        state = storage.load_game(save_name)
    else:
        save_name = "mp_" + ask("Name for this multiplayer game", "%s_lobby" % name)
    port = int(ask("Port", SETTINGS.get("port", 47474)))
    g = Game(state, mode="multi")
    try:
        server = net.Server(g, port, save_name, name, lobby_name="%s's game" % name)
    except OSError as e:
        say(c("Could not open port %d: %s" % (port, e), "red"))
        return
    server.start()
    say(c("\nLobby open! Friends can join with:", "green", "b"))
    say("  Same network : choose 'Join' -> 'Search my network', or IP %s port %d" % (net.local_ip(), port))
    say("  Over internet: forward TCP port %d on your router to this PC, or use a virtual LAN" % port)
    say("                 (Tailscale / ZeroTier / Radmin VPN) and give friends that IP.")
    say("  Up to %d players. The day ends when everybody typed 'end'. Host commands: /help" % net.MAX_PLAYERS)
    net.run_client("127.0.0.1", port, name, SETTINGS.get("color", True))
    server.stop()
    say("Game saved as '%s'." % save_name)


def join_game():
    name = player_name()
    v = ask("1. Search my network  2. Enter an IP address", "1", ["1", "2"])
    host, port = None, SETTINGS.get("port", 47474)
    if v == "1":
        say("Searching...")
        games = net.discover()
        if not games:
            say("No games found on your network. Try entering the host's IP address.")
            v = "2"
        else:
            for i, gm in enumerate(games, 1):
                say("  %d. %s (host %s, %d players, v%s) at %s:%d" % (i, gm["name"], gm["host"], gm["players"], gm["version"], gm["ip"], gm["port"]))
            n = ask("Number", "1")
            if n.isdigit() and 0 < int(n) <= len(games):
                host, port = games[int(n) - 1]["ip"], games[int(n) - 1]["port"]
    if v == "2":
        host = ask("Host IP address", SETTINGS.get("last_host") or None)
        port = int(ask("Port", port))
        SETTINGS["last_host"] = host
        storage.save_settings(SETTINGS)
    if host:
        net.run_client(host, int(port), name, SETTINGS.get("color", True))


# ------------------------------------------------------------------ settings & updates
def settings_menu():
    while True:
        say("\n1. Automatic updates: %s" % ("ON" if SETTINGS["auto_update"] else "OFF"))
        say("2. Colours: %s" % ("ON" if SETTINGS.get("color", True) else "OFF"))
        say("3. Default port: %s" % SETTINGS.get("port", 47474))
        say("4. Show save folder")
        say("0. Back")
        v = ask("Choice", "0")
        if v == "1":
            SETTINGS["auto_update"] = not SETTINGS["auto_update"]
        elif v == "2":
            SETTINGS["color"] = not SETTINGS.get("color", True)
        elif v == "3":
            SETTINGS["port"] = int(ask("Port", SETTINGS.get("port", 47474)))
        elif v == "4":
            say(storage.saves_dir())
        else:
            storage.save_settings(SETTINGS)
            return
        storage.save_settings(SETTINGS)


def check_updates():
    say("Checking %s ..." % updater.REPO)
    remote = updater.check()
    if remote is None:
        say("Could not reach GitHub. Are you online?")
    elif updater.newer(remote):
        if ask("Version %s is available (you have %s). Install now? (y/n)" % (remote, VERSION), "y", ["y", "n"]) == "y":
            try:
                updater.apply_update(say)
                say("Updated. Restarting...")
                updater.restart()
            except Exception as e:
                say(c("Update failed: %s" % e, "red"))
    else:
        say("You have the latest version (%s)." % VERSION)


def window_mode():
    """Play in the game window (the default)."""
    from cyc import webui
    say(c("Opening the game window...", "cyan"))
    webui.serve(SETTINGS, open_browser="--no-browser" not in sys.argv, log=say)
    say("Game closed. See you next time!")


def main():
    if "--version" in sys.argv:
        print(VERSION)
        return
    if "--no-update" not in sys.argv:
        updater.auto_update(SETTINGS, say)
    if "--text" not in sys.argv:
        banner()
        try:
            return window_mode()
        except OSError as e:
            say(c("The game window could not start (%s). Using the text version." % e, "yellow"))
    else:
        banner()
    while True:
        say("\n" + c("MAIN MENU", "b"))
        say("  W. Open the game window")
        say("  1. New single player game")
        say("  2. Load single player game")
        say("  3. Host multiplayer game (up to 4 players)")
        say("  4. Join multiplayer game")
        say("  5. Settings")
        say("  6. Check for updates")
        say("  0. Quit")
        v = ask("Choice", "1")
        if v == "1":
            single_player()
        elif v == "2":
            n = choose_save()
            if n:
                st = storage.load_game(n)
                if st.get("mode") == "multi":
                    say("That is a multiplayer save: use 'Host multiplayer game' -> 'Load'.")
                else:
                    single_player(st, n)
        elif v == "3":
            host_game()
        elif v == "4":
            join_game()
        elif v == "5":
            settings_menu()
        elif v == "6":
            check_updates()
        elif v.lower() == "w":
            return window_mode()
        elif v in ("0", "q", "quit"):
            say("Goodbye!")
            return


if __name__ == "__main__":
    main()
