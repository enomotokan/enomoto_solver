#!/bin/bash
# HEAD5 の依頼 (2026-12-22): ENOMOTO_MIP_SYM_UNION=3 の確かめ一式。済んだものは飛ばすので、止まったら同じ命令で続きから回る。
# リポジトリの根から: bash analysis/slow_coll_20261219/symfix/unslow/verify3.sh
# 結果は v3.jsonl (sec: node = 生成元が変わらない問題の 1T ノード数の一致、seed = 生成元が変わる問題の種 1〜3、luck = shiftreg1-4・neos-1337307 の種 1〜3)、
# fuzz は ../fuzz_union3_t{1,4}.out、check_default は ../check_default_union3.out。
# 問題の並びは nodechk3.txt (生成元が変わらない問題から数問) と changed3.txt (scan3_all.jsonl で =3 が生成元を足した問題)。
cd "$(dirname "$0")/../../../.."
export PYTHONPATH=$PWD/python
D=analysis/slow_coll_20261219/symfix/unslow; S=analysis/slow_coll_20261219/symfix; mkdir -p $D/logs3
G=$(git rev-parse --git-dir); printf 'pid %s\nwhat symfix verify3 (Gkoa)\n' $$ > $G/measuring; trap 'rm -f $G/measuring' EXIT
V=$(git rev-parse --short HEAD)
one() { # sec 問題 腕 種 スレッド 秒
  local sec=$1 p=$2 a=$3 s=$4 t=$5 tl=$6; local n=${sec}_${p}_${a}_t${t}_s$s
  grep -q "\"run\": \"$n\"" $D/v3.jsonl 2>/dev/null && return
  local x=""; [ $a = u3 ] && x=ENOMOTO_MIP_SYM_UNION=3
  local m=$PWD/.miplib_cache/$p.mps; [ -f $m ] || m=$m.gz
  local r=$(SEED=$s python3 $S/abx/tsrun3.py $PWD $m $t $tl $D/logs3/$n.log $x)
  echo "{\"run\": \"$n\", \"sec\": \"$sec\", \"problem\": \"$p\", \"arm\": \"$a\", \"seed\": $s, \"threads\": $t, \"commit\": \"$V\", \"r\": $r}" >> $D/v3.jsonl
}
for p in $(cat $D/nodechk3.txt); do for a in def u3; do one node $p $a 1 1 600; done; done
for t in 4 1; do for s in 1 2 3; do for p in $(cat $D/changed3.txt); do for a in def u3; do one seed $p $a $s $t 600; done; done; done; done
for s in 1 2 3; do for p in shiftreg1-4 neos-1337307; do for a in def u3; do one luck $p $a $s 4 600; done; done; done
for t in 1 4; do
  O=$S/fuzz_union3_t$t.out
  grep -q "^== fuzz_sym_infeas " $O 2>/dev/null && grep -A3 "^== fuzz_sym_infeas " $O | grep -q "^\(bad\|done\) " && continue
  OUT=$O bash $S/fuzz_union3.sh $t >> $O 2>&1
done
[ -s $S/check_default_union3.out ] || python3 analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_SYM_UNION=3 > $S/check_default_union3.out 2>&1
echo ALLDONE
