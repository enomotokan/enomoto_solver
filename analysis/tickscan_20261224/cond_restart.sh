export S=/tmp/claude-0/s/696821459100/scratchpad LD_LIBRARY_PATH=/usr/local/lib OPENBLAS_NUM_THREADS=1
one(){ case $2 in def) e=X=1;; er) e=ENOMOTO_SIMPLEX_TINY_SKIP=er;; r0) e="ENOMOTO_SIMPLEX_TINY_SKIP=r ENOMOTO_T_SIMPLEX_TINY_ALPHA=0";; esac
 o=$(env $e ENOMOTO_DEBUG_EXT_ITERS=1 LPF=$1 ENOMOTO_REPLAY_MODE=$3 timeout 100 bash $S/rp3.sh); r=$(echo "$o" | grep -oE "(Optimal|[A-Z][A-Za-z]+) after [0-9]+ iters [0-9.]+s"); b=$(echo "$o" | grep -oE 'stalled at iter=[0-9]+' | cut -d= -f2 | paste -sd+); echo "$(basename $(dirname $1))/$(basename $1) $2 $3 ${r:-時間切れ} [${b:-0}]"; }
export -f one
for f in $S/dmp7/*.bas $S/dmp9/*.bas; do l=${f%.bas}; for n in def er r0; do for m in warm warm:3/1 warm:2/3 warm:1/5; do echo "$l $n $m"; done; done; done | xargs -P 4 -L1 bash -c 'one $0 $1 $2' > $S/cond3.txt
python3 - <<'P'
import math
from collections import defaultdict
R=defaultdict(dict)
for l in open('/tmp/claude-0/s/696821459100/scratchpad/cond3.txt'):
    p=l.split(); b=sum(map(int,p[-1][1:-1].split('+'))); ok='after' in p; R[p[0],p[2]][p[1]]=((int(p[5]) if ok else 100000)+b,float(p[7][:-1]) if ok else 100,p[3],b)
V=list(R.values()); f=[v for v in V if v['er'][3]]
print('やめた組',len(f),'/',len(V))
for a in ('def','er','r0'):
    g=lambda W:round(math.exp(sum(math.log(v[a][0]+10) for v in W)/len(W)),1)
    print(a,'反復 (やめる前の分も足す) 相乗平均 全部',g(V),'やめた組',g(f),'最大',max(v[a][0] for v in V),'和',sum(v[a][0] for v in V),'秒の和',round(sum(v[a][1] for v in V),1),'Optimal 以外',sum(v[a][2]!='Optimal' for v in V),'既定より反復が多い組',sum(v[a][0]>v['def'][0] for v in f))
P
