#!/bin/bash
# 天井の見積り (HEAD5 の追加の依頼): 延長が起きる 18 問を既定 (tip) と PRBEXT=0 (xPRB) で解き終わるまで (1T・600 秒・1 本ずつ)。
# 使い方 (リポジトリの根から): ceil.sh 秒数 → その秒数を過ぎたら次の (問題, 種) に入らず終わる (途中の push のため)。同じ命令で続きから回る。結果は res_ceil.jsonl
D=analysis/worse031_20261223; T0=$SECONDS
J="reblock166:1 maritime-jg3d9:1 physiciansched3-4:1 physiciansched3-3:1 piperout-27:1 piperout-d27:1 piperout-d20:1 s55:1 neos-4722843-widden:1 neos-4724674-aorere:1 neos-4260495-otere:1 neos-4805882-barwon:1 neos-4306827-ravan:1 neos-578379:1 ex9:1 rail01:1 rail02:1 neos-3555904-turama:1"
for s in 2 3; do for p in neos-4722843-widden neos-4724674-aorere neos-4260495-otere neos-4805882-barwon; do J="$J $p:$s"; done; done
for j in $J; do
  p=${j%:*}; s=${j#*:}
  [ "$(grep -c "\"$p\", \"threads\": 1, \"seed\": $s," $D/res_ceil.jsonl 2>/dev/null)" = 2 ] && continue
  [ $((SECONDS - T0)) -gt "$1" ] && { echo "区切り: 残りあり ($j から)"; exit 0; }
  python3 -u $D/run.py abl --jobs $p:1:$s --out res_ceil.jsonl --arms tip xPRB=ENOMOTO_MIP_PRBEXT=0 || exit 1
done
echo "全部済み"
