#!/usr/bin/env python3
"""Build dist/ControlYourCompany-<version>.zip with installers and uninstallers."""
import os
import stat
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = open(os.path.join(ROOT, "game", "VERSION")).read().strip()
TOP = "ControlYourCompany-%s" % VERSION

README = """Control your Company %(v)s
=========================

A text based management game: run your own technical installation company.

INSTALL
  Windows       : double-click  Install-Windows.bat
                  (installs Python automatically if you don't have it)
  macOS / Linux : open a terminal in this folder and run:  sh install.sh

UNINSTALL
  Windows       : Start menu > Control your Company > Uninstall, Windows Settings > Apps,
                  or double-click Uninstall-Windows.bat
  macOS / Linux : sh uninstall.sh
  Your saved games are only removed if you say so.

UPDATES
  The game checks GitHub (Fearless96/Control-your-company) every time it starts
  and installs new versions automatically. You can switch this off in Settings.

MULTIPLAYER (up to 4 players)
  One player chooses "Host multiplayer game", the others choose "Join".
  On the same network friends find the game automatically. Over the internet,
  forward TCP port 47474 to the host or use a virtual LAN (Tailscale, ZeroTier,
  Radmin VPN) and join with the host's IP address.

Type 'guide' in the game for a walkthrough and 'help' for all commands.
"""


def add(z, src, arc, executable=False):
    info = zipfile.ZipInfo.from_file(src, arc)
    mode = 0o755 if executable else 0o644
    info.external_attr = (stat.S_IFREG | mode) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    with open(src, "rb") as f:
        z.writestr(info, f.read())


def build():
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    out = os.path.join(ROOT, "dist", TOP + ".zip")
    inst = os.path.join(ROOT, "installer")
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(TOP + "/README.txt", README % {"v": VERSION})
        add(z, os.path.join(inst, "install_windows.bat"), TOP + "/Install-Windows.bat")
        add(z, os.path.join(inst, "uninstall_windows.bat"), TOP + "/Uninstall-Windows.bat")
        add(z, os.path.join(inst, "install.sh"), TOP + "/install.sh", True)
        add(z, os.path.join(inst, "uninstall.sh"), TOP + "/uninstall.sh", True)
        for fn in sorted(os.listdir(inst)):
            add(z, os.path.join(inst, fn), TOP + "/files/installer/" + fn, fn.endswith(".sh"))
        game = os.path.join(ROOT, "game")
        for dirpath, dirs, files in os.walk(game):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for fn in sorted(files):
                if fn.endswith(".pyc"):
                    continue
                src = os.path.join(dirpath, fn)
                rel = os.path.relpath(src, game).replace(os.sep, "/")
                add(z, src, TOP + "/files/game/" + rel)
    print(out)
    return out


if __name__ == "__main__":
    build()
