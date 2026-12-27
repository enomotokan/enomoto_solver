# 1T・300 秒・種 1〜3、同じ台・直列。問題と種ごとに、先端 (def)・HiGHS (highs)・12-23 の版 (d23) を続けて回し、始める腕を種で替える。済みは飛ばす
# 使い方: bash batch.sh <版の置き場の親>
S=$1; cd "$(dirname "$0")"; export OPENBLAS_NUM_THREADS=1
def() { python3 run.py $S/pl27 $1 1 $2 300 ours def; }; hi() { python3 run.py $S/pl27 $1 1 $2 300 highs highs; }; d23() { python3 run.py $S/p23 $1 1 $2 300 ours d23; }
for s in 1 2 3; do for p in ex9 neos-911970 dano3_3 csched008 neos-4413714-turia; do
  case $s in 1) A="def hi d23";; 2) A="hi d23 def";; 3) A="d23 def hi";; esac
  for a in $A; do $a $p $s; done
done; done; echo 全部済み
