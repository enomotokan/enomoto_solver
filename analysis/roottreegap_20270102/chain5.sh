S=/tmp/claude-0/s/447483074584/scratchpad; cd /home/user/enomoto_solver/analysis/roottreegap_20270102; source $S/savefn.sh
while pgrep -f "scratchpad/chain4.sh" >/dev/null; do sleep 5; done
A="off=;on=ENOMOTO_MIP_INFTIGHT=1"
RTG_P=neos-3046615-murg python3 runq.py inft.jsonl $S/inftpy 1 4,5,6,7,8,9,10,11,12,13,14,15 300 "$A"
RTG_P=neos-3046615-murg,nu25-pr12,gen-ip002,gen-ip054 python3 runq.py inft.jsonl $S/inftpy 4 1,2,3 300 "$A"
save "INFTIGHT: murg の種の追加と 4T"
