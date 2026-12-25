# 見ていない種 9〜16 で切・入だけ (害が本物かの確かめ)。種の数と判定 (片方だけ解けた組の符号検定) は回す前に決めた
S=/tmp/claude-0/s/096189777443/scratchpad
for s in 9 10 11 12 13 14 15 16; do for p in neos-1456979 swath3; do for a in $([ $((s%2)) = 0 ] && echo 0 1 || echo 1 0); do python3 $S/why/run.py $S/pkdiag2 $p $s $a 1 300 $S/why/res.jsonl; done; done; done
