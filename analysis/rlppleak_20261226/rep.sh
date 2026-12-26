# rep.sh <版> <mps> <スレッド> <秒> <種の始め> <終わり> [環境]: 種ごとの答えを数える
S=/tmp/claude-0/s/987882697773/scratchpad; v=$1 f=$2 t=$3 tl=$4 a=$5 b=$6; shift 6; cd $S/mf; O=o_$$.json
for i in $(seq $a $b); do rm -f $O; env "$@" PYTHONPATH=/home/user/es_v/$v/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$t ENOMOTO_T_MIP_SEED=$i ENOMOTO_MIP_LOG=1 python3 tool/run.py --one $f $tl $t $S/mf/$O > rep_$v.log 2>&1; python3 -c "
import json,os
r=json.load(open('$O')) if os.path.exists('$O') else None
print(('落ちた' if r is None else (r['status'],round(r['objective'],4) if r['objective'] is not None else None,round(r['bound'],4))), '捨てた箱' if 'fixes discarded' in open('rep_$v.log').read() else '')"; done | sort | uniq -c; rm -f $O
