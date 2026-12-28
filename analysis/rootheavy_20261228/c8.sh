# c (ENOMOTO_XO_PUSH_TRIAL) の本番の比べ: 8 問を直列、元の並びと並べ替え 1、腕の順は問題ごとに入れ替え。bash c8.sh <作業の置き場> [ビルド済みの作業木] (済んだものは飛ばすので、時間の上限で止まったら同じコマンドで続ける)
cd "$(dirname "$0")"; SW=${2:+$2/analysis/rootheavy_20261228/}sweep.py; export FULL=1; M=../../.git/measuring; printf "pid $$\nwhat rootheavy c8\n" > $M; trap "rm -f $M" EXIT
off() { SUF=off$2 PERM=$2 python3 $SW c8.jsonl 900 1 $W $3 $1; }
trial() { SUF=trial$2 PERM=$2 ENOMOTO_XO_PUSH_TRIAL=1 python3 $SW c8.jsonl 900 1 $W $3 $1; }
W=$1; i=0
for s in "" 1; do for q in neos-1354092:miplib chromaticindex1024-7:miplib neos-4532248-waihi:miplib neos-631710:miplib neos-5251015:mitt savsched1:mitt graph40-40:mitt woodlands09:mitt; do
  i=$((i+1)); if [ $((i%2)) = 1 ]; then off ${q%:*} "$s" ${q#*:}; trial ${q%:*} "$s" ${q#*:}; else trial ${q%:*} "$s" ${q#*:}; off ${q%:*} "$s" ${q#*:}; fi
done; done
