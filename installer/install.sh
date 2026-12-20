#!/bin/sh
# Control your Company - installer for Linux and macOS (current user, no root needed)
set -e
APP="Control your Company"
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$HERE/files/game" ]; then FILES="$HERE/files"; else FILES="$(dirname "$HERE")"; fi
if [ "$(uname)" = "Darwin" ]; then
  DEST="$HOME/Applications/ControlYourCompany"
else
  DEST="${XDG_DATA_HOME:-$HOME/.local/share}/control-your-company-app"
fi
BIN="$HOME/.local/bin"
VERSION="$(cat "$FILES/game/VERSION")"
echo ""
echo "=== $APP $VERSION - installer ==="
echo "Install folder: $DEST"

PY=""
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3,7) else 1)' 2>/dev/null; then
    PY="$(command -v "$p")"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.7+ is required but was not found."
  if [ "$(uname)" = "Darwin" ]; then
    echo "Install it with:  xcode-select --install   or   brew install python   or from https://www.python.org"
  elif command -v apt-get >/dev/null 2>&1; then
    printf "Install it now with 'sudo apt-get install -y python3'? (Y/n) "; read a
    if [ "$a" != "n" ]; then sudo apt-get install -y python3; PY="$(command -v python3)"; fi
  elif command -v dnf >/dev/null 2>&1; then
    printf "Install it now with 'sudo dnf install -y python3'? (Y/n) "; read a
    if [ "$a" != "n" ]; then sudo dnf install -y python3; PY="$(command -v python3)"; fi
  else
    echo "Install python3 with your package manager and run this installer again."
  fi
  [ -n "$PY" ] || exit 1
fi
echo "Using Python: $PY"

mkdir -p "$DEST" "$BIN"
cp -R "$FILES/game/." "$DEST/"
cp "$FILES/installer/uninstall.sh" "$DEST/uninstall.sh"
chmod +x "$DEST/uninstall.sh"

cat > "$BIN/control-your-company" <<LAUNCH
#!/bin/sh
cd "$DEST" && exec "$PY" main.py "\$@"
LAUNCH
chmod +x "$BIN/control-your-company"

if [ "$(uname)" = "Darwin" ]; then
  CMDF="$HOME/Desktop/$APP.command"
  printf '#!/bin/sh\n"%s"\n' "$BIN/control-your-company" > "$CMDF"
  chmod +x "$CMDF"
  echo "A launcher was placed on your Desktop: $APP.command"
else
  mkdir -p "$HOME/.local/share/applications"
  cat > "$HOME/.local/share/applications/control-your-company.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=$APP
Comment=Run your own technical installation company
Exec=$BIN/control-your-company
Terminal=true
Icon=utilities-terminal
Categories=Game;StrategyGame;
DESK
fi

echo ""
echo "Installed! Start the game with:  control-your-company"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "(Add $BIN to your PATH, or run $BIN/control-your-company)";; esac
echo "Uninstall later with:  sh \"$DEST/uninstall.sh\""
echo "The game updates itself automatically from GitHub when a new version is released."
