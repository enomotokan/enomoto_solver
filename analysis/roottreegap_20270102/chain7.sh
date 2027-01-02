# OBJUB の腕の取り直し: a・p を足すと列の詰め (FINALDROP) が切れる混ざりを除く。nofd は既定から詰めだけを切る対照
S=/tmp/claude-0/s/447483074584/scratchpad; cd /home/user/enomoto_solver/analysis/roottreegap_20270102; source $S/savefn.sh
while pgrep -f "scratchpad/chain[456].sh" >/dev/null; do sleep 5; done
grep -q ビルド済み $S/chain6.out || { echo "chain6 のビルドがない"; exit 1; }
export RTG_P=$(python3 -c "
from common import *
print(','.join(p for p in B+C if p not in ('supportcase42','lotsize')))")
python3 runq.py pb.jsonl /home/user/es_rtgd/python 1 1,2 300 "def=ENOMOTO_RTG_X=0;nofd=ENOMOTO_MIP_FINALDROP=0;ctl=ENOMOTO_MIP_OBJUB=apql3h,ENOMOTO_RTG_FDKEEP=1,ENOMOTO_RTG_UBNO=1;pa=ENOMOTO_MIP_OBJUB=apql3h,ENOMOTO_RTG_FDKEEP=1"
save "OBJUB の腕の取り直し (列の詰めを残す) と、詰めだけを切る対照"
