"""Bridge for the Android app. There the game runs in Pyodide (Python compiled to
WebAssembly) inside the app's web view, and the game window calls handle()
instead of the local web server. Multiplayer needs network sockets, which the
app does not have, so it is single player. Updates are downloaded by the app."""
import json
import traceback

from . import VERSION, storage, webui

APP = None
NOT_ON_ANDROID = ("host", "join", "discover")


def init():
    global APP
    APP = webui.App(storage.load_settings())
    return VERSION


def handle(method, route, body_json="", query_json="{}"):
    """Answer one request of the game window: returns JSON {"code": .., "data": ..}."""
    try:
        body = json.loads(body_json) if body_json else {}
        qs = {k: [v] for k, v in json.loads(query_json or "{}").items()}
        if route in NOT_ON_ANDROID:
            raise ValueError("Multiplayer is not available in the Android app. Play it on a computer to host or join a game.")
        if route in ("update/check", "update/install", "quit"):
            raise ValueError("The app handles this itself.")
        data = webui.route_api(APP, method, route, body, qs)
        if route == "home":
            data = dict(data, platform="android", lan_ip=None)
        return json.dumps({"code": 200, "data": data})
    except (ValueError, KeyError, OSError, ConnectionError) as e:
        return json.dumps({"code": 400, "data": {"error": str(e)}})
    except Exception as e:  # keep the app alive
        traceback.print_exc()
        return json.dumps({"code": 500, "data": {"error": "Internal error: %r" % e}})


def save_now():
    """Save the running game (the app calls this when it goes to the background)."""
    if APP and APP.session:
        APP.session.save()
        return True
    return False
