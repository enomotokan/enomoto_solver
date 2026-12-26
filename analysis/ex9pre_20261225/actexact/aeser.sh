# 補償を省く形の秒: 並列の走りで遅く見えた問題を 1T・種 1 で直列に、切・入・入・切
S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver; O=$S/aeser.jsonl
for p in neos-860300 neos5 roll3000 eil33-2 h80x6320d mc11 physiciansched6-2 neos17 neos-960392 30n20b8; do for a in 0 1 1 0; do
 ( unset ${!ENOMOTO_@}; export ENOMOTO_MIP_ACTEXACT=$a ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/pkae2; cd /
 d=$(python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/$p.mps --time-limit 300 --threads 1 2>/dev/null | grep '^{' | tail -1); echo "{\"problem\": \"$p\", \"arm\": $a, ${d#\{}" >> $O ); done; done
python3 - <<'P'
import json,math
from collections import defaultdict
R=defaultdict(lambda:defaultdict(list))
for r in map(json.loads,open('/tmp/claude-0/s/096189777443/scratchpad/aeser.jsonl')): R[r['problem']][r['arm']].append(r)
v=[]
for p,d in R.items():
    t={a:[round(x['time'],1) for x in d[a]] for a in(0,1)}; q=sum(math.log(x) for x in t[1])/len(t[1])-sum(math.log(x) for x in t[0])/len(t[0]); v.append(q); print(p,'切',t[0],'入',t[1],'比',round(math.exp(q),3),{x['nodes'] for a in d for x in d[a]})
print('全体',round(math.exp(sum(v)/len(v)),3))
P
