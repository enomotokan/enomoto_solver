#!/bin/bash
# 残りの fuzz の問題を、4T・4 本同時で、1 問を何度もくり返して解く: bash rep_all.sh <版の python/> <結果.jsonl> <1 束の種の数> <くり返し> <束の番号の始め> <束の数> [名 ...]
# 束ごとに、全部の名を順に 1 プロセスずつ (種 = 束の番号 × 束の種の数 から) 回す。ENOMOTO_ の印は呼んだ側のものをそのまま渡す (例: ENOMOTO_T_ROWERR_GUARD=0)
D=$(cd "$(dirname "$0")" && pwd); export PYTHONPATH=$1 O=$2 K=$3 R=$4 D ENOMOTO_MIP_THREADS=4 OPENBLAS_NUM_THREADS=1; A=$5 B=$6; shift 6
[ $# = 0 ] && set -- bigbound:gen bigbound:rc bigm binpack clique components covclique eqtri equivprobe fixed_charge genlazy implbd implint mcf objclq pairrow roundoff sym_infeas symeq symmetric tailbits timelimit unitcoef vs_highs
one() { s=$(($2 * K)); o=$(timeout 3000 python3 $D/rep_fuzz.py $1 $s $K $R 2>/dev/null); rc=$?; o=$(grep -a '^{"' <<<"$o"); [ -n "$o" ] && echo "$o" >> $O; [ $rc = 0 ] || echo "{\"crash\": \"$1\", \"s0\": $s, \"rc\": $rc}" >> $O; }
export -f one
for ((i = A; i < A + B; i++)); do for n; do echo $n $i; done; done | xargs -P 4 -L 1 bash -c 'one "$@"' _
