S=/tmp/claude-0/s/096189777443/scratchpad
for t in 4 1; do for s in 1 2 3; do for a in $([ $((s%2)) = 0 ] && echo 0 1 || echo 1 0); do python3 $S/why/run.py $S/pkdiag2 swath3 $s $a $t 600 $S/why/res4.jsonl; done; done; done
