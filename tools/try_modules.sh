#!/bin/zsh
# Trial translation of every library module, in parallel, with a summary
cd "$(dirname "$0")/.."; ks=(${@:-a_msvcr71 b_msvcp71 c_mss32 d_mssmp3 e_mssvoice f_mssdsp h_mssds3d i_mssdolby j_msssrs}); [[ $# == 0 ]] && ks=(${=ks}); for k in $ks; do
 (.venv/bin/python kit/tools/recomp/translate.py --game . --module $k --out build/recomp/try-$k --report build/recomp/try-$k.json > logs/translate-$k.log 2>&1 || { echo "FAIL $k"; tail -3 logs/translate-$k.log | cut -c1-500; }) & done; wait
python3 -I -c "
import json,glob
for f in sorted(glob.glob('build/recomp/try-*.json')):
    d=json.load(open(f)); print(f[17:-5],d['functions_ok'],'/',d['functions_total'],'failures',str(d['failures'])[:200],'unmodelled',str(d['unmodelled'])[:400],'gaps',str(d['table_gaps'])[:200])"
