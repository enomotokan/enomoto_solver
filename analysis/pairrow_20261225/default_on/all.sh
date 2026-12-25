#!/bin/bash
# 既定を入にした版 (es_ex9n) の確かめを全部、順に
S=/tmp/claude-0/s/096189777443/scratchpad; V=$S/ver; R=/home/user/enomoto_solver
while pgrep -f "pip wheel" >/dev/null; do sleep 5; done
[ -d $S/pkdef/enomoto_solver ] || { echo "wheel なし"; exit 1; }
export PYTHONPATH=$S/pkdef OPENBLAS_NUM_THREADS=1
echo "== check_default"; python3 $R/analysis/protoscreen_20261124/check_default.py 2>&1 | tail -8
echo "== fuzz 1T"; python3 $V/fuzz_def.py 1 150 pkdef | tee $V/f1.txt | grep -oE "^mip[a-z_0-9]+|rc=[^ ]+|bad [0-9]+ of [0-9]+" | paste -sd' ' | sed 's/mip_/\nmip_/g'
echo "== fuzz 4T"; python3 $V/fuzz_def.py 4 60 pkdef | tee $V/f4.txt | grep -oE "^mip[a-z_0-9]+|rc=[^ ]+|bad [0-9]+ of [0-9]+" | paste -sd' ' | sed 's/mip_/\nmip_/g'
echo "== 専用 1T 1000・4T 400"
for i in 0 1 2 3; do ENOMOTO_MIP_THREADS=1 python3 $R/scripts/mip_fuzz_pairrow.py 250 $((20000+i*250)) 2>&1 | tail -1 & done; wait
for i in 0 1; do ENOMOTO_MIP_THREADS=4 python3 $R/scripts/mip_fuzz_pairrow.py 200 $((30000+i*200)) 2>&1 | tail -1; done
echo "== LP fuzz"
for a in "3000 simplex" "2000 auto" "1500 ipm_crossover"; do python3 $R/scripts/lp_fuzz_vs_highs.py $a 2>&1 | tail -1 | sed "s/^/$a: /" & done; wait
for th in 1 4; do ENOMOTO_MIP_THREADS=$th python3 $R/scripts/lp_fuzz_wide.py 400 0 mip 2>&1 | tail -1 | sed "s/^/wide mip ${th}T: /"; done
python3 $R/scripts/lp_fuzz_wide.py 1000 0 lp 2>&1 | tail -1 | sed "s/^/wide lp: /"
echo "== P58 1T の道筋"; python3 $V/path_def.py $S/pkdef $V/path_p58_def.jsonl 4 1 300 $(python3 -c "import json;print(*json.load(open('$R/analysis/pairrow_20261225/sets.json'))['p58'])")
python3 - <<'P'
import json
R={}
for r in map(json.loads,open('/tmp/claude-0/s/096189777443/scratchpad/ver/path_p58_def.jsonl')): R[r['problem'],r['arm']]=r
ps=sorted({k[0] for k in R}); d=[p for p in ps if R[p,'0']['lines']!=R[p,'d']['lines']]
print(len(ps),'問、ログが違う',len(d),d,'縮約が違う',[p for p in ps if R[p,'0']['hash']!=R[p,'d']['hash']])
P
echo "== cargo test (es_ex9n)"
cd /home/user/es_ex9n; F='target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]'
LD_LIBRARY_PATH=/usr/local/lib cargo test --release --config "$F" 2>&1 | grep -E "^test result|FAILED|panicked" | head
ENOMOTO_MIP_THREADS=4 LD_LIBRARY_PATH=/usr/local/lib cargo test --release --config "$F" --lib mip:: 2>&1 | grep -E "^test result|FAILED|panicked" | head
echo "== 終わり"
