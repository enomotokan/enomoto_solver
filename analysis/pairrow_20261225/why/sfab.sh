# SUBFIX の直しの切・入: P58 で効いた roll3000 と、害を見つけた neos-1456979 (種 6・12)・roi5alpha10n8。1 本ずつ直列
# sfab.sh <種の並び roll3000> … 済みは飛ばす。出力 sfab.jsonl
S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver; O=$S/why/sfab.jsonl; touch $O; mkdir -p $S/why/sfablog
one(){ # 問題 種 スレッド 腕
 grep -q "\"problem\": \"$1\", \"seed\": $2, \"threads\": $3, \"arm\": $4," $O && return
 ( unset ${!ENOMOTO_@}; export ENOMOTO_MIP_SUBFIX_SAMEC=$4 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=$2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/pksfn; cd /
   d=$(python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/$1.mps --time-limit 300 --threads $3 2>$S/why/sfablog/$1_s$2_t$3_c$4.log | grep '^{' | tail -1)
   f=$(grep -c 'again after a conflict' $S/why/sfablog/$1_s$2_t$3_c$4.log); gzip -f $S/why/sfablog/$1_s$2_t$3_c$4.log
   echo "{\"problem\": \"$1\", \"seed\": $2, \"threads\": $3, \"arm\": $4, \"fire\": $f, ${d#\{}" >> $O ); }
pair(){ if [ $(($2%2)) = 1 ]; then one $1 $2 $3 0; one $1 $2 $3 1; else one $1 $2 $3 1; one $1 $2 $3 0; fi; }
for s in $1; do for t in 1 4; do pair roll3000 $s $t; done; done
for s in $2; do for t in 1 4; do pair neos-1456979 $s $t; done; done
for s in $3; do for t in 1 4; do pair roi5alpha10n8 $s $t; done; done
python3 - <<'P'
import json
for r in map(json.loads,open('/tmp/claude-0/s/096189777443/scratchpad/why/sfab.jsonl')): print(r['problem'],'種',r['seed'],'T',r['threads'],'直し',r['arm'],'発動',r['fire'],r['status'],round(r['time'],1),r.get('objective'),r.get('bound'),r.get('nodes'))
P
