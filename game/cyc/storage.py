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


def save_game(state, name):
    path = os.path.join(saves_dir(), safe_name(name) + ".json")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)
    return path


def load_game(name):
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
