#!/bin/zsh
# Play a scripted run on the GPU without a window: run_script.sh <script> [seconds] [log name]
# Frames named by the script's "dump" lines land in build/script-frames.
cd "$(dirname "$0")/.."; F=$1; S=${2:-90}; N=${3:-script}; D=$PWD/build/script-frames; P=$PWD/build/profile-script
rm -rf $D $P; mkdir -p $D $P logs/run; [[ -n $PREFS ]] && cp $PREFS $P/prefs.dat; [[ -n $SAVES ]] && cp -R $SAVES $P/saves
RECOMP_PROFILE_DIR=$P RECOMP_HOST_DUMP_DIR=$D RECOMP_SMOKE_SECONDS=$S perl -e 'alarm shift; exec @ARGV' $((S+30)) \
  build/recomp/pop_smoke --script $F original/dreamfall.exe > logs/run/$N.log 2>&1
echo "exit $?, $(ls $D | wc -l) files, $(wc -l < logs/run/$N.log) log lines"
