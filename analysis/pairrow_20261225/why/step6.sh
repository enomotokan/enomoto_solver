# 見ていない種 9〜16。害の 2 問は切・入・ecn、得の 2 問は切・入 (ecn は上限に届かず入と同じ前処理)。種ごとに腕の順を回す
S=/tmp/claude-0/s/096189777443/scratchpad
for s in 9 10 11 12 13 14 15 16; do
  case $((s%3)) in 0) o="0 1 ecn";; 1) o="1 ecn 0";; *) o="ecn 0 1";; esac
  for p in neos-1456979 swath3; do for a in $o; do python3 $S/why/run.py $S/pkdiag3 $p $s $a 1 300 $S/why/res9.jsonl; done; done
  for p in swath2 neos-1396125; do for a in ${o/ecn/}; do python3 $S/why/run.py $S/pkdiag3 $p $s $a 1 300 $S/why/res9.jsonl; done; done
done
