#!/bin/zsh
# Run the headless host: run_headless.sh [seconds] [name]; the log goes to logs/run/<name>.log
cd "$(dirname "$0")/.."; S=${1:-20}; L=logs/run/${2:-last}.log; mkdir -p logs/run
RECOMP_PROFILE_DIR=$PWD/build/profile RECOMP_MAX_SECONDS=$S RECOMP_MAX_FRAMES=${FRAMES:-2000} perl -e 'alarm shift; exec @ARGV' $((S+25)) build/recomp/pop_headless original/dreamfall.exe > $L 2>&1
echo "exit $?, $(wc -l < $L) lines in $L"
