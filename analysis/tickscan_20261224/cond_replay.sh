# medium04 のカットの LP (dmp7・dmp9 の書き出し) × 重み 4 通りの反復: 既定 / e / ed / es
export S=/tmp/claude-0/s/696821459100/scratchpad
one(){ [ $2 = def ] && e=X=1 || e=ENOMOTO_SIMPLEX_TINY_SKIP=$2
 r=$(env $e LPF=$1 ENOMOTO_REPLAY_MODE=$3 timeout 100 bash $S/rp3.sh | grep -oE "(Optimal|[A-Z][A-Za-z]+) after [0-9]+ iters [0-9.]+s"); echo "$(basename $(dirname $1))/$(basename $1) $2 $3 ${r:-時間切れ}"; }
export -f one
for f in $S/dmp7/*.bas $S/dmp9/*.bas; do l=${f%.bas}; for n in def e es er; do for m in warm warm:3/1 warm:2/3 warm:1/5; do echo "$l $n $m"; done; done; done | xargs -P 4 -L1 bash -c 'one $0 $1 $2' > $S/cond_r.txt
python3 - <<'P'
import math,re
from collections import defaultdict
R=defaultdict(dict)
for l in open('/tmp/claude-0/s/696821459100/scratchpad/cond_r.txt'):
    p=l.split(); ok='after' in p; R[p[0],p[2]][p[1]]=(int(p[5]) if ok else 100000,p[3],float(p[7][:-1]) if ok else 100)
A=["def","e","es","er"]; V=list(R.values()); print(len(V),'組')
for a in A:
    x=[v[a][0] for v in V]; print(a,'相乗平均(+10)',round(math.exp(sum(math.log(i+10) for i in x)/len(x)),1),'最大',max(x),'和',sum(x),'秒の和',round(sum(v[a][2] for v in V),1),'Optimal 以外',sum(v[a][1]!='Optimal' for v in V),'既定と反復が違う組',sum(v[a][0]!=v['def'][0] for v in V))
P
