#!/bin/zsh
# Build Dreamfall.app from source.
#
#   ./build.sh                        dist/Dreamfall.app, which asks for the game when it is opened
#   ./build.sh --install <GOG .exe or game folder>
#                                     the same, then the game itself, all in the terminal: ready to play
#   ./build.sh --image                the disk image that is released
#
# Needs Apple silicon, Xcode or its Command Line Tools, and Python 3.11.4 or newer.
set -euo pipefail
cd "$(dirname "$0")"

die() { print -u2 "Error: $*"; exit 1; }

mode=${1:-} source=
case $mode in
  ""|--image) (( $# <= 1 )) || die "see the top of build.sh" ;;
  --install)
    (( $# == 2 )) || die "usage: ./build.sh --install <setup_dreamfall_....exe or the folder of the game>"
    source=$OLDPWD/$2; [[ $2 == /* ]] && source=$2
    [[ -e $source ]] || die "not found: $source" ;;
  *) die "unknown option $mode; see the top of build.sh" ;;
esac

[[ "$PWD" != *[[:space:]]* ]] || die "FFmpeg cannot be built below a folder with a space in its name: $PWD"
[[ "$(uname -sm)" == "Darwin arm64" ]] || die "an Apple silicon Mac is needed."
xcrun --find clang >/dev/null 2>&1 || die "install the Command Line Tools first: xcode-select --install"

if [[ ! -x .venv/bin/python ]]; then
  for python in python3.13 python3.12 python3.11 python3; do
    command -v $python >/dev/null && $python -c 'import sys; sys.exit(sys.version_info < (3, 11, 4))' && break
    python=
  done
  [[ -n $python ]] || die "Python 3.11.4 or newer is needed, for example: brew install python@3.13"
  $python -m venv .venv
fi
export PATH="$PWD/.venv/bin:$PATH"
pip install --quiet --disable-pip-version-check -r kit/requirements-build.txt

python kit/tools/build.py --game-dir "$PWD" --target app
python kit/builder/toolchain.py build/toolchain
package=(python kit/tools/package_mac.py --game-dir . --toolchain build/toolchain --out dist)
if [[ $mode == --image ]]; then
  $package
else
  $package --no-image
fi
[[ $mode == --install ]] || exit 0

tools=build/toolchain
screen=$(osascript -l JavaScript -e 'ObjC.import("AppKit"); var s = $.NSScreen.mainScreen;
  var r = s.convertRectToBacking(s.frame); Math.round(r.size.width) + "x" + Math.round(r.size.height)')
$tools/python/bin/python3 -I kit/builder/build_game.py --game-dir . --source "$source" --screen "$screen" \
  --data "$HOME/Library/Application Support/DreamfallRecomp" \
  --innoextract $tools/innoextract --cc "$PWD/$tools/zig/zig" cc
place=/Applications; [[ -w $place ]] || { place=~/Applications; mkdir -p $place }
if [[ -e $place/Dreamfall.app ]]; then
  [[ "$(defaults read "$place/Dreamfall.app/Contents/Info" CFBundleIdentifier 2>/dev/null)" == local.dreamfall-recomp ]] ||
    die "$place/Dreamfall.app is another app. The game is built; open dist/Dreamfall.app."
  rm -rf "$place/Dreamfall.app"
fi
cp -cR dist/Dreamfall.app $place/
print "Ready to play: $place/Dreamfall.app"
