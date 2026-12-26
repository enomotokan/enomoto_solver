# czrun.sh 版 : 厚くした対称の問題の突き合わせ
S=/tmp/claude-0/s/646460386404/scratchpad; v=$1
R="ENOMOTO_MIP_SYMCUT=1 ENOMOTO_MIP_ORBROWS_CHECK=1 ENOMOTO_MIP_ROOTRESTART2=none ENOMOTO_T_MIP_RESTART_FIRST_FAC=0.0000001"
T="$R ENOMOTO_T_MIP_TREE_RESTART_FIRST=2 ENOMOTO_T_MIP_TREE_RESTART_EVERY=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_MIP_TREE_RESTART_GUARD=x"
run() { n=$1 th=$2 s=$3 e=$4; mkdir -p $S/sck/$n; rm -f $S/sck/$n/* $S/sc_$n.jsonl; MF_KEEPLOG=$S/sck/$n MF_LOG=1 MF_ENV="$e" OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/es_ab/$v/python nice -n 19 python3 $S/mftool/run.py $S/sc_$n.jsonl $S/${5:-mftrue}.jsonl $th $s 10 ${6:-$S/cz/*.mps $S/cy/*.mps} > /dev/null 2>&1; }
run zroot1 1 0 "$R"
run zall1 1 1 "$R ENOMOTO_MIP_RESTART_KEEP_ALL_CUTS=1" & run ztree1 1 2 "$T" & run zcarry1 1 3 "$R ENOMOTO_MIP_DROPFIXED_CARRY=1" & run zroot1b 1 4 "$R" & wait
run zroot4 4 1 "$R"; run zall4 4 2 "$R ENOMOTO_MIP_RESTART_KEEP_ALL_CUTS=1"
# オービトープのある問題 (試作は動かないはず。動いたら門の漏れ)
run zorb1 1 5 "$T" mftrue "$S/mf/*.mps"
python3 $S/scsum.py zroot1 zall1 ztree1 zcarry1 zroot1b zroot4 zall4 zorb1; echo ALLDONE
