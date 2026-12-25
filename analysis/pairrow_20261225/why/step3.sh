S=/tmp/claude-0/s/096189777443/scratchpad
for s in 4 5 6 7 8; do for p in swath2 neos-1396125; do for a in $([ $((s%2)) = 0 ] && echo 0 ex eclp 1 || echo 1 eclp ex 0); do python3 $S/why/run.py $S/pkdiag2 $p $s $a 1 300 $S/why/res.jsonl; done; done; done
