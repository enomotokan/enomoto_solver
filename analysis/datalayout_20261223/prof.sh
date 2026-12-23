#!/bin/bash
# 双対証明の並べ替え (HOTSPOT 候補 6) の前に、先端で時間の割合を取り直す。hotspot_20261211/prof.sh の写し。
# 使い方 (本体の根から): bash analysis/datalayout_20261223/prof.sh <作業木> <問題> <秒> <スレッド>
#   作業木の python/ (フレームポインタ・行番号つき、LTO fat・CGU 1・PGO なしで build した .so) で解く。
#   → analysis/datalayout_20261223/out/<問題>_<スレッド>t.{result.json,self.txt,children.txt}。perf.data は $PERFDIR (コミットしない)。
set -u
P=$(ls /usr/lib/linux-tools/*/perf | head -1)
D=analysis/datalayout_20261223/out; mkdir -p $D
wt=$1; prob=$2; tl=$3; th=$4
tag=${prob}_${th}t
data=${PERFDIR:?}/$tag.data
CACHE=/home/user/es_coll/.miplib_cache; [ -d $CACHE ] || CACHE=.miplib_cache
env $(env | grep -o '^ENOMOTO_[A-Z_0-9]*' | sed 's/^/-u /') PYTHONPATH=$wt/python ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 \
  $P record -F 499 -g --call-graph fp -o $data -- python3 $wt/scripts/run_miplib_benchmark.py --worker-ours $CACHE/$prob.mps --time-limit $tl --threads $th \
  2>/dev/null | tail -1 > $D/$tag.result.json
$P report -i $data --no-children --sort symbol --stdio --percent-limit 0.2 2>/dev/null | grep -E '^ +[0-9]' | sed 's/[ \t]*$//' | head -80 > $D/$tag.self.txt
$P report -i $data --children --sort symbol --stdio --percent-limit 1 -g none 2>/dev/null | grep -E '^ +[0-9]' | sed 's/[ \t]*$//' | head -100 > $D/$tag.children.txt
echo "$tag $(cut -c1-120 $D/$tag.result.json)"
grep -E "apply_dual_proofs|proof_absorb|proof" $D/$tag.self.txt | head -5
