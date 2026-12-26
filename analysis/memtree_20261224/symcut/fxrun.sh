# fxrun.sh 版 : 固定を軌道で広げる試作 SYMFIXW の突き合わせ
S=/tmp/claude-0/s/646460386404/scratchpad; v=$1
R="ENOMOTO_MIP_SYMCUT=1 ENOMOTO_MIP_ORBROWS_CHECK=1 ENOMOTO_MIP_ROOTRESTART2=none ENOMOTO_T_MIP_RESTART_FIRST_FAC=0.0000001"
T="$R ENOMOTO_T_MIP_TREE_RESTART_FIRST=2 ENOMOTO_T_MIP_TREE_RESTART_EVERY=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_MIP_TREE_RESTART_GUARD=x"
run() { n=$1 th=$2 s=$3 e=$4; mkdir -p $S/sck/$n; rm -f $S/sck/$n/* $S/sc_$n.jsonl; MF_KEEPLOG=$S/sck/$n MF_LOG=1 MF_ENV="$e" OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/es_ab/$v/python nice -n 19 python3 $S/mftool/run.py $S/sc_$n.jsonl $S/${5:-mftrue}.jsonl $th $s 10 ${6:-$S/cz/*.mps $S/cy/*.mps} > /dev/null 2>&1; }
W="ENOMOTO_MIP_SYMFIXW=1"
run fw1 1 0 "$R $W" & run fo1 1 1 "$R $W ENOMOTO_MIP_SYMCUT=0" & run ft1 1 2 "$T $W" & run fc1 1 3 "$R $W ENOMOTO_MIP_DROPFIXED_CARRY=1" & wait
run fw4 4 1 "$R $W"; run fk4 4 2 "$R $W ENOMOTO_MIP_RESTART_KEEP_ALL_CUTS=1"
run forb1 1 5 "$T $W" mftrue "$S/mf/*.mps"
python3 $S/fxsum.py fw1 fo1 ft1 fc1 fw4 fk4 forb1; echo ALLDONE
