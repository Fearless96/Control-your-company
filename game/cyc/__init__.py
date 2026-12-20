"""Control your Company - a text based technical services company management game."""
import os

_here = os.path.dirname(os.path.abspath(__file__))
try:
    with open(os.path.join(os.path.dirname(_here), "VERSION")) as _f:
        VERSION = _f.read().strip()
except OSError:
    VERSION = "0.0.0"

GAME_NAME = "Control your Company"
REPO = "Fearless96/control-your-company"
