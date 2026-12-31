#!/bin/zsh
# Run the windowed app: run_app.sh [seconds, 0 = until closed] [name]. EVERY=60 also saves every 60th frame
# to build/app-frames: 18 MB each at full resolution, and each one costs the game about two frames.
cd "$(dirname "$0")/.."; S=${1:-30}; N=${2:-app}; D=$PWD/build/app-frames; rm -rf "$D"; mkdir -p "$D" logs/run
export RECOMP_PROFILE_DIR=${RECOMP_PROFILE_DIR:-"$HOME/Library/Application Support/DreamfallRecomp"}
[[ -n $EVERY ]] && export RECOMP_HOST_DUMP_DIR="$D" RECOMP_HOST_DUMP_EVERY=$EVERY
build/DreamfallRecomp.app/Contents/MacOS/DreamfallRecomp --exe "$PWD/original/dreamfall.exe" > "logs/run/$N.log" 2>&1 & P=$!
if [[ $S == 0 ]]; then wait $P; else for i in {1..$S}; do kill -0 $P 2>/dev/null || break; sleep 1; done; kill -0 $P 2>/dev/null && { echo "alive after ${S}s"; kill $P; } || echo "ended early"; fi
echo "$(ls "$D" | wc -l) frames, $(wc -l < "logs/run/$N.log") log lines"
