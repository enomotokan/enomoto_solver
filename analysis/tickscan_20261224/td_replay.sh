cd /home/user/enomoto_solver; S=/tmp/claude-0/s/696821459100/scratchpad; export S
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1; mkdir -p $S/dmp7 $S/dmp9
r(){ PYTHONPATH=$S/py6 ENOMOTO_SIMPLEX_TINY_SKIP=e ENOMOTO_T_SIMPLEX_TINY_TD=$2 ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=$S/$1 python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/nursesched-medium04.mps --time-limit 600 --threads 1 > $S/$1/log 2>&1; }
r dmp7 1e-7 & r dmp9 1e-9 & wait; unset ENOMOTO_MIP_LOG ENOMOTO_T_MIP_SEED
one(){ l=$1; n=$2; m=$3; case $n in def) e=X=1;; td7) e="ENOMOTO_SIMPLEX_TINY_SKIP=e ENOMOTO_T_SIMPLEX_TINY_TD=1e-7";; td8) e="ENOMOTO_SIMPLEX_TINY_SKIP=e ENOMOTO_T_SIMPLEX_TINY_TD=1e-8";; td9) e="ENOMOTO_SIMPLEX_TINY_SKIP=e ENOMOTO_T_SIMPLEX_TINY_TD=1e-9";; esac
 r=$(env $e LPF=$l ENOMOTO_REPLAY_MODE=$m timeout 100 bash $S/rp2.sh | grep -oE "(Optimal|[A-Z][A-Za-z]+) after [0-9]+ iters [0-9.]+s"); echo "$(basename $(dirname $l))/$(basename $l) $n $m ${r:-時間切れ}"; }
export -f one
for f in $S/dmp7/*.bas $S/dmp9/*.bas; do l=${f%.bas}; for n in def td7 td8 td9; do for m in warm warm:3/1 warm:2/3 warm:1/5; do echo "$l $n $m"; done; done; done | xargs -P 4 -L1 bash -c 'one $0 $1 $2' > $S/td2.txt
wc -l $S/td2.txt
python3 - <<'P'
import os,re,math
from collections import defaultdict
R=defaultdict(dict)
for l in open(os.environ['S']+'/td2.txt'):
    p=l.split(); it=int(p[5]) if len(p)>5 and p[4]=='after' else 100000
    R[(p[0],p[2])][p[1]]=(it,p[3])
arms=['def','td7','td8','td9']
bylp=defaultdict(list)
for (lp,m),v in R.items(): bylp[lp].append([v[a][0] for a in arms])
for lp,x in sorted(bylp.items(), key=lambda t:(t[0].split('/')[0], int(re.search(r'_r(\d+)',t[0]).group(1)))): print(lp, ' | '.join(' '.join(str(r[i]) for r in x) for i in range(4)))
al=[r for x in bylp.values() for r in x]
print('相乗平均', [round(math.exp(sum(math.log(r[i]+10) for r in al)/len(al)),1) for i in range(4)], '最大',[max(r[i] for r in al) for i in range(4)], '和',[sum(r[i] for r in al) for i in range(4)])
P
