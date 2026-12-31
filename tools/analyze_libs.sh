#!/bin/zsh
# Run Ghidra headless analysis over the Miles modules, three at a time.
# Requires GHIDRA_HOME and JAVA_HOME to be set.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${GHIDRA_HOME:?Set GHIDRA_HOME to your extracted Ghidra 12.1.3 directory}"
: "${JAVA_HOME:?Set JAVA_HOME to your JDK directory}"
mkdir -p logs
mods=(${@:-mss32.dll mssmp3.asi mssvoice.asi mssdsp.flt mssds3d.flt mssdolby.flt msssrs.flt})
one() {
  .venv/bin/python tools/analyze.py --ghidra-home "$GHIDRA_HOME" --java-home "$JAVA_HOME" --max-memory 3G --only "$1" \
    > "logs/ghidra-$1.log" 2>&1 \
    && echo "ok $1 $(wc -l < "analysis/decompiled/$1/functions.tsv")" \
    || { echo "FAIL $1"; tail -3 "logs/ghidra-$1.log"; }
}
for m in $mods; do
  while (( ${#jobstates} >= 3 )); do sleep 1; done
  one "$m" &
done
wait
