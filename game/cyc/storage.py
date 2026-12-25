"""Save games and settings, stored outside the install folder so updates and
uninstalling the program never touch them unless you ask."""
import json
import os
import sys
import time


def data_dir():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "ControlYourCompany")
    elif sys.platform == "darwin":
        path = os.path.expanduser("~/Library/Application Support/ControlYourCompany")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        path = os.path.join(base, "control-your-company")
    os.makedirs(os.path.join(path, "saves"), exist_ok=True)
    return path


def saves_dir():
    return os.path.join(data_dir(), "saves")


DEFAULTS = {"auto_update": True, "player_name": "", "last_host": "", "port": 47474, "color": True}


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(os.path.join(data_dir(), "settings.json")) as f:
            s.update(json.load(f))
    except (OSError, ValueError):
        pass
    return s


def save_settings(s):
    with open(os.path.join(data_dir(), "settings.json"), "w") as f:
        json.dump(s, f, indent=2)


def safe_name(name):
    keep = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in name).strip()
    return keep.replace(" ", "_") or "save"


KEEP_DAYS = 7          # previous days kept per game for rolling back
_saved_day = {}


def backups_dir():
    path = os.path.join(saves_dir(), "backups")
    os.makedirs(path, exist_ok=True)
    return path


def _keep_previous_day(path, name, state):
    """Before a save that starts a new game day, keep a copy of the save as it was at the end of the day before."""
    day = state.get("day")
    prev = _saved_day.get(name)
    if prev is None and os.path.exists(path):
        try:
            with open(path) as f:
                prev = json.load(f).get("day")
        except (OSError, ValueError):
            prev = None
    _saved_day[name] = day
    if prev is None or day is None or prev == day or not os.path.exists(path):
        return
    import shutil
    shutil.copyfile(path, os.path.join(backups_dir(), "%s.day%d.json" % (safe_name(name), prev)))
    for _d, p in backups(name)[KEEP_DAYS:]:
        try:
            os.remove(p)
        except OSError:
            pass


def backups(name):
    """[(day, path)] of the kept previous days of a game, newest first."""
    pre = safe_name(name) + ".day"
    out = []
    for fn in os.listdir(backups_dir()):
        if fn.startswith(pre) and fn.endswith(".json") and fn[len(pre):-5].isdigit():
            out.append((int(fn[len(pre):-5]), os.path.join(backups_dir(), fn)))
    return sorted(out, reverse=True)


def rollback(name):
    """Go back to the previous kept day of a game. Returns the day it is back at."""
    path = os.path.join(saves_dir(), safe_name(name) + ".json")
    with open(path) as f:
        now = json.load(f).get("day")
    older = [(d, p) for d, p in backups(name) if now is None or d < now]
    if not older:
        raise ValueError("There is no earlier day kept for this game (days are kept from version 1.19.3 on).")
    day, src = older[0]
    st = load_settings()                  # rolled back by hand: the one-time rollback is not needed any more
    todo = _pending_rollbacks(st)
    if name in todo:
        todo.remove(name)
        save_settings(st)
    os.replace(src, path)
    _saved_day[name] = day
    for d, p in backups(name):            # days after the one we went back to are gone
        if d >= day:
            os.remove(p)
    return day


def save_game(state, name):
    path = os.path.join(saves_dir(), safe_name(name) + ".json")
    _keep_previous_day(path, name, state)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)
    return path


def _pending_rollbacks(s):
    """The saves that existed when version 1.19.5 first ran: they go back one day once (the planning fix of
    1.19.4 is then applied to that day). Games started later are never rolled back automatically."""
    if "rollback_1195" not in s:
        s["rollback_1195"] = [n for n, _t in list_saves() if backups(n)]
        save_settings(s)
    return s["rollback_1195"]


def one_time_rollback(name):
    """Roll an existing save back one game day the first time it is loaded with this version. Returns the day or None."""
    s = load_settings()
    todo = _pending_rollbacks(s)
    if name not in todo:
        return None
    todo.remove(name)
    save_settings(s)
    try:
        return rollback(name)
    except (ValueError, OSError):
        return None


def load_game(name):
    one_time_rollback(name)
    path = os.path.join(saves_dir(), safe_name(name) + ".json")
    with open(path) as f:
        return json.load(f)


def list_saves():
    out = []
    for fn in os.listdir(saves_dir()):
        if fn.endswith(".json"):
            p = os.path.join(saves_dir(), fn)
            out.append((fn[:-5], time.strftime("%d-%m-%Y %H:%M", time.localtime(os.path.getmtime(p)))))
    return sorted(out, key=lambda x: x[1], reverse=True)
