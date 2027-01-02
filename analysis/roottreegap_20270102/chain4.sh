S=/tmp/claude-0/s/447483074584/scratchpad; cd /home/user/enomoto_solver/analysis/roottreegap_20270102; source $S/savefn.sh
while pgrep -f "runq.py inft.jsonl" >/dev/null; do sleep 3; done
save "INFTIGHT の入切 (1T、発火した 6 問)"
(cd /home/user/es_rtgd; CARGO_TARGET_DIR=$PWD/target cargo build --release > $S/bld.out 2>&1 || { echo ビルド失敗; exit 1; }; cp target/release/lib_core.so python/enomoto_solver/_core.so; git diff > /home/user/enomoto_solver/analysis/roottreegap_20270102/diag.patch) || exit 1
echo ビルド済み
python3 runo.py 1 1,2 300; save "やり直しの得の出所 (def・force・nocut・alt)"
export RTG_P=$(python3 -c "
from common import *
print(','.join(p for p in B+C if p not in ('supportcase42','lotsize')))")
python3 runq.py pa18.jsonl /home/user/es_rtgd/python 1 1,2 300 "def=ENOMOTO_RTG_X=0;pa=ENOMOTO_MIP_OBJUB=apql3h;ctl=ENOMOTO_MIP_OBJUB=apql3h,ENOMOTO_RTG_UBNO=1"
save "OBJUB=apql3h・上下限を書かない対照・既定"
W=/home/user/es_rtgd/python; ARM="def=ENOMOTO_RTG_X=0;rlb=ENOMOTO_RTG_RLB=1;rlbw=ENOMOTO_RTG_RLB=w"
RTG_P=roll3000 python3 runq.py rlb.jsonl $W 1 1,2,3,4,5,6,7,8 600 "$ARM"
RTG_P=neos-3024952-loue,uct-subprob,n3div36,leo1 python3 runq.py rlb.jsonl $W 1 1,2 300 "$ARM"
# P58: 既定を種 1 で 300 秒走らせ、木の再スタートの見張りが R で止めたか通した問題だけを比べる
export RTG_P=$(python3 -c "
import json;print(','.join(sorted({x[0] for s in json.load(open('../scipslow_20261119/shards_P.json'))['shards'] for x in s}-{'roll3000'})))")
python3 runq.py rlb.jsonl $W 1 1 300 "def=ENOMOTO_RTG_X=0"
export RTG_P=$(python3 - <<'P'
import glob,gzip,json,os,re
ps=os.environ["RTG_P"].split(",")
from common import short
print(",".join(p for p in ps if any(re.search(r"TRSTAT: .*guard (R|pass)",l) for l in gzip.open(f"logs/rlb_{short(p)}_def_1_t1.log.gz","rt",errors="replace"))))
P
); echo "見張り R か通過: $RTG_P"
[ -n "$RTG_P" ] && python3 runq.py rlb.jsonl $W 1 1,2 300 "$ARM"
save "見張り R の残りの見積もりを下界の伸びから出す腕"
