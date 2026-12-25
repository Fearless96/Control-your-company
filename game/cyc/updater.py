"""Remote updates straight from the GitHub repository.

The game compares its VERSION with the VERSION file on the main branch of
the repository. When a newer version exists it downloads the repository
archive and replaces the game files in the install folder. Saves and
settings live elsewhere and are never touched."""
import io
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile

from . import VERSION, REPO

BRANCH = "main"
VERSION_URL = "https://raw.githubusercontent.com/%s/%s/game/VERSION" % (REPO, BRANCH)
ARCHIVE_URL = "https://codeload.github.com/%s/zip/refs/heads/%s" % (REPO, BRANCH)
INSTALL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ver(v):
    out = []
    for part in v.strip().split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out)


def _get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "ControlYourCompany-updater"})
    import ssl      # imported here: the Android app (Pyodide) has no ssl module
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return r.read()


def newer(remote, local=VERSION):
    return _ver(remote) > _ver(local)


def check():
    """Return the remote version string, or None when offline."""
    try:
        import time    # a fresh answer: the plain address is cached for minutes after a push
        return _get(VERSION_URL + "?t=%d" % time.time(), timeout=6).decode().strip()
    except Exception:
        return None


def apply_update(log=print):
    """Download the latest game and install it over the current one."""
    log("Downloading the latest version...")
    blob = _get(ARCHIVE_URL, timeout=60)
    zf = zipfile.ZipFile(io.BytesIO(blob))
    names = zf.namelist()
    root = names[0].split("/")[0]
    prefix = root + "/game/"
    tmp = tempfile.mkdtemp(prefix="cyc-update-")
    try:
        for n in names:
            if n.startswith(prefix) and not n.endswith("/"):
                rel = n[len(prefix):]
                if ".." in rel.split("/"):
                    continue
                dest = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(n) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        # installer scripts (the uninstaller lives in the install folder)
        for n in names:
            if n.startswith(root + "/installer/uninstall") and not n.endswith("/"):
                with zf.open(n) as src, open(os.path.join(tmp, os.path.basename(n)), "wb") as dst:
                    shutil.copyfileobj(src, dst)
        if not os.path.exists(os.path.join(tmp, "main.py")):
            raise RuntimeError("The downloaded archive does not contain the game.")
        backup = os.path.join(tempfile.gettempdir(), "cyc-backup")
        shutil.rmtree(backup, ignore_errors=True)
        shutil.copytree(os.path.join(INSTALL_DIR, "cyc"), os.path.join(backup, "cyc"))
        for dirpath, _, files in os.walk(tmp):
            for fn in files:
                src = os.path.join(dirpath, fn)
                rel = os.path.relpath(src, tmp)
                dest = os.path.join(INSTALL_DIR, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy2(src, dest)
                if fn.endswith(".sh"):
                    os.chmod(dest, 0o755)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with open(os.path.join(INSTALL_DIR, "VERSION")) as f:
        return f.read().strip()


def restart():
    args = [sys.executable, os.path.join(INSTALL_DIR, "main.py")] + [a for a in sys.argv[1:] if a != "--no-update"]
    if os.name == "nt":
        import subprocess
        subprocess.Popen(args)
        sys.exit(0)
    os.execv(sys.executable, args)


def auto_update(settings, log=print, interactive=True):
    """Check and install updates at start-up. Returns True when restarted."""
    if not settings.get("auto_update", True) or os.environ.get("CYC_NO_UPDATE"):
        return False
    if os.path.exists(os.path.join(INSTALL_DIR, "..", ".git")):
        return False  # running from a development checkout
    remote = check()
    if not remote or not newer(remote):
        return False
    log("A new version is available: %s (you have %s). Updating automatically..." % (remote, VERSION))
    try:
        v = apply_update(log)
        log("Updated to %s. Restarting..." % v)
        restart()
        return True
    except Exception as e:
        log("Update failed (%s). Continuing with %s." % (e, VERSION))
        return False
