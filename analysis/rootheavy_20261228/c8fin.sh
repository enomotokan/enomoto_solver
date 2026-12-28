# 途中の基底から単体を始める形 (既にある札 ENOMOTO_XO_PUSH_FINISH: 今の時間切れの所で、残りを近い境界に置いた基底から仕上げの単体へ) を 8 問で 1 回だけ。c8.sh が終わるのを待つ
# bash c8fin.sh <作業の置き場> <ビルド済みの作業木>
cd "$(dirname "$0")"; while pgrep -f "[c]8.sh $1 " > /dev/null; do sleep 5; done
export FULL=1 SUF=fin ENOMOTO_XO_PUSH_FINISH=1; M=../../.git/measuring; printf "pid $$\nwhat rootheavy c8fin\n" > $M; trap "rm -f $M" EXIT; SW=$2/analysis/rootheavy_20261228/sweep.py
python3 $SW c8.jsonl 900 1 $1 miplib neos-1354092 chromaticindex1024-7 neos-4532248-waihi neos-631710
python3 $SW c8.jsonl 900 1 $1 mitt neos-5251015 savsched1 graph40-40 woodlands09
