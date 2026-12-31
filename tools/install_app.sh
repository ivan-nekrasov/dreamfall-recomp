#!/bin/zsh
# Install the built app as ~/Applications/Dreamfall.app for the Finder. It plays the files in
# original/ and keeps settings, saves, shaders and the log of the last run in ~/Library/Application Support/DreamfallRecomp;
# build/profile-app is linked there so tools/run_app.sh and Finder share the same saves.
set -euo pipefail

cd "$(dirname "$0")/.."
HERE="$PWD"
SRC_APP="$HERE/build/DreamfallRecomp.app"
APP="$HOME/Applications/Dreamfall.app"
DATA="$HOME/Library/Application Support/DreamfallRecomp"
EXPECTED_ID="local.dreamfall-recomp"

die() { print -u2 "Error: $*"; exit 1; }

[[ -d "$SRC_APP" ]] || die "Built app not found at $SRC_APP. Run ./setup.sh first."
pgrep -qf 'MacOS/DreamfallRecomp' && die "Dreamfall is running; close it first."

# Locate dreamfall.exe (case-insensitive) before touching any installed files
EXE=""
if [[ -d "$HERE/original" ]]; then
  for f in "$HERE"/original/*(N); do
    if [[ "${f:t:l}" == "dreamfall.exe" ]]; then
      EXE="$f"
      break
    fi
  done
fi
[[ -n "$EXE" ]] || die "dreamfall.exe not found in $HERE/original"

# If an existing Dreamfall.app is present, verify it belongs to this port before replacing it
if [[ -e "$APP" || -L "$APP" ]]; then
  [[ ! -L "$APP" && -d "$APP" ]] || die "Refusing to replace $APP (not a regular .app bundle)."
  EXISTING_ID="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP/Contents/Info.plist" 2>/dev/null || true)"
  if [[ "$EXISTING_ID" != "$EXPECTED_ID" ]]; then
    die "Refusing to overwrite $APP (CFBundleIdentifier is '${EXISTING_ID:-unknown}', expected '$EXPECTED_ID')."
  fi
fi

mkdir -p "$DATA" "$HOME/Applications"

# Stage, patch plist, sign and verify next to the destination before touching the existing app
STAGE="$HOME/Applications/.Dreamfall.app.staging.$$"
BACKUP="$HOME/Applications/.Dreamfall.app.prev.$$"
cleanup() {
  rm -rf "$STAGE"
  if [[ -d "$BACKUP" && ! -d "$APP" ]]; then
    mv "$BACKUP" "$APP"
  fi
}
trap cleanup EXIT

cp -R "$SRC_APP" "$STAGE"
for K V in CFBundleName Dreamfall LSApplicationCategoryType public.app-category.adventure-games; do
  plutil -replace "$K" -string "$V" "$STAGE/Contents/Info.plist"
done
codesign --force --deep --sign - "$STAGE"
codesign --verify --deep --strict "$STAGE"

# Atomically swap the verified bundle into place (rollback on failure via trap)
if [[ -d "$APP" ]]; then
  mv "$APP" "$BACKUP"
fi
mv "$STAGE" "$APP"
rm -rf "$BACKUP"
touch "$APP"

# Migrate any legacy build/profile-app without clobbering user files, and link build/profile-app -> DATA
mkdir -p "$HERE/build"
if [[ -d "$HERE/build/profile-app" && ! -L "$HERE/build/profile-app" ]]; then
  cp -Rpn "$HERE/build/profile-app/" "$DATA/" || true
  if [[ -d "$HERE/build/profile-app/saves" ]]; then
    for sav in "$HERE/build/profile-app/saves"/*(N); do
      dst="$DATA/saves/${sav:t}"
      [[ -e "$dst" ]] || die "Save migration check failed: $dst missing"
    done
  fi
  mv "$HERE/build/profile-app" "$HERE/build/profile-app.before.$$"
  ln -s "$DATA" "$HERE/build/profile-app"
elif [[ ! -e "$HERE/build/profile-app" && ! -L "$HERE/build/profile-app" ]]; then
  ln -s "$DATA" "$HERE/build/profile-app"
fi

[[ -d "$HERE/build/warm" && ! -d "$DATA/shaders" ]] && cp -R "$HERE/build/warm" "$DATA/shaders"

# Atomically update game-path.txt after successful install
TMP_PATH="$DATA/.game-path.txt.$$"
print -r -- "$EXE" > "$TMP_PATH"
mv -f "$TMP_PATH" "$DATA/game-path.txt"

echo "Installed $APP"
