#!/bin/zsh
# One-command build & install of Dreamfall for Apple Silicon macOS (no Ghidra needed).
#
# Usage:
#   ./setup.sh "/path/to/Dreamfall The Longest Journey"
#   ./setup.sh                    # if original/ is already linked or populated
set -euo pipefail

CALLER_PWD="$PWD"
RAW_SRC="${1:-}"

cd "$(dirname "$0")"
ROOT="$PWD"
EXPECTED_SHA="ad646a5ce390553e52025a0745ef2df27badaedb5defd34b2a0241c07bd6d063"
REQUIRED_DLLS=(msvcr71.dll msvcp71.dll mss32.dll mssmp3.asi mssvoice.asi mssdsp.flt mssds3d.flt mssdolby.flt msssrs.flt)

die() { print -u2 "Error: $*"; exit 1; }

find_ci() {
  local dir="$1" target="$2" f
  for f in "$dir"/*(N); do
    if [[ "${f:t:l}" == "$target" ]]; then
      print -r -- "$f"
      return 0
    fi
  done
  return 1
}

# 1. Platform & Xcode CLT check
if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  die "This port requires an Apple Silicon Mac (arm64 macOS)."
fi
if ! xcrun --find clang >/dev/null 2>&1; then
  die "Xcode Command Line Tools are required. Run: xcode-select --install"
fi

# 2. Find Python 3.11+
PYTHON=""
for cand in python3.11 python3.12 python3.13 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
      PYTHON="$(command -v "$cand")"
      break
    fi
  fi
done
if [[ -z "$PYTHON" ]]; then
  die "Python 3.11+ is required. Install it with: brew install python@3.11"
fi

# 3. Resolve & validate game folder BEFORE modifying any existing original/ link
GAME_DIR=""
if [[ -n "$RAW_SRC" ]]; then
  # Resolve relative to caller's working directory before we cd'd to ROOT
  if [[ "$RAW_SRC" != /* ]]; then
    RAW_SRC="$CALLER_PWD/$RAW_SRC"
  fi
  [[ -f "$RAW_SRC" && "${RAW_SRC:t:l}" == "dreamfall.exe" ]] && RAW_SRC="${RAW_SRC:h}"
  [[ -d "$RAW_SRC" ]] || die "Directory not found: $RAW_SRC"
  GAME_DIR="$(cd "$RAW_SRC" && pwd -P)"
else
  [[ -d "$ROOT/original" ]] || die "original/ not found. Pass your GOG Dreamfall folder: ./setup.sh \"/path/to/Dreamfall\""
  GAME_DIR="$(cd "$ROOT/original" && pwd -P)"
fi

EXE="$(find_ci "$GAME_DIR" "dreamfall.exe" || true)"
[[ -n "$EXE" ]] || die "dreamfall.exe not found in $GAME_DIR"

ACTUAL_SHA="$(shasum -a 256 "$EXE" | awk '{print $1}')"
if [[ "$ACTUAL_SHA" != "$EXPECTED_SHA" ]]; then
  die "Unsupported dreamfall.exe:\n  found SHA-256:    $ACTUAL_SHA\n  expected SHA-256: $EXPECTED_SHA\nCurrently only the GOG 1.0 (18470) Windows release is supported."
fi

for dll in "${REQUIRED_DLLS[@]}"; do
  find_ci "$GAME_DIR" "$dll" >/dev/null || die "Missing required runtime file '$dll' in $GAME_DIR"
done
[[ -f "$GAME_DIR/bin/res/startup.pak" ]] || die "Missing $GAME_DIR/bin/res/startup.pak (incomplete game folder)."
print "[1/5] Verified dreamfall.exe (GOG 1.0 / 18470) and required game files"

# Only now update original/ symlink if needed (safe if pointing to same physical directory)
if [[ -n "$RAW_SRC" ]]; then
  ORIG_PHYS=""
  [[ -d "$ROOT/original" ]] && ORIG_PHYS="$(cd "$ROOT/original" && pwd -P)"
  if [[ "$GAME_DIR" != "$ORIG_PHYS" ]]; then
    if [[ -L "$ROOT/original" ]]; then
      ln -sfn "$GAME_DIR" "$ROOT/original"
      print "Linked original -> $GAME_DIR"
    elif [[ -e "$ROOT/original" ]]; then
      die "$ROOT/original already exists as a real folder. Remove or rename it, or run ./setup.sh with no arguments."
    else
      ln -s "$GAME_DIR" "$ROOT/original"
      print "Linked original -> $GAME_DIR"
    fi
  fi
fi

# 4. Python virtual environment & build tools (capstone, pefile, tomli, numpy, Pillow, cmake, ninja)
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  print "[2/5] Creating Python virtual environment (.venv)..."
  "$PYTHON" -m venv "$ROOT/.venv"
fi
if ! "$ROOT/.venv/bin/python" -c "import capstone, pefile, tomli, numpy, PIL" 2>/dev/null \
   || [[ ! -x "$ROOT/.venv/bin/cmake" && -z "$(command -v cmake 2>/dev/null)" ]] \
   || [[ ! -x "$ROOT/.venv/bin/ninja" && -z "$(command -v ninja 2>/dev/null)" ]]; then
  print "[2/5] Installing Python build tools (capstone, pefile, numpy, Pillow, cmake, ninja)..."
  "$ROOT/.venv/bin/pip" install --upgrade pip >/dev/null
  "$ROOT/.venv/bin/pip" install -r "$ROOT/kit/requirements-dev.txt"
else
  print "[2/5] Python build environment ready"
fi
export PATH="$ROOT/.venv/bin:$PATH"

# 5. Rebase runtime DLLs & disassemble from address-only manifests (no Ghidra!)
print "[3/5] Rebasing DLLs and disassembling from manifests (Capstone, ~15s)..."
"$ROOT/.venv/bin/python" "$ROOT/tools/rebase_pe.py" --verify "$ROOT/original"
"$ROOT/.venv/bin/python" "$ROOT/tools/disasm_manifest.py"

# 6. Translate x86 -> C -> ARM64 & build DreamfallRecomp.app
print "[4/5] Translating and building DreamfallRecomp.app (first build downloads & builds FFmpeg/SDL3)..."
"$ROOT/.venv/bin/python" "$ROOT/kit/tools/build.py" --game-dir "$ROOT" --regenerate --target app

# 7. Install ~/Applications/Dreamfall.app
print "[5/5] Installing ~/Applications/Dreamfall.app..."
"$ROOT/tools/install_app.sh"

cat <<'EOF'

============================================================
  Dreamfall for macOS is ready!
  Launch:   ~/Applications/Dreamfall.app
  Menu:     Press F10 in-game for graphics & controls
  Saves:    ~/Library/Application Support/DreamfallRecomp
  Note:     Keep this repo folder and your GOG game folder
            in place; if you move them, re-run ./setup.sh.
============================================================
EOF
