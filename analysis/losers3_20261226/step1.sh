# 種 1〜3 を直列に。種ごとに当方と HiGHS の順を入れ替える
S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver/analysis/losers3_20261226/run.py
for s in 1 2 3; do [ $((s%2)) = 1 ] && o="ours highs" || o="highs ours"; for w in $o; do python3 $R $S/pkl neos-933966 4 $s 600 $w; done; done
for s in 1 2 3; do [ $((s%2)) = 1 ] && o="ours highs" || o="highs ours"; for w in $o; do python3 $R $S/pkl supportcase33 1 $s 900 $w; done; done
