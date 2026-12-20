#!/bin/sh
# Control your Company - uninstaller for Linux and macOS
APP="Control your Company"
if [ "$(uname)" = "Darwin" ]; then
  DEST="$HOME/Applications/ControlYourCompany"
  SAVES="$HOME/Library/Application Support/ControlYourCompany"
else
  DEST="${XDG_DATA_HOME:-$HOME/.local/share}/control-your-company-app"
  SAVES="${XDG_DATA_HOME:-$HOME/.local/share}/control-your-company"
fi
printf "Remove %s from this computer? (y/N) " "$APP"; read a
[ "$a" = "y" ] || { echo "Nothing was removed."; exit 0; }
rm -rf "$DEST"
rm -f "$HOME/.local/bin/control-your-company" "$HOME/.local/share/applications/control-your-company.desktop" "$HOME/Desktop/$APP.command"
if [ -d "$SAVES" ]; then
  printf "Also delete your saved games and settings in %s ? (y/N) " "$SAVES"; read b
  if [ "$b" = "y" ]; then rm -rf "$SAVES"; echo "Saved games deleted."; else echo "Your saved games were kept."; fi
fi
echo "$APP has been uninstalled."
