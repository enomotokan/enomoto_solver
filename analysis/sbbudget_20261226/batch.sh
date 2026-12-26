# 強分枝の予算を HiGHS の大きさ (SB_BUDGET_HIGHS = 100000 + 0.5 倍) にする腕 sbh と既定 def を、1T・300 秒・種 1〜3 で同じ問題・種を続けて直列に。奇数の種は def が先、偶数は sbh が先。
# 予算の数え (sbq_*) を取るため、両腕とも ENOMOTO_MIP_DYNCOUNT=1 (数えるだけで道筋は変わらない)。1 回の上限が 2 時間なので、時間の上限で区切り、同じ行を何度でも呼び直せる (済みは飛ばす)。
# 使い方: bash batch.sh <版の置き場> <始めてよい時間の上限 (秒)>
cd "$(dirname "$0")"; export OPENBLAS_NUM_THREADS=1; T0=$SECONDS
for s in 1 2 3; do for p in csched008 supportcase33 tr12-30 neos5 unitcal_7 fiball neos-911970 mas76 swath3 pk1 neos-1456979 rout timtab1; do
  A="def sbh"; [ $((s % 2)) = 0 ] && A="sbh def"
  [ $((SECONDS - T0)) -gt $2 ] && { echo "区切り"; exit; }
  for a in $A; do e=; [ $a = sbh ] && e=ENOMOTO_MIP_SB_BUDGET_HIGHS=1; python3 run.py $1 $p 1 $s 300 ours $a ENOMOTO_MIP_DYNCOUNT=1 $e; done
done; done; echo 全部済み
