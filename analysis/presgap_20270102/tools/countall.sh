# 手の数え: bash countall.sh <env の python> <MPS の場所> <出力 jsonl> [書き換えた形の場所]。4 並列、1 問 200 秒まで (超えたら時間切れの行を残す)。済みの問題は飛ばす
D=$(dirname "$0"); export PY=$1 OUT=$3 WR=$4 D OPENBLAS_NUM_THREADS=1; touch $OUT
ls -Sr $2/*.mps.gz | while read f; do p=$(basename $f .mps.gz); grep -q "\"p\": \"$p\"" $OUT || echo $f; done |
xargs -P4 -I{} bash -c 'timeout 200 $PY $D/count1.py {} $OUT $WR >/dev/null 2>$OUT.$(basename {} .mps.gz).err; r=$?; [ $r = 0 ] && rm -f $OUT.$(basename {} .mps.gz).err || echo "{\"p\": \"$(basename {} .mps.gz)\", \"fail\": $r}" >> $OUT'
