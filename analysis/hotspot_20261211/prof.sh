#!/bin/bash
# 1 問を perf record (cpu-clock、499 Hz、フレームポインタの呼び出しの鎖) で解き、自身の時間・子を含む時間の上位を出す。
# 使い方 (計測用の作業コピーの根から): bash analysis/hotspot_20261211/prof.sh 版(base|v3) 問題 秒 スレッド
#   → analysis/hotspot_20261211/out/<版>_<問題>_<スレッド>t.{result.json,self.txt,children.txt}
# 版は INST_<版> (pip install --target で入れた所) を PYTHONPATH の先頭に置いて切り替える。perf.data は PERFDIR に置き、コミットしない。
set -u
P=/usr/lib/linux-tools/6.8.0-155-generic/perf
D=analysis/hotspot_20261211/out; mkdir -p $D
v=$1; prob=$2; tl=$3; th=$4
inst=${INST_DIR:?}/inst-$v
tag=${v}_${prob}_${th}t
data=${PERFDIR:?}/$tag.data
env $(env | grep -o '^ENOMOTO_[A-Z_0-9]*' | sed 's/^/-u /') PYTHONPATH=$inst ENOMOTO_T_MIP_SEED=1 \
  $P record -F 499 -g --call-graph fp -o $data -- python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$prob.mps --time-limit $tl --threads $th \
  2>/dev/null | tail -1 > $D/$tag.result.json
$P report -i $data --no-children --sort symbol --stdio --percent-limit 0.2 2>/dev/null | grep -E '^ +[0-9]' | sed 's/[ \t]*$//' | head -80 > $D/$tag.self.txt
$P report -i $data --children --sort symbol --stdio --percent-limit 1 -g none 2>/dev/null | grep -E '^ +[0-9]' | sed 's/[ \t]*$//' | head -100 > $D/$tag.children.txt
echo "$tag $(cut -c1-120 $D/$tag.result.json)"
